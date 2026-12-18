# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "requests",
# ]
# ///
"""ハチペイ ふるさと納税ポイント利用可能店舗を公式サイトのAPIから取得し、
国土地理院のジオコーダで緯度経度を付けて data/shops.json に保存する。

使い方:  uv run scripts/fetch_shops.py
"""
import base64
import json
import os
import sys
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote, unquote

import requests

API = "https://i0zhcu8mz1.execute-api.ap-northeast-1.amazonaws.com/prod/shibuya/shops"
GSI = "https://msearch.gsi.go.jp/address-search/AddressSearch?q="
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "shops.json"
CACHE = ROOT / "data" / "geocode_cache.json"
UA = {"User-Agent": "hachipay-map/1.0 (store map generator)",
      "Origin": "https://www.hachi-pay.tokyo",
      "Referer": "https://www.hachi-pay.tokyo/shop/furusato/"}

s = requests.Session()
s.headers.update(UA)


def trim_cursor(raw):
    """APIの cursor は URLエンコード済みの base64(JSON)。
    previousKeys（「前へ」用の履歴）がページごとに増えて URL が長くなり、
    20ページ程度で 422 になるため、空にしてから使う。"""
    js = json.loads(base64.b64decode(unquote(raw)))
    js["previousKeys"] = []
    return base64.b64encode(json.dumps(js, ensure_ascii=False, separators=(",", ":")).encode()).decode()


def get_json(url):
    for attempt in range(5):
        try:
            r = s.get(url, timeout=60)
            r.raise_for_status()
            return r.json()["result"]
        except Exception as e:  # noqa: BLE001
            print(f"  retry {attempt + 1}: {e}", file=sys.stderr)
            time.sleep(3 * (attempt + 1))
    raise SystemExit("API取得に失敗しました")


def fetch_all():
    """大分類ごとに1回ずつ取得する（接続先の負担を減らすため）。

    大分類を指定すると、APIはページ分けせずにその分類の全件を返す（hasMoreData=false）。
    大分類はIDではなく名前（例: 「飲食」）で指定する。公式ページのJSも同じ渡し方をしている。
    大分類の一覧は毎回APIから取るので、ふるさと納税ポイントの店がほかの分類に増えても取りこぼさない。
    1回の更新でのアクセス数: 大分類の一覧1回 + 大分類の数（現在5）。
    """
    cats = get_json(f"{API}/categories")
    rows = []
    for cat in cats:
        name = cat["name"]
        cursor = ""
        while True:
            url = (f"{API}?is_furusato=1&name=&parent={quote(name)}&middle=&child=&search="
                   f"&cursor={quote(cursor, safe='')}")
            res = get_json(url)
            rows += res["data"]
            print(f"{name}: +{len(res['data'])} (分類内 {res.get('totalCount')} 件 / 計 {len(rows)})")
            meta = res["meta"]
            # 通常は1回で終わる。API の仕様が変わってページ分けされた場合だけ続きをたどる
            if not meta.get("hasMoreData") or not meta.get("cursor"):
                break
            cursor = trim_cursor(meta["cursor"])
            time.sleep(1)
        time.sleep(1)
    return rows


# 渋谷区のおおよその範囲（これを外れた座標は誤りとみなす）
BBOX = (35.63, 35.70, 139.65, 139.73)


def in_shibuya(lat, lng):
    return BBOX[0] < lat < BBOX[1] and BBOX[2] < lng < BBOX[3]


def address(r):
    # 対象は渋谷区内の店舗のみ。pref 欄の誤記（神奈川県など）があるため都・区は固定する
    shi = (r.get("addr_shi03") or "").strip().replace("東京都", "").replace("渋谷区", "")
    return "東京都渋谷区" + shi


def short_address(addr):
    """番地まで含む住所で外れたとき用に、丁目までに切り詰める（例: 道玄坂2-29-18 → 道玄坂二丁目）"""
    import re
    m = re.match(r"(東京都渋谷区\D+?)(\d+)", addr)
    return f"{m.group(1)}{m.group(2)}丁目" if m else None


def geocode(addr, cache):
    if addr in cache:
        return cache[addr]
    try:
        r = s.get(GSI + quote(addr), timeout=30)
        r.raise_for_status()
        js = r.json()
        if js:
            lng, lat = js[0]["geometry"]["coordinates"]
            cache[addr] = [round(lat, 6), round(lng, 6), js[0]["properties"].get("title", "")]
        else:
            cache[addr] = None
    except Exception as e:  # noqa: BLE001
        print(f"  geocode error {addr}: {e}", file=sys.stderr)
        return None  # キャッシュしない（次回再試行）
    time.sleep(0.3)
    return cache[addr]


def main():
    rows = fetch_all()
    cache = json.loads(CACHE.read_text("utf-8")) if CACHE.exists() else {}
    shops, seen, ng = [], set(), 0
    for i, r in enumerate(rows):
        if r.get("del_flg") == "1":
            continue
        key = (r.get("memberstore_id"), r.get("show_name"))
        if key in seen:
            continue
        seen.add(key)
        lat = lng = None
        try:
            if r.get("app_latitude") and r.get("app_longitude"):
                lat, lng = float(r["app_latitude"]), float(r["app_longitude"])
        except ValueError:
            pass
        if lat is None or not in_shibuya(lat, lng):
            lat = lng = None
            for a in (address(r), short_address(address(r))):
                g = geocode(a, cache) if a else None
                if g and in_shibuya(g[0], g[1]):
                    lat, lng = g[0], g[1]
                    break
                print(f"  out of area: {r.get('show_name')} {a} {g}")
        if lat is None:
            ng += 1
        if i % 100 == 0:
            CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), "utf-8")
            print(f"geocode {i}/{len(rows)}")
        shops.append({
            "id": r.get("memberstore_id"),
            "name": r.get("show_name"),
            "kana": r.get("search_kana_name"),
            "cat1": r.get("parent_category"),
            "cat2": r.get("middle_category"),
            "cat3": r.get("child_category"),
            "zip": r.get("zip"),
            "addr": address(r),
            "bldg": r.get("addr_buil03") or "",
            "tel": r.get("tel") or "",
            "start": r.get("start_date"),
            "lat": lat,
            "lng": lng,
        })
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=0), "utf-8")
    shops.sort(key=sort_key)

    # 前回のデータと店舗の中身を比べ、変わったときだけ日付を更新する。
    # APIは更新日時を返さないため、「中身が変わったのを見つけた日」をデータの日付とする。
    old_text = OUT.read_text("utf-8") if OUT.exists() else ""
    prev = json.loads(old_text) if old_text else {}
    prev_shops = sorted(prev.get("shops") or [], key=sort_key)
    if prev_shops and len(shops) < len(prev_shops) * 0.5:
        raise SystemExit(f"店舗数が前回の半分未満です（{len(prev_shops)} → {len(shops)}）。取得失敗とみなして保存しません")
    jst = timezone(timedelta(hours=9))
    prev_changed = (prev.get("changed") or prev.get("updated") or "")[:10]
    if prev_shops and shops == prev_shops and prev_changed:
        changed = prev_changed
        print(f"店舗データに変化なし（最終変更 {changed}）")
    else:
        changed = datetime.now(jst).date().isoformat()
        print(f"店舗データが変わりました → {changed}")
        summary = summarize(prev_shops, shops)
        print(summary)
        # GitHub Actions のコミットメッセージ用（COMMIT_MSG_FILE が指定されたときだけ書く）
        if os.environ.get("COMMIT_MSG_FILE"):
            Path(os.environ["COMMIT_MSG_FILE"]).write_text(
                f"Update shop data {changed}（{len(prev_shops)} → {len(shops)} 件）\n\n{summary}\n", "utf-8")

    new_text = dump_shops(changed, shops)
    if new_text == old_text:
        return  # ファイルを書き換えない（コミットも発生しない）
    OUT.write_text(new_text, "utf-8")
    print(f"saved {len(shops)} shops ({ng} without coordinates) -> {OUT}")


def sort_key(x):
    return (int(x["id"]) if str(x["id"]).isdigit() else 0, x["name"] or "")


def dump_shops(changed, shops):
    """1店舗を1行にして書き出す（Git の差分で、どの店が変わったかを読めるようにするため）。"""
    head = json.dumps({"changed": changed,
                       "source": "https://www.hachi-pay.tokyo/shop/furusato/",
                       "count": len(shops)}, ensure_ascii=False, separators=(",", ":"))
    lines = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in shops)
    return head[:-1] + ',"shops":[\n' + lines + "\n]}\n"


FIELD_LABELS = {"name": "店名", "kana": "読み", "cat1": "大分類", "cat2": "中分類", "cat3": "小分類",
                "zip": "郵便番号", "addr": "住所", "bldg": "建物", "tel": "電話", "start": "加盟開始日",
                "lat": "緯度", "lng": "経度"}


def summarize(old, new, limit=30):
    """前回との違いを、コミットメッセージ向けの文章にまとめる。"""
    o = {x["id"]: x for x in old}
    n = {x["id"]: x for x in new}
    added = [n[k] for k in n if k not in o]
    removed = [o[k] for k in o if k not in n]
    changed = [(o[k], n[k]) for k in n if k in o and o[k] != n[k]]

    def block(title, items):
        out = [f"{title}: {len(items)}件"]
        out += [f"- {s}" for s in items[:limit]]
        if len(items) > limit:
            out.append(f"- ほか {len(items) - limit} 件")
        return out

    lines = []
    lines += block("追加", [f"{x['name']}（{x['cat3']}／{x['addr']}）" for x in added])
    lines += block("削除", [f"{x['name']}（{x['cat3']}／{x['addr']}）" for x in removed])
    ch = []
    for a, b in changed:
        diffs = [f"{FIELD_LABELS.get(f, f)}: {a.get(f)} → {b.get(f)}" for f in b if a.get(f) != b.get(f)]
        ch.append(f"{b['name']}（{'、'.join(diffs)}）")
    lines += block("変更", ch)
    return "\n".join(lines)


if __name__ == "__main__":
    main()
