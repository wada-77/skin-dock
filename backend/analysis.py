"""時系列分析・有意差検定（Pythonの主役）。

- スコアごとの移動平均・トレンド
- 介入（製品切替）前後の比較: Welch の t検定 + 効果量 Cohen's d
- 変化点検出（ruptures があれば使用、なければ区間比較ベースのフォールバック）

数値はフロントの可視化にそのまま渡せる形（プレーンな dict / list）で返す。
"""
from __future__ import annotations

import math
import statistics
from typing import Optional

from concerns import CONCERN_KEYS, LABELS
from db import list_measurements

try:  # scipy があれば正確な p値を使う
    from scipy import stats as _scipy_stats
except Exception:  # pragma: no cover
    _scipy_stats = None

# 数値スコア項目以外で時系列表示を許可する列（肌年齢・総合スコア）
EXTRA_SERIES = {"skin_age": "肌年齢", "overall_score": "総合スコア"}


# --- データ取得 ---------------------------------------------------------------
def _series(concern: str) -> tuple[list[str], list[float], list[Optional[str]]]:
    rows = list_measurements()
    dates, values, products = [], [], []
    for r in rows:
        v = r.get(concern)
        if v is None:
            continue
        dates.append(r["date"])
        values.append(float(v))
        products.append(r.get("product_label"))
    return dates, values, products


def _moving_average(values: list[float], window: int) -> list[Optional[float]]:
    out: list[Optional[float]] = []
    for i in range(len(values)):
        if i + 1 < window:
            out.append(None)
        else:
            out.append(round(sum(values[i + 1 - window:i + 1]) / window, 2))
    return out


# --- 時系列 -------------------------------------------------------------------
def timeseries(concern: str, window: int = 7) -> dict:
    if concern not in CONCERN_KEYS and concern not in EXTRA_SERIES:
        raise ValueError(f"unknown concern: {concern}")
    dates, values, products = _series(concern)
    ma = _moving_average(values, window)
    # 製品が切り替わった最初の日を介入ラインとして拾う
    interventions = _detect_product_switches(dates, products)
    points = [
        {"date": d, "value": v, "ma": m}
        for d, v, m in zip(dates, values, ma)
    ]
    return {
        "concern": concern,
        "label": LABELS.get(concern) or EXTRA_SERIES.get(concern) or concern,
        "window": window,
        "points": points,
        "interventions": interventions,
    }


def _detect_product_switches(dates, products) -> list[dict]:
    switches = []
    prev = None
    for d, p in zip(dates, products):
        if p is not None and p != prev and prev is not None:
            switches.append({"date": d, "from": prev, "to": p})
        if p is not None:
            prev = p
    return switches


# --- 介入前後の検定 -----------------------------------------------------------
def _cohens_d(a: list[float], b: list[float]) -> float:
    na, nb = len(a), len(b)
    if na < 2 or nb < 2:
        return 0.0
    va, vb = statistics.variance(a), statistics.variance(b)
    pooled = math.sqrt(((na - 1) * va + (nb - 1) * vb) / (na + nb - 2))
    if pooled == 0:
        return 0.0
    return (statistics.mean(b) - statistics.mean(a)) / pooled


def _welch_ttest(a: list[float], b: list[float]) -> tuple[float, float]:
    """Welch の t検定。(t統計量, 両側p値) を返す。"""
    if _scipy_stats is not None:
        res = _scipy_stats.ttest_ind(b, a, equal_var=False)
        return float(res.statistic), float(res.pvalue)
    # フォールバック（scipy無し）: t統計量と正規近似のp値
    na, nb = len(a), len(b)
    ma, mb = statistics.mean(a), statistics.mean(b)
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / na + vb / nb)
    if se == 0:
        return 0.0, 1.0
    t = (mb - ma) / se
    # 正規分布近似での両側p値
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(t) / math.sqrt(2))))
    return t, p


def _interpret_d(d: float) -> str:
    ad = abs(d)
    if ad < 0.2:
        return "ほぼ無視できる"
    if ad < 0.5:
        return "小さい"
    if ad < 0.8:
        return "中程度"
    return "大きい"


def intervention_test(concern: str, split_date: Optional[str] = None) -> dict:
    """介入（製品切替）前後でスコア差を検定する。

    split_date 未指定なら、製品ラベルが最初に切り替わった日を境界に使う。
    """
    if concern not in CONCERN_KEYS:
        raise ValueError(f"unknown concern: {concern}")
    dates, values, products = _series(concern)
    if not dates:
        return {"concern": concern, "label": LABELS.get(concern, concern),
                "available": False, "reason": "no data"}

    switches = _detect_product_switches(dates, products)
    if split_date is None:
        if not switches:
            return {"concern": concern, "label": LABELS.get(concern, concern),
                    "available": False, "reason": "介入（製品切替）が検出できません"}
        split_date = switches[0]["date"]

    before = [v for d, v in zip(dates, values) if d < split_date]
    after = [v for d, v in zip(dates, values) if d >= split_date]
    if len(before) < 2 or len(after) < 2:
        return {"concern": concern, "label": LABELS.get(concern, concern),
                "available": False, "reason": "前後いずれかのサンプルが不足"}

    t, p = _welch_ttest(before, after)
    d = _cohens_d(before, after)
    mean_before = round(statistics.mean(before), 2)
    mean_after = round(statistics.mean(after), 2)
    delta = round(mean_after - mean_before, 2)
    return {
        "concern": concern,
        "label": LABELS.get(concern, concern),
        "available": True,
        "split_date": split_date,
        "product_from": switches[0]["from"] if switches else None,
        "product_to": switches[0]["to"] if switches else None,
        "n_before": len(before),
        "n_after": len(after),
        "mean_before": mean_before,
        "mean_after": mean_after,
        "delta": delta,
        "t_stat": round(t, 3),
        "p_value": round(p, 5),
        "significant": p < 0.05,
        "improved": delta > 0,
        "cohens_d": round(d, 3),
        "effect_size_label": _interpret_d(d),
    }


# --- 変化点検出 ---------------------------------------------------------------
def detect_changepoint(concern: str) -> dict:
    dates, values, _ = _series(concern)
    if len(values) < 10:
        return {"concern": concern, "changepoint_date": None, "method": "n/a"}

    try:
        import numpy as np
        import ruptures as rpt
        signal = np.array(values).reshape(-1, 1)
        algo = rpt.Pelt(model="rbf").fit(signal)
        bkps = algo.predict(pen=10)
        idx = [b for b in bkps if b < len(values)]
        cp = idx[0] if idx else None
        return {
            "concern": concern,
            "changepoint_date": dates[cp] if cp is not None else None,
            "method": "ruptures.Pelt",
        }
    except Exception:
        # フォールバック: 各分割点での前後平均差が最大の位置
        best_i, best_diff = None, -1.0
        for i in range(5, len(values) - 5):
            diff = abs(statistics.mean(values[i:]) - statistics.mean(values[:i]))
            if diff > best_diff:
                best_diff, best_i = diff, i
        return {
            "concern": concern,
            "changepoint_date": dates[best_i] if best_i is not None else None,
            "method": "max-mean-diff (fallback)",
        }


# --- サマリー -----------------------------------------------------------------
def summary() -> dict:
    """全項目について介入前後検定を行い、効果の大きい順に並べて返す。"""
    results = []
    for k in CONCERN_KEYS:
        r = intervention_test(k)
        if r.get("available"):
            results.append(r)
    # 有意かつ効果量大の順
    results.sort(key=lambda r: (not r["significant"], -abs(r["cohens_d"])))
    return {"results": results, "n_concerns": len(results)}
