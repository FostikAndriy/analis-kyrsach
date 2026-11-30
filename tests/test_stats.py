"""Перевірка статистичного модуля на відомих відповідях.
Запуск: python -m unittest discover tests
"""
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from abtest import stats_tests as st  # noqa: E402
from abtest.eda import iqr_bounds, log_zscore_outliers  # noqa: E402


class ProportionTests(unittest.TestCase):
    def test_ztest_equals_chi_square(self):
        # для таблиці 2x2 без поправки Єйтса chi2 = z^2 і p-значення збігаються
        z = st.proportions_ztest(200, 1000, 240, 1000)
        chi = st.chi_square_test(200, 1000, 240, 1000)
        self.assertAlmostEqual(z.statistic ** 2, chi.statistic, places=6)
        self.assertAlmostEqual(z.p_value, chi.p_value, places=10)

    def test_no_difference(self):
        r = st.proportions_ztest(100, 1000, 100, 1000)
        self.assertAlmostEqual(r.p_value, 1.0)
        self.assertFalse(r.significant)

    def test_ci_contains_diff(self):
        r = st.proportions_ztest(450, 1000, 500, 1000)
        self.assertLess(r.ci_low, r.abs_diff)
        self.assertGreater(r.ci_high, r.abs_diff)


class MeansTests(unittest.TestCase):
    def test_welch_matches_scipy(self):
        rng = np.random.default_rng(0)
        a, b = rng.normal(10, 2, 500), rng.normal(10.5, 3, 400)
        ours = st.welch_ttest(a, b)
        ref = stats.ttest_ind(b, a, equal_var=False)
        self.assertAlmostEqual(ours.p_value, ref.pvalue, places=10)

    def test_bootstrap_ci_close_to_normal(self):
        rng = np.random.default_rng(1)
        a = rng.binomial(1, 0.20, 5000)
        b = rng.binomial(1, 0.23, 5000)
        boot, _ = st.bootstrap_test(a, b, n_iter=1000)
        z = st.proportions_ztest(a.sum(), len(a), b.sum(), len(b))
        self.assertAlmostEqual(boot.ci_low, z.ci_low, delta=0.004)
        self.assertAlmostEqual(boot.ci_high, z.ci_high, delta=0.004)


class PlanningTests(unittest.TestCase):
    def test_sample_size_gives_target_power(self):
        n = st.sample_size_proportions(0.10, 0.10)
        self.assertAlmostEqual(st.power_proportions(0.10, 0.11, n), 0.80, delta=0.01)

    def test_srm(self):
        self.assertFalse(st.srm_check(5000, 5000)["srm_warning"])
        self.assertTrue(st.srm_check(5000, 5400)["srm_strict"])

    def test_holm_monotone(self):
        res = st.holm_correction([0.01, 0.04, 0.03])
        self.assertEqual([r["reject"] for r in res], [True, False, False])
        self.assertAlmostEqual(res[0]["p_holm"], 0.03)


class EdaTests(unittest.TestCase):
    def test_iqr(self):
        import pandas as pd
        lo, hi = iqr_bounds(pd.Series([1, 2, 3, 4, 5, 6, 7, 8]))
        self.assertAlmostEqual(hi, 6.25 + 1.5 * 3.5)

    def test_log_z_catches_extreme(self):
        import pandas as pd
        s = pd.Series(list(np.random.default_rng(2).poisson(30, 2000)) + [50000])
        self.assertTrue(log_zscore_outliers(s).iloc[-1])


if __name__ == "__main__":
    unittest.main()
