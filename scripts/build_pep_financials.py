#!/usr/bin/env python3
"""Build the PepsiCo (PEP) financial table from SEC XBRL facts + 8-K releases.

PepsiCo reports on a 52/53-week fiscal year ending in late December
(FY2025 ended 2025-12-27; Q3 2026 ended 2026-09-05), so the generic
``build_financials.py`` calendar-year assumptions do not fit. This script
uses the actual fiscal period ends and transcribes the core (non-GAAP)
figures from the quarterly 8-K exhibits, which are not in companyfacts.

TTM = FY2025 + 9M2026 - 9M2025. The DCF's ``operating_income`` is the
normalized/core EBIT (PepsiCo "core operating profit"), while reported GAAP
operating profit is kept separately so impairment charges stay visible.

Outputs: research/PEP/data/financials.csv and summary.json (USD).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from investment_memo.sec import annual_series, instant_series, load_companyfacts

ROOT = Path(__file__).resolve().parents[1]
M = 1_000_000
TAXONOMY = "us-gaap"

FISCAL_YEARS = [
    "2016-12-31",
    "2017-12-30",
    "2018-12-29",
    "2019-12-28",
    "2020-12-26",
    "2021-12-25",
    "2022-12-31",
    "2023-12-30",
    "2024-12-28",
    "2025-12-27",
]

# --- 2026 / 2025 9M flows, transcribed from the 10-Q and 8-K releases --------
# Source: PEP Q3 2026 10-Q (0000077476-26-000048), Q3 2026 8-K exhibit 99.1
# (0000077476-26-000050), Q4 2025 8-K exhibit 99.1 (0000077476-26-000009).
NINE_M_2026_M = {
    "revenue": 68_898,
    "operating_income": 11_496,
    "core_operating_income": 11_394,
    "net_income": 8_356,
    "core_net_income": 8_419,  # core EPS $6.15 x 1,369m diluted shares
    "cfo": 7_950,
    "capex": 2_182,
    "da": 2_531,
    "sbc": 240,
    "dividends": 5_935,
    "buybacks": 739,
}
NINE_M_2025_M = {
    "revenue": 64_582,
    "operating_income": 7_941,
    "core_operating_income": 10_837,
    "net_income": 5_700,
    "core_net_income": 8_073,  # core EPS $5.88 x 1,373m diluted shares
    "cfo": 5_468,
    "capex": 2_499,
    "da": 2_315,
    "sbc": 207,
    "dividends": 5_692,
    "buybacks": 752,
}
FY2025_CORE_M = {
    "core_operating_income": 14_912,  # 9M 10,837 + Q4 4,075
    "core_net_income": 11_176,  # core EPS $8.14 x 1,373m diluted shares
    "core_eps": 8.14,
    "reported_operating_income": 11_498,
    "impairment_of_intangibles": 1_993,
}

LATEST_BALANCE_M = {
    # Condensed consolidated balance sheet, 2026-09-05 (Q3 2026 10-Q).
    "equity": 22_292,
    "cash": 10_675,
    "short_term_investments": 488,
    "debt": 51_881,  # short-term debt obligations 9,223 + long-term debt 42,658
    "minority_interest": 195,
    "equity_method_investments": 2_215,
    "goodwill": 18_884,
    "intangibles": 15_142,  # amortizable 1,165 + indefinite-lived 13,977
    "lease_liabilities_estimate": 3_950,  # FY2025 3,846, grown ~2.7%; Q3 not tagged
}
SHARES = 1_362_741_092  # common shares outstanding, 2026-10-01 (Q3 10-Q cover)
DILUTED_SHARES = 1_369_000_000  # Q3 2026 weighted-average diluted shares
NON_OPERATING_ASSETS = LATEST_BALANCE_M["equity_method_investments"] * M * 0.75

FACTS = load_companyfacts(ROOT / "data" / "raw" / "PEP-companyfacts.json")


def _annual(tag: str, end: str) -> float | None:
    entry = annual_series(FACTS, [tag], taxonomy=TAXONOMY).get(end)
    return entry["val"] if entry else None


def _instant(tag: str, end: str) -> float | None:
    entry = instant_series(FACTS, [tag], taxonomy=TAXONOMY).get(end)
    return entry["val"] if entry else None


def _first_instant(tags: list[str], end: str) -> float | None:
    for tag in tags:
        values = instant_series(FACTS, [tag], taxonomy=TAXONOMY).get(end)
        if values:
            return values["val"]
    return None


def build_annual_row(end: str) -> dict:
    revenue = _annual("Revenues", end)
    gross_profit = _annual("GrossProfit", end)
    operating_income = _annual("OperatingIncomeLoss", end)
    net_income = _annual("NetIncomeLoss", end)
    cfo = _annual("NetCashProvidedByUsedInOperatingActivities", end)
    capex = _annual("PaymentsToAcquireProductiveAssets", end)
    da = _annual("DepreciationDepletionAndAmortization", end)
    sbc = _annual("ShareBasedCompensation", end)
    equity = _instant("StockholdersEquity", end)
    cash = _instant("CashAndCashEquivalentsAtCarryingValue", end)
    securities = _instant("ShortTermInvestments", end)
    # Balance-sheet total debt = current debt obligations (commercial paper +
    # current maturities) + non-current long-term debt. ``LongTermDebt`` alone
    # excludes commercial paper and understates leverage.
    short_term = _instant("ShortTermBorrowings", end) or 0.0
    long_term = _instant("LongTermDebtNoncurrent", end)
    if long_term is None:
        long_term = _first_instant(
            ["LongTermDebtAndCapitalLeaseObligations", "LongTermDebt"], end
        ) or 0.0
    debt = short_term + long_term
    leases = _instant("OperatingLeaseLiability", end) or 0.0
    goodwill = _instant("Goodwill", end)
    intangibles = (_instant("IndefiniteLivedIntangibleAssetsExcludingGoodwill", end) or 0.0) + (
        _instant("IntangibleAssetsNetExcludingGoodwill", end) or 0.0
    )
    core = FY2025_CORE_M if end == "2025-12-27" else {}
    return {
        "period": f"FY{end[:4]}",
        "period_end": end,
        "revenue": revenue,
        "revenue_growth": None,
        "gross_profit": gross_profit,
        "gross_margin": gross_profit / revenue if gross_profit and revenue else None,
        "operating_income": operating_income,
        "operating_margin": operating_income / revenue if operating_income and revenue else None,
        "core_operating_income": core.get("core_operating_income", 0) * M or None,
        "core_operating_margin": (
            core["core_operating_income"] * M / revenue
            if core.get("core_operating_income") and revenue
            else None
        ),
        "net_income": net_income,
        "net_margin": net_income / revenue if net_income and revenue else None,
        "core_net_income": core.get("core_net_income", 0) * M or None,
        "core_eps": core.get("core_eps"),
        "cfo": cfo,
        "capex": capex,
        "fcf": (cfo - capex) if cfo is not None and capex is not None else None,
        "fcf_margin": (
            (cfo - capex) / revenue if cfo is not None and capex is not None and revenue else None
        ),
        "da": da,
        "sbc": sbc,
        "equity": equity,
        "cash_and_securities": ((cash or 0.0) + (securities or 0.0))
        if cash is not None or securities is not None
        else None,
        "total_debt": debt,
        "lease_liabilities": leases,
        "goodwill": goodwill,
        "intangibles": intangibles,
        "equity_method_investments": _instant("EquityMethodInvestments", end) or 0.0,
        "dividends_paid": _annual("PaymentsOfDividends", end),
        "buybacks": _annual("PaymentsForRepurchaseOfCommonStock", end),
    }


def build_ttm_row(fy_row: dict) -> dict:
    def ttm(key: str, scale: int = M) -> float:
        return fy_row[key] + NINE_M_2026_M[key] * scale - NINE_M_2025_M[key] * scale

    revenue = ttm("revenue")
    operating_income = ttm("operating_income")
    core_operating_income = (
        FY2025_CORE_M["core_operating_income"]
        + NINE_M_2026_M["core_operating_income"]
        - NINE_M_2025_M["core_operating_income"]
    ) * M
    net_income = ttm("net_income")
    core_net_income = (
        FY2025_CORE_M["core_net_income"]
        + NINE_M_2026_M["core_net_income"]
        - NINE_M_2025_M["core_net_income"]
    ) * M
    gross_profit = 53216 * M  # FY2025 50,859 + 9M2026 37,596 - 9M2025 35,239
    cfo = ttm("cfo")
    capex = ttm("capex")
    da = ttm("da")
    sbc = ttm("sbc")
    return {
        "period": "TTM_2026Q3",
        "period_end": "2026-09-05",
        "revenue": revenue,
        "revenue_growth": None,
        "gross_profit": gross_profit,
        "gross_margin": gross_profit / revenue if gross_profit and revenue else None,
        "operating_income": operating_income,
        "operating_margin": operating_income / revenue,
        # ``operating_income`` in summary.json is core EBIT for the DCF; this
        # row keeps the GAAP figure and the core figure side by side.
        "core_operating_income": core_operating_income,
        "core_operating_margin": core_operating_income / revenue,
        "net_income": net_income,
        "net_margin": net_income / revenue,
        "core_net_income": core_net_income,
        "core_eps": core_net_income / DILUTED_SHARES,
        "cfo": cfo,
        "capex": capex,
        "fcf": cfo - capex,
        "fcf_margin": (cfo - capex) / revenue,
        "da": da,
        "sbc": sbc,
        "equity": LATEST_BALANCE_M["equity"] * M,
        "cash_and_securities": (
            LATEST_BALANCE_M["cash"] + LATEST_BALANCE_M["short_term_investments"]
        )
        * M,
        "total_debt": LATEST_BALANCE_M["debt"] * M,
        "lease_liabilities": LATEST_BALANCE_M["lease_liabilities_estimate"] * M,
        "goodwill": LATEST_BALANCE_M["goodwill"] * M,
        "intangibles": LATEST_BALANCE_M["intangibles"] * M,
        "equity_method_investments": LATEST_BALANCE_M["equity_method_investments"] * M,
        "dividends_paid": (
            fy_row["dividends_paid"]
            + NINE_M_2026_M["dividends"] * M
            - NINE_M_2025_M["dividends"] * M
        ),
        "buybacks": (
            fy_row["buybacks"]
            + NINE_M_2026_M["buybacks"] * M
            - NINE_M_2025_M["buybacks"] * M
        ),
    }


def main() -> None:
    rows = [build_annual_row(end) for end in FISCAL_YEARS]
    previous_revenue = None
    for row in rows:
        if row["revenue"] and previous_revenue:
            row["revenue_growth"] = row["revenue"] / previous_revenue - 1.0
        if row["revenue"]:
            previous_revenue = row["revenue"]
    ttm = build_ttm_row(rows[-1])

    output_dir = ROOT / "research" / "PEP" / "data"
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / "financials.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        for row in [*rows, ttm]:
            writer.writerow(
                {
                    key: (
                        ""
                        if value is None
                        else round(value) if isinstance(value, float) and abs(value) >= 1e5
                        else round(value, 8) if isinstance(value, float)
                        else value
                    )
                    for key, value in row.items()
                }
            )

    cash_and_securities = ttm["cash_and_securities"]
    net_debt = ttm["total_debt"] + ttm["lease_liabilities"] - cash_and_securities
    summary = {
        "ticker": "PEP",
        "company": "PepsiCo, Inc.",
        "cik": "0000077476",
        "as_of": "2026-09-05",
        "source": (
            "SEC XBRL company facts (FY2016-FY2025 10-K) + Q3 2026 10-Q + "
            "Q1/Q2/Q3 2026 and Q4 2025 8-K earnings exhibits"
        ),
        "ttm": {
            "revenue": ttm["revenue"],
            # DCF uses core EBIT; reported GAAP operating profit is shown below.
            "operating_income": ttm["core_operating_income"],
            "reported_operating_income": ttm["operating_income"],
            "core_operating_income": ttm["core_operating_income"],
            "net_income": ttm["net_income"],
            "core_net_income": ttm["core_net_income"],
            "core_eps": ttm["core_eps"],
            "cfo": ttm["cfo"],
            "capex": ttm["capex"],
            "fcf": ttm["fcf"],
            "da": ttm["da"],
            "sbc": ttm["sbc"],
            "dividends_paid": ttm["dividends_paid"],
            "buybacks": ttm["buybacks"],
        },
        "latest_balance": {
            "equity": ttm["equity"],
            "cash": LATEST_BALANCE_M["cash"] * M,
            "securities": LATEST_BALANCE_M["short_term_investments"] * M,
            "debt": ttm["total_debt"],
            "operating_leases": ttm["lease_liabilities"],
            "cash_and_securities": cash_and_securities,
            "net_debt": net_debt,
            "net_debt_including_leases": net_debt,
            "net_debt_excluding_leases": net_debt - ttm["lease_liabilities"],
            "minority_interest": LATEST_BALANCE_M["minority_interest"] * M,
            "equity_method_investments": LATEST_BALANCE_M["equity_method_investments"] * M,
        },
        "non_operating_assets": NON_OPERATING_ASSETS,
        "shares": SHARES,
        "diluted_shares": DILUTED_SHARES,
        "ytd_revenue_growth": NINE_M_2026_M["revenue"] / NINE_M_2025_M["revenue"] - 1.0,
        "ytd_organic_revenue_growth": 0.027,
        "revenue_cagr_fy2016_fy2025": (rows[-1]["revenue"] / rows[0]["revenue"]) ** (1 / 9) - 1.0,
        "normalization": (
            "ttm.operating_income is core operating profit (company non-GAAP), which "
            "excludes mark-to-market, restructuring, acquisition/divestiture charges and "
            "the $1,993m Rockstar/Be & Cheery impairment; reported GAAP operating profit "
            "is shown separately. Core net income is derived from core EPS x diluted shares."
        ),
        "data_note": (
            "PepsiCo's fiscal year ends on the last Saturday of December (FY2025 = "
            "2025-12-27, Q3 2026 = 2026-09-05); TTM = FY2025 + 9M2026 - 9M2025. "
            "9M 2026 core figures are from the Q3 2026 8-K exhibit 99.1; 9M 2025 core "
            "figures from the same exhibit's prior-year columns. The Q3 2026 balance "
            "sheet does not tag operating lease liabilities separately; the $3.95B "
            "figure is FY2025 $3.846B grown 2.7%, flagged as an estimate."
        ),
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"PEP: wrote {output_dir}/financials.csv and summary.json")
    print(
        f"  TTM revenue ${ttm['revenue']/1e9:.2f}B, core EBIT "
        f"${ttm['core_operating_income']/1e9:.2f}B, core net income "
        f"${ttm['core_net_income']/1e9:.2f}B, FCF ${ttm['fcf']/1e9:.2f}B, "
        f"net debt ${net_debt/1e9:.2f}B"
    )


if __name__ == "__main__":
    main()
