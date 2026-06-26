"""LLM（Claude API）によるパーソナルメイク提案の生成。

最適化で見つけた「似合うパラメータ」＋顔写真＋ルールベース提案を入力に、
Claude（ビジョン対応）でその人向けの自然な日本語メイクアドバイスを生成する。

- 設計方針:
  - **APIキーがある時だけ動作**（`ANTHROPIC_API_KEY`）。無ければ None を返し、
    呼び出し側はルールベースの提案のみを表示する（モックファースト維持）。
  - YouCam の「Ask AI」はアプリ実行時に呼べる文章生成APIではない（開発者コンソール上の
    アシスタント）ため、ここでは Claude API を使う。Claude はビジョン対応なので顔写真を
    直接見て提案できる。
  - プライバシー: 有効時のみ顔写真が Anthropic に送信される。READMEに明記し、既定では
    キー未設定＝無効。

参照: docs/youcam-api-notes.md
"""
from __future__ import annotations

import os

# 既定モデル（社内リファレンス準拠。ANTHROPIC_MODEL で上書き可）
DEFAULT_MODEL = "claude-opus-4-8"

_SYSTEM = (
    "あなたは経験豊富なプロのメイクアップアーティスト兼パーソナルカラーアナリストです。"
    "顔写真と、最適化で算出された『その人に似合うメイクの方向性（パラメータ）』および"
    "ルールベースの提案を渡されます。これらをもとに、温かく具体的で実行しやすい"
    "メイク提案を日本語で書いてください。\n"
    "- 写真から読み取れる雰囲気（顔立ち・肌の印象など）に、敬意をもって自然に触れる。"
    "外見を否定する表現や、医療・診断めいた断定は避ける。\n"
    "- リップ／チーク／アイ／眉／仕上げの順に、各2〜3文で『何を・どこに・どう』を具体的に。\n"
    "- 最後に一言、その人を後押しする前向きなまとめを添える。\n"
    "- 全体で日本語400〜600字程度。マークダウンの見出しは使わず、読みやすい短い段落で。"
)


def advice_enabled() -> bool:
    if os.getenv("USE_LLM", "auto").lower() == "false":
        return False
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _media_type(image_bytes: bytes) -> str:
    if image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if image_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    if image_bytes[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "image/jpeg"


def generate_makeup_advice(image_bytes: bytes | None, profile: dict,
                           best_params: dict, rule_proposal: dict) -> str | None:
    """Claude でパーソナルメイク提案を生成。無効/失敗時は None（呼び出し側でフォールバック）。"""
    if not advice_enabled() or not image_bytes:
        return None
    try:
        import base64

        import anthropic

        client = anthropic.Anthropic()
        model = os.getenv("ANTHROPIC_MODEL", DEFAULT_MODEL)

        items_text = "\n".join(
            f"- {it['part']}: {it['title']}"
            + (f"（{it['hex']}）" if it.get("hex") else "")
            + f" / {it['advice']}"
            for it in rule_proposal.get("items", [])
        )
        context = (
            f"パーソナルカラー: {profile.get('personal_color')}\n"
            f"全体の方向性: {rule_proposal.get('look')}\n"
            f"最適パラメータ: {best_params}\n"
            f"ルールベース提案:\n{items_text}\n\n"
            "上記とこの顔写真をふまえ、この人向けのメイク提案を書いてください。"
        )

        resp = client.messages.create(
            model=model,
            max_tokens=2000,
            thinking={"type": "adaptive"},
            system=_SYSTEM,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {
                        "type": "base64",
                        "media_type": _media_type(image_bytes),
                        "data": base64.standard_b64encode(image_bytes).decode(),
                    }},
                    {"type": "text", "text": context},
                ],
            }],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        return text or None
    except Exception:
        # キー不正・ネットワーク障害・モデル差異などはフォールバック（提案自体は出す）
        return None
