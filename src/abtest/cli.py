"""Командний інтерфейс.

Приклади:
    python main.py etl                    # перебудувати сховище з CSV
    python main.py analyze cookie_cats    # тести по Cookie Cats у консоль
    python main.py analyze landing_page --drop-edge-days
    python main.py sql daily_conversion --exp landing_page
    python main.py plan --base 0.19 --mde 0.02
    python main.py report                 # усі графіки + summary.json
"""
from __future__ import annotations

import argparse
import sys

import pandas as pd

from . import analysis, config, etl, queries, report
from . import stats_tests as st

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 20)


def _print_analysis(res: dict) -> None:
    srm = res["srm"]
    print(f"\nSRM: контроль {srm['n_control']}, тест {srm['n_treatment']}, "
          f"частка контролю {srm['control_share']:.4f}, p = {srm['p_value']:.4f}"
          + ("  <-- УВАГА" if srm["srm_warning"] else ""))
    table = analysis.results_table(res["results"])
    cols = ["metric", "method", "control", "treatment", "abs_diff", "rel_diff_pct",
            "ci_low", "ci_high", "p_value", "significant"]
    print("\n" + table[cols].round(5).to_string(index=False))
    if "holm" in res:
        print("\nПоправка Холма:")
        for h in res["holm"]:
            print(f"  {h['metric']:<15} p = {h['p_raw']:.5f} -> p_holm = {h['p_holm']:.5f}"
                  f"  {'відхиляємо H0' if h['reject'] else 'H0 не відхиляємо'}")
    print(f"\nРІШЕННЯ: {res['decision']}\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="abtest", description="Оцінка результатів A/B-тестів")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("etl", help="завантажити CSV у SQLite-сховище")

    a = sub.add_parser("analyze", help="статистична оцінка експерименту")
    a.add_argument("experiment", choices=list(config.EXPERIMENTS))
    a.add_argument("--boot", type=int, default=config.BOOTSTRAP_ITERATIONS)
    a.add_argument("--with-outliers", action="store_true", help="не відкидати викиди (Cookie Cats)")
    a.add_argument("--drop-edge-days", action="store_true", help="без неповних крайніх діб (лендинг)")

    q = sub.add_parser("sql", help="виконати іменований SQL-запит")
    q.add_argument("name", choices=sorted(queries.load_queries()))
    q.add_argument("--exp", default="cookie_cats")
    q.add_argument("--limit", type=int, default=10)

    pl = sub.add_parser("plan", help="розрахунок розміру вибірки перед запуском тесту")
    pl.add_argument("--base", type=float, required=True, help="поточна конверсія, напр. 0.12")
    pl.add_argument("--mde", type=float, required=True, help="відносний ефект, напр. 0.05 = +5%%")
    pl.add_argument("--alpha", type=float, default=config.ALPHA)
    pl.add_argument("--power", type=float, default=config.POWER)
    pl.add_argument("--daily", type=int, default=0, help="трафік на день (обидві групи разом)")

    r = sub.add_parser("report", help="згенерувати графіки та summary.json")
    r.add_argument("--boot", type=int, default=config.BOOTSTRAP_ITERATIONS)

    args = p.parse_args(argv)

    if args.cmd in ("analyze", "sql", "report") and not config.DB_PATH.exists():
        print("Сховище ще не створене, спершу запускаю ETL...")
        etl.run_etl()

    if args.cmd == "etl":
        etl.run_etl()
    elif args.cmd == "analyze":
        if args.experiment == "cookie_cats":
            res = analysis.analyze_cookie_cats(n_boot=args.boot, include_outliers=args.with_outliers)
        else:
            res = analysis.analyze_landing(n_boot=args.boot, drop_edge_days=args.drop_edge_days)
        _print_analysis(res)
    elif args.cmd == "sql":
        print(queries.run(args.name, exp=args.exp, limit=args.limit).to_string(index=False))
    elif args.cmd == "plan":
        n = st.sample_size_proportions(args.base, args.mde, args.alpha, args.power)
        print(f"Потрібно {n:,} користувачів у кожну групу ({2 * n:,} разом).".replace(",", " "))
        if args.daily:
            print(f"При трафіку {args.daily}/день тест триватиме ~{-(-2 * n // args.daily)} дн.")
    elif args.cmd == "report":
        report.build_report(n_boot=args.boot)
    return 0


if __name__ == "__main__":
    sys.exit(main())
