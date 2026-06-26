"""YouCam API 抽象化レイヤ（★差し替え可能設計）。

呼び出し側は `analyze_skin(image_bytes) -> SkinScores` だけを使う。
- USE_MOCK=true のときは実APIキーなしでモック値を返す（戻り値型は実APIと同一）。
- 実APIは「ファイル登録 → S3へPUT → タスク作成 → ポーリング」の非同期フローだが、
  この関数の中で隠蔽し、呼び出し側には同期関数として見せる。

参照: docs/youcam-api-notes.md
"""
from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field

import httpx

from concerns import CONCERN_KEYS, DST_ACTIONS, DST_TO_KEY, SCORE_MAX, SCORE_MIN

# --- 設定（環境変数） ---------------------------------------------------------
API_BASE = os.getenv("YC_API_BASE", "https://yce-api-01.makeupar.com")
API_KEY = os.getenv("YC_API_KEY", "")
# APIバージョン（公式サンプルは v2.1。YC_API_VERSION で上書き可）
API_VERSION = os.getenv("YC_API_VERSION", "v2.1")


def use_mock() -> bool:
    return os.getenv("USE_MOCK", "true").lower() in ("1", "true", "yes")


# --- 戻り値型 -----------------------------------------------------------------
@dataclass
class SkinScores:
    """肌分析の結果。ui_score(1-100, 高いほど良好)を項目ごとに保持。"""

    scores: dict[str, float]          # {concern_key: ui_score}
    overall_score: float | None = None  # API の "all"
    skin_age: float | None = None       # API の "skin_age"
    skin_type: str | None = None        # 肌タイプ（whole ゾーンのクラス）
    skin_type_zones: dict | None = None  # {whole/t_zone/u_zone: class}
    raw: dict = field(default_factory=dict)  # 生レスポンス（監査・再分析用）

    def as_row(self) -> dict:
        row = {k: self.scores.get(k) for k in CONCERN_KEYS}
        row["overall_score"] = self.overall_score
        row["skin_age"] = self.skin_age
        row["skin_type"] = self.skin_type
        return row


# --- 公開API ------------------------------------------------------------------
def analyze_skin(image_bytes: bytes, *, mode: str = "sd") -> SkinScores:
    """画像バイト列を肌分析し、SkinScores を返す（同期）。

    USE_MOCK=true ならモック値。実APIの戻り値型と同一なので呼び出し側は差を意識しない。
    """
    if use_mock():
        return _mock_scores(image_bytes)
    return _real_analyze(image_bytes, mode=mode)


# --- モック -------------------------------------------------------------------
def _mock_scores(image_bytes: bytes) -> SkinScores:
    """画像内容から決定論的に擬似スコアを生成（同じ画像なら同じ結果）。"""
    seed = int(hashlib.sha256(image_bytes or b"empty").hexdigest(), 16)
    scores: dict[str, float] = {}
    for i, key in enumerate(CONCERN_KEYS):
        # 50-90 の範囲でそれっぽくばらつかせる
        v = SCORE_MIN + (seed >> (i * 5)) % (SCORE_MAX - SCORE_MIN)
        scores[key] = float(max(40, min(95, 40 + v % 56)))
    overall = round(sum(scores.values()) / len(scores), 1)
    skin_age = round(40 - (overall - 70) * 0.4, 1)
    skin_type, zones = _derive_skin_type(scores)
    return SkinScores(scores=scores, overall_score=overall, skin_age=skin_age,
                      skin_type=skin_type, skin_type_zones=zones, raw={"mock": True})


def _derive_skin_type(scores: dict[str, float]) -> tuple[str, dict]:
    """皮脂・うるおい・赤みスコアから肌タイプを擬似判定（mock用）。"""
    oily = scores.get("oiliness", 70) < 58
    dry = scores.get("moisture", 70) < 58
    redness = scores.get("redness", 70) < 58
    if oily and dry:
        base = "Combination"
    elif oily:
        base = "Oily"
    elif dry:
        base = "Dry"
    else:
        base = "Combination"
    cls = f"{base} & Redness" if redness else base
    return cls, {"whole": cls, "t_zone": "Oily" if oily else base, "u_zone": "Dry" if dry else base}


# --- 実API（非同期フローを隠蔽） ---------------------------------------------
def _headers() -> dict:
    if not API_KEY:
        raise RuntimeError(
            "YC_API_KEY が未設定です。実APIを使うには .env に YC_API_KEY を設定するか、"
            "USE_MOCK=true にしてください。"
        )
    return {"Authorization": f"Bearer {API_KEY}"}


def _content_type(image_bytes: bytes) -> tuple[str, str]:
    """画像バイト列から (content_type, ファイル拡張子) を判定。"""
    if image_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png", "png"
    if image_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg", "jpg"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp", "webp"
    return "image/jpeg", "jpg"


def _real_analyze(image_bytes: bytes, *, mode: str = "sd",
                  timeout_s: float = 30.0, poll_interval_s: float = 1.5) -> SkinScores:
    content_type, ext = _content_type(image_bytes)
    with httpx.Client(base_url=API_BASE, timeout=30.0) as client:
        # 1. ファイル登録 → 署名付きURL & file_id
        reg = client.post(
            f"/s2s/{API_VERSION}/file/skin-analysis",
            headers=_headers(),
            json={"files": [{
                "content_type": content_type,
                "file_name": f"selfie.{ext}",
                "file_size": len(image_bytes),
            }]},
        )
        reg.raise_for_status()
        fmeta = reg.json()["data"]["files"][0]
        file_id = fmeta["file_id"]
        up = fmeta["requests"][0]

        # 2. 署名付きS3 URLへ画像をPUT
        put = client.request(up["method"], up["url"],
                             headers=up.get("headers", {}), content=image_bytes)
        put.raise_for_status()

        # 3. タスク作成（skin_type も要求。mask画像は未使用なので生成オフ）
        task = client.post(
            f"/s2s/{API_VERSION}/task/skin-analysis",
            headers=_headers(),
            json={
                "src_file_id": file_id,
                "dst_actions": [*DST_ACTIONS, "skin_type"],
                "miniserver_args": {"enable_mask_overlay": False},
                "format": "json",
                "pf_camera_kit": False,
            },
        )
        task.raise_for_status()
        task_id = task.json()["data"]["task_id"]

        # 4. ポーリング
        deadline = time.monotonic() + timeout_s
        while True:
            poll = client.get(
                f"/s2s/{API_VERSION}/task/skin-analysis/{task_id}", headers=_headers())
            poll.raise_for_status()
            data = poll.json()["data"]
            status = data.get("task_status")
            if status == "success":
                return _parse_result(data)
            if status == "error":
                reason = (data.get("error") or {})
                raise RuntimeError(
                    "分析に失敗しました。顔がはっきり写った、明るく正面の写真でお試しください。"
                    f"（詳細: {reason}）"
                )
            if time.monotonic() > deadline:
                raise TimeoutError(
                    "分析が時間内に完了しませんでした。顔が検出できない／画像が不鮮明な可能性があります。"
                    "顔が大きく写った、明るく正面のセルフィーで撮り直してお試しください。"
                )
            time.sleep(poll_interval_s)


def _parse_result(data: dict) -> SkinScores:
    results = data.get("results", {})
    scores: dict[str, float] = {}
    for item in results.get("output", []):
        key = DST_TO_KEY.get(item.get("type"))
        if key is not None and item.get("ui_score") is not None:
            scores[key] = float(item["ui_score"])
    # 総合スコア "all" は実APIのレスポンスに含まれないことがある（その場合は各スコアの平均で算出）
    overall = results.get("all")
    if isinstance(overall, dict):
        overall = overall.get("score")
    if overall is None and scores:
        overall = round(sum(scores.values()) / len(scores), 1)

    # 肌年齢: このAPIは返さないため、総合スコアから推定（mock と同じ式で一貫させる）
    skin_age = results.get("skin_age")
    if skin_age is None and overall is not None:
        skin_age = round(max(18.0, 40 - (overall - 70) * 0.4), 1)

    # 肌タイプ：results.skin_type（dict）か、output[] の type=="skin_type" を拾う
    skin_type = skin_type_zones = None
    st = results.get("skin_type")
    if isinstance(st, dict):
        skin_type_zones = {z: (v.get("class") if isinstance(v, dict) else v)
                           for z, v in st.items()}
        skin_type = skin_type_zones.get("whole")
    else:
        for item in results.get("output", []):
            if item.get("type") == "skin_type":
                skin_type = (item.get("class") or item.get("ui_class")
                             or item.get("skin_type"))
                break

    return SkinScores(
        scores=scores,
        overall_score=float(overall) if overall is not None else None,
        skin_age=float(skin_age) if skin_age is not None else None,
        skin_type=skin_type,
        skin_type_zones=skin_type_zones,
        raw=data,
    )
