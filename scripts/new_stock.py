#!/usr/bin/env python3
"""Scaffold a new covered stock in one command.

Creates:
  * a watchlist row (pool = 观察池) in watchlist/watchlist.csv
  * a valuation skeleton configs/{ticker}.json (company fields must be filled)
  * research/{ticker}/data/ and an initial research note from the template

Usage:
    python scripts/new_stock.py --ticker GOOGL --name "Alphabet Inc." \\
        --market 美股 --industry "互联网广告/云计算" [--cik 0001652044]

``--cik`` is optional: the script tries to look it up from SEC's public
company list; if the lookup fails it prints a warning and you can pass
``--cik`` later. Filling in ``configs/{ticker}.json`` is required before
running the valuation.

The script is importable so tests can scaffold into a temporary root:

    from scripts.new_stock import scaffold
    scaffold(root, "GOOGL", "Alphabet Inc.", "美股", "互联网广告/云计算")
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEC_USER_AGENT = os.environ.get(
    "SEC_USER_AGENT", "Investment Memo research contact@example.com"
)
SEC_COMPANIES_URL = "https://www.sec.gov/files/company_tickers.json"

TICKER_PATTERN = re.compile(r"[A-Z0-9]{1,6}(\.(HK|N|O))?")

WATCHLIST_FIELDS = [
    "ticker",
    "name",
    "market",
    "industry",
    "pool",
    "one_line_thesis",
    "moat_type",
    "moat_trend",
    "date_added",
    "score",
    "deep_score",
    "intrinsic_low",
    "intrinsic_high",
    "buy_price_low",
    "buy_price_high",
    "last_review",
    "next_review",
    "thesis_status",
    "owner",
    "notes",
]


def today() -> str:
    return datetime.date.today().isoformat()


def lookup_cik(ticker: str) -> str | None:
    """Try to resolve the 10-digit SEC CIK for a ticker."""
    try:
        request = urllib.request.Request(SEC_COMPANIES_URL, headers={"User-Agent": SEC_USER_AGENT})
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except Exception as exc:  # network or parse failure -> non-fatal
        print(f"  ! CIK 自动查询失败（{exc}）；可稍后用 --cik 指定")
        return None
    for entry in data.values():
        if entry.get("ticker", "").upper() == ticker.upper():
            return f"{int(entry['cik_str']):010d}"
    print(f"  ! SEC 公司清单中未找到 {ticker}；可稍后用 --cik 指定")
    return None


def load_watchlist(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def write_watchlist_row(path: Path, ticker: str, name: str, market: str, industry: str, date: str) -> None:
    row = {
        "ticker": ticker,
        "name": name,
        "market": market,
        "industry": industry,
        "pool": "观察池",
        "one_line_thesis": "",
        "moat_type": "",
        "moat_trend": "待验证",
        "date_added": date,
        "score": "",
        "deep_score": "",
        "intrinsic_low": "-",
        "intrinsic_high": "-",
        "buy_price_low": "-",
        "buy_price_high": "-",
        "last_review": date,
        "next_review": "",
        "thesis_status": "待验证",
        "owner": "",
        "notes": "",
    }
    with open(path, "a", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=WATCHLIST_FIELDS)
        writer.writerow(row)


def write_config_skeleton(path: Path, ticker: str, name: str, date: str) -> None:
    zero = [0.0] * 10
    config = {
        "ticker": ticker,
        "company": name,
        "as_of": date,
        "price": 0.0,
        "price_source": "待填写（例如：Yahoo Finance chart API）",
        "shares": 0.0,
        "base_revenue": 0.0,
        "net_debt": 0.0,
        "non_operating_assets": 0.0,
        "minority_interest": 0,
        "discount_rate": 0.085,
        "terminal_growth": 0.03,
        "policy": {
            "predictability": "medium",
            "capital_profile": "long_term",
            "note": "待研究后填写：very_high/high/medium/low × permanent/long_term/redeemable",
        },
        "tax_rate": 0.21,
        "nwc_pct_incremental_revenue": 0.04,
        "scenarios": [
            {
                "name": "bear",
                "revenue_growth": zero,
                "ebit_margin": zero,
                "da_pct_revenue": zero,
                "capex_pct_revenue": zero,
                "rationale": "待填写：竞争加剧、份额流失等可发生的坏情况",
            },
            {
                "name": "base",
                "revenue_growth": zero,
                "ebit_margin": zero,
                "da_pct_revenue": zero,
                "capex_pct_revenue": zero,
                "rationale": "待填写：竞争优势延续、增长与利润率温和收敛",
            },
            {
                "name": "bull",
                "revenue_growth": zero,
                "ebit_margin": zero,
                "da_pct_revenue": zero,
                "capex_pct_revenue": zero,
                "rationale": "待填写：份额提升、新品成功、利润率改善",
            },
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_research_note(
    note_path: Path,
    template_path: Path,
    ticker: str,
    name: str,
    market: str,
    industry: str,
    date: str,
) -> None:
    text = template_path.read_text(encoding="utf-8")
    replacements = {
        "`TICKER`": ticker,
        "`公司名称`": name,
        "`A股 / 港股 / 美股`": market,
        "`行业`": industry,
        "`YYYY-MM-DD`": date,
    }
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    # Research notes live two levels below root; fix the template's sibling link.
    text = text.replace("](entry-report.md)", "](../../docs/templates/entry-report.md)")
    note_path.write_text(text, encoding="utf-8")


def scaffold(
    root: Path,
    ticker: str,
    name: str,
    market: str = "美股",
    industry: str = "",
    cik: str | None = None,
    date: str | None = None,
    template_path: Path | None = None,
) -> dict:
    """Create the watchlist row, config skeleton and research directory.

    Raises SystemExit if the ticker already exists anywhere in the workspace.
    Returns a summary dict of created paths.
    """
    ticker = ticker.upper().strip()
    if not TICKER_PATTERN.fullmatch(ticker):
        raise SystemExit(
            f"无效代码：{ticker}。支持 1-6 位字母/数字，可选后缀 .HK/.N/.O。"
        )
    date = date or today()

    watchlist_csv = root / "watchlist" / "watchlist.csv"
    if not watchlist_csv.exists():
        raise SystemExit(f"未找到 {watchlist_csv}，请在工作区根目录运行本脚本")
    existing = load_watchlist(watchlist_csv)
    if any(row["ticker"].upper() == ticker for row in existing):
        raise SystemExit(f"{ticker} 已存在于 watchlist，请勿重复登记")

    research_dir = root / "research" / ticker
    if research_dir.exists():
        raise SystemExit(f"{research_dir} 已存在，请勿重复创建")
    config_path = root / "configs" / f"{ticker}.json"
    if config_path.exists():
        raise SystemExit(f"{config_path} 已存在")

    if not cik:
        cik = lookup_cik(ticker)

    write_watchlist_row(watchlist_csv, ticker, name, market, industry, date)
    write_config_skeleton(config_path, ticker, name, date)
    (research_dir / "data").mkdir(parents=True)

    default_template = root / "docs" / "templates" / "research-note.md"
    template = template_path or default_template
    if not template.exists():
        raise SystemExit(f"研究笔记模板不存在：{template}")
    note_path = research_dir / f"{date}-研究笔记.md"
    write_research_note(note_path, template, ticker, name, market, industry, date)

    return {
        "ticker": ticker,
        "date": date,
        "cik": cik,
        "watchlist": str(watchlist_csv.relative_to(root)),
        "config": str(config_path.relative_to(root)),
        "research": str(research_dir.relative_to(root)),
        "research_note": str(note_path.relative_to(root)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ticker", required=True, help="股票代码，如 GOOGL / 600519 / 0700.HK")
    parser.add_argument("--name", required=True, help="公司名称")
    parser.add_argument("--market", default="美股", help="市场：A股 / 港股 / 美股（默认 美股）")
    parser.add_argument("--industry", default="", help="行业")
    parser.add_argument("--cik", default=None, help="SEC CIK（10 位，可选；缺省自动查询）")
    args = parser.parse_args()

    summary = scaffold(ROOT, args.ticker, args.name, args.market, args.industry, args.cik)
    ticker = summary["ticker"]
    print(f"已登记 {ticker}（{args.name}）：")
    for key, value in summary.items():
        if key != "ticker":
            print(f"  {key}: {value}")
    print()
    print("下一步：")
    print(f"  1. 编辑 configs/{ticker}.json：填 price/shares/base_revenue/net_debt/非经营性资产，")
    print("     以及三情景的增长率、利润率、资本开支假设（当前为占位值，直接运行会失败）")
    if summary["cik"]:
        print(f"  2. 下载数据：python scripts/fetch_data.py {ticker}  （CIK {summary['cik']}）")
    else:
        print(f"  2. 下载数据：python scripts/fetch_data.py {ticker} --cik <10位CIK>")
    print(f"  3. 重建财务表：python scripts/build_financials.py {ticker}")
    print(f"  4. 运行估值：python scripts/run_valuation.py configs/{ticker}.json")
    print(f"  5. 完成研究后写报告并生成 HTML：python scripts/render_reports.py")


if __name__ == "__main__":
    main()
