"""Tests for the periodic price checklist helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import price_check as pc  # noqa: E402


class PriceCheckTest(unittest.TestCase):
    def test_classify_buy(self) -> None:
        status, flag, distance = pc.classify(77.08, 77.08)
        self.assertEqual(status, "buy")
        self.assertEqual(flag, "✅ 可买")
        self.assertAlmostEqual(distance, 0.0)

    def test_classify_close(self) -> None:
        status, flag, distance = pc.classify(84.0, 77.08)
        self.assertEqual(status, "close")
        self.assertEqual(flag, "🔔 接近")
        self.assertAlmostEqual(distance, (84.0 / 77.08 - 1) * 100, places=6)
        self.assertLessEqual(distance, 10.0)

    def test_classify_wait(self) -> None:
        status, flag, distance = pc.classify(90.0, 77.08)
        self.assertEqual(status, "wait")
        self.assertEqual(flag, "⏳ 等待")
        self.assertGreater(distance, 10.0)

    def test_parse_float(self) -> None:
        self.assertIsNone(pc.parse_float("-"))
        self.assertIsNone(pc.parse_float(""))
        self.assertIsNone(pc.parse_float("N/A"))
        self.assertEqual(pc.parse_float("77.08"), 77.08)
        self.assertEqual(pc.parse_float("$1,234.50"), 1234.50)

    def test_pool_row_class(self) -> None:
        self.assertEqual(pc.pool_row_class("研究池"), "pool-research")
        self.assertEqual(pc.pool_row_class("观察池"), "pool-watch")
        self.assertEqual(pc.pool_row_class("持仓池"), "pool-holding")
        self.assertEqual(pc.pool_row_class("放弃池"), "pool-pass")
        self.assertEqual(pc.pool_row_class("淘汰池"), "pool-pass")
        self.assertEqual(pc.pool_row_class("其他"), "")

    def test_apply_pool_status_elimination(self) -> None:
        self.assertEqual(pc.apply_pool_status("放弃池", "buy", "✅ 可买"), ("pass", "⛔ 淘汰"))
        self.assertEqual(pc.apply_pool_status("淘汰池", "close", "🔔 接近"), ("pass", "⛔ 淘汰"))
        self.assertEqual(pc.apply_pool_status("研究池", "buy", "✅ 可买"), ("buy", "✅ 可买"))

    def test_actionable_excludes_observation(self) -> None:
        obs = SimpleNamespace(pool="观察池", status="buy")
        research = SimpleNamespace(pool="研究池", status="buy")
        close = SimpleNamespace(pool="持仓池", status="close")
        wait = SimpleNamespace(pool="研究池", status="wait")
        self.assertFalse(pc.is_actionable(obs))
        self.assertTrue(pc.is_actionable(research))
        self.assertEqual(pc.actionable_rows([obs, research, close, wait]), [research, close])
        self.assertEqual(pc.observation_rows([obs, research]), [obs])

    def test_colorize_pool_rows(self) -> None:
        html = (
            "<table><tbody>"
            "<tr><th>代码</th><th>股票池</th></tr>"
            "<tr><td>AAA</td><td>研究池</td></tr>"
            "<tr><td>BBB</td><td>观察池</td></tr>"
            "</tbody></table>"
        )
        colored = pc.colorize_pool_rows(html)
        self.assertIn('<tr class="pool-research"><td>AAA</td><td>研究池</td></tr>', colored)
        self.assertIn('<tr class="pool-watch"><td>BBB</td><td>观察池</td></tr>', colored)
        self.assertIn("<tr><th>代码</th>", colored)

    def test_parse_trigger(self) -> None:
        self.assertEqual(pc.parse_trigger("<=330.00"), 330.0)
        self.assertEqual(pc.parse_trigger("≤26.00"), 26.0)
        self.assertEqual(pc.parse_trigger("HK$294"), 294.0)
        self.assertEqual(pc.parse_trigger(310), 310.0)
        self.assertEqual(pc.parse_trigger("<=61.51 且 2027-01-20 四条清单 ≥3 条成立"), 61.51)
        self.assertIsNone(pc.parse_trigger(None))
        self.assertIsNone(pc.parse_trigger("после ревью"))

    def test_select_next_add_price(self) -> None:
        ladder = [
            {"trigger": "349.00", "status": "executed"},
            {"trigger": "<=330.00", "status": "planned"},
            {"trigger": "<=310.00", "status": "planned"},
            {"trigger": "<=294.00", "status": "planned"},
            {"trigger": "<=270.00", "status": "optional_top_up"},
        ]
        self.assertEqual(pc.select_next_add_price(ladder, 344.4), (330.0, False))
        self.assertEqual(pc.select_next_add_price(ladder, 300.0), (294.0, False))
        self.assertEqual(pc.select_next_add_price(ladder, 250.0), (330.0, True))
        self.assertEqual(pc.select_next_add_price([], 300.0), (None, False))

    def test_table_holdings_columns_are_opt_in(self) -> None:
        row = SimpleNamespace(
            ticker="0700", name="Tencent", pool="持仓池", price=344.0,
            price_time="2026-12-22 15:30", price_source="Yahoo Finance",
            target=427.21, target_source="watchlist", intrinsic=534.01,
            irr=0.1492, required_buffer=0.2, distance_pct=-19.5, mos_pct=35.6,
            status="buy", flag="✅ 可买", note="",
            shares=300.0, avg_cost=345.67, next_add_price=330.0,
            next_add_triggered=False,
        )
        plain = pc.table([row], show_holdings=False)
        self.assertNotIn("持仓股数", plain)
        self.assertNotIn("HK$330.00", plain)
        held = pc.table([row], show_holdings=True)
        self.assertIn("持仓股数", held)
        self.assertIn("| 300 |", held)
        self.assertIn("HK$345.67", held)
        self.assertIn("HK$330.00", held)

    def test_load_holdings_from_ledger(self) -> None:
        holdings = pc.load_holdings()
        self.assertIn("0700", holdings)
        self.assertEqual(holdings["0700"]["shares"], 300.0)
        self.assertAlmostEqual(holdings["0700"]["avg_cost"], 345.67, places=2)
        self.assertIn("ONON", holdings)

    def test_holding_next_add_from_records(self) -> None:
        self.assertEqual(pc.holding_next_add("0700", 344.4), 330.0)
        self.assertEqual(pc.holding_next_add("ONON", 28.5), 26.0)

    def test_valuation_buy_prefers_policy(self) -> None:
        valuation = {"buy_price": 10.0, "policy": {"buy_price": 12.0}}
        self.assertEqual(pc.valuation_buy(valuation), 12.0)
        self.assertEqual(pc.valuation_buy({"buy_price": 10.0}), 10.0)
        self.assertIsNone(pc.valuation_buy({}))


if __name__ == "__main__":
    unittest.main()


class ReportLinkTest(unittest.TestCase):
    """Ticker cells must link to the newest full research report."""

    def test_latest_report_prefers_main_report_over_review(self) -> None:
        report = pc.latest_research_report("PDD")
        self.assertIsNotNone(report)
        self.assertEqual(report.name, "2026-12-11-研究报告.md")

    def test_latest_report_picks_highest_revision(self) -> None:
        self.assertEqual(pc.latest_research_report("NFLX").name, "2026-12-14-研究报告-v1.1.md")
        self.assertEqual(pc.latest_research_report("BRK").name, "2026-12-12-研究报告-v1.2.md")
        self.assertEqual(pc.latest_research_report("GOOGL").name, "2026-12-11-研究报告-v1.2.md")

    def test_latest_report_skips_companion_frameworks(self) -> None:
        self.assertEqual(pc.latest_research_report("ONON").name, "2026-12-13-研究报告.md")
        self.assertEqual(pc.latest_research_report("DECK").name, "2026-12-13-研究报告.md")

    def test_latest_report_for_new_tickers(self) -> None:
        self.assertEqual(pc.latest_research_report("TCOM").name, "2026-12-21-研究报告.md")
        self.assertEqual(pc.latest_research_report("SRAD").name, "2026-12-21-研究报告.md")

    def test_unknown_ticker_has_no_report(self) -> None:
        self.assertIsNone(pc.latest_research_report("NOTATICKER"))
        self.assertIsNone(pc.report_href("NOTATICKER"))

    def test_report_href_uses_html_and_prefix(self) -> None:
        self.assertEqual(
            pc.report_href("TCOM"),
            "../research/TCOM/2026-12-21-研究报告.html",
        )
        self.assertEqual(
            pc.report_href("TCOM", link_prefix="../../"),
            "../../research/TCOM/2026-12-21-研究报告.html",
        )

    def test_ticker_cell_links_and_falls_back(self) -> None:
        cell = pc.ticker_cell("TCOM")
        self.assertEqual(cell, "**[TCOM](../research/TCOM/2026-12-21-研究报告.html)**")
        self.assertEqual(pc.ticker_cell("ZZZZ", bold=False), "ZZZZ")

    def test_render_markdown_rewrites_prefix(self) -> None:
        rows = pc.build_rows(refresh=False)
        root_text = pc.render_markdown(rows, "2026-12-22 00:00", "2026-12-22")
        archive_text = pc.render_markdown(
            rows, "2026-12-22 00:00", "2026-12-22", link_prefix="../../"
        )
        self.assertIn("(../research/TCOM/", root_text)
        self.assertIn("(../../research/TCOM/", archive_text)
        self.assertNotIn("(../../research/TCOM/", root_text)
