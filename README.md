# ハチペイ ふるさと納税ポイント 利用可能店舗マップ

[![Update shop data](https://github.com/yugo-yamamoto/hachipay-map/actions/workflows/update-data.yml/badge.svg)](https://github.com/yugo-yamamoto/hachipay-map/actions/workflows/update-data.yml)

渋谷区のデジタル地域通貨「ハチペイ」の **ふるさと納税ポイント** が使える店舗を地図で表示する、GitHub Pages 用の SPA です。

**公開URL: https://yugo-yamamoto.github.io/hachipay-map/**

> 非公式のマップです。渋谷区・ハチペイ運営とは関係ありません。
> 最新・正確な情報は [ハチペイ公式の店舗検索](https://www.hachi-pay.tokyo/shop/furusato/) やハチペイアプリで確認してください。

## できること

- 利用できる店舗（約2,000件）を地図に表示します（近い店舗はまとめて件数で表示）。
- 地図の下に、基準地点から近い店舗の **上位20件** を距離つきで表示します。
  基準地点は「現在地」「地図をクリックした地点」「ピンをドラッグした地点」「地図の中心」から選べます。最初は渋谷駅です。
- 店名・住所での絞り込み、大分類・中分類での絞り込みができます。
- 各店舗から Googleマップを開けます（道案内用のリンクのみ。Googleの地図やAPIは使っていません）。
- 画面下の「イベントログ」で動作を確認でき、ログをクリップボードにコピーできます。

地図は [Leaflet](https://leafletjs.com/) と [地理院タイル](https://maps.gsi.go.jp/development/ichiran.html) を使っています（OpenStreetMap にも切替可）。APIキーや料金は不要です。

## ファイル構成

| パス | 内容 |
|---|---|
| `index.html` | SPA 本体（ビルド不要。Leaflet は CDN から読み込み） |
| `data/shops.json` | 店舗データ（画面が読み込むファイル） |
| `data/geocode_cache.json` | 住所 → 緯度経度のキャッシュ |
| `scripts/fetch_shops.py` | 公式データを取得して `data/shops.json` を作るスクリプト |
| `.github/workflows/update-data.yml` | 毎日データを確認・更新する GitHub Actions |
| `.nojekyll` | GitHub Pages で Jekyll の処理をさせないための空ファイル |

## データ更新の仕組み

```mermaid
flowchart TD
    A["GitHub Actions<br>毎日 03:00 JST（手動実行も可）"] --> B["scripts/fetch_shops.py"]
    B --> C["① 公式APIから全店舗を取得<br>（大分類ごとに1回ずつ、計6回）"]
    C --> D["② 緯度経度を付ける<br>キャッシュ → なければ国土地理院API"]
    D --> E{"③ 前回の shops.json と<br>中身が同じ？"}
    E -- 同じ --> F["何も書き換えない<br>→ コミットなし"]
    E -- 違う --> G["shops.json を書き換え<br>changed = 今日の日付"]
    G --> H["Actions がコミットして push"]
    H --> I["GitHub Pages が自動で再公開"]
```

### ① 公式APIから全店舗を取得

- 取得元は、公式サイトの店舗検索ページ（`/shop/furusato/`）が内部で使っている API です。
  `https://i0zhcu8mz1.execute-api.ap-northeast-1.amazonaws.com/prod/shibuya/shops?is_furusato=1`
- 接続先の負担を減らすため、**大分類ごとに1回ずつ** 取得します。
  大分類を指定すると、API はページ分けせずにその分類の全件を返します（`hasMoreData: false`）。
- 大分類は ID ではなく **名前** で指定します（例: `parent=飲食`）。`parent=50` のように ID で指定すると0件になります。
  公式ページの JS も、画面の URL の ID をカテゴリ名に変えてから API に渡しています。
- 大分類の一覧は毎回 `/shops/categories` から取ります。ふるさと納税ポイントの店がほかの分類（物販など）に増えても取りこぼしません。
- 1回の更新でのアクセス数は **6回**（大分類の一覧1回＋大分類5つ）で、全体で10秒ほどで終わります。
  現在、店舗があるのは「飲食」と「サービス」だけで、残りの3分類は0件です。
- 大分類を指定しないと20件ずつのページ分けになります（約105回のアクセスが必要）。
  API の仕様が変わって大分類でもページ分けされた場合に備え、`hasMoreData` が `true` のときだけ `cursor` で続きをたどる処理を残しています。
  `cursor` の中身は base64 の JSON で、その中の `previousKeys`（「前へ」用の履歴）はページごとに増え、
  20ページ目あたりで `422` エラーになります。そのため、続きをたどるときは `previousKeys` を空にしてから使います。
- 削除フラグ（`del_flg=1`）の店舗と、重複している店舗は除きます。

### ② 緯度経度を付ける

公式データには緯度経度がほぼ入っていないため、住所から割り出します。

1. 公式データに緯度経度が入っていて、渋谷区の範囲内ならそれを使います。
2. なければ、住所（`東京都渋谷区` + 番地）を [国土地理院 住所検索API](https://msearch.gsi.go.jp/address-search/AddressSearch) で調べます。
   結果は `data/geocode_cache.json` に保存し、2回目以降は API を呼びません（新しい店舗の分だけ呼びます）。
3. 結果が渋谷区の範囲外だったら誤りとみなし、住所を丁目まで切り詰めて（例: `道玄坂2-29-18` → `道玄坂2丁目`）もう一度調べます。

公式データの都道府県欄に誤り（例: 「神奈川県渋谷区」）があることがあるため、住所の「東京都渋谷区」は固定で付けています。
位置は住所からの推定なので、建物単位では多少ずれることがあります。

### ③ 前回と比べて、変わったときだけ更新

- 今回取得した店舗の一覧と、前回の `data/shops.json` の店舗の一覧を比べます（店舗IDの順に並べて比較）。
- **同じとき**: ファイルを書き換えません。そのため Actions はコミットせず、日付も変わりません。
- **違うとき**: `data/shops.json` を書き換え、`changed` を今日の日付にします。Actions がコミットして push すると、GitHub Pages が自動で再公開します。
- **安全装置**: 取得できた件数が前回の半分未満のときは、API の不調などで取得に失敗したとみなし、保存せずにエラー終了します（店舗が大量に消えたデータが公開されるのを防ぐため）。

### 画面の「店舗データ: YYYY/MM/DD 時点」の意味

**公式の店舗情報が前回から変わったのを、このマップが見つけた日** です。

公式 API は一覧の更新日時を返さないため（レスポンスヘッダーにも `Last-Modified` などはありません）、この日付で代わりにしています。
毎日確認しているので、公式側が実際に更新した日とのずれは最大1日です。

参考: 公式サイトにある店舗一覧の PDF には「2026/12/08 現在」のように日付が書かれていますが、
PDF は手作業で作り直されているもので、このマップが使っている API の日付ではありません。

### `data/shops.json` の形式

Git の差分でどの店が変わったかを読めるように、**1店舗を1行** にして書き出しています（JSON としては普通に読めます）。
店舗は店舗IDの順に並べているので、店が増えたり変わったりしても、関係ない行は動きません。

```
{"changed":"2026-12-18","source":"https://www.hachi-pay.tokyo/shop/furusato/","count":2084,"shops":[
{"id":"4","name":"Counter Sharing imantokoro","kana":"カウンターシェアリングイマントコロ","cat1":"飲食",...,"lat":35.66,"lng":139.69},
{"id":"5","name":"...", ...},
...
]}
```

各店舗の項目: `id`（店舗ID）、`name`、`kana`、`cat1`〜`cat3`（大・中・小分類）、`zip`、`addr`、`bldg`（建物名）、`tel`、`start`（加盟開始日）、`lat`、`lng`。

`start` は公式データの加盟開始日です。

### GitHub Actions（`.github/workflows/update-data.yml`）

- 実行タイミング: 毎日 03:00（日本時間、cron `0 18 * * *` UTC）と、Actions タブからの手動実行（「Update shop data」→「Run workflow」）。
- 処理: `uv run scripts/fetch_shops.py` を実行し、`data/shops.json` に差分があるときだけ `github-actions[bot]` としてコミット・push します。
- コミットメッセージには、前回からの変更の要約が入ります（各30件まで。それ以上は「ほか N 件」）。

  ```
  Update shop data 2026-12-18（2082 → 2084 件）

  追加: 2件
  - zum（美容／東京都渋谷区西原2丁目35番1号）
  - アテ スタンド タギル（その他／東京都渋谷区代々木4-11-16）
  削除: 0件
  変更: 0件
  ```

  変更があった店は「店名（電話: 旧 → 新、住所: 旧 → 新）」のように、変わった項目だけを書きます。
  細かい中身は、そのコミットの `data/shops.json` の差分（1店1行）で確認できます。
- 書き込み権限は workflow の `permissions: contents: write` で付けています。
- **Node.js を使わない作り** にしています。`actions/checkout` や `astral-sh/setup-uv` のような Node.js で動く部品は使わず、
  リポジトリの取得は `GITHUB_TOKEN` を付けた `git clone`、uv のインストールは `pipx install uv==<版>`（版は固定）で行います。
  Node.js の版の切り替えで警告が出たり、動きが変わったりするのを避けるためです。
  uv を新しい版にしたいときは、`update-data.yml` の版の番号を書き換えます。
- GitHub Pages の公開（GitHub が自動で動かす `pages-build-deployment`）は GitHub が管理しているので、そちらでは Node.js の部品が使われています。
- 失敗したときは Actions の一覧に赤い印が付き、GitHub から通知が来ます。
- README 先頭のバッジは、この workflow の最後の実行結果です（緑の passing＝成功、赤の failing＝失敗）。クリックすると実行の一覧が開きます。
  店舗データに変化がなくてコミットしなかった日も、取得と比較ができていれば「成功」です。

## 手元で動かす

[uv](https://docs.astral.sh/uv/) があれば、追加のインストールは不要です（依存ライブラリはスクリプト先頭の PEP 723 メタデータで指定）。

```bash
# データを取得・更新（約10秒。新しい店舗があればジオコーディングの分だけ長くなる）
uv run scripts/fetch_shops.py

# 画面を確認
uv run --no-project python -m http.server 8000
# → http://localhost:8000/ を開く
```

## GitHub Pages の設定

リポジトリの Settings → Pages で「Deploy from a branch」、`main` ブランチの `/ (root)` を指定しています。
`main` に push されると自動で再公開されます。

## うまく動かないとき

| 症状 | 考えられる原因 |
|---|---|
| Actions が「API取得に失敗しました」で止まる | 公式 API の一時的な不調、または API の URL・仕様の変更。公式の店舗検索ページの JS（`/shop/furusato/main.js`、`/assets/js/utils.js`）で API の URL を確認する |
| 「店舗数が前回の半分未満です」で止まる | 取得が途中で失敗した可能性。時間をおいて再実行する。本当に店舗が減った場合は、手元で `data/shops.json` を消してから実行する |
| 地図上で店舗の位置がおかしい | 住所からの推定がずれている。`data/geocode_cache.json` の該当住所を直すか消して再実行する |
| 画面の日付が変わらない | 公式の店舗情報が変わっていない（正常）。Actions の実行履歴で毎日動いているかを確認する |

## 出典・ライセンス

- 店舗データ: [ハチペイ](https://www.hachi-pay.tokyo/)（渋谷区）
- 地図: [地理院タイル](https://maps.gsi.go.jp/development/ichiran.html)（国土地理院）、[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- 位置の推定: [国土地理院 住所検索API](https://msearch.gsi.go.jp/address-search/AddressSearch)
