import unittest

from investment_memo.metrics import (
    buy_price,
    cagr,
    cash_conversion,
    free_cash_flow,
    gordon_growth_value,
    invested_capital,
    margin_of_safety,
    net_debt,
    owner_earnings,
    roic,
    ttm,
)


class MetricsTest(unittest.TestCase):
    def test_cagr(self):
        self.assertAlmostEqual(cagr(100, 121, 2), 0.10, places=10)

    def test_cagr_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            cagr(0, 100, 1)
        with self.assertRaises(ValueError):
            cagr(100, 200, 0)

    def test_ttm(self):
        self.assertAlmostEqual(ttm(100, 30, 40), 110)

    def test_owner_earnings(self):
        self.assertAlmostEqual(owner_earnings(100, 20, 15, 5), 100)

    def test_owner_earnings_rejects_negative_maintenance_capex(self):
        with self.assertRaises(ValueError):
            owner_earnings(100, 20, -1, 0)

    def test_free_cash_flow(self):
        self.assertAlmostEqual(free_cash_flow(100, 40), 60)

    def test_cash_conversion(self):
        self.assertAlmostEqual(cash_conversion(120, 100), 1.2)
        with self.assertRaises(ValueError):
            cash_conversion(120, 0)

    def test_invested_capital_and_roic(self):
        capital = invested_capital(500, 100, 50, 20, 10)
        self.assertAlmostEqual(capital, 540)
        self.assertAlmostEqual(roic(108, capital), 0.20)

    def test_net_debt(self):
        self.assertAlmostEqual(net_debt(100, 40), 60)
        self.assertAlmostEqual(net_debt(40, 100), -60)

    def test_margin_of_safety_and_buy_price(self):
        self.assertAlmostEqual(margin_of_safety(70, 100), 0.30)
        self.assertAlmostEqual(buy_price(100, 0.30), 70)
        with self.assertRaises(ValueError):
            buy_price(100, 1.0)

    def test_gordon_growth_value(self):
        self.assertAlmostEqual(gordon_growth_value(10, 0.10, 0.02), 127.5)
        with self.assertRaises(ValueError):
            gordon_growth_value(10, 0.02, 0.02)


if __name__ == "__main__":
    unittest.main()
