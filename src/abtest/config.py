"""Шляхи та налаштування проєкту в одному місці."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

DATA_RAW = ROOT / "data" / "raw"
DB_PATH = ROOT / "data" / "ab_warehouse.db"
SQL_DIR = ROOT / "sql"
REPORTS = ROOT / "reports"
FIGURES = REPORTS / "figures"

COOKIE_CSV = DATA_RAW / "cookie_cats.csv"
LANDING_CSV = DATA_RAW / "ab_data.csv"

# Опис експериментів, які завантажуються в сховище.
EXPERIMENTS = {
    "cookie_cats": {
        "title": "Cookie Cats: перенесення воріт з 30-го на 40-й рівень",
        "primary_metric": "retention_7",
        "source_url": "https://www.kaggle.com/datasets/yufengsui/mobile-games-ab-testing",
        "variants": {
            "gate_30": (1, "Ворота на 30-му рівні (поточна версія)"),
            "gate_40": (0, "Ворота на 40-му рівні"),
        },
    },
    "landing_page": {
        "title": "Нова сторінка оформлення замовлення інтернет-магазину",
        "primary_metric": "converted",
        "source_url": "https://www.kaggle.com/datasets/zhangluyuan/ab-testing",
        "variants": {
            "control": (1, "Стара сторінка (old_page)"),
            "treatment": (0, "Нова сторінка (new_page)"),
        },
    },
}

ALPHA = 0.05
POWER = 0.80
BOOTSTRAP_ITERATIONS = 2000
RANDOM_SEED = 42
