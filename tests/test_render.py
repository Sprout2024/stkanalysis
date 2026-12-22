"""Tests for the Markdown-to-HTML report renderer.

The renderer imports the optional ``markdown`` package; tests skip when it is
not installed so the suite stays green in minimal environments.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import markdown  # noqa: F401
    HAS_MARKDOWN = True
except ImportError:
    HAS_MARKDOWN = False

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import render_reports as rr  # noqa: E402


SAMPLE_ENTRY = """# `示例公司`（TEST）建仓评估报告

| 项目 | 内容 |
|---|---|
| 报告版本 | v1.0 |
| 报告日期 | 2026-12-11 |
| 报告状态 | 草案 / 待复核 |
| 股票代码 | TEST |
| 股票池 | 研究池 |

---

## 1. 摘要与结论

| 情景 | 每股内在价值 |
|---|---:|
| 悲观 | $10 |
| 中性 | $20 |

> 本报告为内部研究记录，不构成投资建议。
"""

SAMPLE_RESEARCH = """# 示例公司（TEST）研究报告

> 数据截止：2026-09-30 ｜ 报告日期：2026-12-11 ｜ 状态：待复核

**一句话结论**：示例。
"""


@unittest.skipUnless(HAS_MARKDOWN, "markdown package not installed")
class RenderReportsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.workdir = Path(tempfile.mkdtemp(prefix="im-test-")).resolve()
        self.old_globals = (rr.ROOT, rr.REPORTS_DIR, rr.RESEARCH_DIR, rr.POSITIONS_DIR)

    def tearDown(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)
        rr.ROOT, rr.REPORTS_DIR, rr.RESEARCH_DIR, rr.POSITIONS_DIR = self.old_globals

    def _install(self) -> None:
        reports_dir = self.workdir / "reports"
        research_dir = self.workdir / "research" / "TEST"
        reports_dir.mkdir(parents=True)
        research_dir.mkdir(parents=True)
        (reports_dir / "TEST-20261211-建仓评估报告.md").write_text(SAMPLE_ENTRY, encoding="utf-8")
        (research_dir / "2026-12-11-研究报告.md").write_text(SAMPLE_RESEARCH, encoding="utf-8")
        rr.ROOT = self.workdir
        rr.REPORTS_DIR = reports_dir
        rr.RESEARCH_DIR = research_dir
        rr.POSITIONS_DIR = self.workdir / "positions"

    def test_find_sources_discovers_all_reports(self) -> None:
        self._install()
        sources = rr.find_sources()
        self.assertEqual(len(sources), 2)
        kinds = sorted(item.kind for item in sources)
        self.assertEqual(kinds, ["建仓评估报告", "研究报告"])
        entry = [item for item in sources if item.kind == "建仓评估报告"][0]
        self.assertEqual(entry.ticker, "TEST")
        self.assertEqual(entry.pool, "研究池")
        self.assertEqual(entry.meta.get("报告状态"), "草案 / 待复核")

    def test_render_report_produces_html(self) -> None:
        self._install()
        source = rr.find_sources()[0]
        output = rr.render_report(
            source,
            {str(source.path.relative_to(rr.ROOT)): str(source.output.relative_to(rr.ROOT))},
            "2026-12-11 00:00",
        )
        self.assertIn("<!DOCTYPE html>", output)
        self.assertIn("<h1>示例公司（TEST）建仓评估报告</h1>", output)
        self.assertIn("<table>", output)
        self.assertIn("class=\"toc\"", output)
        self.assertIn("class=\"badge draft\"", output)
        self.assertIn("代码 TEST", output)
        self.assertIn("股票池 研究池", output)
        self.assertIn("window.print()", output)

    def test_rewrite_md_links(self) -> None:
        self._install()
        text = "参见 [研究报告](../research/TEST/2026-12-11-研究报告.md) 与 [外部](https://example.com)。"
        source = rr.find_sources()[0]
        output_map = {
            "reports/TEST-20261211-建仓评估报告.md": "reports/TEST-20261211-建仓评估报告.html",
            "research/TEST/2026-12-11-研究报告.md": "research/TEST/2026-12-11-研究报告.html",
        }
        rewritten = rr.rewrite_md_links(text, source.path, output_map)
        self.assertIn("../research/TEST/2026-12-11-研究报告.html", rewritten)
        self.assertIn("https://example.com", rewritten)
        self.assertNotIn("研究报告.md)", rewritten)

    def test_status_badge_classification(self) -> None:
        self.assertEqual(rr.status_badge("已通过"), ("approved", "已通过"))
        self.assertEqual(rr.status_badge("已否决"), ("rejected", "已否决"))
        self.assertEqual(rr.status_badge("已复核（已执行）"), ("approved", "已复核（已执行）"))
        self.assertEqual(rr.status_badge("草案 / 待复核"), ("draft", "草案 / 待复核"))


if __name__ == "__main__":
    unittest.main()
