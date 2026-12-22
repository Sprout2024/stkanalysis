"""Reproducibility checks for the ARK + option valuation model (SPCX/TSLA)."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class ArkModelTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load("configs/SPCX.json")
        self.val = load("research/SPCX/data/valuation.json")

    def test_probabilities_sum_to_one(self) -> None:
        total = sum(s["probability"] for s in self.cfg["scenarios"])
        self.assertAlmostEqual(total, 1.0, places=9)

    def test_weighted_value_matches_scenarios(self) -> None:
        weighted = sum(
            scenario["per_share"] * scenario["probability"]
            for scenario in self.val["scenarios"].values()
        )
        self.assertAlmostEqual(weighted, self.val["weighted_value"], places=4)

    def test_terminal_revenue_compounds(self) -> None:
        base_cfg = next(s for s in self.cfg["scenarios"] if s["name"] == "base")
        years = self.cfg["forecast_years"]
        for segment in base_cfg["segments"]:
            expected = segment["base_revenue"] * (1 + segment["revenue_cagr"]) ** years
            self.assertAlmostEqual(
                self.val["scenarios"]["base"]["segment_2031"][segment["name"]], expected, delta=1
            )

    def test_equity_bridge(self) -> None:
        base = self.val["scenarios"]["base"]
        expected = base["enterprise_value"] - self.cfg["net_debt"] + self.cfg["non_operating_assets"]
        self.assertAlmostEqual(base["equity_value"], expected, delta=1)

    def test_option_buy_price_uses_buffer(self) -> None:
        expected = self.val["weighted_value"] * (1 - self.cfg["option_buffer"])
        self.assertAlmostEqual(self.val["policy"]["buy_price"], expected, places=4)

    def test_market_cap_matches_price_and_shares(self) -> None:
        expected = self.cfg["price"] * self.cfg["shares"]
        self.assertAlmostEqual(self.val["market_cap"], expected, delta=1)

    def test_position_is_capped_by_loss_budget_and_hard_limit(self) -> None:
        policy = self.val["policy"]
        expected = min(
            self.cfg["max_position"],
            self.cfg["risk_budget"] / abs(policy["bear_drawdown"]),
        )
        self.assertAlmostEqual(policy["position_by_risk"], expected, places=9)
        self.assertLessEqual(policy["position_by_risk"], self.cfg["max_position"])


class TslaArkTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cfg = load("configs/TSLA.json")
        self.val = load("research/TSLA/data/valuation.json")

    def test_weighted_value_and_irr(self) -> None:
        weighted = sum(
            scenario["per_share"] * scenario["probability"]
            for scenario in self.val["scenarios"].values()
        )
        self.assertAlmostEqual(weighted, self.val["weighted_value"], places=4)
        irr = (weighted / self.cfg["price"]) ** (1 / self.cfg["forecast_years"]) - 1
        self.assertAlmostEqual(irr, self.val["policy"]["implied_irr_base"], places=6)

    def test_bear_base_bull_bracket_price(self) -> None:
        per_share = [self.val["scenarios"][name]["per_share"] for name in ("bear", "base", "bull")]
        self.assertLess(per_share[0], per_share[1])
        self.assertLess(per_share[1], per_share[2])

    def test_price_status_matches_buy_price(self) -> None:
        price = self.cfg["price"]
        buy = self.val["policy"]["buy_price"]
        self.assertEqual(self.val["policy"]["price_status"], "wait")
        self.assertGreater(price, buy * 1.10)


if __name__ == "__main__":
    unittest.main()
