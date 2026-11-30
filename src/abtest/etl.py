"""ETL: сирі CSV з Kaggle -> очищення -> SQLite-сховище.

Запуск окремо:  python -m abtest.etl
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import config
from .eda import log_zscore_outliers


@dataclass
class QualityReport:
    """Що змінилось у даних під час очищення."""
    rows: list[tuple[str, str, int, str]] = field(default_factory=list)

    def add(self, experiment: str | None, check: str, n: int, note: str = "") -> None:
        self.rows.append((experiment, check, int(n), note))


# ---------------------------------------------------------------- extract

def read_cookie_cats(path=config.COOKIE_CSV) -> pd.DataFrame:
    df = pd.read_csv(path)
    # у CSV булеві значення записані як TRUE/FALSE
    for col in ("retention_1", "retention_7"):
        df[col] = df[col].astype(str).str.upper().eq("TRUE").astype(int)
    return df


def read_landing(path=config.LANDING_CSV) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["timestamp"])
    return df.rename(columns={"user_id": "userid"})


# -------------------------------------------------------------- transform

def clean_cookie_cats(df: pd.DataFrame, qr: QualityReport) -> pd.DataFrame:
    exp = "cookie_cats"
    qr.add(exp, "raw_rows", len(df), "рядків у сирому файлі")

    n_na = int(df.isna().any(axis=1).sum())
    qr.add(exp, "missing_values", n_na, "рядки з пропусками (видаляються)")
    df = df.dropna()

    dup = df["userid"].duplicated(keep="first")
    qr.add(exp, "duplicate_userid", dup.sum(), "повтори userid (видаляються)")
    df = df[~dup].copy()

    # Важкий хвіст: класичний IQR тут позначив би кожного десятого гравця,
    # тому для прапорця викиду беремо Z-оцінку логарифма кількості раундів.
    df["is_outlier"] = log_zscore_outliers(df["sum_gamerounds"], threshold=3.0).astype(int)
    qr.add(exp, "outliers_log_z3", df["is_outlier"].sum(),
           "гравці з |z(log1p(rounds))| > 3; лишаються в БД з прапорцем is_outlier")
    return df


def clean_landing(df: pd.DataFrame, qr: QualityReport) -> pd.DataFrame:
    exp = "landing_page"
    qr.add(exp, "raw_rows", len(df), "рядків у сирому файлі")

    expected = {"control": "old_page", "treatment": "new_page"}
    mismatch = df["landing_page"] != df["group"].map(expected)
    qr.add(exp, "group_page_mismatch", mismatch.sum(),
           "група не відповідає показаній сторінці (видаляються)")
    df = df[~mismatch].copy()

    df = df.sort_values("timestamp")
    dup = df["userid"].duplicated(keep="first")
    qr.add(exp, "duplicate_userid", dup.sum(), "повторні візити одного користувача (лишаємо перший)")
    df = df[~dup].copy()

    # Неповні крайні доби (2 і 24 січня) спотворюють денну конверсію
    days = df["timestamp"].dt.normalize()
    first, last = days.min(), days.max()
    edge = (days == first) | (days == last)
    qr.add(exp, "edge_days_flag", edge.sum(),
           f"візити за неповні доби {first.date()} і {last.date()} (лишаються, але враховуються в аналізі)")
    return df


# ------------------------------------------------------------------- load

def _connect(db_path=config.DB_PATH) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    return con


def _insert_experiment(con: sqlite3.Connection, code: str) -> tuple[int, dict[str, int]]:
    meta = config.EXPERIMENTS[code]
    cur = con.execute(
        "INSERT INTO experiments(code, title, primary_metric, source_url) VALUES (?,?,?,?)",
        (code, meta["title"], meta["primary_metric"], meta["source_url"]),
    )
    exp_id = cur.lastrowid
    variant_ids = {}
    for v_code, (is_control, descr) in meta["variants"].items():
        cur = con.execute(
            "INSERT INTO variants(experiment_id, code, is_control, description) VALUES (?,?,?,?)",
            (exp_id, v_code, is_control, descr),
        )
        variant_ids[v_code] = cur.lastrowid
    return exp_id, variant_ids


def _insert_participants(con, exp_id, users: pd.Series, variants: pd.Series, variant_ids) -> pd.Series:
    """Вставляє учасників і повертає їхні participant_id у тому ж порядку."""
    start = con.execute("SELECT COALESCE(MAX(participant_id), 0) FROM participants").fetchone()[0] + 1
    ids = np.arange(start, start + len(users))
    rows = zip(ids.tolist(), [exp_id] * len(users), users.astype(int).tolist(),
               variants.map(variant_ids).astype(int).tolist())
    con.executemany(
        "INSERT INTO participants(participant_id, experiment_id, external_user_id, variant_id) "
        "VALUES (?,?,?,?)", rows)
    return pd.Series(ids, index=users.index)


def load(cookie: pd.DataFrame, landing: pd.DataFrame, qr: QualityReport, db_path=config.DB_PATH) -> None:
    con = _connect(db_path)
    try:
        con.executescript((config.SQL_DIR / "schema.sql").read_text(encoding="utf-8"))

        exp_ids = {}
        # --- cookie cats
        exp_id, vids = _insert_experiment(con, "cookie_cats")
        exp_ids["cookie_cats"] = exp_id
        pid = _insert_participants(con, exp_id, cookie["userid"], cookie["version"], vids)
        con.executemany(
            "INSERT INTO gameplay_metrics VALUES (?,?,?,?,?)",
            zip(pid.tolist(), cookie["sum_gamerounds"].tolist(), cookie["retention_1"].tolist(),
                cookie["retention_7"].tolist(), cookie["is_outlier"].tolist()),
        )

        # --- landing page
        exp_id, vids = _insert_experiment(con, "landing_page")
        exp_ids["landing_page"] = exp_id
        pid = _insert_participants(con, exp_id, landing["userid"], landing["group"], vids)
        ts = landing["timestamp"]
        con.executemany(
            "INSERT INTO web_sessions(participant_id, event_ts, event_date, landing_page, converted) "
            "VALUES (?,?,?,?,?)",
            zip(pid.tolist(), ts.dt.strftime("%Y-%m-%d %H:%M:%S").tolist(),
                ts.dt.strftime("%Y-%m-%d").tolist(), landing["landing_page"].tolist(),
                landing["converted"].astype(int).tolist()),
        )

        con.executemany(
            "INSERT INTO data_quality_log(experiment_id, check_name, rows_affected, note) VALUES (?,?,?,?)",
            [(exp_ids.get(e), c, n, note) for e, c, n, note in qr.rows],
        )
        con.commit()
    finally:
        con.close()


def run_etl(db_path=config.DB_PATH, verbose: bool = True) -> QualityReport:
    qr = QualityReport()
    cookie = clean_cookie_cats(read_cookie_cats(), qr)
    landing = clean_landing(read_landing(), qr)
    load(cookie, landing, qr, db_path)
    if verbose:
        print(f"Сховище оновлено: {db_path}")
        for exp, check, n, note in qr.rows:
            print(f"  [{exp}] {check:<22} {n:>8}  {note}")
    return qr


if __name__ == "__main__":
    run_etl()
