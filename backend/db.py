"""SQLite アクセス層。

measurements テーブルのスコア列は concerns.CONCERN_KEYS から動的に生成するので、
スコア項目を増減しても db.py を直す必要はない（単一情報源）。
"""
from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager

from concerns import CONCERN_KEYS

DB_PATH = os.getenv("SKIN_DOCK_DB", os.path.join(os.path.dirname(__file__), "skin_dock.db"))

# スコア列（REAL）の定義文
_SCORE_COLS = ",\n    ".join(f'"{k}" REAL' for k in CONCERN_KEYS)

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS measurements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,              -- 撮影日 YYYY-MM-DD
    product_label TEXT,              -- 適用中の製品名（介入ラベル）
    {_SCORE_COLS},
    overall_score REAL,
    skin_age REAL,
    skin_type TEXT,
    raw_json TEXT,
    created_at TEXT DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_measurements_date ON measurements(date);
"""


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(_SCHEMA)
        # 既存DBにスコア項目や skin_type 列が増えた場合の軽量マイグレーション
        existing = {r["name"] for r in conn.execute("PRAGMA table_info(measurements)")}
        for col in CONCERN_KEYS:
            if col not in existing:
                conn.execute(f'ALTER TABLE measurements ADD COLUMN "{col}" REAL')
        if "skin_type" not in existing:
            conn.execute('ALTER TABLE measurements ADD COLUMN "skin_type" TEXT')


def insert_measurement(*, date: str, product_label: str | None,
                       scores: dict[str, float],
                       overall_score: float | None,
                       skin_age: float | None,
                       skin_type: str | None = None,
                       raw: dict | None) -> int:
    cols = ["date", "product_label", *CONCERN_KEYS,
            "overall_score", "skin_age", "skin_type", "raw_json"]
    placeholders = ", ".join("?" for _ in cols)
    values = [
        date, product_label,
        *[scores.get(k) for k in CONCERN_KEYS],
        overall_score, skin_age, skin_type,
        json.dumps(raw or {}, ensure_ascii=False),
    ]
    quoted = ", ".join(f'"{c}"' for c in cols)
    with get_conn() as conn:
        cur = conn.execute(
            f"INSERT INTO measurements ({quoted}) VALUES ({placeholders})", values
        )
        return cur.lastrowid


def list_measurements() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM measurements ORDER BY date ASC, id ASC"
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def clear_measurements() -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM measurements")


def count_measurements() -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) AS n FROM measurements").fetchone()["n"]


def _row_to_dict(row: sqlite3.Row) -> dict:
    d = dict(row)
    # raw_json は文字列のまま返す（フロントでは通常不要）
    return d
