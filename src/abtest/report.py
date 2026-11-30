"""Генерація графіків і текстового звіту за результатами аналізу."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import analysis, config, queries
from .eda import describe_numeric, outlier_comparison, log_zscore_outliers

C_CTRL = "#4C72B0"
C_TEST = "#DD8452"
plt.rcParams.update({
    "figure.dpi": 110, "savefig.dpi": 200, "font.size": 10,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.alpha": 0.25,
})


def _save(fig, name: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


# ------------------------------------------------------------ figures

def fig_rounds_hist(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    bins = np.arange(0, 201, 5)
    for var, color in (("gate_30", C_CTRL), ("gate_40", C_TEST)):
        ax.hist(df.loc[df["variant"] == var, "sum_gamerounds"].clip(upper=200), bins=bins,
                alpha=0.55, color=color, label=var)
    ax.set_yscale("log")
    ax.set_xlabel("Кількість зіграних раундів за 14 днів (усе, що > 200, у крайньому стовпці)")
    ax.set_ylabel("Гравців (лог. шкала)")
    ax.legend()
    return fig


def fig_outliers(df_all: pd.DataFrame):
    s = df_all["sum_gamerounds"]
    flag = log_zscore_outliers(s)
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.4))
    axes[0].boxplot(s, vert=False, widths=0.5, flierprops={"markersize": 3, "alpha": 0.4})
    axes[0].set_title("Сирі значення")
    axes[0].set_xlabel("sum_gamerounds")
    axes[0].set_yticks([])
    log_s = np.log1p(s)
    axes[1].hist(log_s, bins=60, color="#8C8C8C")
    thr = log_s.mean() + 3 * log_s.std(ddof=0)
    axes[1].axvline(thr, color="crimson", ls="--", lw=1.2, label=f"межа z = 3 (≈{np.expm1(thr):.0f} раундів)")
    axes[1].set_title(f"log1p(раунди): позначено {int(flag.sum())} викидів")
    axes[1].set_xlabel("log1p(sum_gamerounds)")
    axes[1].legend(fontsize=8)
    return fig


def fig_bootstrap_retention(boots: dict):
    fig, axes = plt.subplots(1, 2, figsize=(8.5, 3.4))
    for ax, metric, title in zip(axes, ("retention_1", "retention_7"),
                                 ("Утримання 1-го дня", "Утримання 7-го дня")):
        b = boots[metric]
        ax.hist(b["means_a"], bins=50, alpha=0.6, color=C_CTRL, label="gate_30", density=True)
        ax.hist(b["means_b"], bins=50, alpha=0.6, color=C_TEST, label="gate_40", density=True)
        ax.set_title(title)
        ax.set_xlabel("Бутстреп-оцінка частки")
        ax.legend(fontsize=8)
    return fig


def fig_bootstrap_diff(boots: dict):
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    for metric, color, label in (("retention_1", "#55A868", "retention_1"),
                                 ("retention_7", "#C44E52", "retention_7")):
        rel = boots[metric]["rel_diff_pct"]
        lo, hi = np.quantile(rel, [0.025, 0.975])
        ax.hist(rel, bins=60, alpha=0.55, color=color, density=True,
                label=f"{label}: 95% ДІ [{lo:.2f}%; {hi:.2f}%]")
    ax.axvline(0, color="black", lw=1)
    ax.set_xlabel("Відносна зміна gate_40 відносно gate_30, %")
    ax.set_ylabel("Щільність")
    ax.legend(fontsize=8)
    return fig


def fig_funnel(funnel: pd.DataFrame):
    labels = {"install": "Встановили", "played_1_round": "Зіграли ≥1 раунд",
              "returned_day_1": "Повернулись на 1-й день",
              "returned_day_1_and_7": "Повернулись на 1-й і 7-й день"}
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    steps = funnel["step_name"].unique()
    y = np.arange(len(steps))
    for i, (var, color) in enumerate((("gate_30", C_CTRL), ("gate_40", C_TEST))):
        part = funnel[funnel["variant"] == var].set_index("step_name").loc[steps]
        vals = part["from_start"].values * 100
        ax.barh(y + (i - 0.5) * 0.38, vals, height=0.36, color=color, label=var)
        for yy, v in zip(y + (i - 0.5) * 0.38, vals):
            ax.text(v + 0.8, yy, f"{v:.1f}%", va="center", fontsize=8)
    ax.set_yticks(y, [labels[s] for s in steps])
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xlabel("Частка від тих, хто встановив гру, %")
    ax.legend(loc="lower right", fontsize=8)
    return fig


def fig_deciles(dec: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(7.5, 3.3))
    for var, color in (("gate_30", C_CTRL), ("gate_40", C_TEST)):
        part = dec[dec["variant"] == var]
        ax.plot(part["decile"], part["retention_7"] * 100, marker="o", color=color, label=var)
    ax.set_xticks(range(1, 11))
    ax.set_xlabel("Дециль активності (1 — найменш активні)")
    ax.set_ylabel("Утримання 7-го дня, %")
    ax.legend(fontsize=8)
    return fig


def fig_daily_conversion(daily: pd.DataFrame):
    daily = daily.copy()
    daily["event_date"] = pd.to_datetime(daily["event_date"])
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=False)
    for var, color in (("control", C_CTRL), ("treatment", C_TEST)):
        part = daily[daily["variant"] == var]
        axes[0].plot(part["event_date"], part["daily_cr"] * 100, marker=".", color=color, label=var)
        axes[1].plot(part["event_date"], part["cum_cr"] * 100, color=color, label=var)
    axes[0].set_title("Денна конверсія")
    axes[1].set_title("Накопичувальна конверсія")
    for ax in axes:
        ax.set_ylabel("%")
        ax.tick_params(axis="x", rotation=45, labelsize=8)
        ax.legend(fontsize=8)
    return fig


def fig_sequential(seq: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(7.5, 3.2))
    ax.plot(pd.to_datetime(seq["event_date"]), seq["p_value"], marker="o", color="#4C4C4C")
    ax.axhline(0.05, color="crimson", ls="--", lw=1, label="α = 0.05")
    ax.set_ylabel("p-значення на накопичених даних")
    ax.set_ylim(0, 1)
    ax.tick_params(axis="x", rotation=45, labelsize=8)
    ax.legend(fontsize=8)
    return fig


def fig_power(curves: dict[str, pd.DataFrame], actual: dict[str, int]):
    fig, ax = plt.subplots(figsize=(7.5, 3.4))
    colors = {"retention_7 (Cookie Cats)": "#C44E52", "конверсія (лендинг)": "#4C72B0"}
    for name, c in curves.items():
        ax.plot(c["rel_effect_pct"], c["n_per_group"], color=colors[name], label=name)
        ax.axhline(actual[name], color=colors[name], ls=":", lw=1)
    ax.set_yscale("log")
    ax.set_xlabel("Відносний ефект, який хочемо помітити, %")
    ax.set_ylabel("Користувачів на групу (лог.)")
    ax.legend(fontsize=8)
    return fig


# --------------------------------------------------------- full report

def _jsonable(obj):
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    raise TypeError(type(obj))


def build_report(db_path=config.DB_PATH, out_dir: Path = config.REPORTS,
                 n_boot: int = config.BOOTSTRAP_ITERATIONS, verbose: bool = True) -> dict:
    fig_dir = out_dir / "figures"
    cc = analysis.analyze_cookie_cats(db_path, n_boot)
    lp = analysis.analyze_landing(db_path, n_boot)
    all_players = queries.gameplay_frame(db_path, include_outliers=True)

    funnel = queries.run("engagement_funnel", db_path, exp="cookie_cats")
    deciles = queries.run("rounds_deciles", db_path, exp="cookie_cats")
    daily = queries.run("daily_conversion", db_path, exp="landing_page")
    seq = analysis.sequential_pvalues(lp["data"])
    curves = {
        "retention_7 (Cookie Cats)": analysis.power_curve(cc["power"]["retention_7"]["p_base"]),
        "конверсія (лендинг)": analysis.power_curve(lp["power"]["p_base"]),
    }
    actual = {"retention_7 (Cookie Cats)": cc["power"]["retention_7"]["n_per_group"],
              "конверсія (лендинг)": lp["power"]["n_per_group"]}

    figs = {
        "01_rounds_hist": fig_rounds_hist(cc["data"]),
        "02_outliers": fig_outliers(all_players),
        "03_bootstrap_retention": fig_bootstrap_retention(cc["boots"]),
        "04_bootstrap_diff": fig_bootstrap_diff(cc["boots"]),
        "05_funnel": fig_funnel(funnel),
        "06_deciles": fig_deciles(deciles),
        "07_daily_conversion": fig_daily_conversion(daily),
        "08_sequential_pvalue": fig_sequential(seq),
        "09_power_curve": fig_power(curves, actual),
    }
    paths = {k: str(_save(f, k, fig_dir)) for k, f in figs.items()}

    summary = {
        "cookie_cats": {
            "srm": cc["srm"],
            "tests": analysis.results_table(cc["results"]).to_dict("records"),
            "holm": cc["holm"],
            "power": cc["power"],
            "decision": cc["decision"],
            "prob_gate40_better_r7": cc["boots"]["retention_7"]["prob_treatment_better"],
            "prob_gate40_better_r1": cc["boots"]["retention_1"]["prob_treatment_better"],
            "rounds_stats": describe_numeric(all_players["sum_gamerounds"]),
            "outlier_methods": outlier_comparison(all_players["sum_gamerounds"]).to_dict("records"),
            "gate_reach": queries.run("gate_reach", db_path, exp="cookie_cats").to_dict("records"),
            "funnel": funnel.to_dict("records"),
        },
        "landing_page": {
            "srm": lp["srm"],
            "tests": analysis.results_table(lp["results"]).to_dict("records"),
            "power": lp["power"],
            "decision": lp["decision"],
            "prob_treatment_better": lp["boots"]["converted"]["prob_treatment_better"],
            "sequential": seq.assign(event_date=seq["event_date"].astype(str)).to_dict("records"),
            "weekday": queries.run("weekday_conversion", db_path, exp="landing_page").to_dict("records"),
        },
        "quality_log": queries.run("quality_log", db_path).to_dict("records"),
        "figures": paths,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, default=_jsonable), encoding="utf-8")
    analysis.results_table(cc["results"] + lp["results"]).to_csv(
        out_dir / "test_results.csv", index=False, encoding="utf-8-sig")

    if verbose:
        print(f"Графіки: {fig_dir}")
        print(f"Підсумок: {out_dir / 'summary.json'}")
        print(f"Cookie Cats -> {cc['decision']}")
        print(f"Лендинг     -> {lp['decision']}")
    return summary
