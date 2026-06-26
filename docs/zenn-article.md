---
title: "YouCam肌分析APIで「化粧品、本当に効いてる？」を統計で証明するアプリを作った"
emoji: "🧴"
type: "tech"
topics: ["youcamapi", "nextjs", "fastapi", "python", "個人開発"]
published: true
---

> 本記事は **ZennFes Spring 2026 / YouCam API活用テーマ**（パーフェクト株式会社）への投稿です。

## TL;DR

- 毎日のセルフィーを **YouCam肌分析API** でスコア化し、**「製品を切り替える前後で肌スコアが有意に改善したか」を統計的検定（t検定＋効果量）で判定**するアプリ「**パーソナル肌ドック**」を作りました。
- 「測るだけ」の肌診断は多いですが、**“効いたかどうかを統計で言い切る”** ところまでやるのが本アプリの独自性です。
- 仕上げに **ベイズ最適化＋LLM** で「その人に似合うメイク提案」も実装。
- この記事は **API実装の再現手順**＋**公式ドキュメントだけでは分からなかった実レスポンスの癖・ハマりどころ** を全部書きます。`USE_MOCK=true` でAPIキー無しでも全機能が動く設計にしたので、手元でそのまま試せます。

---

## 1. 課題：美容は「主観」で語られすぎている

スキンケアの効果は数週間〜数ヶ月かけてゆっくり現れます。毎日鏡を見ても変化に気づけないし、記憶は曖昧。だから私たちは「なんとなく合わない気がする」で次々と化粧品を買い替えます。

- 消費者：**効いているか分からない** → お金と時間の浪費
- ブランド：**効果を客観的に示せない** → 広告はイメージ頼み、サブスクは続かない

ここで思いました。**「効いた／効いてない」を、感覚ではなくデータと統計で判定できないか？**

幸い、YouCam APIの **AI Skin Analysis** は1枚のセルフィーから肌の状態を多項目でスコア化してくれます。これを「美容効果を測るセンサー」として使えば、**日々のスコアを蓄積 → 製品切り替えの前後で統計検定** ができるはずです。

## 2. 作ったもの

「パーソナル肌ドック」は3つの機能でできています。

1. **計測**：セルフィー → YouCam肌分析APIで15項目を自動スコア化（毛穴・シワ・キメ・赤み・うるおい…）＋肌タイプ判定
2. **証明**：日々のスコアを時系列で蓄積し、**製品を切り替えた前後でt検定**。「毛穴が有意に改善（p<0.05, 効果量 大）」のように言い切る
3. **提案**：顔写真から **ベイズ最適化（Optuna）＋LLM** で「似合うメイク」を提案

<!-- スクショ① を挿入（ダッシュボード：毛穴スコアの時系列＋介入ライン＋有意差サマリー＋肌年齢の推移） -->
![継続計測ダッシュボード](dashboard.png)

技術スタック：

| レイヤ | 技術 |
|---|---|
| フロント | Next.js (App Router) + TypeScript + Recharts |
| バックエンド | Python / FastAPI |
| DB | SQLite |
| 肌分析 | **YouCam AI Skin Analysis API** |
| 最適化 | Optuna |
| 提案文生成 | Claude API（任意） |

```
[ブラウザ] --(画像)--> [FastAPI] --(肌分析)--> [YouCam API]
                          |
                          +--> [SQLite] <-- 時系列蓄積・統計検定
```

## 3. YouCam肌分析APIの使い方（再現手順）

> 無償トライアル：YouCam APIに新規登録すると自動で **1000ユニット** が付与されます。コンソールでAPIキーを発行してください。

肌分析は **非同期（ジョブ投入 → ポーリング）** です。ローカル画像を解析する流れは次の4ステップ。

1. **ファイル登録**：`POST /s2s/v2.1/file/skin-analysis` → 署名付きS3アップロードURLと `file_id` を取得
2. **画像アップロード**：返ってきたURLへ画像を `PUT`
3. **タスク作成**：`POST /s2s/v2.1/task/skin-analysis` に `src_file_id` と `dst_actions` を渡し `task_id` 取得
4. **ポーリング**：`GET /s2s/v2.1/task/skin-analysis/{task_id}` を `task_status` が `success`/`error` になるまで取得

認証はシンプルな Bearer トークンです。

```
Authorization: Bearer <YOUR_API_KEY>
```

### 実装（これ単体で動く最小コード）

```python
import time
import httpx

API_BASE = "https://yce-api-01.makeupar.com"
API_VERSION = "v2.1"
API_KEY = "YOUR_API_KEY"  # ← 直書きしない。環境変数推奨

# 取得したいスコア項目（SDモード）。HD項目とは同時指定不可。
DST_ACTIONS = [
    "wrinkle", "pore", "texture", "acne", "redness", "oiliness",
    "moisture", "dark_circle_v2", "age_spot", "radiance", "firmness",
    "eye_bag", "droopy_upper_eyelid", "droopy_lower_eyelid",
    "tear_trough", "skin_type",
]

def analyze_skin(image_bytes: bytes) -> dict:
    headers = {"Authorization": f"Bearer {API_KEY}"}
    with httpx.Client(base_url=API_BASE, timeout=30.0) as c:
        # 1. ファイル登録
        reg = c.post(f"/s2s/{API_VERSION}/file/skin-analysis", headers=headers, json={
            "files": [{"content_type": "image/jpeg",
                       "file_name": "selfie.jpg",
                       "file_size": len(image_bytes)}]
        })
        reg.raise_for_status()
        f = reg.json()["data"]["files"][0]
        file_id, up = f["file_id"], f["requests"][0]

        # 2. 署名付きS3 URLへPUT
        c.request(up["method"], up["url"],
                  headers=up.get("headers", {}), content=image_bytes).raise_for_status()

        # 3. タスク作成
        task = c.post(f"/s2s/{API_VERSION}/task/skin-analysis", headers=headers, json={
            "src_file_id": file_id,
            "dst_actions": DST_ACTIONS,
            "miniserver_args": {"enable_mask_overlay": False},
            "format": "json",
            "pf_camera_kit": False,
        })
        task.raise_for_status()
        task_id = task.json()["data"]["task_id"]

        # 4. ポーリング
        deadline = time.monotonic() + 30
        while True:
            poll = c.get(f"/s2s/{API_VERSION}/task/skin-analysis/{task_id}", headers=headers)
            poll.raise_for_status()
            data = poll.json()["data"]
            status = data.get("task_status")
            if status == "success":
                return data["results"]
            if status == "error":
                raise RuntimeError(f"task failed: {data}")
            if time.monotonic() > deadline:
                raise TimeoutError("timed out（顔が検出できない画像の可能性）")
            time.sleep(1.5)
```

公式サンプルは公開URL（`src_file_url`）を渡す方式ですが、**ローカル画像をアップロードする場合は上の「ファイル登録 → PUT → src_file_id」**の流れになります。

## 4. 【重要】公式ドキュメントだけでは分からなかった“実レスポンスの癖”

ここが本記事の一番の有益ポイントです。実際にAPIを叩いて初めて分かったことを共有します。

### 4-1. `results` の中身は `output[]` だけ。`all`（総合）と `skin_age`（肌年齢）は返ってこない

ドキュメントの要約だけ読むと「総合スコア `all` と肌年齢 `skin_age` が取れる」と読めますが、**実際のレスポンスでは `null`** でした。返ってくるのは項目ごとの `output[]` 配列のみ。

```json
{
  "task_status": "success",
  "results": {
    "output": [
      {"type": "pore", "ui_score": 79, "raw_score": 76.49, "mask_urls": ["https://.../pore_output.png"]},
      {"type": "redness", "ui_score": 97, "raw_score": 95.1, "mask_urls": ["..."]}
    ],
    "all": null,
    "skin_age": null
  }
}
```

- `ui_score`：1–100（動機づけ補正済み、**高いほど良い**）
- `raw_score`：1–100（技術値）
- `mask_urls`：検出箇所のマスク画像URL（オーバーレイ表示用。完了後24時間有効）

→ **対策**：総合スコアは各 `ui_score` の平均で自前算出。肌年齢は総合スコアから推定（or 非表示）にしました。

```python
scores = {o["type"]: o["ui_score"] for o in results["output"] if o.get("ui_score") is not None}
overall = round(sum(scores.values()) / len(scores), 1)  # all が無いので自前で
```

### 4-2. `skin_type`（肌タイプ）は `results.skin_type` ではなく `output[]` の中に来る

`dst_actions` に `skin_type` を入れると、肌タイプ（Oily / Dry / Combination ±Redness …）が返りますが、**`results.skin_type` は `null`** で、実体は `output[]` の `type == "skin_type"` 要素に入っていました。両方を見るのが安全です。

```python
skin_type = None
st = results.get("skin_type")
if isinstance(st, dict):
    skin_type = st.get("whole")
else:
    for o in results["output"]:
        if o.get("type") == "skin_type":
            skin_type = o.get("class") or o.get("ui_class")
```

### 4-3. APIバージョンは `v2.1` を使う

`v2.0` でも動きますが、公式サンプルは **`v2.1`**（新しいAIエンジン・高解像度対応）。`/s2s/v2.1/...` を使いましょう。

### 4-4. 画像が分析不可だと「エラー」ではなく「タイムアウト」になりがち

顔が検出できない／不鮮明な画像を投げると、`task_status` が `error` になるとは限らず、**いつまでも `running` のまま** になることがありました（結果としてポーリングがタイムアウト）。
→ **対策**：ポーリングに**短めのタイムアウト（30秒）**を設け、ユーザーには「顔が大きく写った明るい正面の写真で」と促す。要件は **JPEG/PNG・10MB未満・短辺480px以上・顔が画像幅の60〜80%**。iPhoneのHEICは非対応なので注意。

### 4-5. アップロード画像の `content_type` は実体に合わせる

`content_type` は実際の画像形式に合わせて送るのが無難（PNGなら `image/png`）。マジックバイトで判定すると確実です。

```python
def content_type(b: bytes) -> str:
    if b[:8] == b"\x89PNG\r\n\x1a\n": return "image/png"
    if b[:3] == b"\xff\xd8\xff":      return "image/jpeg"
    return "image/jpeg"
```

## 5. 差し替え可能設計＋モックファースト（再現性のキモ）

APIキーが無い人でも動かせるよう、肌分析の呼び出しを1関数に閉じ込め、`USE_MOCK=true` のときは決定論的なダミースコアを返すようにしました。**戻り値の型は本物と同じ**なので、上位ロジック（統計・UI）は一切変わりません。

```python
def analyze_skin(image_bytes: bytes) -> SkinScores:
    if os.getenv("USE_MOCK", "true").lower() == "true":
        return _mock_scores(image_bytes)   # キー不要で全機能が動く
    return _real_analyze(image_bytes)      # 本物のYouCam API
```

これで「記事を読んだ人がAPIキー無しでもクローンして即動かせる」状態になります（審査基準の**再現性**対策）。スコア項目名は1箇所（`concerns.py`）に集約し、実APIのフィールド名が変わっても差し替えやすくしています。

## 6. 本題：統計で「効いたか」を判定する

肌分析APIを“センサー”にしただけでは「測るアプリ」止まりです。本アプリの独自性は**ここから**。

### 移動平均でノイズを均す

撮影ごとの照明差でスコアは日々ブレます。まず**7日移動平均**でトレンドを見ます。

### 介入（製品切替）の前後でt検定＋効果量

「いつから新しい美容液に変えたか」を境界に、前後のスコア分布を **Welchのt検定**で比較し、**効果量（Cohen's d）**も出します。

```python
from scipy import stats
import statistics, math

def intervention_test(before: list[float], after: list[float]):
    t, p = stats.ttest_ind(after, before, equal_var=False)  # Welch
    # 効果量 Cohen's d（プールSD）
    va, vb = statistics.variance(before), statistics.variance(after)
    na, nb = len(before), len(after)
    pooled = math.sqrt(((na-1)*va + (nb-1)*vb) / (na+nb-2))
    d = (statistics.mean(after) - statistics.mean(before)) / pooled
    return {
        "delta": round(statistics.mean(after) - statistics.mean(before), 2),
        "p_value": round(float(p), 5),
        "significant": p < 0.05,
        "cohens_d": round(d, 3),
    }
```

これで例えば「**毛穴スコアが平均 57.7 → 68.6（+10.9）、p < 0.001、Cohen's d = 2.5（効果量：大）で有意に改善**」と、感覚ではなく統計で言い切れます。ダッシュボードには時系列折れ線・**介入ライン**・検定サマリーカード・**肌年齢の推移**を表示します。

<!-- スクショ② を挿入（介入効果サマリー：各項目の平均変化・Cohen's d・有意/n.s.） -->
![介入効果サマリー（効果量つき）](significance.png)

## 7. おまけ：ベイズ最適化＋LLMで「似合うメイク提案」

最終章として、顔写真から **印象スコアを最大化するメイク/スタイルのパラメータをOptunaで探索** し、見つかった最適パラメータを **具体的なメイク提案（リップ/チーク/アイ/眉、色名・HEX付き）に翻訳**しました。提案文はルールベースに加えて、画像を見られる **LLM（Claude）** でパーソナルに生成できるようにしています（キーが無ければルールベースにフォールバック）。

「測る → 効果を証明する → 似合うを提案する」までを1つにまとめたのが、エンドユーザーにとっての便益です。

<!-- スクショ③ を挿入（印象最適化：パーソナルカラー判定＋部位別メイク提案） -->
![印象最適化：似合うメイク提案](optimizer.png)

## 8. ハマりどころ集（時間を溶かした順）

実装で詰まったポイントを共有します。同じ轍を踏まないように。

- **`all` / `skin_age` が返らない**：4-1参照。自前算出に切り替え。
- **`skin_type` の場所**：4-2参照。`output[]` の中。
- **「Failed to fetch」なのにAPIユニットは減っている**：バックエンドは成功（200）しているのにフロントで失敗 → **CORS**が原因。ローカル開発はオリジンが揺れがちなので、ローカル用途では許可オリジンを緩める（`allow_origin_regex`）と安定。
- **`localhost` と `127.0.0.1`**：Windowsだと `localhost` がIPv6(::1)に解決され、`127.0.0.1`待ち受けのサーバーに繋がらないことがある。フロントの接続先は `127.0.0.1` 固定が無難。
- **分析が終わらない**：顔が検出できない画像はタイムアウトしがち（4-4）。短めのタイムアウト＋分かりやすいエラーメッセージを。

## 9. まとめ

- YouCam肌分析APIを「美容効果を測るセンサー」として使い、**統計的有意差検定で“効いたか”を可視化**するアプリを作りました。
- 「測るだけ」で終わらせず**統計まで踏み込む**こと、**モックファーストで誰でも再現できる**ことが本アプリの工夫です。
- APIの実レスポンスには公式要約と異なる点（`all`/`skin_age`が無い、`skin_type`の場所など）があり、本記事にすべて書きました。これからYouCam肌分析APIを使う方の時短になれば嬉しいです。

化粧品ブランドにとっては「効果のエビデンス取得・サブスク継続率の改善」、消費者にとっては「無駄な買い替えの削減」という便益があり、**美容を“感覚”から“科学”へ**進める一歩だと考えています。

---

### 参考リンク
- YouCam API ドキュメント：https://docs.perfectcorp.com/
- AI Skin Analysis リファレンス：https://yce.perfectcorp.com/reference/ai_skin_analysis
- API Playground：https://yce.perfectcorp.com/api-console/ja/api-playground/ai-skin-analysis/

> ※ ソースコード（リポジトリURL）はこちら → 〔GitHubのURLを記入〕
> ※ 画像はプライバシー配慮のため数値スコアのみ保存し、画像自体は永続保存していません。
