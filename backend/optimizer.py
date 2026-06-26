"""【最終章】印象最適化エンジン ＋ メイク提案。

「いま撮った/選んだ1枚の顔写真」を入力に、その人に合うメイク/スタイルのパラメータを
ベイズ最適化（Optuna）で探索し、見つかった最適パラメータを **具体的なメイク提案**
（リップ/チーク/アイ/眉/仕上げ：色名・HEX・塗り方）に翻訳して返す。

- 実際の試着API/顔分析APIは仕様確認が別途必要なため、ここでは
  「顔写真 → 顔プロファイル（パーソナルカラー等）」と「params → 印象スコア」を
  モックにしてある（写真ごとに最適解と提案が変わる）。
- 実APIに差し替える場合:
    _face_profile_from_image() … 顔分析APIで肌トーン/顔型を取得
    _impression_score()        … params で試着画像を生成→顔分析API→印象スコア
  の2関数を置き換えれば、本ファイルの外側（API/フロント）は変更不要。
"""
from __future__ import annotations

import hashlib
import math
import random

# 探索するパラメータ空間（印象に効く想定のメイク/スタイル変数）
PARAM_SPACE = {
    "lip_hue": (0.0, 360.0),        # リップの色相
    "lip_saturation": (0.0, 1.0),   # リップの彩度
    "blush_intensity": (0.0, 1.0),  # チークの濃さ
    "brow_definition": (0.0, 1.0),  # 眉の明瞭さ
    "contrast": (0.0, 1.0),         # 全体コントラスト（華やかさ）
}
_WIDTH = {
    "lip_hue": 22.0, "lip_saturation": 0.22, "blush_intensity": 0.25,
    "brow_definition": 0.3, "contrast": 0.28,
}


# ============================================================================
# 1. 顔写真 → 顔プロファイル（モック。実APIでは顔分析APIに置換）
# ============================================================================
def _face_profile_from_image(image_bytes: bytes | None) -> dict:
    """顔写真から肌トーン等のプロファイルを決定論的に推定（同じ写真なら同じ結果）。"""
    digest = hashlib.sha256(image_bytes or b"no-image").digest()
    undertone = "warm" if digest[0] % 2 == 0 else "cool"   # イエベ / ブルベ
    depth = "light" if digest[1] % 2 == 0 else "deep"       # 明るい / 深い
    season = {
        ("warm", "light"): "イエベ春（スプリング）",
        ("warm", "deep"): "イエベ秋（オータム）",
        ("cool", "light"): "ブルベ夏（サマー）",
        ("cool", "deep"): "ブルベ冬（ウィンター）",
    }[(undertone, depth)]
    brightness = round(45 + digest[2] / 255 * 30, 1)  # 表示用の明度メトリクス
    return {
        "undertone": undertone,
        "depth": depth,
        "personal_color": season,
        "brightness": brightness,
        "source": "mock" if not image_bytes else "mock(from-image)",
    }


def _ideal_for_profile(profile: dict) -> dict:
    """その顔プロファイルにとっての「似合う」パラメータ（最適化が探り当てる対象＝未知）。"""
    warm = profile["undertone"] == "warm"
    light = profile["depth"] == "light"
    return {
        # 暖色顔はコーラル寄り、寒色顔はローズ寄りの色相
        "lip_hue": 28.0 if warm else 345.0,
        "lip_saturation": 0.70 if light else 0.60,
        "blush_intensity": 0.50 if light else 0.40,
        "brow_definition": 0.65 if light else 0.75,
        "contrast": 0.45 if light else 0.62,
    }


# ============================================================================
# 2. 目的関数（モック。実APIでは「試着→顔分析→印象スコア」に置換）
# ============================================================================
def _impression_score(params: dict, ideal: dict, rng: random.Random) -> float:
    """印象スコア(0-100)。理想（似合う度）に近いほど高く、観測ノイズを乗せる。"""
    score = 0.0
    for k, ideal_v in ideal.items():
        diff = params[k] - ideal_v
        # 色相は循環するので最短差をとる
        if k == "lip_hue":
            diff = ((diff + 180) % 360) - 180
        score += math.exp(-(diff ** 2) / (2 * _WIDTH[k] ** 2))
    score = 100.0 * score / len(ideal)
    score += rng.gauss(0, 1.5)  # 顔分析の観測ノイズ
    return max(0.0, min(100.0, score))


# ============================================================================
# 3. 最適化本体
# ============================================================================
def optimize(image_bytes: bytes | None = None, n_trials: int = 60, seed: int = 0) -> dict:
    profile = _face_profile_from_image(image_bytes)
    ideal = _ideal_for_profile(profile)
    rng = random.Random(seed)
    try:
        result = _optimize_optuna(ideal, n_trials, seed, rng)
    except Exception:
        result = _optimize_random(ideal, n_trials, rng)

    result["face_profile"] = profile
    proposal = build_makeup_proposal(result["best_params"], profile)

    # LLM（Claude）でパーソナルなメイク提案文を生成（キーがある時だけ。無ければルールベースのまま）
    import llm
    proposal["ai_advice"] = llm.generate_makeup_advice(
        image_bytes, profile, result["best_params"], proposal
    )
    proposal["ai_enabled"] = llm.advice_enabled()

    result["makeup_proposal"] = proposal
    return result


def _optimize_optuna(ideal: dict, n_trials: int, seed: int, rng: random.Random) -> dict:
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    history: list[dict] = []

    def objective(trial: "optuna.Trial") -> float:
        params = {k: trial.suggest_float(k, lo, hi) for k, (lo, hi) in PARAM_SPACE.items()}
        return _impression_score(params, ideal, rng)

    study = optuna.create_study(
        direction="maximize",
        sampler=optuna.samplers.TPESampler(seed=seed),
    )
    best = -math.inf
    for t in range(n_trials):
        study.optimize(objective, n_trials=1)
        best = max(best, study.trials[-1].value)
        history.append({"trial": t + 1, "score": round(study.trials[-1].value, 2),
                        "best": round(best, 2)})
    return {
        "method": "optuna.TPESampler",
        "n_trials": n_trials,
        "best_score": round(study.best_value, 2),
        "best_params": {k: round(v, 3) for k, v in study.best_params.items()},
        "history": history,
    }


def _optimize_random(ideal: dict, n_trials: int, rng: random.Random) -> dict:
    history, best, best_params = [], -math.inf, {}
    for t in range(n_trials):
        params = {k: rng.uniform(lo, hi) for k, (lo, hi) in PARAM_SPACE.items()}
        s = _impression_score(params, ideal, rng)
        if s > best:
            best, best_params = s, params
        history.append({"trial": t + 1, "score": round(s, 2), "best": round(best, 2)})
    return {
        "method": "random-search (fallback)",
        "n_trials": n_trials,
        "best_score": round(best, 2),
        "best_params": {k: round(v, 3) for k, v in best_params.items()},
        "history": history,
    }


# ============================================================================
# 4. 最適パラメータ → 具体的なメイク提案
# ============================================================================
def _hsl_to_hex(h: float, s: float, l: float) -> str:
    h = h % 360
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = l - c / 2
    if h < 60:
        r, g, b = c, x, 0
    elif h < 120:
        r, g, b = x, c, 0
    elif h < 180:
        r, g, b = 0, c, x
    elif h < 240:
        r, g, b = 0, x, c
    elif h < 300:
        r, g, b = x, 0, c
    else:
        r, g, b = c, 0, x
    return "#%02X%02X%02X" % (round((r + m) * 255), round((g + m) * 255), round((b + m) * 255))


def _lip_color_name(hue: float, sat: float) -> str:
    h = hue % 360
    if h < 10 or h >= 358:
        base = "レッド"
    elif h < 22:
        base = "ローズレッド"
    elif h < 38:
        base = "コーラル"
    elif h < 52:
        base = "アプリコット"
    elif h < 300:
        base = "（個性派カラー）"  # 唇には通常出ない色域
    elif h < 330:
        base = "プラム／ベリー"
    elif h < 350:
        base = "ローズピンク"
    else:  # 350-358
        base = "ローズレッド"
    prefix = "ディープ" if sat > 0.7 else ("ソフト" if sat < 0.45 else "")
    return (prefix + base).strip()


def _look_name(contrast: float) -> tuple[str, str]:
    if contrast < 0.45:
        return "ナチュラル", "肌なじみ重視。引き算メイクで抜け感を出すと好印象。"
    if contrast < 0.62:
        return "フェミニン", "血色感と立体感をバランスよく。デイリーに使いやすい華やかさ。"
    return "華やか（モード）", "コントラスト高め。目元・唇のどちらかを主役に振ると締まる。"


def build_makeup_proposal(params: dict, profile: dict) -> dict:
    """最適パラメータと顔プロファイルから、実行できるメイク提案を組み立てる。"""
    warm = profile["undertone"] == "warm"
    light = profile["depth"] == "light"

    # --- リップ ---
    lip_hue = params["lip_hue"]
    lip_sat = params["lip_saturation"]
    lip_l = 0.52 if light else 0.42
    lip_hex = _hsl_to_hex(lip_hue, max(0.45, lip_sat), lip_l)
    lip_name = _lip_color_name(lip_hue, lip_sat)
    lip_finish = "ツヤ／グロウ" if light else "セミマット"

    # --- チーク（リップと色相を合わせ、彩度を落として血色感に） ---
    blush = params["blush_intensity"]
    blush_hex = _hsl_to_hex(lip_hue + 6, max(0.3, lip_sat * 0.6), lip_l + 0.12)
    blush_amount = "ふんわり1層" if blush < 0.4 else ("しっかり2層" if blush > 0.7 else "標準")
    blush_place = "笑った時の頬の高い位置に楕円形" if light else "頬骨に沿って斜めに"

    # --- アイ（パーソナルカラーで色families、コントラストで濃淡） ---
    contrast = params["contrast"]
    if warm:
        eye_hex = _hsl_to_hex(28, 0.5, 0.34 if contrast > 0.55 else 0.42)
        eye_name = "ブラウン／テラコッタ"
    else:
        eye_hex = _hsl_to_hex(330, 0.28, 0.40 if contrast > 0.55 else 0.5)
        eye_name = "モーブ／グレージュ"
    eye_advice = ("アイライン・締め色をしっかり効かせる" if contrast > 0.6
                  else "アイシャドウは中間色までで自然に")

    # --- 眉 ---
    brow = params["brow_definition"]
    brow_color = "ライトブラウン" if warm else "アッシュブラウン"
    brow_advice = ("毛流れを整える程度のナチュラルアーチ" if brow < 0.55
                   else "輪郭を取り、毛のない部分を描き足してしっかりめに")

    look, look_advice = _look_name(contrast)

    items = [
        {"part": "リップ", "title": lip_name, "hex": lip_hex,
         "advice": f"{lip_finish}質感。唇の中央から指でなじませ、輪郭は軽くぼかすと今っぽい。"},
        {"part": "チーク", "title": f"リップと同系（{blush_amount}）", "hex": blush_hex,
         "advice": f"{blush_place}に入れる。リップと色相を合わせると統一感が出る。"},
        {"part": "アイ", "title": eye_name, "hex": eye_hex,
         "advice": eye_advice + "。パーソナルカラーに沿った色味で浮かせない。"},
        {"part": "眉", "title": brow_color, "hex": _hsl_to_hex(28 if warm else 20, 0.3, 0.4),
         "advice": brow_advice + "。髪色よりワントーン明るめが軽やか。"},
        {"part": "仕上げ", "title": f"{look}な印象", "hex": None,
         "advice": look_advice},
    ]

    summary = (
        f"{profile['personal_color']}タイプ。"
        f"探索の結果、{lip_name}のリップを主役に、{look}な方向性がもっとも印象スコアを高めました。"
        "下のスウォッチの色味と塗り方を目安にしてください。"
    )
    return {"personal_color": profile["personal_color"], "look": look,
            "summary": summary, "items": items}


if __name__ == "__main__":
    out = optimize(image_bytes=b"sample-face")
    print(out["method"], "best:", out["best_score"])
    print(out["face_profile"])
    for it in out["makeup_proposal"]["items"]:
        print(" -", it["part"], it["title"], it.get("hex"))
