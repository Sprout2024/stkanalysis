"""Tests for the capital-profile pricing policy."""

import unittest

from investment_memo.policy import (
    CAPITAL_PREMIUMS,
    PREDICTABILITY_BUFFERS,
    buy_price_at_buffer,
    describe,
    effective_tier,
    price_status,
    required_buffer,
    safety_score,
    widen_tier,
)


class RequiredBufferTest(unittest.TestCase):
    def test_legacy_default_is_thirty_percent(self):
        # medium predictability (25%) + long_term capital (5%) = the old 30%.
        result = required_buffer("medium", "long_term")
        self.assertAlmostEqual(result["required_buffer"], 0.30)

    def test_permanent_capital_carries_no_premium(self):
        result = required_buffer("high", "permanent")
        self.assertAlmostEqual(result["required_buffer"], PREDICTABILITY_BUFFERS["high"])
        self.assertEqual(result["capital_premium"], 0.0)

    def test_redeemable_capital_adds_premium(self):
        result = required_buffer("high", "redeemable")
        self.assertAlmostEqual(result["required_buffer"], 0.15 + CAPITAL_PREMIUMS["redeemable"])

    def test_quality_gate_widens_tier(self):
        # A 15% buffer requires moat >= 21 and financial quality >= 22.
        gated = required_buffer("high", "permanent", moat_score=20, financial_score=20)
        self.assertEqual(gated["effective_tier"], "medium")
        self.assertTrue(gated["quality_gate_applied"])
        ungated = required_buffer("high", "permanent", moat_score=23, financial_score=24)
        self.assertEqual(ungated["effective_tier"], "high")

    def test_widen_tier_clamps_at_low(self):
        self.assertEqual(widen_tier("medium"), "low")
        self.assertEqual(widen_tier("low", steps=3), "low")

    def test_unknown_tiers_rejected(self):
        with self.assertRaises(ValueError):
            required_buffer("excellent", "permanent")
        with self.assertRaises(ValueError):
            required_buffer("high", "forever")
        with self.assertRaises(ValueError):
            effective_tier("nope")


class BuyPriceTest(unittest.TestCase):
    def test_buy_price(self):
        self.assertAlmostEqual(buy_price_at_buffer(300, 0.15), 255.0)

    def test_invalid_buffer(self):
        with self.assertRaises(ValueError):
            buy_price_at_buffer(300, 1.0)
        with self.assertRaises(ValueError):
            buy_price_at_buffer(-1, 0.15)


class SafetyScoreTest(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(safety_score(0.15, 0.15), 15)
        self.assertEqual(safety_score(0.20, 0.15), 15)
        self.assertEqual(safety_score(0.12, 0.15), 8)
        self.assertEqual(safety_score(0.085, 0.15), 4)
        self.assertEqual(safety_score(0.0, 0.15), 0)
        self.assertEqual(safety_score(-0.16, 0.15), 0)


class StatusTest(unittest.TestCase):
    def test_status(self):
        self.assertEqual(price_status(250, 252.72), "buy")
        self.assertEqual(price_status(271.98, 252.72), "close")
        self.assertEqual(price_status(300, 252.72), "wait")

    def test_describe(self):
        info = describe(271.98, 297.31, required_buffer("high", "permanent"))
        self.assertAlmostEqual(info["required_buffer"], 0.15)
        self.assertAlmostEqual(info["buy_price_at_required_buffer"], 252.7135, places=4)
        self.assertAlmostEqual(info["margin_of_safety"], 0.0852, places=3)
        self.assertEqual(info["price_status"], "close")


if __name__ == "__main__":
    unittest.main()
