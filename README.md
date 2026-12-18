# ハチペイ ふるさと納税ポイント 利用可能店舗マップ

渋谷区のデジタル地域通貨「ハチペイ」の **ふるさと納税ポイント** が使える店舗を地図で表示する、GitHub Pages 用の SPA です。

- 地図: [Leaflet](https://leafletjs.com/) と [地理院タイル](https://maps.gsi.go.jp/development/ichiran.html)（OpenStreetMap にも切替可）。APIキーは不要です。
- 地図の下に、基準地点（現在地・クリックした地点・ピンの位置・地図の中心）から近い店舗の上位20件を表示します。
- 店名、住所、分類で絞り込めます。

## データ

- 元データ: [ハチペイ公式 ふるさと納税ポイント利用可能店舗](https://www.hachi-pay.tokyo/shop/furusato/)（公式サイトの検索で使われている API）
- 緯度経度: 住所を [国土地理院 住所検索API](https://msearch.gsi.go.jp/address-search/AddressSearch) でジオコーディングしたもの。`data/geocode_cache.json` にキャッシュします。
- 更新: `.github/workflows/update-data.yml` が毎日 03:00（日本時間）に公式データを確認します（Actions から手動でも実行できます）。
  店舗の中身が前回から変わったときだけ `data/shops.json` を書き換えてコミットします。
- 画面の「店舗データ: YYYY/MM/DD 時点」は、公式の店舗情報が前回から変わったのを見つけた日です。
  公式APIは更新日時を返さないため、この日付で代わりにしています（`shops.json` の `changed`）。

手元で更新する場合:

```bash
uv run scripts/fetch_shops.py
```

## ローカルで確認

```bash
uv run --no-project python -m http.server 8000
```

## GitHub Pages で公開

リポジトリの Settings → Pages で「Deploy from a branch」を選び、`main` ブランチの `/ (root)` を指定してください。
