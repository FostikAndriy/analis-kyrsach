"""Розвідувальний аналіз: описова статистика, пропуски, викиди (IQR / Z-score)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def describe_numeric(s: pd.Series) -> dict:
    """Описова статистика з тим, що зазвичай не дає df.describe(): мода, асиметрія, ексцес."""
    s = s.dropna()
    mode = s.mode()
    return {
        "count": int(s.count()),
        "mean": float(s.mean()),
        "median": float(s.median()),
        "mode": float(mode.iloc[0]) if len(mode) else np.nan,
        "std": float(s.std()),
        "var": float(s.var()),
        "min": float(s.min()),
        "q1": float(s.quantile(0.25)),
        "q3": float(s.quantile(0.75)),
        "p99": float(s.quantile(0.99)),
        "max": float(s.max()),
        "skew": float(s.skew()),
        "kurtosis": float(s.kurt()),
    }


def missing_report(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({
        "missing": df.isna().sum(),
        "missing_pct": df.isna().mean().round(5) * 100,
        "dtype": df.dtypes.astype(str),
        "unique": df.nunique(),
    })
    return out


def iqr_bounds(s: pd.Series, k: float = 1.5) -> tuple[float, float]:
    q1, q3 = s.quantile([0.25, 0.75])
    iqr = q3 - q1
    return float(q1 - k * iqr), float(q3 + k * iqr)


def iqr_outliers(s: pd.Series, k: float = 1.5) -> pd.Series:
    lo, hi = iqr_bounds(s, k)
    return (s < lo) | (s > hi)


def zscore_outliers(s: pd.Series, threshold: float = 3.0) -> pd.Series:
    z = (s - s.mean()) / s.std(ddof=0)
    return z.abs() > threshold


def log_zscore_outliers(s: pd.Series, threshold: float = 3.0) -> pd.Series:
    """Z-оцінка після log1p. Для лічильників з довгим правим хвостом
    (кількість раундів, сесій, покупок) це чесніше, ніж Z на сирих числах,
    бо один гравець з 50 тис. раундів сам роздуває std."""
    return zscore_outliers(np.log1p(s.clip(lower=0)), threshold)


def outlier_comparison(s: pd.Series) -> pd.DataFrame:
    """Скільки спостережень відсікає кожен метод — для таблиці в звіті."""
    rows = []
    for name, mask, bound in [
        ("IQR, k=1.5", iqr_outliers(s, 1.5), iqr_bounds(s, 1.5)[1]),
        ("IQR, k=3", iqr_outliers(s, 3.0), iqr_bounds(s, 3.0)[1]),
        ("Z-score, |z|>3", zscore_outliers(s, 3.0), s.mean() + 3 * s.std(ddof=0)),
        ("Z-score log1p, |z|>3", log_zscore_outliers(s, 3.0),
         float(np.expm1(np.log1p(s).mean() + 3 * np.log1p(s).std(ddof=0)))),
    ]:
        rows.append({
            "method": name,
            "upper_bound": round(float(bound), 1),
            "flagged": int(mask.sum()),
            "flagged_pct": round(100 * mask.mean(), 2),
            "mean_after": round(float(s[~mask].mean()), 2),
            "std_after": round(float(s[~mask].std()), 2),
        })
    return pd.DataFrame(rows)
