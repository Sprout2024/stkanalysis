#!/usr/bin/env python3
"""Build the SpaceX (SPCX) annual/TTM financial table from SEC filings.

SpaceX listed on 2026-06-12.  The FY2023–FY2025 audited statements and the
Q1 2026 interim statements are in the 424B4 prospectus; Q2/Q3 2026 are in the
2026-09-30 10-Q.  The companyfacts XBRL feed only carries a short history, so
the annual rows below are transcribed from the prospectus (USD millions) and
cross-checked against the 10-Q.  TTM = FY2025 + 9M 2026 - 9M 2025.

Usage:
    python scripts/build_spacex_financials.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "research" / "SPCX" / "data"

# USD millions.  Source: 424B4 (FY2023-FY2025, Q1 2026) and 2026Q3 10-Q.
ANNUAL = [
    {
        "period": "FY2023", "period_end": "2023-12-31",
        "revenue": 10387, "revenue_growth": None,
        "operating_income": -3505, "net_income": -4628,
        "cfo": 4520, "capex": 4415, "da": 2635, "sbc": 679,
    },
    {
        "period": "FY2024", "period_end": "2024-12-31",
        "revenue": 14015, "revenue_growth": 0.3493,
        "operating_income": 466, "net_income": 791,
        "cfo": 5776, "capex": 11163, "da": 3824, "sbc": 784,
        "equity": 4863,
    },
    {
        "period": "FY2025", "period_end": "2025-12-31",
        "revenue": 18674, "revenue_growth": 0.3324,
        "operating_income": -2589, "net_income": -4937,
        "cfo": 6785, "capex": 20737, "da": 6701, "sbc": 1947,
        "equity": 2573, "cash_and_securities": 24747,
        "total_debt": 22049, "finance_leases": 1237,
    },
]

TTM = {
    "period": "TTM_2026Q3", "period_end": "2026-09-30",
    "revenue": 32043, "revenue_growth": None,
    "operating_income": -668, "net_income": -2760,
    "cfo": 15762, "capex": 54960, "da": 10851, "sbc": 4736,
    "equity": 176768, "cash_and_securities": 89855,
    "total_debt": 38006, "finance_leases": 983,
}


def enrich(row: dict) -> dict:
    revenue = row["revenue"]
    row["operating_margin"] = row["operating_income"] / revenue
    row["net_margin"] = row["net_income"] / revenue
    row["fcf"] = row["cfo"] - row["capex"]
    row["fcf_margin"] = row["fcf"] / revenue if row["fcf"] is not None else None
    return row


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = [enrich(dict(row)) for row in ANNUAL + [TTM]]
    fields = [
        "period", "period_end", "revenue", "revenue_growth", "operating_income",
        "operating_margin", "net_income", "net_margin", "cfo", "capex", "fcf",
        "fcf_margin", "da", "sbc", "equity", "cash_and_securities", "total_debt",
        "finance_leases",
    ]
    with open(OUT / "financials.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("" if row.get(key) is None else row.get(key, "")) for key in fields})

    latest = rows[-1]
    summary = {
        "ticker": "SPCX",
        "company": "Space Exploration Technologies Corp.",
        "cik": "0001181412",
        "as_of": "2026-09-30",
        "source": "424B4 (FY2023-FY2025, Q1 2026) + 2026Q3 10-Q; TTM = FY2025 + 9M26 - 9M25",
        "ttm": {
            "revenue": latest["revenue"] * 1e6,
            "operating_income": latest["operating_income"] * 1e6,
            "net_income": latest["net_income"] * 1e6,
            "cfo": latest["cfo"] * 1e6,
            "capex": latest["capex"] * 1e6,
            "da": latest["da"] * 1e6,
            "sbc": latest["sbc"] * 1e6,
            "fcf": latest["fcf"] * 1e6,
        },
        "latest_balance": {
            "equity": latest["equity"] * 1e6,
            "cash": 51294 * 1e6,
            "securities": 38561 * 1e6,
            "debt": latest["total_debt"] * 1e6,
            "finance_leases": latest["finance_leases"] * 1e6,
            "cash_and_securities": latest["cash_and_securities"] * 1e6,
            "net_debt": (latest["total_debt"] + latest["finance_leases"] - latest["cash_and_securities"]) * 1e6,
        },
        "non_operating_assets": 0,
        "ytd_revenue_growth": 27083 / 13714 - 1.0,
        "revenue_cagr_fy2023_fy2025": (18674 / 10387) ** 0.5 - 1.0,
        "fcf_margin": latest["fcf"] / latest["revenue"],
        "operating_margin": latest["operating_margin"],
    }
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"SPCX: wrote {OUT/'financials.csv'} and summary.json")


if __name__ == "__main__":
    main()
