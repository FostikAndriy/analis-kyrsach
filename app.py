"""Веб-інтерфейс комплексу (Streamlit).

Запуск:  streamlit run app.py
У PyCharm: Run configuration -> Module name: streamlit, Parameters: run app.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import plotly.express as px  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
import streamlit as st  # noqa: E402

from abtest import analysis, config, etl, queries  # noqa: E402
from abtest import stats_tests as stt  # noqa: E402
from abtest.eda import describe_numeric, missing_report, outlier_comparison  # noqa: E402

st.set_page_config(page_title="A/B Analyzer", page_icon="🧪", layout="wide")

if not config.DB_PATH.exists():
    with st.spinner("Перший запуск: будую сховище з CSV..."):
        etl.run_etl(verbose=False)


@st.cache_data(show_spinner="Рахую тести...")
def run_cookie(n_boot: int, with_outliers: bool):
    res = analysis.analyze_cookie_cats(n_boot=n_boot, include_outliers=with_outliers)
    res["boots"] = {k: {kk: vv for kk, vv in v.items()} for k, v in res["boots"].items()}
    return res


@st.cache_data(show_spinner="Рахую тести...")
def run_landing(n_boot: int, drop_edge: bool):
    return analysis.analyze_landing(n_boot=n_boot, drop_edge_days=drop_edge)


@st.cache_data
def sql(name: str, exp: str, limit: int = 20):
    return queries.run(name, exp=exp, limit=limit)


# ------------------------------------------------------------------ sidebar
st.sidebar.title("🧪 A/B Analyzer")
exp = st.sidebar.radio(
    "Експеримент",
    ["cookie_cats", "landing_page", "свій CSV"],
    format_func=lambda x: {"cookie_cats": "Cookie Cats (утримання)",
                           "landing_page": "Лендинг (конверсія)",
                           "свій CSV": "Завантажити свій CSV"}[x],
)
alpha = st.sidebar.select_slider("Рівень значущості α", [0.01, 0.05, 0.10], value=0.05)
n_boot = st.sidebar.select_slider("Ітерацій бутстрепу", [500, 1000, 2000, 5000], value=1000)
st.sidebar.caption("Дані: Kaggle — Mobile Games A/B Testing (Cookie Cats) та A/B Testing (ab_data).")


def kpi_row(res: dict, metric_label: str, main_metric: str):
    srm = res["srm"]
    main = next(r for r in res["results"] if r.metric == main_metric and r.method.startswith("z-test"))
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Користувачів", f"{srm['n_control'] + srm['n_treatment']:,}".replace(",", " "))
    c2.metric(f"{metric_label}: контроль", f"{main.control * 100:.2f}%")
    c3.metric(f"{metric_label}: тест", f"{main.treatment * 100:.2f}%",
              f"{main.rel_diff_pct:+.2f}% відн.")
    c4.metric("p-значення", f"{main.p_value:.4f}")
    srm_txt = (f"Частка контролю {srm['control_share']:.4f}, χ² = {srm['chi2']:.2f}, "
               f"p = {srm['p_value']:.4f}")
    if srm["srm_strict"]:
        st.error("SRM: спліт зламаний. " + srm_txt)
    elif srm["srm_warning"]:
        st.warning("SRM: є відхилення від 50/50, варто з'ясувати причину. " + srm_txt)
    else:
        st.success("SRM: спліт у нормі. " + srm_txt)
    # значущість перераховуємо під α, обраний у боковій панелі
    main.significant = main.p_value < alpha
    st.info(f"**Рішення:** {stt.decide(main, srm_problem=srm['srm_strict'])}")


def tests_table(res: dict):
    df = analysis.results_table(res["results"])
    df["significant"] = df["p_value"] < alpha
    show = df[["metric", "method", "control", "treatment", "abs_diff", "rel_diff_pct",
               "ci_low", "ci_high", "p_value", "significant"]]
    st.dataframe(show.style.format({
        "control": "{:.4f}", "treatment": "{:.4f}", "abs_diff": "{:+.4f}",
        "rel_diff_pct": "{:+.2f}%", "ci_low": "{:+.4f}", "ci_high": "{:+.4f}", "p_value": "{:.5f}",
    }).map(lambda v: "background-color:#d4edda" if v is True else "", subset=["significant"]),
        width="stretch", hide_index=True)


def boot_chart(boot: dict, title: str):
    rel = boot["rel_diff_pct"]
    lo, hi = np.quantile(rel, [alpha / 2, 1 - alpha / 2])
    fig = px.histogram(x=rel, nbins=70, opacity=0.8, title=title,
                       labels={"x": "Відносна різниця тест vs контроль, %"})
    fig.add_vline(x=0, line_color="black")
    fig.add_vrect(x0=lo, x1=hi, fillcolor="green", opacity=0.08, line_width=0,
                  annotation_text=f"{int((1 - alpha) * 100)}% ДІ", annotation_position="top left")
    fig.update_layout(showlegend=False, height=330, margin=dict(t=50, b=10))
    st.plotly_chart(fig, width="stretch")
    st.caption(f"Ймовірність, що тестова версія краща: {(boot['diff'] > 0).mean() * 100:.1f}%")


# ------------------------------------------------------------- cookie cats
if exp == "cookie_cats":
    st.title("Cookie Cats: ворота на 30-му чи 40-му рівні?")
    with_outliers = st.sidebar.checkbox("Враховувати викиди", value=False)
    res = run_cookie(n_boot, with_outliers)
    kpi_row(res, "Retention D7", "retention_7")

    t1, t2, t3, t4, t5 = st.tabs(["Тести", "Бутстреп", "Воронка і децилі", "EDA", "SQL"])
    with t1:
        tests_table(res)
        st.subheader("Поправка Холма на три метрики")
        st.dataframe(pd.DataFrame(res["holm"]), hide_index=True)
        st.subheader("Потужність")
        st.dataframe(pd.DataFrame(res["power"]).T, width="stretch")
    with t2:
        c1, c2 = st.columns(2)
        with c1:
            boot_chart(res["boots"]["retention_1"], "Retention D1")
        with c2:
            boot_chart(res["boots"]["retention_7"], "Retention D7")
        boot_chart(res["boots"]["sum_gamerounds"], "Середня кількість раундів")
    with t3:
        fun = sql("engagement_funnel", "cookie_cats")
        fig = px.funnel(fun, x="users", y="step_name", color="variant",
                        color_discrete_sequence=["#4C72B0", "#DD8452"])
        st.plotly_chart(fig, width="stretch")
        dec = sql("rounds_deciles", "cookie_cats")
        fig = px.line(dec, x="decile", y="retention_7", color="variant", markers=True,
                      title="Retention D7 за децилями активності")
        st.plotly_chart(fig, width="stretch")
        st.dataframe(sql("gate_reach", "cookie_cats"), hide_index=True)
    with t4:
        raw = queries.gameplay_frame(include_outliers=True)
        st.write("Описова статистика `sum_gamerounds` (усі гравці):")
        st.json(describe_numeric(raw["sum_gamerounds"]))
        st.write("Порівняння методів пошуку викидів:")
        st.dataframe(outlier_comparison(raw["sum_gamerounds"]), hide_index=True)
        st.write("Пропуски та типи:")
        st.dataframe(missing_report(raw))
        cap = st.slider("Обрізати вісь X на", 50, 1000, 200, step=50)
        fig = px.histogram(raw[raw["sum_gamerounds"] <= cap], x="sum_gamerounds", color="variant",
                           barmode="overlay", nbins=cap // 5, log_y=True, opacity=0.6)
        st.plotly_chart(fig, width="stretch")
    with t5:
        q = st.selectbox("Запит", ["variant_summary", "retention_lift", "rounds_deciles",
                                   "engagement_funnel", "gate_reach", "top_players"])
        st.code(queries.load_queries()[q], language="sql")
        st.dataframe(sql(q, "cookie_cats"), hide_index=True)

# ----------------------------------------------------------------- landing
elif exp == "landing_page":
    st.title("Нова сторінка оформлення замовлення")
    drop_edge = st.sidebar.checkbox("Прибрати неповні крайні доби", value=False)
    res = run_landing(n_boot, drop_edge)
    kpi_row(res, "Конверсія", "converted")

    t1, t2, t3, t4 = st.tabs(["Тести", "Динаміка", "Підглядання", "SQL"])
    with t1:
        tests_table(res)
        boot_chart(res["boots"]["converted"], "Бутстреп різниці конверсій")
        st.dataframe(pd.Series(res["power"], name="значення"), width="stretch")
    with t2:
        daily = sql("daily_conversion", "landing_page")
        y = st.radio("Показник", ["daily_cr", "cum_cr", "cr_ma7"], horizontal=True,
                     format_func={"daily_cr": "денна", "cum_cr": "накопичувальна",
                                  "cr_ma7": "ковзна 7 днів"}.get)
        st.plotly_chart(px.line(daily, x="event_date", y=y, color="variant", markers=True),
                        width="stretch")
        st.dataframe(sql("weekday_conversion", "landing_page"), hide_index=True)
    with t3:
        st.write("p-значення, якби тест зупиняли наприкінці кожного дня:")
        seq = analysis.sequential_pvalues(res["data"])
        fig = go.Figure(go.Scatter(x=seq["event_date"], y=seq["p_value"], mode="lines+markers"))
        fig.add_hline(y=alpha, line_dash="dash", line_color="red")
        fig.update_layout(height=350, yaxis_range=[0, 1])
        st.plotly_chart(fig, width="stretch")
    with t4:
        q = st.selectbox("Запит", ["conversion_summary", "daily_conversion", "weekday_conversion"])
        st.code(queries.load_queries()[q], language="sql")
        st.dataframe(sql(q, "landing_page"), hide_index=True)

# ---------------------------------------------------------------- own csv
else:
    st.title("Оцінка власного A/B-тесту")
    st.write("CSV має містити колонку з групою і хоча б одну числову метрику "
             "(0/1 для конверсії або довільне число для середнього).")
    up = st.file_uploader("CSV-файл", type="csv")
    if up is not None:
        df = pd.read_csv(up)
        st.dataframe(df.head(), hide_index=True)
        gcol = st.selectbox("Колонка групи", df.columns)
        groups = df[gcol].dropna().unique().tolist()
        if len(groups) != 2:
            st.error(f"Потрібно рівно дві групи, знайдено {len(groups)}: {groups[:5]}")
        else:
            ctrl_name = st.selectbox("Контрольна група", groups)
            mcol = st.selectbox("Метрика", [c for c in df.select_dtypes("number").columns if c != gcol])
            a = df.loc[df[gcol] == ctrl_name, mcol].dropna().values
            b = df.loc[df[gcol] != ctrl_name, mcol].dropna().values
            srm = stt.srm_check(len(a), len(b))
            st.write(f"SRM p = {srm['p_value']:.4f}")
            binary = set(np.unique(np.concatenate([a, b]))) <= {0, 1}
            if binary:
                r = stt.proportions_ztest(int(a.sum()), len(a), int(b.sum()), len(b), mcol, alpha)
            else:
                r = stt.welch_ttest(a, b, mcol, alpha)
            rb, boot = stt.bootstrap_test(a, b, mcol, n_boot, alpha)
            tests_table({"results": [r, rb]})
            boot_chart(boot, f"Бутстреп: {mcol}")
            st.info(f"**Рішення:** {stt.decide(r, srm_problem=srm['srm_strict'])}")

    st.divider()
    st.subheader("Калькулятор розміру вибірки")
    c1, c2, c3 = st.columns(3)
    base = c1.number_input("Поточна конверсія", 0.001, 0.99, 0.12, step=0.01, format="%.3f")
    mde = c2.number_input("Відносний ефект (MDE)", 0.001, 1.0, 0.05, step=0.01, format="%.3f")
    daily = c3.number_input("Трафік на день (обидві групи)", 0, 10_000_000, 10_000, step=1000)
    n = stt.sample_size_proportions(base, mde, alpha)
    st.metric("Користувачів на групу", f"{n:,}".replace(",", " "),
              f"≈ {-(-2 * n // daily)} дн. тесту" if daily else None, delta_color="off")
