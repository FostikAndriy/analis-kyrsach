# A/B Analyzer

Програмний комплекс для оцінки результатів A/B-тестування продуктових метрик.
Курсова робота з дисципліни «Аналіз даних» (МАУП, F2 «Інженерія програмного забезпечення»).

## Дані

| Файл | Джерело | Що всередині |
|---|---|---|
| `data/raw/cookie_cats.csv` | [Kaggle: Mobile Games A/B Testing](https://www.kaggle.com/datasets/yufengsui/mobile-games-ab-testing) | 90 189 гравців, ворота на 30-му або 40-му рівні, retention D1/D7 |
| `data/raw/ab_data.csv` | [Kaggle: A/B Testing](https://www.kaggle.com/datasets/zhangluyuan/ab-testing) | 294 478 візитів, стара/нова сторінка, конверсія |

## Запуск

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt

python main.py etl              # CSV -> data/ab_warehouse.db
python main.py report           # графіки в reports/figures + reports/summary.json
streamlit run app.py            # веб-інтерфейс на http://localhost:8501
```

У PyCharm після відкриття папки з'являться готові конфігурації запуску (папка `.run`):
`main (повний звіт)`, `Streamlit app`, `Unit tests`.

### Інші команди CLI

```bash
python main.py analyze cookie_cats
python main.py analyze cookie_cats --with-outliers
python main.py analyze landing_page --drop-edge-days
python main.py sql daily_conversion --exp landing_page
python main.py sql top_players --limit 20
python main.py plan --base 0.12 --mde 0.05 --daily 13000
python -m unittest discover tests
```

## Структура

```
sql/schema.sql          схема сховища (6 таблиць)
sql/queries.sql         іменовані аналітичні запити з віконними функціями
src/abtest/etl.py       завантаження й очищення
src/abtest/eda.py       описова статистика, пропуски, IQR / Z-score
src/abtest/stats_tests.py  SRM, z-тест, хі-квадрат, Велч, Манн-Уітні, бутстреп, потужність, Холм
src/abtest/analysis.py  основний алгоритм оцінки експерименту
src/abtest/report.py    графіки та summary.json
src/abtest/cli.py       командний інтерфейс
app.py                  Streamlit-дашборд
tools/diagrams.py       ER-діаграма та схема архітектури
tests/                  модульні тести
```
