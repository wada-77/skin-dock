"""肌スコア項目の単一情報源（★差し替え集約点）。

実APIのフィールド名が変わった場合は、この CONCERNS だけを直せばよいように、
DBスキーマ・分析・モック生成・APIレスポンスはすべてここを参照する。
フロント側 (frontend/lib/types.ts) の CONCERNS と必ず一致させること。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Concern:
    key: str          # 本アプリ内の正規キー（DB列名・JSONキー）
    dst_action: str   # YouCam API の dst_actions に渡す名前
    label_ja: str     # 表示用ラベル


# SD（標準）肌分析の項目。SDとHDは同時指定不可（docs参照）。
CONCERNS: list[Concern] = [
    Concern("wrinkle", "wrinkle", "シワ"),
    Concern("pore", "pore", "毛穴"),
    Concern("texture", "texture", "キメ"),
    Concern("acne", "acne", "ニキビ"),
    Concern("redness", "redness", "赤み"),
    Concern("oiliness", "oiliness", "皮脂"),
    Concern("moisture", "moisture", "うるおい"),
    Concern("dark_circle", "dark_circle_v2", "くま"),
    Concern("age_spot", "age_spot", "シミ"),
    Concern("radiance", "radiance", "ハリ・ツヤ"),
    Concern("firmness", "firmness", "弾力"),
    Concern("eye_bag", "eye_bag", "目袋"),
    Concern("droopy_upper_eyelid", "droopy_upper_eyelid", "上まぶたのたるみ"),
    Concern("droopy_lower_eyelid", "droopy_lower_eyelid", "下まぶたのたるみ"),
    Concern("tear_trough", "tear_trough", "目の下の溝（ゴルゴ）"),
]

# skin_type はカテゴリ判定（1-100スコアではない）ため CONCERNS とは別扱い。
# 部位別（whole/t_zone/u_zone）にクラスが返る。
SKIN_TYPE_LABEL_JA = "肌タイプ"
SKIN_TYPE_ZONES = ["whole", "t_zone", "u_zone"]
SKIN_TYPE_ZONE_LABELS = {"whole": "全体", "t_zone": "Tゾーン", "u_zone": "Uゾーン"}
SKIN_TYPE_CLASSES = [
    "Normal", "Oily", "Dry", "Combination",
    "Redness", "Dry & Redness", "Oily & Redness", "Combination & Redness",
]
SKIN_TYPE_CLASS_JA = {
    "Normal": "普通肌",
    "Oily": "脂性肌",
    "Dry": "乾燥肌",
    "Combination": "混合肌",
    "Redness": "赤み肌",
    "Dry & Redness": "乾燥＋赤み",
    "Oily & Redness": "脂性＋赤み",
    "Combination & Redness": "混合＋赤み",
}

CONCERN_KEYS: list[str] = [c.key for c in CONCERNS]
DST_ACTIONS: list[str] = [c.dst_action for c in CONCERNS]
LABELS: dict[str, str] = {c.key: c.label_ja for c in CONCERNS}
# APIの type(=dst_action) → 正規キー の逆引き
DST_TO_KEY: dict[str, str] = {c.dst_action: c.key for c in CONCERNS}

# 全項目に共通の値域（ui_score）。高いほど良い。
SCORE_MIN = 1
SCORE_MAX = 100
