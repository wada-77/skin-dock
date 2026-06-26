"""記事用のリアルなダミー時系列を生成する。

- 数ヶ月分の日次データ。
- 製品切替（介入）の前後でスコアが変化する（毛穴・キメが緩やかに改善）。
- 照明差由来のノイズも少し混ぜて、分析（移動平均・検定）が映えるようにする。

決定論的（seed固定）なので、記事の再現性が保たれる。
"""
from __future__ import annotations

import math
import random
from datetime import date, timedelta

from concerns import CONCERN_KEYS
from db import clear_measurements, init_db, insert_measurement
from youcam_client import _derive_skin_type

# 介入設計
N_DAYS = 120
INTERVENTION_DAY = 75          # この日から新製品に切替
PRODUCT_BEFORE = "ベースモイスチャライザー"
PRODUCT_AFTER = "ビタミンC美容液"
IMPROVING = {"pore": 16.0, "texture": 11.0}  # 介入で改善する項目と最終的な上げ幅
RAMP_DAYS = 18.0               # 改善が効いてくるまでの日数（シグモイド）

# 各項目のベースライン平均（ui_score, 高いほど良好）
_BASELINE = {
    "wrinkle": 72, "pore": 58, "texture": 64, "acne": 80, "redness": 70,
    "oiliness": 66, "moisture": 68, "dark_circle": 62, "age_spot": 74,
    "radiance": 69, "firmness": 71, "eye_bag": 65,
    "droopy_upper_eyelid": 73, "droopy_lower_eyelid": 70, "tear_trough": 67,
}


def _sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def generate(seed: int = 42, end_date: date | None = None) -> list[dict]:
    rng = random.Random(seed)
    end = end_date or date(2026, 6, 24)
    start = end - timedelta(days=N_DAYS - 1)

    rows: list[dict] = []
    # 緩やかなベースライン・ドリフト（季節要因など）の係数
    drift = {k: rng.uniform(-0.02, 0.02) for k in CONCERN_KEYS}

    for d in range(N_DAYS):
        day_date = start + timedelta(days=d)
        post = d >= INTERVENTION_DAY
        # 照明ノイズ: 一部の日に全項目へ共通オフセット
        lighting = rng.gauss(0, 4.0) if rng.random() < 0.18 else 0.0

        scores: dict[str, float] = {}
        for k in CONCERN_KEYS:
            base = _BASELINE.get(k, 68) + drift[k] * d
            # 介入効果（該当項目のみ、シグモイドで緩やかに立ち上げ）
            effect = 0.0
            if post and k in IMPROVING:
                t = (d - INTERVENTION_DAY) / RAMP_DAYS
                effect = IMPROVING[k] * _sigmoid((t - 0.5) * 4.0)
            noise = rng.gauss(0, 3.0)
            val = base + effect + noise + lighting
            scores[k] = round(max(40.0, min(98.0, val)), 1)

        overall = round(sum(scores.values()) / len(scores), 1)
        skin_age = round(40 - (overall - 70) * 0.4 + rng.gauss(0, 0.5), 1)
        skin_type, zones = _derive_skin_type(scores)
        rows.append({
            "date": day_date.isoformat(),
            "product_label": PRODUCT_AFTER if post else PRODUCT_BEFORE,
            "scores": scores,
            "overall_score": overall,
            "skin_age": skin_age,
            "skin_type": skin_type,
            "raw": {"mock": True, "lighting_offset": round(lighting, 2),
                    "skin_type_zones": zones},
        })
    return rows


def seed_db(seed: int = 42) -> int:
    """DBを初期化し、ダミー時系列を一括投入する。投入件数を返す。"""
    init_db()
    clear_measurements()
    rows = generate(seed=seed)
    for r in rows:
        insert_measurement(
            date=r["date"], product_label=r["product_label"],
            scores=r["scores"], overall_score=r["overall_score"],
            skin_age=r["skin_age"], skin_type=r["skin_type"], raw=r["raw"],
        )
    return len(rows)


if __name__ == "__main__":
    n = seed_db()
    print(f"seeded {n} measurements into DB")
