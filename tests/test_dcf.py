import unittest

from investment_memo.dcf import (
    Scenario,
    ValuationInputs,
    evaluate,
    evaluate_all,
    implied_return,
    sensitivity,
    solve_growth_delta,
)


def simple_inputs() -> ValuationInputs:
    return ValuationInputs(
        base_revenue=100.0,
        shares=1.0,
        net_debt=10.0,
        non_operating_assets=5.0,
        minority_interest=1.0,
        discount_rate=0.10,
        terminal_growth=0.02,
    )


def simple_scenario(name: str = "base") -> Scenario:
    return Scenario(
        name=name,
        revenue_growth=(0.10,),
        ebit_margin=(0.20,),
        da_pct_revenue=(0.10,),
        capex_pct_revenue=(0.10,),
        nwc_pct_incremental_revenue=0.0,
        tax_rate=0.0,
    )


class DCFTest(unittest.TestCase):
    def test_single_year_dcf(self):
        result = evaluate(simple_inputs(), simple_scenario())
        # Revenue 110, EBIT 22, D&A 11, capex 11, FCF 22.
        # PV FCF = 20; TV = 22 * 1.02 / 0.08 = 280.5; PV TV = 255.
        self.assertAlmostEqual(result.pv_fcff, 20.0)
        self.assertAlmostEqual(result.terminal_value, 280.5)
        self.assertAlmostEqual(result.pv_terminal, 255.0)
        self.assertAlmostEqual(result.enterprise_value, 275.0)
        self.assertAlmostEqual(result.equity_value, 269.0)
        self.assertAlmostEqual(result.per_share, 269.0)
        self.assertAlmostEqual(result.terminal_share, 255.0 / 275.0)

    def test_projection_rows(self):
        result = evaluate(simple_inputs(), simple_scenario())
        row = result.years[0]
        self.assertAlmostEqual(row.revenue, 110.0)
        self.assertAlmostEqual(row.ebit, 22.0)
        self.assertAlmostEqual(row.nopat, 22.0)
        self.assertAlmostEqual(row.fcff, 22.0)
        self.assertAlmostEqual(row.discount_factor, 1 / 1.10)
        self.assertAlmostEqual(row.pv_fcff, 20.0)

    def test_evaluate_all(self):
        results = evaluate_all(
            simple_inputs(),
            [simple_scenario("bear"), simple_scenario("base"), simple_scenario("bull")],
        )
        self.assertEqual(set(results), {"bear", "base", "bull"})
        self.assertTrue(all(r.per_share > 0 for r in results.values()))

    def test_reverse_dcf_solves_target(self):
        inputs = simple_inputs()
        scenario = simple_scenario()
        target = evaluate(inputs, scenario).per_share
        self.assertAlmostEqual(solve_growth_delta(inputs, scenario, target), 0.0, places=5)

        higher = target * 1.2
        delta = solve_growth_delta(inputs, scenario, higher)
        self.assertIsNotNone(delta)
        self.assertGreater(delta, 0)

    def test_sensitivity_shape(self):
        table = sensitivity(simple_inputs(), simple_scenario(), [0.09, 0.10], [0.02, 0.03])
        self.assertEqual(len(table), 2)
        self.assertEqual(len(table[0]), 2)
        self.assertGreater(table[0][0], table[1][0])

    def test_invalid_discount_rate(self):
        with self.assertRaises(ValueError):
            ValuationInputs(100, 1, 0, 0, 0, discount_rate=0.02, terminal_growth=0.02)

    def test_mismatched_scenario_lengths(self):
        with self.assertRaises(ValueError):
            Scenario(
                "bad",
                revenue_growth=(0.1, 0.1),
                ebit_margin=(0.2,),
                da_pct_revenue=(0.1,),
                capex_pct_revenue=(0.1,),
                nwc_pct_incremental_revenue=0,
                tax_rate=0.2,
            )

    def test_negative_terminal_fcf_rejected(self):
        inputs = simple_inputs()
        scenario = Scenario(
            "bad",
            revenue_growth=(0.0,),
            ebit_margin=(0.01,),
            da_pct_revenue=(0.0,),
            capex_pct_revenue=(0.5,),
            nwc_pct_incremental_revenue=0,
            tax_rate=0.2,
        )
        with self.assertRaises(ValueError):
            evaluate(inputs, scenario)


if __name__ == "__main__":
    unittest.main()


class ImpliedReturnTest(unittest.TestCase):
    def test_implied_return_at_fair_value_equals_discount_rate(self):
        inputs = ValuationInputs(
            base_revenue=1000,
            shares=100,
            net_debt=0,
            non_operating_assets=0,
            minority_interest=0,
            discount_rate=0.085,
            terminal_growth=0.03,
        )
        scenario = Scenario(
            name="base",
            revenue_growth=(0.1,) * 5,
            ebit_margin=(0.3,) * 5,
            da_pct_revenue=(0.08,) * 5,
            capex_pct_revenue=(0.2,) * 5,
            nwc_pct_incremental_revenue=0.05,
            tax_rate=0.2,
        )
        fair = evaluate(inputs, scenario).per_share
        self.assertAlmostEqual(implied_return(inputs, scenario, fair), 0.085, places=4)

    def test_implied_return_rises_when_price_falls(self):
        inputs = ValuationInputs(
            base_revenue=1000,
            shares=100,
            net_debt=0,
            non_operating_assets=0,
            minority_interest=0,
            discount_rate=0.085,
            terminal_growth=0.03,
        )
        scenario = Scenario(
            name="base",
            revenue_growth=(0.1,) * 5,
            ebit_margin=(0.3,) * 5,
            da_pct_revenue=(0.08,) * 5,
            capex_pct_revenue=(0.2,) * 5,
            nwc_pct_incremental_revenue=0.05,
            tax_rate=0.2,
        )
        fair = evaluate(inputs, scenario).per_share
        self.assertGreater(
            implied_return(inputs, scenario, fair * 0.8),
            implied_return(inputs, scenario, fair),
        )

    def test_implied_return_none_when_price_above_value(self):
        inputs = ValuationInputs(
            base_revenue=1000,
            shares=100,
            net_debt=0,
            non_operating_assets=0,
            minority_interest=0,
            discount_rate=0.085,
            terminal_growth=0.03,
        )
        scenario = Scenario(
            name="base",
            revenue_growth=(0.1,) * 5,
            ebit_margin=(0.3,) * 5,
            da_pct_revenue=(0.08,) * 5,
            capex_pct_revenue=(0.2,) * 5,
            nwc_pct_incremental_revenue=0.05,
            tax_rate=0.2,
        )
        fair = evaluate(inputs, scenario).per_share
        self.assertIsNone(implied_return(inputs, scenario, fair * 100))
