"""Статистичні методи оцінки A/B-тестів.

Тут зібрано все, що потрібно для рішення "викочувати чи ні":
перевірка SRM, z-тест і хі-квадрат для конверсій, t-тест Велча і
Манна-Уітні для середніх, бутстреп, розрахунок вибірки та потужності,
поправка Холма на множинні порівняння.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict

import numpy as np
from scipy import stats

from . import config


@dataclass
class TestResult:
    metric: str
    method: str
    control: float
    treatment: float
    abs_diff: float
    rel_diff_pct: float
    ci_low: float
    ci_high: float
    statistic: float
    p_value: float
    significant: bool = False

    def as_dict(self) -> dict:
        return asdict(self)


# ------------------------------------------------------------------ SRM

def srm_check(n_control: int, n_treatment: int, expected_ratio: float = 0.5) -> dict:
    """Sample Ratio Mismatch: чи відповідає фактичний розподіл трафіку задуманому.
    Поріг p < 0.001 — загальноприйнятий у практиці (Kohavi et al.)."""
    total = n_control + n_treatment
    expected = [total * expected_ratio, total * (1 - expected_ratio)]
    chi2, p = stats.chisquare([n_control, n_treatment], f_exp=expected)
    return {
        "n_control": n_control,
        "n_treatment": n_treatment,
        "control_share": n_control / total,
        "chi2": float(chi2),
        "p_value": float(p),
        "srm_strict": bool(p < 0.001),   # серйозна проблема зі сплітом
        "srm_warning": bool(p < 0.05),   # варто з'ясувати причину
    }


# ---------------------------------------------------------- proportions

def proportions_ztest(x_c: int, n_c: int, x_t: int, n_t: int, metric: str = "conversion",
                      alpha: float = config.ALPHA) -> TestResult:
    """Двовибірковий z-тест для часток + довірчий інтервал різниці (Вальд)."""
    p_c, p_t = x_c / n_c, x_t / n_t
    p_pool = (x_c + x_t) / (n_c + n_t)
    se_pool = np.sqrt(p_pool * (1 - p_pool) * (1 / n_c + 1 / n_t))
    z = (p_t - p_c) / se_pool
    p_value = 2 * stats.norm.sf(abs(z))

    se_diff = np.sqrt(p_c * (1 - p_c) / n_c + p_t * (1 - p_t) / n_t)
    z_crit = stats.norm.ppf(1 - alpha / 2)
    diff = p_t - p_c
    return TestResult(metric, "z-test (дві частки)", p_c, p_t, diff, 100 * diff / p_c,
                      diff - z_crit * se_diff, diff + z_crit * se_diff,
                      float(z), float(p_value), bool(p_value < alpha))


def chi_square_test(x_c: int, n_c: int, x_t: int, n_t: int, metric: str = "conversion",
                    alpha: float = config.ALPHA) -> TestResult:
    """Хі-квадрат Пірсона для таблиці 2x2 (без поправки Єйтса — вибірки великі)."""
    table = np.array([[x_c, n_c - x_c], [x_t, n_t - x_t]])
    chi2, p_value, _, _ = stats.chi2_contingency(table, correction=False)
    p_c, p_t = x_c / n_c, x_t / n_t
    diff = p_t - p_c
    # ДІ беремо той самий, що й у z-тесті: для 2x2 хі-квадрат = z^2
    ref = proportions_ztest(x_c, n_c, x_t, n_t, metric, alpha)
    return TestResult(metric, "хі-квадрат 2x2", p_c, p_t, diff, 100 * diff / p_c,
                      ref.ci_low, ref.ci_high, float(chi2), float(p_value), bool(p_value < alpha))


# ----------------------------------------------------------------- means

def welch_ttest(a: np.ndarray, b: np.ndarray, metric: str = "mean",
                alpha: float = config.ALPHA) -> TestResult:
    """t-критерій Стьюдента у формі Велча (дисперсії груп не вважаються рівними)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    t, p_value = stats.ttest_ind(b, a, equal_var=False)
    m_a, m_b = a.mean(), b.mean()
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    se = np.sqrt(va + vb)
    dof = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    t_crit = stats.t.ppf(1 - alpha / 2, dof)
    diff = m_b - m_a
    return TestResult(metric, "t-тест Велча", m_a, m_b, diff, 100 * diff / m_a,
                      diff - t_crit * se, diff + t_crit * se, float(t), float(p_value),
                      bool(p_value < alpha))


def mann_whitney(a: np.ndarray, b: np.ndarray, metric: str = "distribution",
                 alpha: float = config.ALPHA) -> TestResult:
    """U-критерій Манна-Уітні: непараметрична альтернатива t-тесту.
    Порівнює медіани (точніше — зсув розподілів), тому стійкий до викидів."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    u, p_value = stats.mannwhitneyu(b, a, alternative="two-sided")
    med_a, med_b = np.median(a), np.median(b)
    diff = med_b - med_a
    rel = 100 * diff / med_a if med_a else np.nan
    return TestResult(metric, "Манн-Уітні (медіани)", med_a, med_b, diff, rel,
                      np.nan, np.nan, float(u), float(p_value), bool(p_value < alpha))


# ------------------------------------------------------------- bootstrap

def bootstrap_means(a: np.ndarray, b: np.ndarray, n_iter: int = config.BOOTSTRAP_ITERATIONS,
                    seed: int = config.RANDOM_SEED, chunk: int = 100) -> dict:
    """Непараметричний бутстреп середніх обох груп.
    Повертає масиви бутстреп-середніх, щоб їх можна було намалювати.
    Ресемплінг іде шматками, аби не тримати в пам'яті матрицю n_iter x N."""
    rng = np.random.default_rng(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    means_a = np.empty(n_iter)
    means_b = np.empty(n_iter)
    for start in range(0, n_iter, chunk):
        k = min(chunk, n_iter - start)
        means_a[start:start + k] = a[rng.integers(0, len(a), (k, len(a)))].mean(axis=1)
        means_b[start:start + k] = b[rng.integers(0, len(b), (k, len(b)))].mean(axis=1)
    return {"means_a": means_a, "means_b": means_b}


def bootstrap_test(a: np.ndarray, b: np.ndarray, metric: str = "mean",
                   n_iter: int = config.BOOTSTRAP_ITERATIONS, alpha: float = config.ALPHA,
                   seed: int = config.RANDOM_SEED) -> tuple[TestResult, dict]:
    """Бутстреп-оцінка різниці середніх: перцентильний ДІ і двобічне p-значення
    (частка ітерацій, де різниця має протилежний знак, помножена на 2)."""
    boot = bootstrap_means(a, b, n_iter, seed)
    diff = boot["means_b"] - boot["means_a"]
    rel = 100 * diff / boot["means_a"]
    lo, hi = np.quantile(diff, [alpha / 2, 1 - alpha / 2])
    p_one = min((diff <= 0).mean(), (diff >= 0).mean())
    p_value = min(1.0, 2 * p_one)
    m_a, m_b = float(np.mean(a)), float(np.mean(b))
    res = TestResult(metric, f"бутстреп ({n_iter} ітерацій)", m_a, m_b, m_b - m_a,
                     100 * (m_b - m_a) / m_a, float(lo), float(hi), float(np.mean(diff)),
                     float(p_value), bool(p_value < alpha))
    boot.update({"diff": diff, "rel_diff_pct": rel,
                 "prob_treatment_better": float((diff > 0).mean())})
    return res, boot


# ------------------------------------------------------- planning / power

def sample_size_proportions(p_base: float, mde_rel: float, alpha: float = config.ALPHA,
                            power: float = config.POWER) -> int:
    """Скільки користувачів потрібно в КОЖНУ групу, щоб помітити відносну зміну mde_rel."""
    p2 = p_base * (1 + mde_rel)
    z_a = stats.norm.ppf(1 - alpha / 2)
    z_b = stats.norm.ppf(power)
    p_bar = (p_base + p2) / 2
    num = (z_a * np.sqrt(2 * p_bar * (1 - p_bar)) +
           z_b * np.sqrt(p_base * (1 - p_base) + p2 * (1 - p2))) ** 2
    return int(np.ceil(num / (p2 - p_base) ** 2))


def power_proportions(p_base: float, p_treat: float, n_per_group: int,
                      alpha: float = config.ALPHA) -> float:
    """Фактична потужність тесту для заданого розміру груп."""
    se = np.sqrt(p_base * (1 - p_base) / n_per_group + p_treat * (1 - p_treat) / n_per_group)
    z_a = stats.norm.ppf(1 - alpha / 2)
    shift = abs(p_treat - p_base) / se
    return float(stats.norm.sf(z_a - shift) + stats.norm.cdf(-z_a - shift))


def mde_proportions(p_base: float, n_per_group: int, alpha: float = config.ALPHA,
                    power: float = config.POWER) -> float:
    """Мінімальний абсолютний ефект, який тест такого розміру здатен виявити."""
    z = stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)
    return float(z * np.sqrt(2 * p_base * (1 - p_base) / n_per_group))


# --------------------------------------------------- multiple comparisons

def holm_correction(p_values: list[float], alpha: float = config.ALPHA) -> list[dict]:
    """Поправка Холма-Бонферроні. Менш консервативна за класичного Бонферроні,
    але так само контролює ймовірність хоча б однієї хибної тривоги (FWER)."""
    m = len(p_values)
    order = np.argsort(p_values)
    adjusted = np.empty(m)
    running_max = 0.0
    for rank, idx in enumerate(order):
        adj = min(1.0, (m - rank) * p_values[idx])
        running_max = max(running_max, adj)
        adjusted[idx] = running_max
    return [{"p_raw": float(p_values[i]), "p_holm": float(adjusted[i]),
             "reject": bool(adjusted[i] < alpha)} for i in range(m)]


# ----------------------------------------------------------- decision

def decide(result: TestResult, higher_is_better: bool = True, practical_rel: float = 0.0,
           srm_problem: bool = False) -> str:
    """Перекладає статистику на мову продукту. Логіка навмисно проста:
    рішення має бути таким, щоб його можна було пояснити менеджеру за хвилину."""
    if srm_problem:
        return "ПЕРЕВІРИТИ СПЛІТ: розподіл трафіку відрізняється від запланованого"
    if not result.significant:
        return "НЕМАЄ ДОВЕДЕНОГО ЕФЕКТУ: різниця в межах випадкового шуму"
    good = (result.abs_diff > 0) == higher_is_better
    if good and abs(result.rel_diff_pct) >= practical_rel * 100:
        return "ВПРОВАДЖУВАТИ: тестова версія статистично краща"
    if good:
        return "ЕФЕКТ Є, АЛЕ МАЛИЙ: оцінити вартість впровадження"
    return "НЕ ВПРОВАДЖУВАТИ: тестова версія статистично гірша"
