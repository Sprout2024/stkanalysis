#!/usr/bin/env python3
"""Fetch raw SEC company facts and Yahoo Finance price history.

Usage:
    python scripts/fetch_data.py GOOGL AMZN
    python scripts/fetch_data.py --ticker MSFT --cik 0000789019

Known tickers use the preset CIK/Yahoo mapping. For a new ticker use
``--ticker`` with ``--cik`` (10-digit, required) and optional ``--yahoo``.

Set SEC_USER_AGENT to a real contact string before relying on the SEC endpoint.
Raw files are written to data/raw/ (ignored by git): a 10-year monthly
series (valuation price anchor) and a 1-year daily series (52-week range).
"""

from __future__ import annotations

import argparse
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

TICKERS = {
    "GOOGL": {"cik": "0001652044", "yahoo": "GOOGL"},
    "AMZN": {"cik": "0001018724", "yahoo": "AMZN"},
    "CRCL": {"cik": "0001876042", "yahoo": "CRCL"},
    "BRK": {"cik": "0001067983", "yahoo": "BRK-B"},
    "ALC": {"cik": "0001167379", "yahoo": "ALC"},
    "EWBC": {"cik": "0001069157", "yahoo": "EWBC"},
    "PEP": {"cik": "0000077476", "yahoo": "PEP"},
    "TCOM": {"cik": "0001269238", "yahoo": "TCOM"},
    "SPCX": {"cik": "0001181412", "yahoo": "SPCX"},
    "TSLA": {"cik": "0001318605", "yahoo": "TSLA"},
}

SEC_TEMPLATE = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
YAHOO_TEMPLATE = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=10y&interval=1mo"
)
YAHOO_DAILY_TEMPLATE = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=1y&interval=1d"
)


def download(url: str, destination: Path, headers: dict[str, str]) -> None:
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = response.read()
    destination.write_bytes(payload)
    print(f"  {destination.relative_to(ROOT)} ({len(payload):,} bytes)")


def resolve_tickers(args) -> list[dict]:
    """Build a list of ``{ticker, cik, yahoo}`` specs from CLI args."""
    if args.ticker:
        ticker = args.ticker.upper().strip()
        cik = args.cik
        if not cik and ticker in TICKERS:
            cik = TICKERS[ticker]["cik"]
        if not cik:
            raise SystemExit(f"缺少 CIK：python scripts/fetch_data.py --ticker {ticker} --cik <10位CIK>")
        yahoo = args.yahoo or ticker
        return [{"ticker": ticker, "cik": cik, "yahoo": yahoo}]
    specs = []
    for ticker in args.tickers:
        if ticker not in TICKERS:
            raise SystemExit(
                f"{ticker} 不在预置清单中；请用 --ticker --cik 指定："
                f"python scripts/fetch_data.py --ticker {ticker} --cik <10位CIK>"
            )
        spec = dict(TICKERS[ticker])
        spec["ticker"] = ticker
        specs.append(spec)
    return specs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tickers", nargs="*", help="预置清单中的代码（GOOGL / AMZN）")
    parser.add_argument("--ticker", default=None, help="任意新代码，配合 --cik 使用")
    parser.add_argument("--cik", default=None, help="SEC CIK（10 位，补零，如 0000789019）")
    parser.add_argument("--yahoo", default=None, help="Yahoo 行情代码，默认等于 --ticker")
    args = parser.parse_args()
    if not args.tickers and not args.ticker:
        raise SystemExit("请提供代码：python scripts/fetch_data.py GOOGL 或 --ticker MSFT --cik ...")

    raw_dir = ROOT / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    sec_agent = os.environ.get(
        "SEC_USER_AGENT", "Investment Memo research contact@example.com"
    )
    sec_headers = {"User-Agent": sec_agent}
    yahoo_headers = {"User-Agent": "Mozilla/5.0"}

    for spec in resolve_tickers(args):
        ticker = spec["ticker"]
        print(f"{ticker} (CIK {spec['cik']}): fetching SEC company facts and prices")
        download(
            SEC_TEMPLATE.format(cik=spec["cik"]),
            raw_dir / f"{ticker}-companyfacts.json",
            sec_headers,
        )
        download(
            YAHOO_TEMPLATE.format(symbol=spec["yahoo"]),
            raw_dir / f"{ticker}-prices.json",
            yahoo_headers,
        )
        # Daily bars are used for 52-week high/low; monthly closes are the
        # valuation anchor and are cheaper to store/parse.
        download(
            YAHOO_DAILY_TEMPLATE.format(symbol=spec["yahoo"]),
            raw_dir / f"{ticker}-prices-daily.json",
            yahoo_headers,
        )


if __name__ == "__main__":
    main()
