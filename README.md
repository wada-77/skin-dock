# パーソナル肌ドック ＋ 印象最適化エンジン

YouCam API（パーフェクト株式会社）の **肌分析API** を「美容効果を計測するセンサー」として使い、
日々のセルフィーから肌スコアを蓄積・統計分析する Web アプリです。Zenn 技術記事の題材を想定。

- **①肌ドック（本体）**: セルフィー → 肌分析API → SQLite蓄積 → 時系列分析・有意差検定 → ダッシュボード可視化
- **③印象最適化（最終章）**: 印象スコアを目的関数に、ベイズ最適化（Optuna）でパラメータ探索

> **モックファースト**: `USE_MOCK=true`（既定）なら **実APIキー無しで全機能が動きます**。記事の再現性のための設計です。

---

## 構成

| レイヤ | 技術 |
|---|---|
| フロント | Next.js (App Router) + TypeScript + Recharts |
| バックエンド | Python / FastAPI（時系列分析・検定・最適化） |
| DB | SQLite（ローカルファイル） |
| 最適化 | Optuna |

```
skin-dock/
├── frontend/                 # Next.js + TS
│   ├── app/{page,dashboard,optimizer}  # 計測登録 / ダッシュボード / 印象最適化
│   └── lib/{api.ts,types.ts}           # ★types.ts がスコア項目の単一情報源
├── backend/                  # FastAPI
│   ├── main.py               # APIエンドポイント
│   ├── youcam_client.py      # ★YouCam API 抽象化レイヤ（USE_MOCK対応）
│   ├── concerns.py           # ★スコア項目の単一情報源
│   ├── db.py / analysis.py / mock.py / optimizer.py
│   └── requirements.txt
├── docs/youcam-api-notes.md  # 確定したAPI仕様メモ
├── .env.example
└── README.md
```

★が付いているファイルが「スコア項目の差し替え集約点」です。実APIのフィールド名が変わったら
`backend/concerns.py` と `frontend/lib/types.ts` の2箇所だけを直せば全体に反映されます。

---

## セットアップ

### 1. バックエンド

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    /  macOS,Linux: source .venv/bin/activate
.venv/Scripts/pip install -r requirements.txt   # ↑activate後なら pip install -r requirements.txt

# 環境変数（リポジトリ直下の .env.example をコピー）
cp ../.env.example ../.env          # USE_MOCK=true のままでOK

# 起動
uvicorn main:app --reload --port 8000
```

`http://localhost:8000/health` が `{"ok":true,"use_mock":true,...}` を返せばOK。

#### YouCam API キーをローカルで使う（実APIに切り替え）
1. https://yce.makeupar.com/ でアカウント → API Key タブからキーを発行。
2. **`skin-dock/.env`**（`backend/.env` でも可。`.env.example` をコピーしたファイル）に記入:
   ```env
   USE_MOCK=false
   YC_API_KEY=実際のキー
   ```
   ※ `.env` は `.gitignore` 済み。コードに直書きしないこと。`backend/main.py` は起動ディレクトリに依存せず
   `skin-dock/.env` → `backend/.env` の順で読み込む。
3. バックエンドを起動（または再起動）:
   ```bash
   cd backend && uvicorn main:app --reload --port 8000
   ```
   `/health` が `"use_mock":false` を返せば実API接続。以降、計測登録・印象最適化の画像は YouCam API に送られる。
   モックに戻すには `.env` の `USE_MOCK=true`（または `YC_API_KEY` を空に）して再起動。

#### （任意）Claude によるメイク提案文を有効化
同じ `.env` に Anthropic のキーを追加すると、印象最適化の結果に AI 生成のパーソナル提案文が付く:
```env
ANTHROPIC_API_KEY=sk-ant-...
# ANTHROPIC_MODEL=claude-opus-4-8   # 省略可
```
未設定ならルールベースの提案のみ（モックファースト維持）。**有効時は顔写真が Anthropic に送信される**点に注意。

### 2. フロントエンド

```bash
cd frontend
npm install
cp .env.local.example .env.local    # NEXT_PUBLIC_API_BASE=http://localhost:8000
npm run dev                          # http://localhost:3000
```

> 本リポジトリの開発環境では 3000 番が他アプリで使用中のため `npm run dev -- -p 3100` で 3100 番起動の例も使えます。その場合は backend 側 `FRONTEND_ORIGIN` に `http://localhost:3100` を追加してください（CORS）。

---

## 使い方（デモ）

1. フロントの **計測登録** ページで「**デモ用ダミーデータ投入**」を押す（数ヶ月分の時系列が入る）。
   - CLIなら `cd backend && python seed.py`。
2. **ダッシュボード** で、スコアの時系列・**介入（製品切替）ライン**・有意差検定サマリーを確認。
   - ダミーは 75日目に「ベースモイスチャライザー → ビタミンC美容液」へ切替、**毛穴・キメが有意に改善**するよう設計。
3. **印象最適化** で**いまの顔写真をアップロード**して「この写真で最適化＆メイク提案」を押すと、
   その顔プロファイル（パーソナルカラー等）に合わせて Optuna が探索し、収束過程に加えて
   **似合うメイク提案**（リップ/チーク/アイ/眉/仕上げ：色名・HEXスウォッチ・塗り方）が表示される。
   写真ごとに最適解と提案が変わる。
4. 実際のセルフィーを登録するには、計測登録ページで画像・撮影日・製品名を入れて「肌分析して保存」。
   - 画像を選ぶと**アップロード前にクライアント側で自動チェック**が走る（[frontend/lib/imageCheck.ts](frontend/lib/imageCheck.ts)）:
     形式(JPEG/PNG)・サイズ(<10MB)・解像度(短辺480px以上)が満たせない場合は⛔で送信をブロック、
     暗すぎ/白飛び・顔が小さい/複数/未検出は⚠️で注意喚起（顔検出は対応ブラウザのみ。
     非対応時は「明るい場所・正面・顔が大きく1人」のチェック項目を表示）。同じ仕組みを印象最適化ページの顔写真にも適用。

### `USE_MOCK` の切替
- `USE_MOCK=true`（既定）: 外部送信なし。画像内容から決定論的に擬似スコアを生成。
- `USE_MOCK=false`: `.env` の `YC_API_KEY` を使って実APIを呼ぶ（フロー詳細は `docs/youcam-api-notes.md`）。
  実APIは非同期（ファイル登録→S3へPUT→タスク作成→ポーリング）だが、`analyze_skin()` 内で隠蔽され同期関数として使えます。

---

## API エンドポイント（バックエンド）

| メソッド | パス | 役割 |
|---|---|---|
| GET | `/health` | 稼働確認・MOCK判定・件数 |
| GET | `/concerns` | スコア項目一覧 |
| POST | `/measurements` | 画像を肌分析して保存（multipart: image, date, product_label） |
| GET | `/measurements` | 計測一覧 |
| POST | `/seed` | モック時系列を一括投入 |
| GET | `/analysis/timeseries?concern=&window=` | 時系列＋移動平均＋介入ライン |
| GET | `/analysis/intervention?concern=` | 介入前後の t検定 + Cohen's d |
| GET | `/analysis/changepoint?concern=` | 変化点検出 |
| GET | `/analysis/summary` | 全項目の介入効果サマリー（効果量順） |
| POST | `/optimize` | 顔写真を入力に印象最適化（multipart: image, n_trials, seed）。収束履歴＋顔プロファイル＋メイク提案を返す |

---

## プライバシー / 画像の扱い

- 画像は **ローカルのバックエンドにのみ** 送信され、スコア化後は **数値のみ** を SQLite に保存します（画像ファイル自体は永続保存しません）。
- `USE_MOCK=true` では外部送信は一切ありません。
- 実API利用時のみ、YouCam API に画像が送信されます（結果データの保持は提供元の規定で完了後24時間）。
- `ANTHROPIC_API_KEY` を設定してメイク提案文を有効化した場合のみ、印象最適化で **顔写真が Anthropic (Claude) に送信**されます。未設定なら送信されません。
- APIキーは `.env` のみに置き、リポジトリに含めないでください（`.gitignore` 済み）。

---

## フェーズ別の達成状況

- **A. 計測パイプライン**: ✅ 画像登録→スコア→SQLite保存→一覧API（MOCKで一通り動作）
- **B. モックデータ生成**: ✅ 1コマンドで数ヶ月分（介入前後で変化＋照明ノイズ）
- **C. 時系列分析・検定**: ✅ 移動平均・t検定・Cohen's d・変化点検出
- **D. ダッシュボード**: ✅ 時系列折れ線・介入ライン注釈・検定サマリーカード
- **E. 印象最適化＋メイク提案**: ✅ **顔写真を入力**に、その人の顔プロファイルへ向けた探索の収束可視化＋
  最適パラメータを **具体的なメイク提案**（部位別の色名・HEX・塗り方）に翻訳。
  さらに `ANTHROPIC_API_KEY` があれば **Claude（ビジョン）が顔写真を見てパーソナル提案文を生成**（任意・フォールバックあり）

> Eの実API接続（試着API/顔分析API）は仕様確認が別途必要なため、顔プロファイル推定と目的関数はモックです。
> `backend/optimizer.py` の `_face_profile_from_image()`（顔分析API）と `_impression_score()`
> （params→試着→顔分析→印象スコア）を差し替えれば実APIに接続できます。提案翻訳ロジック
> `build_makeup_proposal()` はそのまま流用できます。
