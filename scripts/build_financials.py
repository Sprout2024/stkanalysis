#!/usr/bin/env python3
"""Build annual and TTM financial tables for a covered company from SEC facts.

Usage:
    PYTHONPATH=src python scripts/build_financials.py GOOGL
    PYTHONPATH=src python scripts/build_financials.py AMZN

Raw inputs live in data/raw/{ticker}-companyfacts.json and are never committed.
Outputs are written to research/{ticker}/data/.
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from investment_memo.metrics import cagr, free_cash_flow
from investment_memo.sec import (
    annual_series,
    instant_series,
    latest_instant,
    load_companyfacts,
    ytd_available_sum,
    ytd_first,
    ytd_value,
)

ROOT = Path(__file__).resolve().parents[1]

COMPANIES = {
    "GOOGL": {
        "name": "Alphabet Inc.",
        "cik": "0001652044",
        "revenue": [
            "Revenues",
            "RevenueFromContractWithCustomerExcludingAssessedTax",
        ],
        "operating_income": ["OperatingIncomeLoss"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["Depreciation", "AmortizationOfIntangibleAssets"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": ["MarketableSecuritiesCurrent"],
        "debt": ["LongTermDebtCurrent", "LongTermDebtNoncurrent"],
        "debt_fallback": [["LongTermDebt"]],
        "finance_leases": ["FinanceLeaseLiabilityCurrent", "FinanceLeaseLiabilityNoncurrent"],
        "non_operating_assets": 135_230_000_000,
        "latest_period": "2026-09-30",
        "ytd_start": "2026-01-01",
        "prior_ytd_start": "2025-01-01",
        "prior_ytd_end": "2025-09-30",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
    "AMZN": {
        "name": "Amazon.com, Inc.",
        "cik": "0001018724",
        "revenue": [
            "RevenueFromContractWithCustomerExcludingAssessedTax",
            "Revenues",
        ],
        "operating_income": ["OperatingIncomeLoss"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquireProductiveAssets", "PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["DepreciationDepletionAndAmortization"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": ["MarketableSecuritiesCurrent"],
        "debt": ["LongTermDebtCurrent", "LongTermDebtNoncurrent"],
        "debt_fallback": [["LongTermDebt"]],
        "finance_leases": ["FinanceLeaseLiabilityCurrent", "FinanceLeaseLiabilityNoncurrent"],
        "non_operating_assets": 289_900_000_000,
        "latest_period": "2026-09-30",
        "ytd_start": "2026-01-01",
        "prior_ytd_start": "2025-01-01",
        "prior_ytd_end": "2025-09-30",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
    "NFLX": {
        "name": "Netflix, Inc.",
        "cik": "0001065280",
        "revenue": ["Revenues"],
        "operating_income": ["OperatingIncomeLoss"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["DepreciationDepletionAndAmortization"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": ["ShortTermInvestments"],
        "debt": ["LongTermDebtNoncurrent"],
        "debt_fallback": [["LongTermDebt"]],
        "finance_leases": [],
        "non_operating_assets": 0,
        "latest_period": "2026-09-30",
        "ytd_start": "2026-01-01",
        "prior_ytd_start": "2025-01-01",
        "prior_ytd_end": "2025-09-30",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
    "TEM": {
        "name": "Tempus AI, Inc.",
        "cik": "0001717115",
        "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax"],
        "operating_income": ["OperatingIncomeLoss"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["Depreciation"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": [],
        "debt": ["ConvertibleDebtNoncurrent", "LongTermLoansPayable"],
        "debt_fallback": [],
        "finance_leases": [],
        "non_operating_assets": 0,
        "latest_period": "2026-09-30",
        "ytd_start": "2026-01-01",
        "prior_ytd_start": "2025-01-01",
        "prior_ytd_end": "2025-09-30",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
    "PDD": {
        "name": "PDD Holdings Inc.",
        "cik": "0001737806",
        "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax"],
        "operating_income": ["OperatingIncomeLoss"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["DepreciationAndAmortization"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": ["MarketableSecuritiesCurrent"],
        "debt": ["ConvertibleDebtCurrent", "ConvertibleDebtNoncurrent"],
        "debt_fallback": [],
        "finance_leases": [],
        "non_operating_assets": 0,
        "has_quarterly": False,
        "optional_flows": ["capex"],
        "latest_period": "2025-12-31",
        "ytd_start": "2025-01-01",
        "prior_ytd_start": "2024-01-01",
        "prior_ytd_end": "2024-12-31",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
    "TSLA": {
        "name": "Tesla, Inc.",
        "cik": "0001318605",
        "revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"],
        "operating_income": ["OperatingIncomeLoss"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["DepreciationDepletionAndAmortization", "Depreciation"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": ["ShortTermInvestments"],
        "debt": ["LongTermDebt"],
        "debt_fallback": [],
        "finance_leases": ["FinanceLeaseLiabilityCurrent", "FinanceLeaseLiabilityNoncurrent"],
        "non_operating_assets": 0,
        "latest_period": "2026-09-30",
        "ytd_start": "2026-01-01",
        "prior_ytd_start": "2025-01-01",
        "prior_ytd_end": "2025-09-30",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
    "ZTS": {
        "name": "Zoetis Inc.",
        "cik": "0001555280",
        "revenue": ["Revenues"],
        "operating_income": None,
        "opinc_derive": ["NetIncomeLoss", "NonoperatingIncomeExpense", "IncomeTaxExpenseBenefit"],
        "net_income": ["NetIncomeLoss"],
        "cfo": ["NetCashProvidedByUsedInOperatingActivities"],
        "capex": ["PaymentsToAcquirePropertyPlantAndEquipment"],
        "da": ["DepreciationDepletionAndAmortization"],
        "sbc": ["ShareBasedCompensation"],
        "equity": ["StockholdersEquity"],
        "cash": ["CashAndCashEquivalentsAtCarryingValue"],
        "securities": ["ShortTermInvestments"],
        "debt": ["LongTermDebtCurrent", "LongTermDebtNoncurrent"],
        "debt_fallback": [],
        "finance_leases": ["FinanceLeaseLiabilityCurrent", "FinanceLeaseLiabilityNoncurrent"],
        "non_operating_assets": 0,
        "latest_period": "2026-09-30",
        "ytd_start": "2026-01-01",
        "prior_ytd_start": "2025-01-01",
        "prior_ytd_end": "2025-09-30",
        "fy_end": "2025-12-31",
        "fy_start": "2025-01-01",
    },
}


def annual_value(facts: dict, tags: list[str], end: str) -> float | None:
    series = annual_series(facts, tags)
    entry = series.get(end)
    return entry["val"] if entry else None


def annual_sum(facts: dict, tags: list[str], end: str) -> float | None:
    values = []
    for tag in tags:
        entry = annual_series(facts, [tag]).get(end)
        if entry:
            values.append(entry["val"])
    return sum(values) if values else None


def instant_value(facts: dict, tags: list[str], end: str) -> float | None:
    series = instant_series(facts, tags)
    entry = series.get(end)
    return entry["val"] if entry else None


def instant_sum(facts: dict, tags: list[str], end: str) -> float | None:
    values = []
    for tag in tags:
        entry = instant_series(facts, [tag]).get(end)
        if entry:
            values.append(entry["val"])
    return sum(values) if values else None


def ytd_sum(facts: dict, tags: list[str], start: str, end: str) -> float:
    return sum(ytd_value(facts, [tag], start, end) for tag in tags)


def instant_first(facts: dict, tag_lists: list[list[str]], end: str) -> float | None:
    """Sum of the first tag list that has any value for ``end``."""
    for tags in tag_lists:
        value = instant_sum(facts, tags, end)
        if value:
            return value
    return None


def annual_derived_opinc(facts: dict, spec: dict, end: str) -> float | None:
    """Operating income = net income - non-operating income + income tax.

    Used when a company does not tag operating income directly (e.g. Zoetis).
    """
    net_income = annual_value(facts, [spec["opinc_derive"][0]], end)
    if net_income is None:
        return None
    non_operating = annual_value(facts, [spec["opinc_derive"][1]], end) or 0.0
    income_tax = annual_value(facts, [spec["opinc_derive"][2]], end) or 0.0
    return net_income - non_operating + income_tax


def build(ticker: str) -> None:
    spec = COMPANIES[ticker]
    facts = load_companyfacts(ROOT / "data" / "raw" / f"{ticker}-companyfacts.json")
    output_dir = ROOT / "research" / ticker / "data"
    output_dir.mkdir(parents=True, exist_ok=True)

    fiscal_years = [f"{year}-12-31" for year in range(2016, 2026)]
    rows: list[dict] = []
    previous_revenue = None
    for end in fiscal_years:
        revenue = annual_value(facts, spec["revenue"], end)
        if spec.get("operating_income"):
            operating_income = annual_value(facts, spec["operating_income"], end)
        else:
            operating_income = annual_derived_opinc(facts, spec, end)
        net_income = annual_value(facts, spec["net_income"], end)
        cfo = annual_value(facts, spec["cfo"], end)
        capex = annual_value(facts, spec["capex"], end)
        da = annual_sum(facts, spec["da"], end)
        sbc = annual_value(facts, spec["sbc"], end)
        equity = instant_value(facts, spec["equity"], end)
        cash = instant_value(facts, spec["cash"], end)
        securities = (
            instant_value(facts, spec["securities"], end) if spec["securities"] else None
        )
        debt = instant_first(
            facts, [spec["debt"], *spec.get("debt_fallback", [])], end
        )
        finance_leases = instant_sum(facts, spec["finance_leases"], end)

        cash_and_securities = (
            (cash or 0.0) + (securities or 0.0)
            if cash is not None or securities is not None
            else None
        )
        fcf = free_cash_flow(cfo, capex) if cfo is not None and capex is not None else None
        rows.append(
            {
                "period": f"FY{end[:4]}",
                "period_end": end,
                "revenue": revenue,
                "revenue_growth": (
                    (revenue / previous_revenue - 1.0)
                    if revenue is not None and previous_revenue
                    else None
                ),
                "operating_income": operating_income,
                "operating_margin": (
                    operating_income / revenue if operating_income is not None and revenue else None
                ),
                "net_income": net_income,
                "net_margin": (
                    net_income / revenue if net_income is not None and revenue else None
                ),
                "cfo": cfo,
                "capex": capex,
                "fcf": fcf,
                "fcf_margin": fcf / revenue if fcf is not None and revenue else None,
                "da": da,
                "sbc": sbc,
                "equity": equity,
                "cash_and_securities": cash_and_securities,
                "total_debt": debt,
                "finance_leases": finance_leases,
            }
        )
        if revenue is not None:
            previous_revenue = revenue

    # TTM: FY + current YTD - prior YTD (annual-only filers: TTM == FY).
    def flow_ttm(tags: list[str], sum_components: bool = False, required: bool = True) -> float | None:
        fy = annual_sum(facts, tags, spec["fy_end"]) if sum_components else annual_value(
            facts, tags, spec["fy_end"]
        )
        if fy is None:
            if not required:
                return None
            raise ValueError(f"missing FY value for {tags} at {spec['fy_end']}")
        if not spec.get("has_quarterly", True):
            return fy
        if sum_components:
            current = ytd_available_sum(facts, tags, spec["ytd_start"], spec["latest_period"])
            prior = ytd_available_sum(facts, tags, spec["prior_ytd_start"], spec["prior_ytd_end"])
        else:
            current = ytd_first(facts, tags, spec["ytd_start"], spec["latest_period"])
            prior = ytd_first(facts, tags, spec["prior_ytd_start"], spec["prior_ytd_end"])
        return fy + current - prior

    def opinc_ttm() -> float:
        if spec.get("operating_income"):
            return flow_ttm(spec["operating_income"])
        net_income = flow_ttm([spec["opinc_derive"][0]])
        non_operating = flow_ttm([spec["opinc_derive"][1]])
        income_tax = flow_ttm([spec["opinc_derive"][2]])
        return net_income - non_operating + income_tax

    ttm = {
        "revenue": flow_ttm(spec["revenue"]),
        "operating_income": opinc_ttm(),
        "net_income": flow_ttm(spec["net_income"]),
        "cfo": flow_ttm(spec["cfo"]),
        "capex": flow_ttm(spec["capex"], required="capex" not in spec.get("optional_flows", [])),
        "da": flow_ttm(spec["da"], sum_components=True),
        "sbc": flow_ttm(spec["sbc"]),
    }
    latest = spec["latest_period"]
    latest_balance = {
        "equity": latest_instant(facts, spec["equity"], latest),
        "cash": latest_instant(facts, spec["cash"], latest),
        "securities": (
            latest_instant(facts, spec["securities"], latest) if spec["securities"] else 0.0
        ),
        "debt": instant_first(facts, [spec["debt"], *spec.get("debt_fallback", [])], latest) or 0.0,
        "finance_leases": (
            sum(latest_instant(facts, [tag], latest) for tag in spec["finance_leases"])
            if spec["finance_leases"]
            else 0.0
        ),
    }
    latest_balance["cash_and_securities"] = (
        latest_balance["cash"] + latest_balance["securities"]
    )
    latest_balance["net_debt"] = (
        latest_balance["debt"]
        + latest_balance["finance_leases"]
        - latest_balance["cash_and_securities"]
    )
    ttm["fcf"] = (
        free_cash_flow(ttm["cfo"], ttm["capex"])
        if ttm["cfo"] is not None and ttm["capex"] is not None
        else None
    )

    has_quarterly = spec.get("has_quarterly", True)
    rows.append(
        {
            "period": "TTM_2026Q3" if has_quarterly else "TTM=FY2025(年度)",
            "period_end": latest,
            "revenue": ttm["revenue"],
            "revenue_growth": None,
            "operating_income": ttm["operating_income"],
            "operating_margin": ttm["operating_income"] / ttm["revenue"],
            "net_income": ttm["net_income"],
            "net_margin": ttm["net_income"] / ttm["revenue"],
            "cfo": ttm["cfo"],
            "capex": ttm["capex"],
            "fcf": ttm["fcf"],
            "fcf_margin": (
                ttm["fcf"] / ttm["revenue"] if ttm["fcf"] is not None else None
            ),
            "da": ttm["da"],
            "sbc": ttm["sbc"],
            "equity": latest_balance["equity"],
            "cash_and_securities": latest_balance["cash_and_securities"],
            "total_debt": latest_balance["debt"],
            "finance_leases": latest_balance["finance_leases"],
        }
    )

    csv_path = output_dir / "financials.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {key: ("" if value is None else value) for key, value in row.items()}
            )

    def pct(value: float | None) -> float | None:
        return None if value is None else value

    latest_revenue = rows[0]["revenue"]
    cagr_2016_2025 = (
        cagr(latest_revenue, rows[-2]["revenue"], len(fiscal_years) - 1)
        if latest_revenue and rows[-2]["revenue"]
        else None
    )
    if has_quarterly:
        current_ytd = ytd_first(facts, spec["revenue"], spec["ytd_start"], latest)
        prior_ytd = ytd_first(facts, spec["revenue"], spec["prior_ytd_start"], spec["prior_ytd_end"])
        ytd_growth = current_ytd / prior_ytd - 1.0
    else:
        current_ytd = annual_value(facts, spec["revenue"], spec["fy_end"])
        prior_ytd = annual_value(facts, spec["revenue"], "2024-12-31")
        ytd_growth = current_ytd / prior_ytd - 1.0 if current_ytd and prior_ytd else None
    summary = {
        "ticker": ticker,
        "company": spec["name"],
        "cik": spec["cik"],
        "as_of": latest,
        "source": f"SEC XBRL company facts (CIK {spec['cik']})",
        "ttm": ttm,
        "latest_balance": latest_balance,
        "non_operating_assets": spec["non_operating_assets"],
        "ytd_revenue_growth": ytd_growth,
        "revenue_cagr_fy2016_fy2025": cagr_2016_2025,
        "fcf_margin": (
            ttm["fcf"] / ttm["revenue"] if ttm["fcf"] is not None else None
        ),
        "operating_margin": ttm["operating_income"] / ttm["revenue"],
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"{ticker}: wrote {csv_path} and summary.json")
    fcf_text = f"${ttm['fcf']/1e9:.1f}B" if ttm["fcf"] is not None else "N/A"
    print(
        f"  TTM revenue ${ttm['revenue']/1e9:.1f}B, EBIT ${ttm['operating_income']/1e9:.1f}B, "
        f"FCF {fcf_text}, net debt ${latest_balance['net_debt']/1e9:.1f}B"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tickers", nargs="+", choices=sorted(COMPANIES))
    args = parser.parse_args()
    for ticker in args.tickers:
        build(ticker)


if __name__ == "__main__":
    main()
