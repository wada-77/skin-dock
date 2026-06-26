# YouCam API 仕様メモ（肌分析）

> 出典: Perfect Corp / YouCam API 開発者ドキュメント
> - 入口: https://docs.perfectcorp.com/develop/introduction
> - クイックスタート: https://docs.perfectcorp.com/develop/quick_start_guide
> - APIサーバ: https://docs.perfectcorp.com/develop/api_server
> - レート制限: https://docs.perfectcorp.com/develop/rate_limit
> - AI Skin Analysis リファレンス: https://yce.perfectcorp.com/reference/ai_skin_analysis
> - APIキー発行 / コンソール: https://yce.makeupar.com/
>
> 確認日: 2026-06-24 / 対象バージョン: **V2 (`/s2s/v2.0`)**
> ※ docs.perfectcorp.com の各ページは `<page>.md` を付けるとMarkdownで取得できる（例: `.../quick_start_guide.md`）。

---

## 1. 認証方式

V2 はシンプルな **Bearer トークン認証**。

```
Authorization: Bearer <YOUR_API_KEY>
```

- APIキーはコンソール（https://yce.makeupar.com/ → アカウント → API Key タブ）で発行・管理する。
- `<` `>` などの括弧をキーの前後に付けないこと（付けるとリクエストが失敗する）。
- レート制限ドキュメント上は「access token」と表現されるが、V2 ではこのAPIキー自体をトークンとして使う（旧S2Sのような `client/auth` での `id_token`→`access_token` 交換の多段フローは V2 クイックスタートには記載なし）。
  - 本リポジトリの `youcam_client.py` は Bearer 直指定で実装。将来 `client/auth` 方式が必要になっても、トークン取得を内部に隠蔽すれば `analyze_skin()` の戻り値型は不変。

## 2. ベースURL

```
https://yce-api-01.makeupar.com
```

すべての肌分析エンドポイントは `/s2s/v2.0/...` 配下。

## 3. 肌分析の処理フロー（**非同期**）

ジョブ投入 → ポーリング型。`analyze_skin()` 内でこの多段を隠蔽し、同期関数として見せる。

| 手順 | メソッド | エンドポイント | 役割 |
|---|---|---|---|
| 1. ファイル登録 | `POST` | `/s2s/v2.0/file/skin-analysis` | アップロード用の署名付きS3 URLと `file_id` を取得 |
| 2. 画像アップロード | `PUT` | （1で返る署名付きS3 URL） | 画像バイト列をそのままPUT |
| 3. タスク作成 | `POST` | `/s2s/v2.0/task/skin-analysis` | `src_file_id` と `dst_actions` を指定。`task_id` を取得 |
| 4. ステータスポーリング | `GET` | `/s2s/v2.0/task/skin-analysis/{task_id}` | `task_status` が `success`/`error` になるまで取得 |

### 画像の渡し方
- 上記の **事前アップロード（File API → 署名付きS3 URLへPUT）→ file_id 参照** が基本。
- もしくはタスク作成時に **公開URL** を直接渡すことも可能。
- 制約: JPG/JPEG/PNG、10MB未満。SDモードは短辺480px以上・長辺2560px以下。顔が画像幅の60〜80%、明るく均一な照明、正面・無表情。

## 4. リクエスト/レスポンス例

### 手順1: ファイル登録
リクエスト:
```json
{ "files": [ { "content_type": "image/png", "file_name": "selfie.png", "file_size": 547541 } ] }
```
レスポンス（抜粋）:
```json
{ "status": 200, "data": { "files": [ {
  "file_id": "SaGaqp...Faud",
  "requests": [ { "method": "PUT", "url": "https://yce-us.s3-accelerate.amazonaws.com/...",
    "headers": { "Content-Length": "547541", "Content-Type": "image/png" } } ]
} ] } }
```

### 手順3: タスク作成
リクエスト:
```json
{
  "src_file_id": "SaGaqp...Faud",
  "dst_actions": ["wrinkle", "pore", "texture", "acne"],
  "format": "json"
}
```
レスポンス:
```json
{ "status": 200, "data": { "task_id": "SaGaqp..._GPi6..." } }
```

### 手順4: ポーリング結果（成功時）
```json
{ "status": 200, "data": {
  "task_status": "success",
  "results": { "output": [
    { "type": "texture", "ui_score": 68, "raw_score": 57.33, "mask_urls": ["https://.../texture_output.jpg"] },
    { "type": "pore",    "ui_score": 92, "raw_score": 95.34, "mask_urls": ["https://.../pore_output.jpg"] }
  ] }
} }
```
- `task_status` が `running` の間はポーリング継続。

## 5. スコア項目（`dst_actions`）と値域

各項目は `ui_score`（整数 1–100, 動機づけ補正済み）と `raw_score`（float 1–100, 技術値）を返す。
**スコアは高いほど良好な肌状態**。全体スコア `all`（float 1–100）と `skin_age` も取得可能。

### SD（標準）肌分析の主な項目
`wrinkle`, `droopy_upper_eyelid`, `droopy_lower_eyelid`, `firmness`, `acne`, `moisture`,
`eye_bag`, `dark_circle_v2`, `age_spot`, `radiance`, `redness`, `oiliness`, `pore`, `texture`,
`tear_trough`, `skin_type`

### HD（高精細）肌分析の主な項目
`hd_redness`, `hd_oiliness`, `hd_age_spot`, `hd_radiance`, `hd_moisture`, `hd_dark_circle`,
`hd_eye_bag`, `hd_firmness`, `hd_texture`, `hd_acne`, `hd_pore`(forehead/nose/cheek/whole),
`hd_wrinkle`(forehead/glabellar/crowfeet/periocular/nasolabial/marionette/whole), ほか

> **重要**: SD と HD の項目は **同時指定できない**。本アプリは SD を採用。

### 本アプリで採用する正規キー（★差し替え集約点）
コード上のスコア項目名は **1箇所に集約**する:
- バックエンド: `backend/concerns.py` の `CONCERNS`
- フロント: `frontend/lib/types.ts` の `CONCERNS`

| 正規キー(本アプリ) | API dst_action | 日本語ラベル |
|---|---|---|
| `wrinkle` | `wrinkle` | シワ |
| `pore` | `pore` | 毛穴 |
| `texture` | `texture` | キメ |
| `acne` | `acne` | ニキビ |
| `redness` | `redness` | 赤み |
| `oiliness` | `oiliness` | 皮脂 |
| `moisture` | `moisture` | うるおい |
| `dark_circle` | `dark_circle_v2` | くま |
| `age_spot` | `age_spot` | シミ |
| `radiance` | `radiance` | ハリ・ツヤ |
| `firmness` | `firmness` | 弾力 |
| `eye_bag` | `eye_bag` | 目袋 |
| `droopy_upper_eyelid` | `droopy_upper_eyelid` | 上まぶたのたるみ |
| `droopy_lower_eyelid` | `droopy_lower_eyelid` | 下まぶたのたるみ |
| `tear_trough` | `tear_trough` | 目の下の溝（ゴルゴ） |

→ SD数値スコア **全15項目**を採用（`skin_type` 以外の数値項目を全取得）。

加えて以下も取得・保持する:
- `overall_score`（=`all`、`{"score": ...}` 形式もハンドリング）
- `skin_age`
- **`skin_type`（肌タイプ）**: カテゴリ判定。`whole`/`t_zone`/`u_zone` の部位別クラス
  （Normal/Oily/Dry/Combination ±Redness）。DBには `whole` のクラスを `skin_type` 列に、
  部位別の内訳は `raw_json` に保存。
- `mask_urls`（検出マスク画像URL）はレスポンス全体を `raw_json` に保持（実API・完了後24h）。

## 6. レート制限・課金

- レート制限: **1 IP / 1 アクセストークンあたり 250 リクエスト / 300秒、かつ 5 QPS**。超過で `429 Too Many Requests`。
- 課金: クレジット（units）消費は **タスク成功時のみ**。`running` 中は消費されない。具体的な単価はプラン依存（コンソール参照）。
- 結果（マスク画像等）の保持期間: 完了後 **24時間**。

## 6.5 実APIで確認した実際の挙動（2026-06-24 / v2.1で実測）

実キーで通すと、`data.results` は **`output[]` のみ**で、`all`/`skin_age` は **返ってこない（null）** ことを確認:
- `output[]` の各要素: `{ "type", "ui_score", "raw_score", "mask_urls", "url" }`
- **総合スコア(`all`)・肌年齢(`skin_age`) はレスポンスに無い** → 本アプリでは総合スコアを「各 `ui_score` の平均」で算出、肌年齢は値が無ければUIで非表示。
- **`skin_type`** は `results.skin_type` ではなく **`output[]` の `type=="skin_type"` 要素**として返る（`class`/`ui_class`）。本アプリは両方を拾う。
- **APIバージョンは `v2.1` を既定**（公式サンプル準拠・新エンジン）。`YC_API_VERSION` で変更可。`miniserver_args.enable_mask_overlay=false`・`pf_camera_kit=false`・`dst_actions` に `skin_type` を含めて送信。
- ローカル画像は「ファイル登録(`/file/skin-analysis`)→署名付きS3へPUT→`src_file_id` でタスク作成」の流れ（公式サンプルの `src_file_url` は公開URL用。本アプリはローカルアップロードなのでファイル登録方式）。

## 7. 未確認・要注意

- 認証は V2 のBearer直指定で実装したが、契約プランによっては `client/auth` 多段フローを要求される可能性あり。その場合も `youcam_client.py` 内に閉じ込めて吸収する。
- `skin_age` / `all` の正確なレスポンス上のキー名は実キーでの実測で最終確定すること（本アプリは `all`→`overall_score`、`skin_age` で受ける想定）。
- HDモードのサブカテゴリ（部位別）を使う場合はスキーマ拡張が必要（現状はSDのみ対応）。
