#!/usr/bin/env python3
"""Build the Alcon (ALC) financial table from IFRS XBRL facts + 6-K supplements.

Alcon is a Swiss foreign private issuer: annual statements are filed on Form
20-F under the ``ifrs-full`` taxonomy, and quarterly results are furnished on
Form 6-K (press release + condensed interim financial statements). The SEC
company-facts API only carries the annual (20-F) XBRL data, so the 2026
year-to-date figures below are transcribed from the Q3 2026 6-K exhibits
(``q32026pressrelease.htm`` / ``q32026interimfinancialrepo.htm``) and are
auditable line by line. TTM = FY2025 + 9M2026 - 9M2025.

Outputs: research/ALC/data/financials.csv and summary.json (raw USD, matching
the other tickers' tables).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from investment_memo.sec import annual_series, instant_series, load_companyfacts

ROOT = Path(__file__).resolve().parents[1]
TAXONOMY = "ifrs-full"
M = 1_000_000

# --- 2026 9M / 2025 9M flows, transcribed from the Q3 2026 6-K exhibits ------
# ($ millions unless noted). Source: ALC 6-K 0001167379-26-000033 (2026-11-10),
# q32026interimfinancialrepo.htm (Consolidated Income Statement, p.14-15) and
# q32026pressrelease.htm (core results / cash flow highlights).
NINE_M_2026_M = {
    "net_sales": 8_184,
    "revenue": 8_266,  # net sales + other revenues
    "operating_income": 684,
    "core_operating_income": 1_735,  # 21.2% core margin on 8,184 net sales
    "amortization": 388,
    "net_income": 449,
    "core_net_income": 1_267,  # derived: core diluted EPS $2.60 x 487.4m shares
    "cfo": 1_689,
    "capex_ppe": 344,
    "capex_intangibles": 136,
    "da_total": 946,  # cash-flow add-back 1,424 less 402 + 38 + 38 impairments/FV
    "sbc": 121,
}
NINE_M_2025_M = {
    "net_sales": 7_617,
    "revenue": 7_683,
    "operating_income": 1_047,
    "core_operating_income": 1_523,  # 20.0% core margin on 7,617 net sales
    "amortization": 521,
    "net_income": 763,
    "core_net_income": 1_139,  # derived: core diluted EPS $2.29 x 497.3m shares
    "cfo": 1_613,
    "capex_ppe": 374,
    "capex_intangibles": 88,
    "da_total": 896,  # 521 amortization + ~375 PP&E/ROU depreciation
    "sbc": 118,
}

# FY2025 core reconciliation, from the 20-F "Reconciliation of IFRS results to
# core results" (p.111): core operating income $2,039m, amortization of certain
# intangibles $696m, core net income $1,521m. Total intangible amortization in
# the cash-flow note is $829m (includes software, which stays in core results).
FY2025_M = {
    "core_operating_income": 2_039,
    "amortization_core": 696,
    "core_net_income": 1_521,
    "intangible_amortization_total": 829,
    "net_sales": 10_319,
}
FY2024_M = {
    "core_operating_income": 2_027,
    "amortization_core": 667,
    "intangible_amortization_total": 752,
    "net_sales": 9_836,
}

LATEST_BALANCE_M = {
    # Consolidated Balance Sheet as of 2026-09-30 (6-K interim report, p.17)
    "equity": 21_733,
    "cash": 1_705,
    "time_deposits": 102,
    "financial_assets": 783,
    "debt": 4_767,  # financial debts: 4,689 non-current + 78 current
    "lease_liabilities": 573,  # 495 non-current + 78 current
    "minority_interest": 1,
}
# 481.0m basic shares: 487.4m at 2025-12-31 (20-F Note 7.1) less ~7.9m shares
# repurchased in 2026 ($574m of treasury purchases) plus ~1.2m equity awards.
SHARES = 481_000_000
DILUTED_SHARES = 483_300_000
NON_OPERATING_ASSETS = LATEST_BALANCE_M["financial_assets"] * M * 0.75  # 25% liquidity/tax haircut

FACTS = load_companyfacts(ROOT / "data" / "raw" / "ALC-companyfacts.json")


def annual(tag: str, end: str, mode: str = "flow") -> float | None:
    if mode == "flow":
        entry = annual_series(FACTS, [tag], taxonomy=TAXONOMY).get(end)
    else:
        entry = instant_series(FACTS, [tag], taxonomy=TAXONOMY).get(end)
    return entry["val"] if entry else None


def build_annual_row(end: str) -> dict:
    revenue = annual("Revenue", end) or annual("RevenueFromContractsWithCustomers", end)
    operating_income = annual("ProfitLossFromOperatingActivities", end)
    net_income = annual("ProfitLoss", end)
    cfo = annual("CashFlowsFromUsedInOperatingActivities", end)
    capex_ppe = annual("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", end)
    capex_int = annual("PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities", end)
    depreciation = annual("DepreciationPropertyPlantAndEquipment", end) or 0.0
    rou = annual("DepreciationRightofuseAssets", end) or 0.0
    amortization_tag = annual("AmortisationIntangibleAssetsOtherThanGoodwill", end)
    sbc = annual("ExpenseFromSharebasedPaymentTransactionsWithEmployees", end)
    equity = annual("Equity", end, "inst")
    cash = annual("CashAndCashEquivalents", end, "inst")
    debt = annual("Borrowings", end, "inst")
    leases = annual("LeaseLiabilities", end, "inst")

    # FY2024/25 amortization is not tagged annually in the XBRL feed; use the
    # 20-F cash-flow note totals (752 / 829) and core-reconciliation figures.
    milestones = {"2025-12-31": FY2025_M, "2024-12-31": FY2024_M}.get(end, {})
    amortization_total = milestones.get("intangible_amortization_total", amortization_tag)
    net_sales = milestones.get("net_sales", revenue)
    core_operating_income = milestones.get("core_operating_income")
    core_net_income = milestones.get("core_net_income")
    # Normalized EBIT = core operating income minus total intangible amortization:
    # core results exclude amortization, but the DCF adds back all D&A, so the
    # EBIT margin input must be *after* amortization to avoid double counting.
    amortization_core = milestones.get("amortization_core", amortization_tag)
    normalized_ebit = (
        core_operating_income * M
        - (amortization_core * M if milestones else (amortization_core or 0.0))
        if core_operating_income is not None and amortization_core is not None
        else None
    )
    da_total = None
    if depreciation is not None and amortization_total is not None:
        da_total = depreciation + rou + (
            amortization_total * M if milestones else amortization_total
        )
    return {
        "period": f"FY{end[:4]}",
        "period_end": end,
        "revenue": revenue,
        "net_sales": net_sales * M if milestones else net_sales,
        "revenue_growth": None,
        "operating_income": operating_income,
        "operating_margin": operating_income / revenue if operating_income and revenue else None,
        "core_operating_income": core_operating_income * M if core_operating_income else None,
        "core_operating_margin": (
            core_operating_income * M / (net_sales * M)
            if core_operating_income is not None and net_sales
            else None
        ),
        "amortization": amortization_total * M if milestones else amortization_total,
        "normalized_ebit": normalized_ebit,
        "normalized_ebit_margin": normalized_ebit / revenue if normalized_ebit and revenue else None,
        "net_income": net_income,
        "core_net_income": core_net_income * M if core_net_income else None,
        "cfo": cfo,
        "capex_ppe": capex_ppe,
        "capex_intangibles": capex_int,
        "capex_total": (capex_ppe or 0.0) + (capex_int or 0.0)
        if capex_ppe is not None or capex_int is not None
        else None,
        "fcf_company": (cfo - capex_ppe) if cfo is not None and capex_ppe is not None else None,
        "fcf_adjusted": (cfo - (capex_ppe or 0.0) - (capex_int or 0.0))
        if cfo is not None and (capex_ppe is not None or capex_int is not None)
        else None,
        "da_total": da_total,
        "sbc": sbc,
        "equity": equity,
        "cash_and_securities": cash,
        "total_debt": debt,
        "lease_liabilities": leases,
        "shares": SHARES if end == "2025-12-31" else None,
    }


def build_ttm_row(fy_row: dict) -> dict:
    def ttm(key: str, fy_key: str | None = None, scale: int = M) -> float:
        return fy_row[fy_key or key] + NINE_M_2026_M[key] * scale - NINE_M_2025_M[key] * scale

    net_sales = (FY2025_M["net_sales"] + NINE_M_2026_M["net_sales"] - NINE_M_2025_M["net_sales"]) * M
    revenue = ttm("revenue")
    operating_income = ttm("operating_income")
    core_operating_income = (
        FY2025_M["core_operating_income"]
        + NINE_M_2026_M["core_operating_income"]
        - NINE_M_2025_M["core_operating_income"]
    ) * M
    amortization = (
        FY2025_M["amortization_core"]
        + NINE_M_2026_M["amortization"]
        - NINE_M_2025_M["amortization"]
    ) * M
    normalized_ebit = core_operating_income - amortization
    net_income = ttm("net_income")
    core_net_income = (
        FY2025_M["core_net_income"] + NINE_M_2026_M["core_net_income"] - NINE_M_2025_M["core_net_income"]
    ) * M
    cfo = ttm("cfo")
    capex_ppe = fy_row["capex_ppe"] + NINE_M_2026_M["capex_ppe"] * M - NINE_M_2025_M["capex_ppe"] * M
    capex_int = (
        fy_row["capex_intangibles"]
        + NINE_M_2026_M["capex_intangibles"] * M
        - NINE_M_2025_M["capex_intangibles"] * M
    )
    da_total = (
        (FY2025_M["intangible_amortization_total"] + 417 + 89) * M
        + NINE_M_2026_M["da_total"] * M
        - NINE_M_2025_M["da_total"] * M
    )
    sbc = fy_row["sbc"] + NINE_M_2026_M["sbc"] * M - NINE_M_2025_M["sbc"] * M
    return {
        "period": "TTM_2026Q3",
        "period_end": "2026-09-30",
        "revenue": revenue,
        "net_sales": net_sales,
        "revenue_growth": None,
        "operating_income": operating_income,
        "operating_margin": operating_income / revenue,
        "core_operating_income": core_operating_income,
        "core_operating_margin": core_operating_income / net_sales,
        "amortization": amortization,
        "normalized_ebit": normalized_ebit,
        "normalized_ebit_margin": normalized_ebit / revenue,
        "net_income": net_income,
        "core_net_income": core_net_income,
        "cfo": cfo,
        "capex_ppe": capex_ppe,
        "capex_intangibles": capex_int,
        "capex_total": capex_ppe + capex_int,
        "fcf_company": cfo - capex_ppe,
        "fcf_adjusted": cfo - capex_ppe - capex_int,
        "da_total": da_total,
        "sbc": sbc,
        "equity": LATEST_BALANCE_M["equity"] * M,
        "cash_and_securities": (LATEST_BALANCE_M["cash"] + LATEST_BALANCE_M["time_deposits"]) * M,
        "total_debt": LATEST_BALANCE_M["debt"] * M,
        "lease_liabilities": LATEST_BALANCE_M["lease_liabilities"] * M,
        "shares": SHARES,
    }


def main() -> None:
    years = [f"{year}-12-31" for year in range(2018, 2026)]
    rows = [build_annual_row(end) for end in years]
    previous_revenue = None
    for row in rows:
        if row["revenue"] and previous_revenue:
            row["revenue_growth"] = row["revenue"] / previous_revenue - 1.0
        if row["revenue"]:
            previous_revenue = row["revenue"]
    ttm = build_ttm_row(rows[-1])

    output_dir = ROOT / "research" / "ALC" / "data"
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
        "ticker": "ALC",
        "company": "Alcon Inc.",
        "cik": "0001167379",
        "as_of": "2026-09-30",
        "source": "SEC XBRL company facts (ifrs-full, 20-F) + Q3 2026 6-K exhibits",
        "ttm": {
            "revenue": ttm["revenue"],
            "net_sales": ttm["net_sales"],
            # ``operating_income`` is the normalized EBIT used by the DCF:
            # core operating income less amortization of acquired intangibles.
            "operating_income": ttm["normalized_ebit"],
            "reported_operating_income": ttm["operating_income"],
            "core_operating_income": ttm["core_operating_income"],
            "amortization": ttm["amortization"],
            "net_income": ttm["net_income"],
            "core_net_income": ttm["core_net_income"],
            "cfo": ttm["cfo"],
            "capex": ttm["capex_total"],
            "fcf": ttm["fcf_adjusted"],
            "fcf_company": ttm["fcf_company"],
            "da": ttm["da_total"],
            "sbc": ttm["sbc"],
        },
        "latest_balance": {
            "equity": ttm["equity"],
            "cash": LATEST_BALANCE_M["cash"] * M,
            "securities": LATEST_BALANCE_M["time_deposits"] * M,
            "debt": ttm["total_debt"],
            "finance_leases": ttm["lease_liabilities"],
            "cash_and_securities": cash_and_securities,
            "net_debt": net_debt,
            "minority_interest": LATEST_BALANCE_M["minority_interest"] * M,
        },
        "non_operating_assets": NON_OPERATING_ASSETS,
        "shares": SHARES,
        "diluted_shares": DILUTED_SHARES,
        "ytd_net_sales_growth": NINE_M_2026_M["net_sales"] / NINE_M_2025_M["net_sales"] - 1.0,
        "revenue_cagr_fy2018_fy2025": (rows[-1]["revenue"] / rows[0]["revenue"]) ** (1 / 7) - 1.0,
        "normalization": (
            "ttm.operating_income is normalized EBIT = TTM core operating income minus "
            "amortization of acquired intangibles; it excludes the $402m pre-tax non-cash "
            "PowerVision charge and efficiency-measure costs. Reported TTM operating income "
            "is shown separately as ttm.reported_operating_income."
        ),
        "data_note": (
            "2026 9M flows are transcribed from the Q3 2026 6-K (not in companyfacts XBRL); "
            "FY2025/FY2024 amortization and core results are from the 20-F core reconciliation. "
            "D&A for 9M2026 = 946 is derived from the cash-flow add-back (1,424) less the "
            "402 PowerVision impairment, 38 product intangible impairment and 38 fair-value "
            "adjustment; 9M2025 = 896 is derived from disclosed amortization 521 + PP&E/ROU "
            "depreciation. Alcon's own FCF excludes intangible purchases and is shown as "
            "fcf_company; fcf_adjusted also deducts intangible purchases."
        ),
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"ALC: wrote {output_dir}/financials.csv and summary.json")
    print(
        f"  TTM revenue ${ttm['revenue']/1e9:.2f}B, normalized EBIT ${ttm['normalized_ebit']/1e9:.2f}B, "
        f"core net income ${ttm['core_net_income']/1e9:.2f}B, "
        f"FCF ${ttm['fcf_adjusted']/1e9:.2f}B, net debt ${net_debt/1e9:.2f}B"
    )


if __name__ == "__main__":
    main()
