"""FastAPI エンドポイント。

フロント(Next.js)はこのAPIを叩く。USE_MOCK=true なら実APIキー無しで全機能が動く。
起動: uvicorn main:app --reload --port 8000  （backend/ ディレクトリ内で）
"""
from __future__ import annotations

import logging
import os
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# .env を明示的に読み込む（起動ディレクトリに依存しないよう、プロジェクト直下と backend/ の両方）
_here = os.path.dirname(__file__)
load_dotenv(os.path.join(_here, "..", ".env"))   # プロジェクト直下 skin-dock/.env
load_dotenv(os.path.join(_here, ".env"))          # backend/.env（あれば上書き）

import analysis  # noqa: E402
import optimizer  # noqa: E402
from concerns import CONCERNS  # noqa: E402
from db import (count_measurements, init_db, insert_measurement,  # noqa: E402
                list_measurements)
from mock import seed_db  # noqa: E402
from youcam_client import analyze_skin, use_mock  # noqa: E402

logger = logging.getLogger("uvicorn.error")

app = FastAPI(title="パーソナル肌ドック API", version="1.0.0")

# ローカル個人ツールのため全オリジンを許可（オリジン不一致による「Failed to fetch」を防ぐ）。
# allow_origin_regex=".*" はリクエストのOriginをそのまま反映するので、ポートやhostが何でも通る。
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=".*",
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {"ok": True, "use_mock": use_mock(), "n_measurements": count_measurements()}


@app.get("/concerns")
def get_concerns() -> dict:
    return {"concerns": [
        {"key": c.key, "label": c.label_ja, "dst_action": c.dst_action} for c in CONCERNS
    ]}


@app.post("/measurements")
async def create_measurement(
    image: UploadFile = File(...),
    date: str = Form(...),
    product_label: Optional[str] = Form(None),
) -> dict:
    """セルフィー画像を肌分析し、結果をDBに保存する（フェーズA）。"""
    image_bytes = await image.read()
    if not image_bytes:
        raise HTTPException(status_code=400, detail="画像が空です")
    try:
        result = analyze_skin(image_bytes)
    except Exception as e:  # 画像が分析不可・実API障害時など（多くは入力画像の問題）
        # バックエンドのターミナルにも理由を表示（デバッグしやすく）
        logger.warning("肌分析に失敗 (date=%s, %d bytes): %s", date, len(image_bytes), e)
        raise HTTPException(status_code=400, detail=str(e))

    row = result.as_row()
    mid = insert_measurement(
        date=date, product_label=product_label,
        scores=result.scores, overall_score=result.overall_score,
        skin_age=result.skin_age, skin_type=result.skin_type, raw=result.raw,
    )
    return {"id": mid, "date": date, "product_label": product_label,
            "scores": result.scores, "overall_score": result.overall_score,
            "skin_age": result.skin_age, "skin_type": result.skin_type,
            "skin_type_zones": result.skin_type_zones, **row}


@app.get("/measurements")
def get_measurements() -> dict:
    return {"measurements": list_measurements()}


class SeedRequest(BaseModel):
    seed: int = 42


@app.post("/seed")
def seed(req: SeedRequest) -> dict:
    """モック時系列をDBへ一括投入（フェーズB）。"""
    n = seed_db(seed=req.seed)
    return {"seeded": n}


@app.get("/analysis/timeseries")
def get_timeseries(concern: str, window: int = 7) -> dict:
    try:
        return analysis.timeseries(concern, window=window)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/analysis/intervention")
def get_intervention(concern: str, split_date: Optional[str] = None) -> dict:
    try:
        return analysis.intervention_test(concern, split_date=split_date)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/analysis/changepoint")
def get_changepoint(concern: str) -> dict:
    try:
        return analysis.detect_changepoint(concern)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/analysis/summary")
def get_summary() -> dict:
    """全項目の介入前後検定サマリー（効果の大きい順）。"""
    return analysis.summary()


@app.post("/optimize")
async def run_optimize(
    image: Optional[UploadFile] = File(None),
    n_trials: int = Form(60),
    seed: int = Form(0),
) -> dict:
    """印象最適化エンジン（フェーズE）。

    アップロードされた顔写真を入力に、その人に合うメイクパラメータを探索し、
    収束履歴・顔プロファイル・具体的なメイク提案を返す。
    """
    image_bytes = await image.read() if image is not None else None
    return optimizer.optimize(image_bytes=image_bytes, n_trials=n_trials, seed=seed)
