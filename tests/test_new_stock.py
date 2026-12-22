"""Tests for the new-stock scaffolding script.

The scaffold writes into a temporary root, so the real workspace is never
touched. The research-note template is copied from the real repo for fidelity.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import new_stock as ns  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
WATCHLIST_HEADER = ns.WATCHLIST_FIELDS


def real_watchlist_header() -> list[str]:
    with open(REPO_ROOT / "watchlist" / "watchlist.csv", encoding="utf-8") as fh:
        import csv

        return list(csv.DictReader(fh).fieldnames or [])


class NewStockTest(unittest.TestCase):
    def setUp(self) -> None:
        self.workdir = Path(tempfile.mkdtemp(prefix="im-newstock-")).resolve()
        watchlist_dir = self.workdir / "watchlist"
        watchlist_dir.mkdir()
        (watchlist_dir / "watchlist.csv").write_text(
            ",".join(WATCHLIST_HEADER) + "\n", encoding="utf-8"
        )
        # Copy the real research-note template for the placeholder-replacement test.
        template_dir = self.workdir / "docs" / "templates"
        template_dir.mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / "docs" / "templates" / "research-note.md",
            template_dir / "research-note.md",
        )

    def tearDown(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)

    def test_scaffold_creates_all_pieces(self) -> None:
        summary = ns.scaffold(
            self.workdir, "GOOGL", "Alphabet Inc.", "美股", "互联网广告/云计算", date="2026-12-11"
        )
        self.assertEqual(summary["ticker"], "GOOGL")
        # watchlist row appended
        rows = ns.load_watchlist(self.workdir / "watchlist" / "watchlist.csv")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ticker"], "GOOGL")
        self.assertEqual(rows[0]["pool"], "观察池")
        self.assertEqual(rows[0]["date_added"], "2026-12-11")
        # config skeleton
        config = (self.workdir / "configs" / "GOOGL.json")
        self.assertTrue(config.exists())
        import json

        data = json.loads(config.read_text(encoding="utf-8"))
        self.assertEqual(data["ticker"], "GOOGL")
        self.assertEqual(len(data["scenarios"]), 3)
        self.assertEqual([s["name"] for s in data["scenarios"]], ["bear", "base", "bull"])
        # research dir + note from template
        note = self.workdir / "research" / "GOOGL" / "2026-12-11-研究笔记.md"
        self.assertTrue(note.exists())
        text = note.read_text(encoding="utf-8")
        self.assertIn("Alphabet Inc.", text)
        self.assertIn("研究日期", text)
        self.assertNotIn("`TICKER`", text)
        self.assertIn("](../../docs/templates/entry-report.md)", text)
        self.assertNotIn("](entry-report.md)", text)

    def test_rejects_existing_ticker(self) -> None:
        ns.scaffold(self.workdir, "GOOGL", "Alphabet Inc.", date="2026-12-11")
        with self.assertRaises(SystemExit):
            ns.scaffold(self.workdir, "googl", "Alphabet Inc.", date="2026-12-11")

    def test_rejects_invalid_ticker(self) -> None:
        with self.assertRaises(SystemExit):
            ns.scaffold(self.workdir, "BAD TICKER!", "X", date="2026-12-11")

    def test_matches_real_watchlist_header(self) -> None:
        self.assertEqual(WATCHLIST_HEADER, real_watchlist_header())


if __name__ == "__main__":
    unittest.main()


class WatchlistIntegrityTest(unittest.TestCase):
    """Guard against silently dropping a watchlist row during rewrites."""

    def setUp(self) -> None:
        import csv
        from pathlib import Path

        path = Path(__file__).resolve().parents[1] / "watchlist" / "watchlist.csv"
        with open(path, encoding="utf-8", newline="") as fh:
            self.rows = list(csv.reader(fh))

    def test_field_count_is_uniform(self) -> None:
        widths = {len(row) for row in self.rows}
        self.assertEqual(widths, {20}, f"watchlist rows have ragged widths: {widths}")

    def test_tickers_are_unique_and_complete(self) -> None:
        tickers = [row[0] for row in self.rows[1:]]
        self.assertEqual(len(tickers), len(set(tickers)), f"duplicate tickers: {tickers}")
        expected = {
            "GOOGL", "AMZN", "NFLX", "TEM", "PDD", "ZTS", "CRCL", "BRK",
            "0700", "625", "ONON", "DECK", "ALC", "EWBC", "PEP", "TCOM", "SRAD",
            "SPCX", "TSLA",
        }
        self.assertEqual(set(tickers), expected, f"missing/extra tickers: {set(tickers) ^ expected}")

    def test_no_blank_rows(self) -> None:
        self.assertFalse([row for row in self.rows[1:] if not any(cell.strip() for cell in row)])
