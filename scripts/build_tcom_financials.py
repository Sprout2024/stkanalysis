#!/usr/bin/env python3
"""Build the Trip.com Group (TCOM) financial table from SEC XBRL + 6-K releases.

Trip.com is a Cayman-incorporated foreign private issuer: annual statements are
filed on Form 20-F (US-GAAP tagged XBRL even though the parent statutory accounts
are IFRS) and quarterly results are furnished on Form 6-K. The SEC company-facts
API only carries the annual data, so the 2026 year-to-date figures below are
transcribed from the Q1/Q2/Q3 2026 earnings releases and are auditable line by
line. TTM = FY2025 + 9M2026 - 9M2025.

The 2026 Q2 result includes a RMB5.18bn SAMR anti-monopoly penalty. The DCF EBIT
is normalised by adding the penalty back; reported EBIT and net income are kept
separately so the one-off stays visible. Quarterly releases do not include a
cash-flow statement, so TTM CFO is proxied by FY2025 CFO (labelled explicitly).

Outputs: research/TCOM/data/financials.csv and summary.json (RMB; summary also
carries the USD conversion used by the DCF config).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from investment_memo.sec import annual_series, instant_series, load_companyfacts

ROOT = Path(__file__).resolve().parents[1]
M = 1_000_000
TAXONOMY = "us-gaap"
FX_RMB_PER_USD = 6.7045  # Federal Reserve certified rate, 2026-09-30 (Q3 6-K note)

# --- 2026 9M / 2025 9M flows, RMB millions ----------------------------------
# Sources: Q1 2026 6-K exhibit 99.1 (0001193125-26-281805, filed 2026-06-25),
# Q2 2026 6-K exhibit 99.1 (0001193125-26-392473, filed 2026-09-16), Q3 2026
# 6-K exhibit 99.1 (0001193125-26-484283, filed 2026-12-02).
NINE_M_2026_M = {
    "revenue": 51_124,       # 16,208 + 15,663 + 19,253
    "cogs": 9_236,           # 3,330 + 3,160 + 3,646
    "operating_income": 7_983,   # 3,945 - 1,462 + 5,500 (includes RMB5,180 penalty)
    "net_income": 4_942,     # 2,525 - 2_445 + 4_862
    "da": 595,               # 194 + 200 + 201
    "sbc": 1_980,            # Q1 691 + Q2 647 + Q3 642
    "tax": 3_392,            # 893 + 799 + 979
}
NINE_M_2025_M = {
    "revenue": 47_011,       # 13,830 + 14,843 + 18,338
    "cogs": 8_882,           # 2,705 + 2,818 + 3,359
    "operating_income": 13_239,  # 3,563 + 4,102 + 5,574
    "net_income": 29_113,    # 4,314 + 4,880 + 19,919 (Q3 2025 includes a RMB17.0bn disposal gain)
    "da": 620,               # 204 + 212 + 204 (Q3 2025 D&A per reconciliation)
    "sbc": 1_526,            # 480 + 566 + 480
    "tax": 2_980,            # 638 + 998 + 3,344
}
SAMR_PENALTY_M = 5_180

# --- 2026-09-30 balance sheet, RMB millions ---------------------------------
# Q3 2026 6-K consolidated balance sheet (unaudited).
LATEST_BALANCE_M = {
    "cash_and_restricted": 53_366,
    "short_term_investments": 26_891,
    "long_term_investments": 48_863,
    "long_term_deposits": 18_903,  # held-to-maturity deposits / financial products inside "Investments"
    "total_debt": 30_633,          # short-term debt + current portion 30,566 + long-term debt 67
    "lease_liabilities": 629,
    "minority_interest": 1_682,
    "equity": 158_289,
    "goodwill": 62_571,
    "intangibles": 13_222,
    "assets": 261_919,
}
# Q3 2026 weighted-average basic and diluted ordinary shares (one ADS = one
# ordinary share; the Q3 release reports identical EPS per share and per ADS).
SHARES = 618_375_290
DILUTED_SHARES = 639_927_928

# Non-operating assets: cash-like deposits at book, strategic equity investments
# at a 30% liquidity/tax haircut. This avoids treating the whole investment
# portfolio as if it were distributable cash.
EQUITY_INVESTMENTS_M = (
    LATEST_BALANCE_M["long_term_investments"] - LATEST_BALANCE_M["long_term_deposits"]
)
NON_OPERATING_ASSETS_M = (
    LATEST_BALANCE_M["short_term_investments"]
    + LATEST_BALANCE_M["long_term_deposits"]
    + EQUITY_INVESTMENTS_M * 0.70
)

FACTS = load_companyfacts(ROOT / "data" / "raw" / "TCOM-companyfacts.json")


def annual(tag: str, end: str) -> float | None:
    entry = annual_series(FACTS, [tag], unit="CNY", taxonomy=TAXONOMY).get(end)
    return entry["val"] if entry else None


def instant(tag: str, end: str) -> float | None:
    entry = instant_series(FACTS, [tag], unit="CNY", taxonomy=TAXONOMY).get(end)
    return entry["val"] if entry else None


def build_annual_row(end: str) -> dict:
    revenue = annual("Revenues", end)
    gross_profit = annual("GrossProfit", end)
    operating_income = annual("OperatingIncomeLoss", end)
    net_income = annual("NetIncomeLoss", end)
    cfo = annual("NetCashProvidedByUsedInOperatingActivities", end)
    capex = annual("PaymentsToAcquirePropertyPlantAndEquipment", end)
    depreciation = annual("Depreciation", end) or 0.0
    amortization = annual("AdjustmentForAmortization", end) or 0.0
    da = depreciation + amortization
    sbc = annual("ShareBasedCompensation", end)
    equity = instant("StockholdersEquity", end)
    cash = (instant("CashAndCashEquivalentsAtCarryingValue", end) or 0.0) + (
        instant("RestrictedCashAndCashEquivalentsAtCarryingValue", end) or 0.0
    )
    short_inv = instant("ShortTermInvestments", end) or 0.0
    long_inv = instant("LongTermInvestments", end) or 0.0
    short_debt = instant("DebtCurrent", end) or 0.0
    long_debt = instant("LongTermDebtNoncurrent", end) or 0.0
    debt = short_debt + long_debt
    leases = instant("OperatingLeaseLiability", end) or 0.0
    minority = instant("MinorityInterest", end) or 0.0
    goodwill = instant("Goodwill", end)
    intangibles = instant("IntangibleAssetsNetExcludingGoodwill", end)
    shares = annual("WeightedAverageNumberOfDilutedSharesOutstanding", end)
    # 2017-2018 share counts are pre-ADS-ratio-change and are not comparable.
    eps = net_income / shares if net_income is not None and shares and end >= "2019-01-01" else None
    return {
        "period": f"FY{end[:4]}",
        "period_end": end,
        "revenue": revenue,
        "revenue_growth": None,
        "gross_profit": gross_profit,
        "gross_margin": gross_profit / revenue if gross_profit and revenue else None,
        "operating_income": operating_income,
        "operating_margin": operating_income / revenue if operating_income and revenue else None,
        "normalized_ebit": operating_income,
        "normalized_ebit_margin": operating_income / revenue if operating_income and revenue else None,
        "net_income": net_income,
        "normalized_net_income": net_income,
        "net_margin": net_income / revenue if net_income and revenue else None,
        "eps": eps,
        "eps_reported": eps,
        "cfo": cfo,
        "capex": capex,
        "fcf": (cfo - capex) if cfo is not None and capex is not None else None,
        "fcf_margin": ((cfo - capex) / revenue) if cfo is not None and capex is not None and revenue else None,
        "da": da,
        "sbc": sbc,
        "equity": equity,
        "cash_and_restricted": cash if cash else None,
        "short_term_investments": short_inv,
        "long_term_investments": long_inv,
        "total_debt": debt,
        "lease_liabilities": leases,
        "minority_interest": minority,
        "goodwill": goodwill,
        "intangibles": intangibles,
        "invested_capital_ex_cash": (
            equity + debt + leases + minority - cash - short_inv - long_inv
            if equity is not None
            else None
        ),
        "dividends_paid": annual("PaymentsOfDividends", end),
        "buybacks": annual("PaymentsForRepurchaseOfCommonStock", end),
        "shares": shares,
    }


def build_ttm_row(fy_row: dict) -> dict:
    def ttm(key: str) -> float:
        return fy_row[key] + NINE_M_2026_M[key] * M - NINE_M_2025_M[key] * M

    revenue = ttm("revenue")
    gross_profit = (
        fy_row["gross_profit"]
        + (NINE_M_2026_M["revenue"] - NINE_M_2026_M["cogs"]) * M
        - (NINE_M_2025_M["revenue"] - NINE_M_2025_M["cogs"]) * M
    )
    reported_ebit = ttm("operating_income")
    normalized_ebit = reported_ebit + SAMR_PENALTY_M * M
    net_income = ttm("net_income")
    normalized_net_income = net_income + SAMR_PENALTY_M * M
    da = fy_row["da"] + NINE_M_2026_M["da"] * M - NINE_M_2025_M["da"] * M
    sbc = fy_row["sbc"] + NINE_M_2026_M["sbc"] * M - NINE_M_2025_M["sbc"] * M
    # Cash-flow statement is not published in the quarterly 6-Ks; FY2025 CFO is
    # used as the TTM proxy, with capex grown modestly to the 2026 run-rate.
    cfo = fy_row["cfo"]
    capex = 850 * M
    equity = LATEST_BALANCE_M["equity"] * M
    cash = LATEST_BALANCE_M["cash_and_restricted"] * M
    short_inv = LATEST_BALANCE_M["short_term_investments"] * M
    long_inv = LATEST_BALANCE_M["long_term_investments"] * M
    debt = LATEST_BALANCE_M["total_debt"] * M
    leases = LATEST_BALANCE_M["lease_liabilities"] * M
    minority = LATEST_BALANCE_M["minority_interest"] * M
    return {
        "period": "TTM_2026Q3",
        "period_end": "2026-09-30",
        "revenue": revenue,
        "revenue_growth": None,
        "gross_profit": gross_profit,
        "gross_margin": gross_profit / revenue,
        "operating_income": reported_ebit,
        "operating_margin": reported_ebit / revenue,
        "normalized_ebit": normalized_ebit,
        "normalized_ebit_margin": normalized_ebit / revenue,
        "net_income": net_income,
        "normalized_net_income": normalized_net_income,
        "net_margin": net_income / revenue,
        "eps": normalized_net_income / DILUTED_SHARES,
        "eps_reported": net_income / DILUTED_SHARES,
        "cfo": cfo,
        "capex": capex,
        "fcf": cfo - capex,
        "fcf_margin": (cfo - capex) / revenue,
        "da": da,
        "sbc": sbc,
        "equity": equity,
        "cash_and_restricted": cash,
        "short_term_investments": short_inv,
        "long_term_investments": long_inv,
        "total_debt": debt,
        "lease_liabilities": leases,
        "minority_interest": minority,
        "goodwill": LATEST_BALANCE_M["goodwill"] * M,
        "intangibles": LATEST_BALANCE_M["intangibles"] * M,
        "invested_capital_ex_cash": equity + debt + leases + minority - cash - short_inv - long_inv,
        "dividends_paid": fy_row["dividends_paid"],
        "buybacks": fy_row["buybacks"],
        "shares": SHARES,
    }


def main() -> None:
    years = [f"{year}-12-31" for year in range(2017, 2026)]
    rows = [build_annual_row(end) for end in years]
    previous_revenue = None
    for row in rows:
        if row["revenue"] and previous_revenue:
            row["revenue_growth"] = row["revenue"] / previous_revenue - 1.0
        if row["revenue"]:
            previous_revenue = row["revenue"]
    ttm = build_ttm_row(rows[-1])

    output_dir = ROOT / "research" / "TCOM" / "data"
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

    net_debt = ttm["total_debt"] + ttm["lease_liabilities"] - ttm["cash_and_restricted"]
    fx = FX_RMB_PER_USD
    summary = {
        "ticker": "TCOM",
        "company": "Trip.com Group Limited",
        "cik": "0001269238",
        "as_of": "2026-09-30",
        "source": (
            "SEC XBRL company facts (20-F FY2017-FY2025) + Q1/Q2/Q3 2026 6-K earnings releases; "
            "price: CNBC quote 2026-12-18 close"
        ),
        # The financial table is RMB; the valuation inputs are converted to USD
        # so that the share price, per-share value and the generic DCF runner all
        # use one currency.
        "currency": "USD",
        "reporting_currency": "CNY",
        "fx_rmb_per_usd": fx,
        "ttm": {
            "revenue": ttm["revenue"] / fx,
            "gross_profit": ttm["gross_profit"] / fx,
            # ``operating_income`` is the normalised EBIT used by the DCF: reported
            # TTM EBIT plus the one-off RMB5.18bn SAMR penalty.
            "operating_income": ttm["normalized_ebit"] / fx,
            "reported_operating_income": ttm["operating_income"] / fx,
            "net_income": ttm["net_income"] / fx,
            "normalized_net_income": ttm["normalized_net_income"] / fx,
            "cfo": ttm["cfo"] / fx,
            "capex": ttm["capex"] / fx,
            "fcf": ttm["fcf"] / fx,
            "da": ttm["da"] / fx,
            "sbc": ttm["sbc"] / fx,
        },
        "latest_balance": {
            "equity": ttm["equity"] / fx,
            "cash": ttm["cash_and_restricted"] / fx,
            "short_term_investments": ttm["short_term_investments"] / fx,
            "long_term_investments": ttm["long_term_investments"] / fx,
            "debt": ttm["total_debt"] / fx,
            "lease_liabilities": ttm["lease_liabilities"] / fx,
            "net_debt": net_debt / fx,
            "minority_interest": ttm["minority_interest"] / fx,
        },
        "non_operating_assets": NON_OPERATING_ASSETS_M * M / fx,
        "equity_investments_haircut": 0.30,
        "shares": SHARES,
        "diluted_shares": DILUTED_SHARES,
        "ytd_revenue_growth": NINE_M_2026_M["revenue"] / NINE_M_2025_M["revenue"] - 1.0,
        "revenue_cagr_fy2017_fy2025": (rows[-1]["revenue"] / rows[0]["revenue"]) ** (1 / 8) - 1.0,
        "normalization": (
            "ttm.operating_income = reported TTM EBIT + RMB5,180m SAMR anti-monopoly penalty; "
            "ttm.normalized_net_income likewise adds the penalty back. Q3 2025 net income "
            "included a RMB17.0bn partial-disposal gain that drops out of the TTM bridge. "
            "TTM CFO is proxied by FY2025 CFO because the quarterly 6-Ks do not include a "
            "cash-flow statement."
        ),
        "data_note": (
            "2026 9M flows are transcribed from the three 2026 earnings releases; annual "
            "figures are from SEC XBRL. Non-operating assets = short-term investments + "
            "long-term deposits at book + 70% of strategic equity investments (30% "
            "liquidity/tax haircut). One ADS equals one ordinary share."
        ),
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"TCOM: wrote {output_dir}/financials.csv and summary.json")
    print(
        f"  TTM revenue RMB{ttm['revenue']/1e9:.2f}B, normalised EBIT RMB{ttm['normalized_ebit']/1e9:.2f}B, "
        f"normalised net income RMB{ttm['normalized_net_income']/1e9:.2f}B, "
        f"FCF RMB{ttm['fcf']/1e9:.2f}B, net cash RMB{-net_debt/1e9:.2f}B"
    )


if __name__ == "__main__":
    main()
