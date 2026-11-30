"""Схеми для пояснювальної записки: ER-діаграма сховища та архітектура комплексу.
Запуск: python tools/diagrams.py
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

OUT = Path(__file__).resolve().parents[1] / "reports" / "figures"
OUT.mkdir(parents=True, exist_ok=True)


def table_box(ax, x, y, name, cols, w=3.6, row_h=0.32, color="#DCE6F2"):
    h = row_h * (len(cols) + 1)
    ax.add_patch(FancyBboxPatch((x, y - h), w, h, boxstyle="round,pad=0.02",
                                fc="white", ec="#333333", lw=1))
    ax.add_patch(FancyBboxPatch((x, y - row_h), w, row_h, boxstyle="round,pad=0.02",
                                fc=color, ec="#333333", lw=1))
    ax.text(x + w / 2, y - row_h / 2, name, ha="center", va="center", fontsize=9, weight="bold")
    for i, c in enumerate(cols):
        ax.text(x + 0.12, y - row_h * (i + 1.5), c, va="center", fontsize=7.5, family="monospace")
    return {"left": (x, y - h / 2), "right": (x + w, y - h / 2),
            "top": (x + w / 2, y), "bottom": (x + w / 2, y - h)}


def link(ax, a, b, label="1 : N"):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color="#555555", lw=1))
    mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
    ax.text(mx, my + 0.1, label, fontsize=7, color="#555555", ha="center")


def er_diagram():
    fig, ax = plt.subplots(figsize=(11, 6.2))
    ax.set_xlim(0, 15)
    ax.set_ylim(2.0, 8.5)
    ax.axis("off")
    exp = table_box(ax, 0.3, 8.2, "experiments", [
        "PK experiment_id  INTEGER", "   code            TEXT UQ", "   title           TEXT",
        "   primary_metric  TEXT", "   source_url      TEXT"])
    var = table_box(ax, 5.6, 8.2, "variants", [
        "PK variant_id     INTEGER", "FK experiment_id  INTEGER", "   code            TEXT",
        "   is_control      0/1", "   description     TEXT"])
    par = table_box(ax, 5.6, 5.4, "participants", [
        "PK participant_id   INTEGER", "FK experiment_id    INTEGER",
        "   external_user_id INTEGER", "FK variant_id       INTEGER"], color="#E2EFDA")
    gm = table_box(ax, 11.0, 8.2, "gameplay_metrics", [
        "PK,FK participant_id INTEGER", "   sum_gamerounds  INTEGER", "   retention_1     0/1",
        "   retention_7     0/1", "   is_outlier      0/1"], color="#FCE4D6")
    ws = table_box(ax, 11.0, 4.4, "web_sessions", [
        "PK session_id     INTEGER", "FK participant_id INTEGER", "   event_ts        TEXT",
        "   event_date      TEXT", "   landing_page    TEXT", "   converted       0/1"], color="#FCE4D6")
    dq = table_box(ax, 0.3, 4.6, "data_quality_log", [
        "PK log_id         INTEGER", "FK experiment_id  INTEGER", "   check_name      TEXT",
        "   rows_affected   INTEGER", "   note            TEXT"], color="#EDEDED")
    link(ax, exp["right"], var["left"])
    link(ax, (exp["right"][0], exp["right"][1] - 0.3), par["left"])
    link(ax, exp["bottom"], dq["top"])
    link(ax, var["bottom"], par["top"])
    link(ax, par["right"], gm["left"], "1 : 1")
    link(ax, (par["right"][0], par["right"][1] - 0.2), ws["left"], "1 : N")
    fig.savefig(OUT / "10_er_diagram.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def box(ax, x, y, w, h, title, lines, fc):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05", fc=fc, ec="#333333"))
    ax.text(x + w / 2, y + h - 0.28, title, ha="center", va="center", fontsize=9.5, weight="bold")
    for i, line in enumerate(lines):
        ax.text(x + w / 2, y + h - 0.68 - i * 0.33, line, ha="center", va="center", fontsize=7.8)


def arrow(ax, a, b):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", lw=1.3, color="#444444"))


def architecture():
    fig, ax = plt.subplots(figsize=(11, 5.4))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8)
    ax.axis("off")
    box(ax, 0.2, 5.3, 2.8, 2.2, "Джерела", ["cookie_cats.csv", "ab_data.csv", "(Kaggle)"], "#EDEDED")
    box(ax, 3.8, 5.3, 3.0, 2.2, "etl.py", ["читання CSV", "очищення, дублікати", "прапорці викидів"], "#DCE6F2")
    box(ax, 7.6, 5.3, 3.2, 2.2, "SQLite-сховище", ["schema.sql", "6 таблиць", "data_quality_log"], "#E2EFDA")
    box(ax, 11.6, 5.3, 3.4, 2.2, "queries.py", ["queries.sql", "віконні функції", "-> DataFrame"], "#DCE6F2")
    box(ax, 0.2, 1.0, 3.2, 2.9, "eda.py", ["описова статистика", "пропуски, типи", "IQR / Z-score"], "#DCE6F2")
    box(ax, 4.2, 1.0, 3.6, 2.9, "stats_tests.py", ["SRM, z-тест, χ²", "Велч, Манн-Уітні", "бутстреп, Холм",
                                                    "потужність, MDE"], "#FFF2CC")
    box(ax, 8.6, 1.0, 3.0, 2.9, "analysis.py", ["основний алгоритм", "оцінки тесту", "рішення"], "#FFF2CC")
    box(ax, 12.4, 2.6, 3.2, 1.6, "cli.py / main.py", ["консоль, report"], "#FCE4D6")
    box(ax, 12.4, 0.5, 3.2, 1.7, "app.py", ["Streamlit-дашборд"], "#FCE4D6")
    arrow(ax, (3.0, 6.4), (3.8, 6.4))
    arrow(ax, (6.8, 6.4), (7.6, 6.4))
    arrow(ax, (10.8, 6.4), (11.6, 6.4))
    arrow(ax, (13.3, 5.3), (10.4, 3.95))
    arrow(ax, (3.4, 2.45), (4.2, 2.45))
    arrow(ax, (7.8, 2.45), (8.6, 2.45))
    arrow(ax, (11.6, 2.9), (12.4, 3.3))
    arrow(ax, (11.6, 2.0), (12.4, 1.4))
    ax.text(13.9, 4.75, "report.py:\nграфіки, summary.json", ha="center", fontsize=8, style="italic", color="#444444")
    fig.savefig(OUT / "11_architecture.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def product_pipeline():
    """Узагальнена схема того, як дані про експеримент проходять через продуктову систему."""
    fig, ax = plt.subplots(figsize=(11, 4.6))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 6.6)
    ax.axis("off")
    box(ax, 0.2, 3.6, 2.9, 2.6, "Клієнт", ["мобільний застосунок", "або сайт", "SDK трекінгу"], "#EDEDED")
    box(ax, 4.0, 3.6, 3.2, 2.6, "Сервіс експериментів", ["розподіл у групи", "feature flags", "журнал показів"], "#FFF2CC")
    box(ax, 8.1, 3.6, 3.2, 2.6, "Збір подій", ["колектор / черга", "(Kafka, Pub/Sub)", "сирі логи"], "#DCE6F2")
    box(ax, 12.2, 3.6, 3.5, 2.6, "Сховище даних", ["BigQuery, Snowflake,", "ClickHouse", "вітрини метрик"], "#E2EFDA")
    box(ax, 8.1, 0.2, 3.2, 2.5, "Аналіз", ["SQL + Python", "статистичні тести", "дашборди"], "#FCE4D6")
    box(ax, 4.0, 0.2, 3.2, 2.5, "Рішення", ["викотити / відкласти", "/ перезапустити"], "#FCE4D6")
    arrow(ax, (3.1, 4.9), (4.0, 4.9))
    arrow(ax, (7.2, 4.9), (8.1, 4.9))
    arrow(ax, (11.3, 4.9), (12.2, 4.9))
    arrow(ax, (13.9, 3.6), (11.3, 1.5))
    arrow(ax, (8.1, 1.45), (7.2, 1.45))
    arrow(ax, (4.0, 1.45), (1.6, 3.6))
    ax.text(1.4, 2.2, "новий реліз", fontsize=8, style="italic", color="#444444")
    fig.savefig(OUT / "12_product_pipeline.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    er_diagram()
    architecture()
    product_pipeline()
    print(f"Схеми збережено в {OUT}")
