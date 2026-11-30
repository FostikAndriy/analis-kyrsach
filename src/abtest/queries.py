"""Доступ до сховища: іменовані SQL-запити з sql/queries.sql -> pandas.DataFrame."""
from __future__ import annotations

import re
import sqlite3
from functools import lru_cache

import pandas as pd

from . import config


@lru_cache(maxsize=1)
def load_queries() -> dict[str, str]:
    text = (config.SQL_DIR / "queries.sql").read_text(encoding="utf-8")
    parts = re.split(r"^-- name:\s*(\w+)\s*$", text, flags=re.MULTILINE)
    # parts = [преамбула, ім'я1, тіло1, ім'я2, тіло2, ...]
    return {name: body.strip() for name, body in zip(parts[1::2], parts[2::2])}


def run(name: str, db_path=config.DB_PATH, **params) -> pd.DataFrame:
    sql = load_queries()[name]
    with sqlite3.connect(db_path) as con:
        return pd.read_sql_query(sql, con, params=params)


def gameplay_frame(db_path=config.DB_PATH, include_outliers: bool = False) -> pd.DataFrame:
    """Плоска таблиця по гравцях Cookie Cats для статистичних тестів."""
    sql = """
        SELECT p.external_user_id AS userid, v.code AS variant, v.is_control,
               g.sum_gamerounds, g.retention_1, g.retention_7, g.is_outlier
        FROM participants p
        JOIN experiments e      ON e.experiment_id = p.experiment_id
        JOIN variants v         ON v.variant_id    = p.variant_id
        JOIN gameplay_metrics g ON g.participant_id = p.participant_id
        WHERE e.code = 'cookie_cats'
    """
    with sqlite3.connect(db_path) as con:
        df = pd.read_sql_query(sql, con)
    return df if include_outliers else df[df["is_outlier"] == 0].reset_index(drop=True)


def landing_frame(db_path=config.DB_PATH) -> pd.DataFrame:
    sql = """
        SELECT p.external_user_id AS userid, v.code AS variant, v.is_control,
               s.event_ts, s.event_date, s.converted
        FROM web_sessions s
        JOIN participants p ON p.participant_id = s.participant_id
        JOIN experiments e  ON e.experiment_id  = p.experiment_id
        JOIN variants v     ON v.variant_id     = p.variant_id
        WHERE e.code = 'landing_page'
    """
    with sqlite3.connect(db_path) as con:
        return pd.read_sql_query(sql, con, parse_dates=["event_ts", "event_date"])
