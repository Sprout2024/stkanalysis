#!/usr/bin/env python3
"""Build annual / TTM financial tables for the two footwear names (DECK, ONON).

DECK reports under US GAAP with a March fiscal year end; ONON reports under
IFRS in CHF with a December year end and files 20-F / 6-K.  The generic
``build_financials.py`` assumes a calendar-year US GAAP filer, so the two
footwear names get a dedicated, explicit builder instead of a fragile
generalisation.

ONON's 2026 Q1-Q3 figures are only available in the 6-K press releases
(not in the SEC company-facts XBRL), so the TTM bridge uses the numbers
transcribed from the Q3 2026 6-K (Exhibit 99.1, filed 2026-11-10).  Every
override is labelled with its source in ``ONON_TTM_OVERRIDE``.

Outputs:
    research/DECK/data/financials.csv
    research/DECK/data/summary.json
    research/ONON/data/financials.csv
    research/ONON/data/summary.json

Usage:
    PYTHONPATH=src python scripts/build_footwear_financials.py
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from investment_memo.metrics import cagr, free_cash_flow

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

# Yahoo Finance CHF=X fix on 2026-12-11 (1 USD = 1.1594 CHF).
FX_CHF_PER_USD = 1.1594

DECK_YEARS = [f"{year}-03-31" for year in range(2017, 2027)]
ONON_YEARS = [f"{year}-12-31" for year in range(2021, 2026)]


def load(ticker: str) -> dict:
    return json.loads((RAW / f"{ticker}-companyfacts.json").read_text(encoding="utf-8"))


def gaap_units(facts: dict, tag: str, unit: str = "USD") -> list[dict]:
    return facts.get("facts", {}).get("us-gaap", {}).get(tag, {}).get("units", {}).get(unit, [])


def ifrs_units(facts: dict, tag: str, unit: str = "CHF") -> list[dict]:
    return facts.get("facts", {}).get("ifrs-full", {}).get(tag, {}).get("units", {}).get(unit, [])


def annual_flow(entries: list[dict], end: str, forms: tuple[str, ...]) -> float | None:
    best = None
    for entry in entries:
        if entry.get("form") not in forms or entry.get("fp") != "FY":
            continue
        if "start" not in entry or entry["end"] != end:
            continue
        days = (dt.date.fromisoformat(entry["end"]) - dt.date.fromisoformat(entry["start"])).days
        if not 300 <= days <= 400:
            continue
        if best is None or entry["filed"] > best["filed"]:
            best = entry
    return best["val"] if best else None


def instant(entries: list[dict], end: str, forms: tuple[str, ...]) -> float | None:
    best = None
    for entry in entries:
        if "start" in entry or entry.get("end") != end or entry.get("form") not in forms:
            continue
        if best is None or entry["filed"] > best["filed"]:
            best = entry
    return best["val"] if best else None


def ytd(entries: list[dict], start: str, end: str) -> float | None:
    best = None
    for entry in entries:
        if entry.get("form") != "10-Q" or entry.get("start") != start or entry.get("end") != end:
            continue
        if best is None or entry["filed"] > best["filed"]:
            best = entry
    return best["val"] if best else None


def ytd_onon(entries: list[dict], start: str, end: str) -> float | None:
    best = None
    for entry in entries:
        if entry.get("form") not in ("6-K", "20-F") or entry.get("start") != start or entry.get("end") != end:
            continue
        if best is None or entry["filed"] > best["filed"]:
            best = entry
    return best["val"] if best else None


def build_deck() -> dict:
    facts = load("DECK")
    forms = ("10-K", "10-Q")
    tags = {
        "revenue": "RevenueFromContractWithCustomerExcludingAssessedTax",
        "gross_profit": "GrossProfit",
        "operating_income": "OperatingIncomeLoss",
        "net_income": "NetIncomeLoss",
        "cfo": "NetCashProvidedByUsedInOperatingActivities",
        "capex": "PaymentsToAcquirePropertyPlantAndEquipment",
        "sbc": "ShareBasedCompensation",
        "tax": "IncomeTaxExpenseBenefit",
        "buyback": "PaymentsForRepurchaseOfCommonStock",
    }
    rows = []
    previous_revenue = None
    for end in DECK_YEARS:
        revenue = annual_flow(gaap_units(facts, tags["revenue"]), end, forms)
        gross_profit = annual_flow(gaap_units(facts, tags["gross_profit"]), end, forms)
        operating_income = annual_flow(gaap_units(facts, tags["operating_income"]), end, forms)
        net_income = annual_flow(gaap_units(facts, tags["net_income"]), end, forms)
        cfo = annual_flow(gaap_units(facts, tags["cfo"]), end, forms)
        capex = annual_flow(gaap_units(facts, tags["capex"]), end, forms)
        # Prefer the combined cash-flow line; only fall back to components when
        # it is missing (summing both would double-count depreciation).
        da = annual_flow(gaap_units(facts, "DepreciationAmortizationAndAccretionNet"), end, forms)
        if da is None:
            da = (annual_flow(gaap_units(facts, "Depreciation"), end, forms) or 0.0) + (
                annual_flow(gaap_units(facts, "AmortizationOfIntangibleAssets"), end, forms) or 0.0
            )
        sbc = annual_flow(gaap_units(facts, tags["sbc"]), end, forms)
        buyback = annual_flow(gaap_units(facts, tags["buyback"]), end, forms)
        equity = instant(gaap_units(facts, "StockholdersEquity"), end, forms)
        cash = instant(gaap_units(facts, "CashAndCashEquivalentsAtCarryingValue"), end, forms)
        inventory = instant(gaap_units(facts, "InventoryNet"), end, forms)
        assets = instant(gaap_units(facts, "Assets"), end, forms)
        lease_current = instant(gaap_units(facts, "OperatingLeaseLiabilityCurrent"), end, forms) or 0.0
        lease_noncurrent = instant(gaap_units(facts, "OperatingLeaseLiabilityNoncurrent"), end, forms) or 0.0
        fcf = free_cash_flow(cfo, capex) if cfo is not None and capex is not None else None
        rows.append({
            "period": f"FY{end[:4]}",
            "period_end": end,
            "currency": "USD",
            "revenue": revenue,
            "revenue_growth": (revenue / previous_revenue - 1.0) if revenue and previous_revenue else None,
            "gross_profit": gross_profit,
            "gross_margin": gross_profit / revenue if gross_profit and revenue else None,
            "operating_income": operating_income,
            "operating_margin": operating_income / revenue if operating_income and revenue else None,
            "net_income": net_income,
            "net_margin": net_income / revenue if net_income and revenue else None,
            "cfo": cfo,
            "capex": capex,
            "fcf": fcf,
            "fcf_margin": fcf / revenue if fcf and revenue else None,
            "da": da,
            "sbc": sbc,
            "buyback": buyback,
            "equity": equity,
            "cash_and_securities": cash,
            "inventory": inventory,
            "assets": assets,
            "operating_leases": lease_current + lease_noncurrent,
            "total_debt": 0.0,
        })
        if revenue:
            previous_revenue = revenue

    # TTM = FY2026 + H1 FY2027 - H1 FY2026 (10-Q 2026-09-30).
    h1_prior = {
        "revenue": 2_395.378e6, "operating_income": 491.8e6, "net_income": 407.4e6,
        "cfo": 44.2e6, "capex": 45.9e6, "da": 39.2e6, "sbc": 19.9e6,
    }
    h1_current = {
        "revenue": 2_500.1e6, "operating_income": 544.8e6, "net_income": 443.1e6,
        "cfo": -9.3e6, "capex": 37.2e6, "da": 36.0e6, "sbc": 21.1e6,
    }
    fy26 = rows[-1]
    ttm = {key: fy26[key] + h1_current[key] - h1_prior[key] for key in h1_prior}
    ttm["fcf"] = free_cash_flow(ttm["cfo"], ttm["capex"])
    # FY26 gross profit plus the H1 FY27 vs H1 FY26 bridge (10-Q values).
    ttm["gross_profit"] = 3_157.7e6 - 1_341.728e6 + 1_470.3e6

    latest_balance = {
        "equity": 2_321.5e6,
        "cash": 1_209.7e6,
        "securities": 0.0,
        "debt": 0.0,
        "finance_leases": 0.0,
        "cash_and_securities": 1_209.7e6,
        "net_debt": -1_209.7e6,
    }
    ttm_rows = dict(rows[-1])
    ttm_rows.update({
        "period": "TTM_2026Q2",
        "period_end": "2026-09-30",
        "revenue": ttm["revenue"],
        "revenue_growth": None,
        "gross_profit": ttm["gross_profit"],
        "gross_margin": ttm["gross_profit"] / ttm["revenue"],
        "operating_income": ttm["operating_income"],
        "operating_margin": ttm["operating_income"] / ttm["revenue"],
        "net_income": ttm["net_income"],
        "net_margin": ttm["net_income"] / ttm["revenue"],
        "cfo": ttm["cfo"],
        "capex": ttm["capex"],
        "fcf": ttm["fcf"],
        "fcf_margin": ttm["fcf"] / ttm["revenue"],
        "da": ttm["da"],
        "sbc": ttm["sbc"],
        "buyback": None,
        "equity": latest_balance["equity"],
        "cash_and_securities": latest_balance["cash_and_securities"],
        "inventory": 860.8e6,
        "assets": 3_948.4e6,
        "operating_leases": 375.2e6,
        "total_debt": 0.0,
    })
    rows.append(ttm_rows)

    summary = {
        "ticker": "DECK",
        "company": "Deckers Outdoor Corporation",
        "cik": "0000910521",
        "as_of": "2026-09-30",
        "currency": "USD",
        "source": "SEC XBRL company facts (CIK 0000910521) + FY2027 Q2 8-K (2026-10-22)",
        "ttm": {
            "revenue": ttm["revenue"], "operating_income": ttm["operating_income"],
            "net_income": ttm["net_income"], "cfo": ttm["cfo"], "capex": ttm["capex"],
            "da": ttm["da"], "sbc": ttm["sbc"], "fcf": ttm["fcf"],
        },
        "latest_balance": latest_balance,
        "non_operating_assets": 0,
        "ytd_revenue_growth": h1_current["revenue"] / h1_prior["revenue"] - 1.0,
        "revenue_cagr_fy2017_fy2026": cagr(rows[-2]["revenue"], rows[0]["revenue"], 9),
        "fcf_margin": ttm["fcf"] / ttm["revenue"],
        "operating_margin": ttm["operating_income"] / ttm["revenue"],
    }
    return {"rows": rows, "summary": summary}


def build_onon() -> dict:
    facts = load("ONON")
    forms = ("20-F",)
    tags = {
        "revenue": "RevenueFromContractsWithCustomers",
        "cost_of_sales": "CostOfSales",
        "gross_profit": "GrossProfit",
        "operating_income": "ProfitLossFromOperatingActivities",
        "net_income": "ProfitLossAttributableToOwnersOfParent",
        "cfo": "CashFlowsFromUsedInOperatingActivities",
        "capex_ppe": "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities",
        "capex_intangibles": "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities",
        "sbc": "ExpenseFromSharebasedPaymentTransactionsWithEmployees",
        "lease_payments": "PaymentsOfLeaseLiabilitiesClassifiedAsFinancingActivities",
    }
    rows = []
    previous_revenue = None
    for end in ONON_YEARS:
        revenue = annual_flow(ifrs_units(facts, tags["revenue"]), end, forms)
        gross_profit = annual_flow(ifrs_units(facts, tags["gross_profit"]), end, forms)
        operating_income = annual_flow(ifrs_units(facts, tags["operating_income"]), end, forms)
        net_income = annual_flow(ifrs_units(facts, tags["net_income"]), end, forms)
        cfo = annual_flow(ifrs_units(facts, tags["cfo"]), end, forms)
        capex_ppe = annual_flow(ifrs_units(facts, tags["capex_ppe"]), end, forms)
        capex_intangibles = annual_flow(ifrs_units(facts, tags["capex_intangibles"]), end, forms)
        capex = (capex_ppe or 0.0) + (capex_intangibles or 0.0)
        da = (
            (annual_flow(ifrs_units(facts, "DepreciationRightofuseAssets"), end, forms) or 0.0)
            + (annual_flow(ifrs_units(facts, "AmortisationIntangibleAssetsOtherThanGoodwill"), end, forms) or 0.0)
            + (annual_flow(ifrs_units(facts, "DepreciationPropertyPlantAndEquipment"), end, forms) or 0.0)
        )
        sbc = annual_flow(ifrs_units(facts, tags["sbc"]), end, forms)
        equity = instant(ifrs_units(facts, "Equity"), end, forms)
        cash = instant(ifrs_units(facts, "CashAndCashEquivalents"), end, forms)
        inventory = instant(ifrs_units(facts, "Inventories"), end, forms)
        assets = instant(ifrs_units(facts, "Assets"), end, forms)
        lease_current = instant(ifrs_units(facts, "CurrentLeaseLiabilities"), end, forms) or 0.0
        lease_noncurrent = instant(ifrs_units(facts, "NoncurrentLeaseLiabilities"), end, forms) or 0.0
        fcf = free_cash_flow(cfo, capex) if cfo is not None else None
        rows.append({
            "period": f"FY{end[:4]}",
            "period_end": end,
            "currency": "CHF",
            "revenue": revenue,
            "revenue_growth": (revenue / previous_revenue - 1.0) if revenue and previous_revenue else None,
            "gross_profit": gross_profit,
            "gross_margin": gross_profit / revenue if gross_profit and revenue else None,
            "operating_income": operating_income,
            "operating_margin": operating_income / revenue if operating_income and revenue else None,
            "net_income": net_income,
            "net_margin": net_income / revenue if net_income and revenue else None,
            "cfo": cfo,
            "capex": capex,
            "fcf": fcf,
            "fcf_margin": fcf / revenue if fcf and revenue else None,
            "da": da,
            "sbc": sbc,
            "buyback": None,
            "equity": equity,
            "cash_and_securities": cash,
            "inventory": inventory,
            "assets": assets,
            "operating_leases": lease_current + lease_noncurrent,
            "total_debt": 0.0,
        })
        if revenue:
            previous_revenue = revenue

    # 2026 YTD figures from the Q3 2026 6-K (Exhibit 99.1, 2026-11-10).
    onon_2026_9m = {
        "revenue": 2_613.6e6, "operating_income": 431.9e6, "net_income": 371.0e6,
        "cfo": 413.3e6, "capex": 84.6e6, "da": 116.7e6, "sbc": 50.4e6,
    }
    onon_2025_9m = {
        "revenue": 2_270.2e6, "operating_income": 294.5e6, "net_income": 134.6e6,
        "cfo": 246.4e6, "capex": 50.0e6, "da": 92.9e6, "sbc": 49.7e6,
    }
    fy25 = rows[-1]
    ttm_chf = {key: fy25[key] + onon_2026_9m[key] - onon_2025_9m[key] for key in onon_2026_9m}
    ttm_chf["fcf"] = free_cash_flow(ttm_chf["cfo"], ttm_chf["capex"])
    latest_balance_chf = {
        "equity": 2_175.9e6, "cash": 1_339.0e6, "securities": 0.0,
        "debt": 0.0, "lease_liabilities": 732.6e6,
        "cash_and_securities": 1_339.0e6,
    }
    net_cash_chf = latest_balance_chf["cash"] - latest_balance_chf["lease_liabilities"]
    latest_balance = {
        "equity": 2_175.9e6 / FX_CHF_PER_USD,
        "cash": 1_339.0e6 / FX_CHF_PER_USD,
        "securities": 0.0,
        "debt": 0.0,
        "finance_leases": 732.6e6 / FX_CHF_PER_USD,
        "cash_and_securities": 1_339.0e6 / FX_CHF_PER_USD,
        "net_debt": -net_cash_chf / FX_CHF_PER_USD,
    }
    ttm_usd = {key: value / FX_CHF_PER_USD for key, value in ttm_chf.items()}
    ttm_rows = dict(rows[-1])
    ttm_rows.update({
        "period": "TTM_2026Q3",
        "period_end": "2026-09-30",
        "currency": "CHF",
        "revenue": ttm_chf["revenue"],
        "revenue_growth": None,
        "gross_profit": 1_766.0e6 + 1_893.6e6 - 1_418.3e6,
        "gross_margin": (1_766.0e6 + 1_893.6e6 - 1_418.3e6) / ttm_chf["revenue"],
        "operating_income": ttm_chf["operating_income"],
        "operating_margin": ttm_chf["operating_income"] / ttm_chf["revenue"],
        "net_income": ttm_chf["net_income"],
        "net_margin": ttm_chf["net_income"] / ttm_chf["revenue"],
        "cfo": ttm_chf["cfo"],
        "capex": ttm_chf["capex"],
        "fcf": ttm_chf["fcf"],
        "fcf_margin": ttm_chf["fcf"] / ttm_chf["revenue"],
        "da": ttm_chf["da"],
        "sbc": ttm_chf["sbc"],
        "equity": latest_balance_chf["equity"],
        "cash_and_securities": latest_balance_chf["cash"],
        "inventory": 495.7e6,
        "assets": 3_661.1e6,
        "operating_leases": 732.6e6,
        "total_debt": 0.0,
    })
    rows.append(ttm_rows)

    summary = {
        "ticker": "ONON",
        "company": "On Holding AG",
        "cik": "0001858985",
        "as_of": "2026-09-30",
        "currency": "CHF",
        "fx_chf_per_usd": FX_CHF_PER_USD,
        "source": "SEC IFRS company facts (CIK 0001858985) + Q3 2026 6-K (2026-11-10)",
        "ttm": ttm_usd,
        "ttm_chf": ttm_chf,
        "latest_balance": latest_balance,
        "latest_balance_chf": latest_balance_chf,
        "non_operating_assets": 0,
        "ytd_revenue_growth": onon_2026_9m["revenue"] / onon_2025_9m["revenue"] - 1.0,
        "revenue_cagr_fy2021_fy2025": cagr(fy25["revenue"], rows[0]["revenue"], 4),
        "fcf_margin": ttm_chf["fcf"] / ttm_chf["revenue"],
        "operating_margin": ttm_chf["operating_income"] / ttm_chf["revenue"],
    }
    return {"rows": rows, "summary": summary}


def write_outputs(ticker: str, rows: list[dict], summary: dict) -> None:
    output_dir = ROOT / "research" / ticker / "data"
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "financials.csv"
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("" if value is None else value) for key, value in row.items()})
    (output_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{ticker}: {csv_path.relative_to(ROOT)} + summary.json")


def main() -> None:
    deck = build_deck()
    onon = build_onon()
    write_outputs("DECK", deck["rows"], deck["summary"])
    write_outputs("ONON", onon["rows"], onon["summary"])
    for name, data in (("DECK", deck), ("ONON", onon)):
        ttm = data["summary"]["ttm"]
        print(
            f"  {name} TTM revenue {ttm['revenue']/1e9:.2f}B, EBIT {ttm['operating_income']/1e9:.2f}B, "
            f"FCF {ttm['fcf']/1e9:.2f}B"
        )


if __name__ == "__main__":
    main()
