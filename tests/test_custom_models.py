"""Reproducibility checks for the two custom valuation models.

CRCL uses an ARK-style stablecoin driver model (``scripts/run_crcl_valuation.py``)
and BRK uses a sum-of-the-parts model (``scripts/run_brk_sotp.py``). These
tests do not re-run the scripts; they recompute the key arithmetic from the
committed configs so a stale or hand-edited ``valuation.json`` cannot slip
through unnoticed.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class CrclValuationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load("configs/CRCL.json")
        self.val = load("research/CRCL/data/valuation.json")

    def test_weighted_value_matches_scenarios(self) -> None:
        weighted = sum(
            scenario["per_share"] * scenario["probability"]
            for scenario in self.val["scenarios"].values()
        )
        self.assertAlmostEqual(weighted, self.val["weighted_value"], places=4)

    def test_probabilities_sum_to_one(self) -> None:
        total = sum(s["probability"] for s in self.cfg["scenarios"])
        self.assertAlmostEqual(total, 1.0, places=9)

    def test_base_usdc_compounds_at_scenario_cagr(self) -> None:
        cfg_base = next(s for s in self.cfg["scenarios"] if s["name"] == "base")
        years = self.cfg["forecast_years"]
        expected = self.cfg["base_usdc"] * (1 + cfg_base["usdc_cagr"]) ** years
        self.assertAlmostEqual(self.val["scenarios"]["base"]["usdc_2031"], expected, delta=1)

    def test_equity_bridge_adds_net_cash(self) -> None:
        base = self.val["scenarios"]["base"]
        self.assertAlmostEqual(
            base["equity_value"], base["exit_enterprise_value"] + self.cfg["net_cash"], delta=1
        )

    def test_buy_price_uses_required_buffer(self) -> None:
        base = self.val["scenarios"]["base"]["per_share"]
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(self.val["policy"]["buy_price"], base * (1 - required), places=4)

    def test_market_cap_matches_price_and_shares(self) -> None:
        expected = self.cfg["price"] * self.cfg["shares"]
        self.assertAlmostEqual(self.val["market_cap"], expected, delta=1)


class NflxAiScenarioTest(unittest.TestCase):
    """The AI cost scenario must be a documented upside case, not a silent override."""

    def setUp(self) -> None:
        self.base = load("research/NFLX/data/valuation.json")
        self.ai = load("research/NFLX/data/valuation-ai.json")
        self.cfg = load("configs/NFLX-ai.json")

    def test_ai_case_raises_value_and_buy_price(self) -> None:
        self.assertGreater(self.ai["scenarios"]["base"]["per_share"],
                           self.base["scenarios"]["base"]["per_share"])
        self.assertGreater(self.ai["policy"]["buy_price"], self.base["policy"]["buy_price"])

    def test_margin_path_is_higher_than_base(self) -> None:
        base_cfg = load("configs/NFLX.json")
        base_margins = next(s for s in base_cfg["scenarios"] if s["name"] == "base")["ebit_margin"]
        ai_margins = next(s for s in self.cfg["scenarios"] if s["name"] == "base")["ebit_margin"]
        for b, a in zip(base_margins, ai_margins):
            self.assertGreaterEqual(a, b)
        self.assertGreater(ai_margins[-1], base_margins[-1])

    def test_price_status_flips_between_tracks(self) -> None:
        self.assertEqual(self.base["policy"]["price_status"], "close")
        self.assertEqual(self.ai["policy"]["price_status"], "buy")


class BrkSotpTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load("configs/BRK.json")
        self.val = load("research/BRK/data/valuation.json")
        self.sotp = self.cfg["sotp"]

    def test_net_investments_after_float_and_tax(self) -> None:
        expected = (
            self.sotp["insurance_investments"]
            + self.sotp["corporate_cash"]
            + self.sotp["equity_method_investments"]
            + self.sotp["other_investments"]
            - self.sotp["insurance_float"]
            - self.sotp["non_operating_debt"]
            - self.sotp["equity_deferred_tax"]
        )
        base = self.val["scenarios"]["base"]
        self.assertAlmostEqual(base["net_investments"], expected, delta=1)

    def test_base_per_share(self) -> None:
        float_value = self.sotp["insurance_float"] * self.sotp["float_value_multiple"]
        expected = (
            self.val["sotp"]["net_investments"]
            + self.sotp["noninsurance_after_tax_earnings"] * self.sotp["noninsurance_multiple"]
            + self.sotp["underwriting_after_tax_earnings"] * self.sotp["underwriting_multiple"]
            + float_value
        )
        self.assertAlmostEqual(
            self.val["scenarios"]["base"]["per_share"],
            expected / self.cfg["b_equivalent_shares"],
            places=4,
        )

    def test_low_and_high_bracket_the_base_case(self) -> None:
        low = self.val["scenarios"]["low"]["per_share"]
        base = self.val["scenarios"]["base"]["per_share"]
        high = self.val["scenarios"]["high"]["per_share"]
        self.assertLess(low, base)
        self.assertLess(base, high)

    def test_buy_price_uses_required_buffer(self) -> None:
        central = self.val["intrinsic_anchors"]["central"]
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(self.val["policy"]["buy_price"], central * (1 - required), places=4)

    def test_implied_irr_consistency(self) -> None:
        implied = self.val["implied_return"]
        base = implied["central_intrinsic"]
        growth = implied["intrinsic_growth"]
        years = implied["years"]
        terminal = base * (1 + growth) ** years
        expected_irr = (terminal / self.cfg["price"]) ** (1 / years) - 1
        self.assertAlmostEqual(implied["irr_at_current_price"], expected_irr, places=6)
        # Buying exactly at the hurdle-entry price must earn the hurdle.
        entry = implied["entry_price_at_hurdle"]
        entry_irr = (terminal / entry) ** (1 / years) - 1
        self.assertAlmostEqual(entry_irr, implied["hurdle"], places=6)
        # The buffer price must be stricter (lower) than the IRR price here.
        self.assertLess(implied["entry_price_at_required_buffer"], entry)

    def test_central_anchor_drives_buy_price(self) -> None:
        anchors = self.val["intrinsic_anchors"]
        central = anchors["central"]
        self.assertAlmostEqual(central, 535.0, places=2)
        self.assertAlmostEqual(
            self.val["policy"]["buy_price"],
            central * (1 - self.val["policy"]["required_buffer"]),
            places=4,
        )
        # conservative anchor and management-signal upper anchor bracket the centre
        self.assertLess(anchors["conservative"], central)
        self.assertLess(central, anchors["high"])

    def test_share_classes_convert_to_b_equivalent(self) -> None:
        shares = load("research/BRK/data/summary.json")["shares"]
        expected = shares["class_b"] + 1500 * shares["class_a"]
        self.assertEqual(expected, self.cfg["b_equivalent_shares"])


if __name__ == "__main__":
    unittest.main()


class AlcDcfValuationTest(unittest.TestCase):
    """ALC uses the generic DCF; check scenario outputs and the buffer math."""

    def setUp(self) -> None:
        self.cfg = load("configs/ALC.json")
        self.val = load("research/ALC/data/valuation.json")

    def test_base_scenario_matches_config(self) -> None:
        from investment_memo.dcf import Scenario, ValuationInputs, evaluate

        inputs = ValuationInputs.from_dict({**self.cfg, "shares": self.cfg["diluted_shares"]})
        base = next(s for s in self.cfg["scenarios"] if s["name"] == "base")
        scenario = Scenario.from_dict(
            {
                **base,
                "tax_rate": self.cfg["tax_rate"],
                "nwc_pct_incremental_revenue": self.cfg["nwc_pct_incremental_revenue"],
            }
        )
        expected = evaluate(inputs, scenario).per_share
        self.assertAlmostEqual(
            self.val["scenarios"]["base"]["per_share"], expected, places=2
        )

    def test_buy_price_uses_required_buffer(self) -> None:
        base = self.val["scenarios"]["base"]["per_share"]
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(self.val["policy"]["buy_price"], base * (1 - required), places=2)

    def test_quality_gate_widened_to_medium(self) -> None:
        policy = self.val["policy"]
        self.assertEqual(policy["predictability"], "high")
        self.assertEqual(policy["effective_tier"], "medium")
        self.assertTrue(policy["quality_gate_applied"])
        self.assertAlmostEqual(policy["required_buffer"], 0.30, places=9)


class EwbcResidualIncomeTest(unittest.TestCase):
    """EWBC residual-income arithmetic must reproduce the stored valuation."""

    def setUp(self) -> None:
        self.cfg = load("configs/EWBC.json")
        self.val = load("research/EWBC/data/valuation.json")

    def test_residual_income_recomputed(self) -> None:
        cfg = self.cfg
        base = next(s for s in cfg["scenarios"] if s["name"] == "base")
        n = len(base["roe_path"])
        book = cfg["book_value_per_share"]
        coe, g = cfg["cost_of_equity"], cfg["terminal_growth"]
        terminal_payout = 1.0 - g / base["terminal_roe"]
        pv_ri = pv_div = 0.0
        for t, roe in enumerate(base["roe_path"], start=1):
            payout = cfg["payout_start"] + (terminal_payout - cfg["payout_start"]) * (t - 1) / (n - 1)
            eps, dps, ri = roe * book, roe * book * payout, (roe - coe) * book
            pv_ri += ri / (1 + coe) ** t
            pv_div += dps / (1 + coe) ** t
            book += eps - dps
        tv = (base["terminal_roe"] - coe) * book / (coe - g)
        value = cfg["book_value_per_share"] + pv_ri + tv / (1 + coe) ** n
        self.assertAlmostEqual(self.val["scenarios"]["base"]["per_share"], value, places=2)
        self.assertAlmostEqual(self.val["scenarios"]["base"]["ddm_cross_check"], value, delta=0.05)

    def test_central_value_is_average_of_three_methods(self) -> None:
        cross = self.val["cross_check"]
        expected = (
            cross["residual_income_base"] + cross["pb_roe_value"] + cross["pe_value"]
        ) / 3.0
        self.assertAlmostEqual(self.val["intrinsic_value"], expected, places=2)

    def test_buy_price_and_market_cap(self) -> None:
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(
            self.val["policy"]["buy_price"], self.val["intrinsic_value"] * (1 - required), places=2
        )
        self.assertAlmostEqual(
            self.val["market_cap"], self.cfg["price"] * self.cfg["shares"], delta=1
        )


if __name__ == "__main__":
    unittest.main()


class PepDcfValuationTest(unittest.TestCase):
    """PEP uses the generic DCF with a 52/53-week fiscal-year TTM bridge."""

    def setUp(self) -> None:
        self.cfg = load("configs/PEP.json")
        self.val = load("research/PEP/data/valuation.json")
        self.summary = load("research/PEP/data/summary.json")

    def test_base_scenario_matches_config(self) -> None:
        from investment_memo.dcf import Scenario, ValuationInputs, evaluate

        inputs = ValuationInputs.from_dict({**self.cfg, "shares": self.cfg["diluted_shares"]})
        base = next(s for s in self.cfg["scenarios"] if s["name"] == "base")
        scenario = Scenario.from_dict(
            {
                **base,
                "tax_rate": self.cfg["tax_rate"],
                "nwc_pct_incremental_revenue": self.cfg["nwc_pct_incremental_revenue"],
            }
        )
        self.assertAlmostEqual(
            self.val["scenarios"]["base"]["per_share"],
            evaluate(inputs, scenario).per_share,
            places=2,
        )

    def test_buy_price_uses_required_buffer(self) -> None:
        base = self.val["scenarios"]["base"]["per_share"]
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(self.val["policy"]["buy_price"], base * (1 - required), places=2)

    def test_quality_gate_not_applied_at_high_tier(self) -> None:
        policy = self.val["policy"]
        self.assertEqual(policy["predictability"], "high")
        self.assertEqual(policy["effective_tier"], "high")
        self.assertFalse(policy["quality_gate_applied"])
        self.assertAlmostEqual(policy["required_buffer"], 0.20, places=9)

    def test_ttm_bridge_uses_fiscal_periods(self) -> None:
        ttm = self.summary["ttm"]
        expected_revenue = 93_925 * 1e6 + 68_898 * 1e6 - 64_582 * 1e6
        self.assertAlmostEqual(ttm["revenue"], expected_revenue, delta=1)
        core = self.summary["ttm"]["core_operating_income"]
        expected_core = (14_912 + 11_394 - 10_837) * 1e6
        self.assertAlmostEqual(core, expected_core, delta=1)

    def test_bear_base_bull_ordering(self) -> None:
        self.assertLess(self.val["scenarios"]["bear"]["per_share"], self.val["scenarios"]["base"]["per_share"])
        self.assertLess(self.val["scenarios"]["base"]["per_share"], self.val["scenarios"]["bull"]["per_share"])




class TcomDcfValuationTest(unittest.TestCase):
    """TCOM uses the generic DCF with a RMB financial table and USD valuation."""

    def setUp(self) -> None:
        self.cfg = load("configs/TCOM.json")
        self.val = load("research/TCOM/data/valuation.json")
        self.summary = load("research/TCOM/data/summary.json")

    def test_base_scenario_matches_config(self) -> None:
        from investment_memo.dcf import Scenario, ValuationInputs, evaluate

        inputs = ValuationInputs.from_dict({**self.cfg, "shares": self.cfg["diluted_shares"]})
        base = next(s for s in self.cfg["scenarios"] if s["name"] == "base")
        scenario = Scenario.from_dict(
            {
                **base,
                "tax_rate": self.cfg["tax_rate"],
                "nwc_pct_incremental_revenue": self.cfg["nwc_pct_incremental_revenue"],
            }
        )
        self.assertAlmostEqual(
            self.val["scenarios"]["base"]["per_share"],
            evaluate(inputs, scenario).per_share,
            places=2,
        )

    def test_buy_price_uses_required_buffer(self) -> None:
        base = self.val["scenarios"]["base"]["per_share"]
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(self.val["policy"]["buy_price"], base * (1 - required), places=2)

    def test_medium_tier_quality_gate_passes(self) -> None:
        policy = self.val["policy"]
        self.assertEqual(policy["predictability"], "medium")
        self.assertEqual(policy["effective_tier"], "medium")
        self.assertFalse(policy["quality_gate_applied"])
        self.assertAlmostEqual(policy["required_buffer"], 0.30, places=9)

    def test_ttm_bridge_is_rmb_and_normalised(self) -> None:
        ttm = self.summary["ttm"]
        expected_revenue = 62_409 * 1e6 + 51_124 * 1e6 - 47_011 * 1e6
        self.assertAlmostEqual(ttm["revenue"] * 6.7045, expected_revenue, delta=2e6)
        expected_ebit = (15_773 + 7_983 - 13_239 + 5_180) * 1e6
        self.assertAlmostEqual(ttm["operating_income"] * 6.7045, expected_ebit, delta=2e6)

    def test_net_cash_and_non_operating_assets(self) -> None:
        latest = self.summary["latest_balance"]
        self.assertAlmostEqual(
            latest["net_debt"], -22_104 * 1e6 / 6.7045, delta=2e5
        )
        self.assertAlmostEqual(
            self.summary["non_operating_assets"], 66_766 * 1e6 / 6.7045, delta=2e5
        )

    def test_market_cap_and_bear_base_bull(self) -> None:
        self.assertAlmostEqual(self.val["market_cap"], self.cfg["price"] * self.cfg["shares"], delta=1)
        self.assertLess(self.val["scenarios"]["bear"]["per_share"], self.val["scenarios"]["base"]["per_share"])
        self.assertLess(self.val["scenarios"]["base"]["per_share"], self.val["scenarios"]["bull"]["per_share"])


class SradDcfValuationTest(unittest.TestCase):
    """SRAD uses the generic DCF in pence; the moat gate must widen to 45%."""

    def setUp(self) -> None:
        self.cfg = load("configs/SRAD.json")
        self.val = load("research/SRAD/data/valuation.json")
        self.summary = load("research/SRAD/data/summary.json")

    def test_base_scenario_matches_config(self) -> None:
        from investment_memo.dcf import Scenario, ValuationInputs, evaluate

        inputs = ValuationInputs.from_dict({**self.cfg, "shares": self.cfg["diluted_shares"]})
        base = next(s for s in self.cfg["scenarios"] if s["name"] == "base")
        scenario = Scenario.from_dict(
            {
                **base,
                "tax_rate": self.cfg["tax_rate"],
                "nwc_pct_incremental_revenue": self.cfg["nwc_pct_incremental_revenue"],
            }
        )
        self.assertAlmostEqual(
            self.val["scenarios"]["base"]["per_share"],
            evaluate(inputs, scenario).per_share,
            places=2,
        )

    def test_buy_price_uses_45_percent_buffer(self) -> None:
        base = self.val["scenarios"]["base"]["per_share"]
        required = self.val["policy"]["required_buffer"]
        self.assertAlmostEqual(self.val["policy"]["buy_price"], base * (1 - required), places=2)

    def test_moat_gate_widens_to_low(self) -> None:
        policy = self.val["policy"]
        self.assertEqual(policy["predictability"], "medium")
        self.assertEqual(policy["effective_tier"], "low")
        self.assertTrue(policy["quality_gate_applied"])
        self.assertAlmostEqual(policy["required_buffer"], 0.45, places=9)

    def test_ttm_bridge_in_pence(self) -> None:
        ttm = self.summary["ttm"]
        self.assertAlmostEqual(ttm["revenue"], 267_128 * 1e3 * 100, delta=1e6)
        self.assertAlmostEqual(ttm["operating_income"], 33_273 * 1e3 * 100, delta=1e6)
        self.assertAlmostEqual(self.summary["latest_balance"]["net_debt"], 64_095 * 1e3 * 100, delta=1e6)

    def test_market_cap_and_scenario_order(self) -> None:
        self.assertAlmostEqual(self.val["market_cap"], self.cfg["price"] * self.cfg["shares"], delta=1)
        self.assertLess(self.val["scenarios"]["bear"]["per_share"], self.val["scenarios"]["base"]["per_share"])
        self.assertLess(self.val["scenarios"]["base"]["per_share"], self.val["scenarios"]["bull"]["per_share"])
