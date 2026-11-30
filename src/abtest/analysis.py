"""Основний аналітичний алгоритм: повна оцінка обох експериментів.

Порядок кроків однаковий для будь-якого тесту:
  1) SRM-перевірка сплітів;
  2) основні тести по кожній метриці;
  3) поправка на множинні порівняння;
  4) потужність / MDE — чи взагалі тест міг щось помітити;
  5) рішення продуктовою мовою.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config, queries
from . import stats_tests as st


def analyze_cookie_cats(db_path=config.DB_PATH, n_boot: int = config.BOOTSTRAP_ITERATIONS,
                        include_outliers: bool = False) -> dict:
    df = queries.gameplay_frame(db_path, include_outliers=include_outliers)
    ctrl = df[df["variant"] == "gate_30"]
    test = df[df["variant"] == "gate_40"]

    srm = st.srm_check(len(ctrl), len(test))

    results: list[st.TestResult] = []
    boots: dict[str, dict] = {}
    for metric in ("retention_1", "retention_7"):
        z = st.proportions_ztest(int(ctrl[metric].sum()), len(ctrl),
                                 int(test[metric].sum()), len(test), metric)
        chi = st.chi_square_test(int(ctrl[metric].sum()), len(ctrl),
                                 int(test[metric].sum()), len(test), metric)
        b, boot = st.bootstrap_test(ctrl[metric].values, test[metric].values, metric, n_boot)
        results += [z, chi, b]
        boots[metric] = boot

    rounds_t = st.welch_ttest(ctrl["sum_gamerounds"], test["sum_gamerounds"], "sum_gamerounds")
    rounds_mw = st.mann_whitney(ctrl["sum_gamerounds"], test["sum_gamerounds"], "sum_gamerounds")
    rounds_b, boot = st.bootstrap_test(ctrl["sum_gamerounds"].values,
                                       test["sum_gamerounds"].values, "sum_gamerounds", n_boot)
    boots["sum_gamerounds"] = boot
    results += [rounds_t, rounds_mw, rounds_b]

    # Холм — по одному "головному" тесту на метрику (z-тест / t-тест)
    family = [r for r in results if r.method.startswith(("z-test", "t-тест"))]
    holm = st.holm_correction([r.p_value for r in family])
    for r, h in zip(family, holm):
        h["metric"] = r.metric

    power = {}
    for metric in ("retention_1", "retention_7"):
        p0 = ctrl[metric].mean()
        n = min(len(ctrl), len(test))
        power[metric] = {
            "p_base": float(p0),
            "n_per_group": int(n),
            "mde_abs": st.mde_proportions(p0, n),
            "observed_power": st.power_proportions(p0, test[metric].mean(), n),
            "n_for_1pct_rel": st.sample_size_proportions(p0, -0.01),
            "n_for_2pct_rel": st.sample_size_proportions(p0, -0.02),
        }

    main = next(r for r in results if r.metric == "retention_7" and r.method.startswith("z-test"))
    decision = st.decide(main, higher_is_better=True, srm_problem=srm["srm_strict"])

    return {"data": df, "srm": srm, "results": results, "boots": boots,
            "holm": holm, "power": power, "decision": decision}


def analyze_landing(db_path=config.DB_PATH, n_boot: int = config.BOOTSTRAP_ITERATIONS,
                    drop_edge_days: bool = False) -> dict:
    df = queries.landing_frame(db_path)
    if drop_edge_days:
        days = df["event_date"]
        df = df[(days != days.min()) & (days != days.max())]
    ctrl = df[df["variant"] == "control"]
    test = df[df["variant"] == "treatment"]

    srm = st.srm_check(len(ctrl), len(test))
    xc, xt = int(ctrl["converted"].sum()), int(test["converted"].sum())
    z = st.proportions_ztest(xc, len(ctrl), xt, len(test), "converted")
    chi = st.chi_square_test(xc, len(ctrl), xt, len(test), "converted")
    b, boot = st.bootstrap_test(ctrl["converted"].values, test["converted"].values,
                                "converted", n_boot)

    p0 = ctrl["converted"].mean()
    n = min(len(ctrl), len(test))
    power = {
        "p_base": float(p0),
        "n_per_group": int(n),
        "mde_abs": st.mde_proportions(p0, n),
        "observed_power": st.power_proportions(p0, test["converted"].mean(), n),
        "n_for_1pct_rel": st.sample_size_proportions(p0, 0.01),
        "n_for_2pct_rel": st.sample_size_proportions(p0, 0.02),
        "n_for_5pct_rel": st.sample_size_proportions(p0, 0.05),
    }

    decision = st.decide(z, higher_is_better=True, srm_problem=srm["srm_strict"])
    return {"data": df, "srm": srm, "results": [z, chi, b], "boots": {"converted": boot},
            "power": power, "decision": decision}


def results_table(results: list[st.TestResult]) -> pd.DataFrame:
    df = pd.DataFrame([r.as_dict() for r in results])
    return df


def sequential_pvalues(df: pd.DataFrame) -> pd.DataFrame:
    """p-значення z-тесту, пораховане наприкінці кожного дня на накопичених даних.
    Ілюструє, чому не можна зупиняти тест при першому p < 0.05."""
    rows = []
    for day in sorted(df["event_date"].unique()):
        cur = df[df["event_date"] <= day]
        c = cur[cur["variant"] == "control"]["converted"]
        t = cur[cur["variant"] == "treatment"]["converted"]
        if len(c) < 100 or len(t) < 100:
            continue
        r = st.proportions_ztest(int(c.sum()), len(c), int(t.sum()), len(t))
        rows.append({"event_date": day, "n_total": len(cur), "p_value": r.p_value,
                     "abs_diff": r.abs_diff, "ci_low": r.ci_low, "ci_high": r.ci_high})
    return pd.DataFrame(rows)


def power_curve(p_base: float, rel_effects=np.linspace(0.005, 0.10, 40)) -> pd.DataFrame:
    return pd.DataFrame({
        "rel_effect_pct": rel_effects * 100,
        "n_per_group": [st.sample_size_proportions(p_base, e) for e in rel_effects],
    })
