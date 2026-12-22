#!/usr/bin/env python3
"""Render Markdown research and entry reports to standalone HTML.

Every ``.md`` file under ``reports/``, ``research/{ticker}/`` and
``positions/{ticker}/`` is treated as a report source. Running this script after writing or updating a report produces:

    reports/{name}.html
    research/{ticker}/{name}.html
    reports/index.html

The Markdown file remains the source of truth; HTML is the reading/printing
format. New reports are discovered automatically, so future reports are
included by the same command.
"""

from __future__ import annotations

import argparse
import html
import os
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

try:
    import markdown
except ImportError as exc:  # pragma: no cover - environment dependent
    raise SystemExit(
        "The 'markdown' package is required. Run `pip install -e .` "
        "(or `pip install markdown`) first."
    ) from exc

ROOT = Path(__file__).resolve().parents[1]
REPORTS_DIR = ROOT / "reports"
RESEARCH_DIR = ROOT / "research"
POSITIONS_DIR = ROOT / "positions"


REPORT_CSS = r"""
:root {
  --ink: #1b2430;
  --muted: #5d6b7a;
  --line: #d9e1ea;
  --soft: #f4f7fa;
  --paper: #ffffff;
  --accent: #164b78;
  --accent-soft: #e8f0f7;
  --warning: #8a5a00;
  --warning-bg: #fff6df;
  --danger: #9b2c2c;
  --danger-bg: #fdecec;
  --success: #1f6b45;
  --success-bg: #e8f5ee;
}

* { box-sizing: border-box; }

html { scroll-behavior: smooth; }

body {
  margin: 0;
  background: #edf1f5;
  color: var(--ink);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "Noto Sans SC",
    "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  font-size: 16px;
  line-height: 1.75;
  -webkit-font-smoothing: antialiased;
  text-rendering: optimizeLegibility;
}

.page {
  width: min(1080px, calc(100% - 32px));
  margin: 24px auto;
  padding: 44px 56px 36px;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: 0 18px 50px rgba(25, 45, 70, 0.08);
}

.report-header {
  border-bottom: 3px solid var(--accent);
  padding-bottom: 22px;
  margin-bottom: 26px;
}

.eyebrow {
  color: var(--accent);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.16em;
  text-transform: uppercase;
  margin-bottom: 8px;
}

h1 {
  font-size: clamp(26px, 4vw, 38px);
  line-height: 1.25;
  margin: 0 0 14px;
  letter-spacing: -0.02em;
}

h2 {
  font-size: 24px;
  line-height: 1.35;
  margin: 42px 0 14px;
  padding-bottom: 8px;
  border-bottom: 1px solid var(--line);
  color: var(--accent);
}

h3 {
  font-size: 19px;
  line-height: 1.4;
  margin: 28px 0 10px;
}

h4 {
  font-size: 16px;
  margin: 22px 0 8px;
}

p { margin: 10px 0; }

a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }

.meta {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-top: 4px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 10px;
  border-radius: 999px;
  background: var(--soft);
  border: 1px solid var(--line);
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.6;
}

.badge {
  padding: 3px 10px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 700;
  line-height: 1.6;
  background: var(--warning-bg);
  color: var(--warning);
  border: 1px solid #f0d99a;
}
.badge.approved { background: var(--success-bg); color: var(--success); border-color: #b7dfc7; }
.badge.rejected { background: var(--danger-bg); color: var(--danger); border-color: #efc0c0; }

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 18px;
}

button, .button {
  appearance: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 8px 14px;
  border-radius: 8px;
  border: 1px solid var(--accent);
  background: var(--accent);
  color: #fff;
  font: inherit;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
}
button:hover, .button:hover { background: #0f3b60; text-decoration: none; }
.button.secondary {
  background: #fff;
  color: var(--accent);
}
.button.secondary:hover { background: var(--accent-soft); }

.toc {
  margin: 26px 0 34px;
  padding: 18px 20px;
  background: var(--soft);
  border: 1px solid var(--line);
  border-radius: 12px;
}
.toc-title {
  font-size: 13px;
  font-weight: 700;
  color: var(--accent);
  letter-spacing: 0.08em;
  margin-bottom: 8px;
}
.toc ul { margin: 0; padding-left: 18px; }
.toc > ul { columns: 2; column-gap: 34px; }
.toc li { margin: 2px 0; font-size: 14px; break-inside: avoid; }
.toc ul ul { margin-top: 2px; }
.toc a { color: var(--muted); }
.toc a:hover { color: var(--accent); }

main > p:first-of-type { font-size: 17px; }

blockquote {
  margin: 18px 0;
  padding: 12px 18px;
  border-left: 4px solid var(--accent);
  background: var(--accent-soft);
  color: #2a4055;
}
blockquote p { margin: 4px 0; }

ul, ol { padding-left: 26px; }
li { margin: 4px 0; }

.table-wrap {
  width: 100%;
  overflow-x: auto;
  margin: 16px 0 22px;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 0;
  font-size: 14px;
  line-height: 1.55;
  display: table;
}
th, td {
  border: 1px solid var(--line);
  padding: 9px 11px;
  vertical-align: top;
}
th {
  background: var(--soft);
  color: #294056;
  font-weight: 700;
  text-align: left;
}
tr:nth-child(even) td { background: #fbfcfd; }
td[style*="text-align: right"], th[style*="text-align: right"] { text-align: right; }
td[style*="text-align: center"], th[style*="text-align: center"] { text-align: center; }

code {
  font-family: "SFMono-Regular", Consolas, "Liberation Mono", Menlo, monospace;
  font-size: 0.9em;
  background: #f1f4f8;
  border: 1px solid #e3e9f0;
  border-radius: 5px;
  padding: 1px 5px;
}

pre {
  background: #0f1b28;
  color: #e6edf5;
  padding: 16px 18px;
  border-radius: 10px;
  overflow-x: auto;
  line-height: 1.55;
}
pre code { background: none; border: 0; color: inherit; padding: 0; }

hr {
  border: 0;
  border-top: 1px solid var(--line);
  margin: 34px 0;
}

.check {
  display: inline-block;
  width: 1.35em;
  color: var(--muted);
  font-weight: 700;
}
.check-on { color: var(--success); }

.report-footer {
  margin-top: 44px;
  padding-top: 16px;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 12.5px;
}
.report-footer p { margin: 4px 0; }

.index-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 16px;
  margin: 22px 0 30px;
}
.report-card {
  border: 1px solid var(--line);
  border-radius: 12px;
  padding: 18px;
  background: #fff;
  transition: box-shadow 0.15s ease, transform 0.15s ease;
}
.report-card:hover {
  box-shadow: 0 8px 24px rgba(25, 45, 70, 0.10);
  transform: translateY(-1px);
}
.report-card .kind { color: var(--accent); font-size: 12px; font-weight: 700; letter-spacing: 0.08em; }
.report-card h3 { margin: 6px 0 8px; font-size: 18px; }
.report-card p { color: var(--muted); font-size: 13px; margin: 4px 0; }
.report-card a { font-weight: 600; }

.timeline-note {
  color: var(--muted);
  font-size: 13px;
  margin-top: -8px;
}

@media (max-width: 760px) {
  .page { margin: 0; width: 100%; border-radius: 0; padding: 28px 20px; }
  .toc > ul { columns: 1; }
  h2 { margin-top: 34px; }
  table { font-size: 12.5px; }
  th, td { padding: 7px 8px; }
}

/* 打印版：缩小字号、收紧间距，优先保证 A4 页数与可读性 */
@page { size: A4; margin: 11mm 12mm 12mm; }

@media print {
  html, body {
    background: #fff !important;
    color: #111;
    font-size: 10pt;
    line-height: 1.42;
    -webkit-print-color-adjust: exact;
    print-color-adjust: exact;
  }
  .page {
    box-shadow: none;
    border: 0;
    margin: 0;
    width: 100%;
    max-width: none;
    padding: 0;
  }
  .no-print, .actions, button { display: none !important; }

  .report-header {
    border-bottom-width: 2px;
    padding-bottom: 7px;
    margin-bottom: 11px;
  }
  .eyebrow { font-size: 7.5pt; margin-bottom: 3px; letter-spacing: 0.12em; }
  h1 { font-size: 19pt; line-height: 1.18; margin: 0 0 6px; }
  h2 { font-size: 13pt; line-height: 1.22; margin: 14px 0 5px; padding-bottom: 3px; }
  h3 { font-size: 11pt; line-height: 1.25; margin: 10px 0 4px; }
  h4 { font-size: 10pt; line-height: 1.3; margin: 8px 0 3px; }
  p { margin: 3px 0; orphans: 2; widows: 2; }
  main > p:first-of-type { font-size: 10pt; }

  .meta { gap: 4px; margin-top: 2px; }
  .chip, .badge { font-size: 7.5pt; padding: 1px 6px; line-height: 1.3; }

  .toc {
    margin: 7px 0 10px;
    padding: 5px 8px;
    border-radius: 6px;
  }
  .toc-title { font-size: 8pt; margin-bottom: 3px; }
  .toc > ul { columns: 3; column-gap: 16px; }
  .toc li { font-size: 8.5pt; margin: 0; line-height: 1.3; }

  blockquote {
    margin: 6px 0;
    padding: 5px 8px;
    border-left-width: 3px;
  }
  blockquote p { margin: 2px 0; }

  ul, ol { padding-left: 16px; margin: 3px 0 5px; }
  li { margin: 1px 0; line-height: 1.35; }

  .table-wrap { margin: 5px 0 8px; overflow: visible; }
  table { font-size: 8.2pt; line-height: 1.22; break-inside: auto; }
  thead { display: table-header-group; }
  tr { break-inside: avoid; }
  th, td { padding: 2px 4px; }
  th { font-size: 8pt; }
  td, th { word-break: break-word; }

  code { font-size: 8pt; padding: 0 2px; }
  pre {
    font-size: 8pt;
    line-height: 1.28;
    padding: 6px 8px;
    margin: 5px 0 8px;
    break-inside: avoid;
  }

  hr { margin: 10px 0; }
  .report-footer { margin-top: 14px; padding-top: 6px; font-size: 7.5pt; }

  h2, h3, h4 { break-after: avoid; }
  pre, blockquote { break-inside: avoid; }
  a { color: inherit; text-decoration: none; }
}
"""


@dataclass
class ReportSource:
    path: Path
    output: Path
    title: str
    kind: str
    meta: dict[str, str] = field(default_factory=dict)

    @property
    def relative_source(self) -> str:
        return str(self.path.relative_to(ROOT))

    @property
    def ticker(self) -> str:
        if "股票代码" in self.meta:
            return self.meta["股票代码"]
        match = re.search(r"[（(]([A-Z]{2,6})[）)]", self.title)
        if match:
            return match.group(1)
        if (
            self.kind == "研究报告"
            and self.path.parent != RESEARCH_DIR
            and self.path.parent.parent == RESEARCH_DIR
        ):
            return self.path.parent.name
        return ""

    @property
    def pool(self) -> str:
        if "股票池" in self.meta:
            return self.meta["股票池"]
        action = self.meta.get("建议动作", "")
        match = re.search(r"(研究池|观察池|持仓池|放弃池)", action)
        return match.group(1) if match else ""


def find_sources() -> list[ReportSource]:
    candidates: list[Path] = []
    candidates.extend(REPORTS_DIR.rglob("*.md"))
    candidates.extend(RESEARCH_DIR.rglob("*.md"))
    candidates.extend(POSITIONS_DIR.rglob("*.md"))

    sources: list[ReportSource] = []
    for path in candidates:
        if path.name in {"README.md", "index.md"}:
            continue
        if "data" in path.parts:
            continue
        relative = path.relative_to(ROOT)
        if relative.parts[0] == "reports":
            kind = "建仓评估报告"
        elif relative.parts[0] == "research":
            kind = "研究报告"
        elif relative.parts[0] == "positions":
            kind = "建仓记录"
        else:
            continue
        title, meta = extract_title_and_meta(path)
        sources.append(
            ReportSource(
                path=path,
                output=path.with_suffix(".html"),
                title=title,
                kind=kind,
                meta=meta,
            )
        )
    return sorted(sources, key=lambda item: (item.kind, item.title))


def extract_title_and_meta(path: Path) -> tuple[str, dict[str, str]]:
    text = path.read_text(encoding="utf-8")
    title = path.stem
    for line in text.splitlines():
        if line.startswith("# "):
            title = line[2:].strip().replace("`", "")
            break

    meta: dict[str, str] = {}
    for line in text.splitlines()[:60]:
        if not line.strip().startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if len(cells) != 2:
            continue
        key, value = cells
        if not key or key in {"项目", "---"} or set(value) <= {"-", ":"}:
            continue
        if key not in meta:
            meta[key] = value

    # Research reports encode date/status in the opening blockquote.
    for line in text.splitlines()[:8]:
        date_match = re.search(r"报告日期[：:]\s*(\d{4}-\d{2}-\d{2})", line)
        if date_match:
            meta.setdefault("报告日期", date_match.group(1))
        status_match = re.search(r"状态[：:]\s*([^｜|\n]+)", line)
        if status_match:
            meta.setdefault("报告状态", status_match.group(1).strip())
    return title, meta


def rewrite_md_links(text: str, source: Path, output_map: dict[str, str]) -> str:
    """Point relative Markdown report links at their HTML counterparts."""

    def replace(match: re.Match[str]) -> str:
        raw = match.group(1)
        if raw.startswith(("http://", "https://", "#", "mailto:")):
            return match.group(0)
        path_part, _, anchor = raw.partition("#")
        if not path_part.endswith(".md"):
            return match.group(0)
        target = (source.parent / path_part).resolve()
        try:
            relative_target = str(target.relative_to(ROOT))
        except ValueError:
            return match.group(0)
        if relative_target not in output_map:
            return match.group(0)
        new_path = os.path.relpath(ROOT / output_map[relative_target], source.parent)
        if anchor:
            new_path += f"#{anchor}"
        return f"]({new_path})"

    return re.sub(r"\]\(([^)]+)\)", replace, text)


def postprocess(html_text: str) -> str:
    # Bare URLs in appendix tables should be clickable.
    html_text = re.sub(
        r"<td>\s*(https?://[^<\s]+)\s*</td>",
        lambda match: (
            f'<td><a href="{match.group(1)}" target="_blank" '
            f'rel="noopener noreferrer">{match.group(1)}</a></td>'
        ),
        html_text,
    )
    html_text = re.sub(
        r'<a href="(https?://[^"]+)"(?![^>]*target=)',
        r'<a href="\1" target="_blank" rel="noopener noreferrer"',
        html_text,
    )
    html_text = re.sub(
        r"<li>\[x\]\s*", '<li><span class="check check-on">✓</span> ', html_text, flags=re.I
    )
    html_text = re.sub(
        r"<li>\[ \]\s*", '<li><span class="check">☐</span> ', html_text
    )
    return html_text


def status_badge(status: str) -> tuple[str, str]:
    if "已通过" in status or "已复核" in status:
        return "approved", status
    if "否决" in status or "放弃" in status:
        return "rejected", status
    return "draft", status or "待复核"


def render_report(
    report: ReportSource, output_map: dict[str, str], generated_at: str
) -> str:
    text = report.path.read_text(encoding="utf-8")
    text = rewrite_md_links(text, report.path, output_map)
    text = re.sub(r"^# .*\n?", "", text, count=1)  # title moves into the page header

    md = markdown.Markdown(
        extensions=["tables", "sane_lists", "toc", "fenced_code", "attr_list"],
        extension_configs={"toc": {"toc_depth": "2-2"}},
    )
    body = postprocess(md.convert(text))
    body = re.sub(
        r"(<table>.*?</table>)",
        r'<div class="table-wrap">\1</div>',
        body,
        flags=re.S,
    )
    toc = f'<nav class="toc no-print"><div class="toc-title">目录</div>{md.toc}</nav>' if md.toc else ""

    badge_class, status = status_badge(report.meta.get("报告状态", "待复核"))
    chips = []
    if report.ticker:
        chips.append(f'<span class="chip">代码 {html.escape(report.ticker)}</span>')
    if report.pool:
        chips.append(f'<span class="chip">股票池 {html.escape(report.pool)}</span>')
    for key in ("报告日期", "研究员", "市场 / 行业"):
        value = report.meta.get(key)
        if value:
            chips.append(
                f'<span class="chip">{html.escape(key)} {html.escape(value)}</span>'
            )
    if not any("报告日期" in chip for chip in chips):
        chips.append(f'<span class="chip">生成 {html.escape(generated_at)}</span>')

    index_link = os.path.relpath(REPORTS_DIR / "index.html", report.path.parent)
    title = html.escape(report.title)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="Investment Memo report renderer">
<title>{title} · Investment Memo</title>
<style>{REPORT_CSS}</style>
</head>
<body>
<div class="page">
  <header class="report-header">
    <div class="eyebrow">Investment Memo · {html.escape(report.kind)}</div>
    <h1>{title}</h1>
    <div class="meta">
      <span class="badge {badge_class}">{html.escape(status)}</span>
      {''.join(chips)}
    </div>
    <div class="actions no-print">
      <button type="button" onclick="window.print()">打印 / 保存 PDF</button>
      <a class="button secondary" href="{html.escape(index_link)}">报告索引</a>
    </div>
  </header>
  {toc}
  <main>
{body}
  </main>
  <footer class="report-footer">
    <p>本报告由 Markdown 源文件自动渲染生成，源文件：<code>{html.escape(report.relative_source)}</code>。</p>
    <p>数据与估值有明确截止日；报告不构成投资建议。生成时间：{html.escape(generated_at)}。</p>
  </footer>
</div>
</body>
</html>
"""


def render_index(reports: list[ReportSource], generated_at: str) -> str:
    index_source = REPORTS_DIR / "index.html"
    sections: list[str] = []
    for kind in ("建仓记录", "建仓评估报告", "研究报告"):
        group = [item for item in reports if item.kind == kind]
        if not group:
            continue
        cards: list[str] = []
        for report in group:
            href = os.path.relpath(report.output, index_source.parent)
            status = report.meta.get("报告状态", "待复核")
            badge_class, status_label = status_badge(status)
            ticker = report.ticker
            date = report.meta.get("报告日期", "")
            detail = " · ".join(part for part in (ticker, report.pool, date) if part)
            cards.append(
                f"""<article class="report-card">
  <div class="kind">{html.escape(kind)}</div>
  <h3><a href="{html.escape(href)}">{html.escape(report.title)}</a></h3>
  <p>{html.escape(detail) if detail else html.escape(report.relative_source)}</p>
  <p><span class="badge {badge_class}">{html.escape(status_label)}</span></p>
</article>"""
            )
        sections.append(
            f"""<h2>{html.escape(kind)}</h2>
<div class="index-grid">
{''.join(cards)}
</div>"""
        )

    price_check = ROOT / "watchlist" / "price-check.html"
    price_section = ""
    if price_check.exists():
        price_section = f"""
<h2>观察工具</h2>
<div class="index-grid">
  <article class="report-card">
    <div class="kind">价格观察清单</div>
    <h3><a href="../watchlist/price-check.html">价格对比清单（最新）</a></h3>
    <p>每周价格对比；距买入价 ≤10% 的标的单独标记。</p>
    <p><span class="badge draft">自动更新</span></p>
  </article>
</div>
"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="Investment Memo report renderer">
<title>报告索引 · Investment Memo</title>
<style>{REPORT_CSS}</style>
</head>
<body>
<div class="page index-page">
  <header class="report-header">
    <div class="eyebrow">Investment Memo · Report Index</div>
    <h1>报告索引</h1>
    <p class="timeline-note">按 Markdown 源文件自动生成；新增或更新报告后运行 <code>scripts/render_reports.py</code> 即可刷新本页。</p>
  </header>
  <main>
{price_section}
{''.join(sections)}
    <h2>使用说明</h2>
    <p>HTML 是阅读与打印格式，Markdown 是编辑格式。每份报告的 HTML 与 Markdown 源文件位于同一目录。报告结论不构成投资建议。</p>
  </main>
  <footer class="report-footer">
    <p>生成时间：{html.escape(generated_at)}。共 {len(reports)} 份报告。</p>
  </footer>
</div>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quiet", action="store_true", help="only print the summary")
    args = parser.parse_args()

    reports = find_sources()
    if not reports:
        raise SystemExit("No report sources found under reports/ or research/.")

    output_map = {
        str(report.path.relative_to(ROOT)): str(report.output.relative_to(ROOT))
        for report in reports
    }
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")
    for report in reports:
        html_text = render_report(report, output_map, generated_at)
        report.output.write_text(html_text, encoding="utf-8")
        if not args.quiet:
            print(f"rendered {report.relative_source} -> {report.output.relative_to(ROOT)}")

    index_html = render_index(reports, generated_at)
    index_path = REPORTS_DIR / "index.html"
    index_path.write_text(index_html, encoding="utf-8")
    print(f"rendered index -> {index_path.relative_to(ROOT)} ({len(reports)} reports)")


if __name__ == "__main__":
    main()
