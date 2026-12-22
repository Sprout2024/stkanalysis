#!/usr/bin/env python3
"""Peter Lynch lens for On Holding (ONON).

Computes the numbers Lynch actually looks at: the six-category classification,
the PEG ratio under several earnings definitions, the balance-sheet quality
checks (cash, debt, inventories), retail-specific ratios (DTC share, store
count, inventory / sales), insider economics, and the "tenbagger" arithmetic.

Everything is derived from committed data:

  * research/ONON/data/financials.csv   (SEC IFRS facts, CHF)
  * research/ONON/data/summary.json     (TTM bridge)
  * research/ONON/data/valuation.json   (price, FX, market cap)
  * ONON FY2024 / FY2025 20-F (store count, doors, ownership) — hard-coded
    with source notes below because the 20-F stores those as narrative text.

Writes research/ONON/data/lynch.json.

Usage:
    PYTHONPATH=src python scripts/lynch_onon.py
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research" / "ONON" / "data"

FX_CHF_PER_USD = 1.1594  # Yahoo CHF=X, 2026-12-11

# 20-F FY2024: "19 retail stores operated by us" + "30 smaller format
# mall-based stores in China" + "approximately 10,500 retail stores" of
# wholesale distribution.
STORES_FY2024 = {"own_ex_china": 19, "china": 30, "total": 49, "wholesale_doors": 10_500}
# 20-F FY2025: "67 retail locations": 14 Americas, 10 Europe, 5 APAC ex-China,
# 38 China (incl. Hong Kong).
STORES_FY2025 = {"own_ex_china": 29, "china": 38, "total": 67}


def load_rows() -> list[dict]:
    with open(DATA / "financials.csv", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def as_float(row: dict, key: str) -> float:
    value = row.get(key)
    return float(value) if value not in ("", None) else 0.0


def pct(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def main() -> None:
    rows = load_rows()
    summary = json.loads((DATA / "summary.json").read_text(encoding="utf-8"))
    valuation = json.loads((DATA / "valuation.json").read_text(encoding="utf-8"))

    price = valuation["price"]                       # USD
    diluted = valuation["diluted_shares"]            # Class A equivalent
    ttm = summary["ttm_chf"]
    ttm_usd = summary["ttm"]
    fx = FX_CHF_PER_USD

    # --- reported and adjusted earnings, CHF -------------------------------
    # Adjusted net income = IFRS net income excluding share-based compensation,
    # per the company's own reconciliation (20-F FY2025 / 6-K Q3 2026).
    # Values in CHF millions, kept in raw CHF for the arithmetic below.
    adj_ni_m = {
        "FY2024": 283.4 + 33.9,
        "FY2025": 239.0 + 27.5,
        "9M2025": 164.0 + 18.9,
        "9M2026": 379.0 + 42.2,
    }
    adj_ni_ttm = (adj_ni_m["FY2025"] + adj_ni_m["9M2026"] - adj_ni_m["9M2025"]) * 1e6

    tax = 0.20

    # FY2026E, reported basis: 9M actual + Q4 at the guided mid-point
    # (revenue CHF 3.515B, adj. EBITDA margin 21.25% incl. tariff refunds).
    q4_revenue = 3.515e9 - 2.6136e9
    q4_ebitda = q4_revenue * 0.2125
    q4_ebit = q4_ebitda - 0.045 * q4_revenue
    q4_adj_ni = q4_ebit * (1 - tax) + 5e6  # ~CHF 5M net interest income
    fy2026_adj_ni = adj_ni_m["9M2026"] * 1e6 + q4_adj_ni

    # FY2026E, normalised: strip the CHF 52.6M tariff refund and the FX swing,
    # i.e. the ex-refund guidance (adj. EBITDA margin 19.75%).
    fy2026_ebitda_ex = 3.515e9 * 0.1975
    fy2026_ebit_ex = fy2026_ebitda_ex - 0.045 * 3.515e9
    fy2026_core_ni = fy2026_ebit_ex * (1 - tax)

    # FY2027E: revenue +16%, adj. EBITDA margin 21.5% (management's 22% target
    # is a 2029 ambition, so 2027 is modelled below it).
    fy2027_rev = 3.515e9 * 1.16
    fy2027_ebit = fy2027_rev * 0.215 - 0.044 * fy2027_rev
    fy2027_core_ni = fy2027_ebit * (1 - tax)

    # Trailing core earnings: EBIT after tax (the valuation model's "core").
    core_ni_ttm = ttm["operating_income"] * (1 - tax)

    def eps_usd(net_income: float, shares: float = diluted) -> float:
        """CHF net income -> USD EPS on the Class-A equivalent share count."""
        return (net_income / shares) / fx

    reported_ttm_eps_usd = eps_usd(ttm["net_income"])
    adjusted_ttm_eps_usd = eps_usd(adj_ni_ttm)
    core_ttm_eps_usd = eps_usd(core_ni_ttm)
    fy2026_eps_usd = eps_usd(fy2026_adj_ni)
    fy2026_normalised_eps_usd = eps_usd(fy2026_core_ni)
    fy2027_eps_usd = eps_usd(fy2027_core_ni)

    pe_reported = price / reported_ttm_eps_usd
    pe_adjusted = price / adjusted_ttm_eps_usd
    pe_core = price / core_ttm_eps_usd
    pe_fy2026_norm = price / fy2026_normalised_eps_usd
    pe_fy2027 = price / fy2027_eps_usd

    # Growth rate used for PEG. The clean number is the normalised FY2026 ->
    # FY2027 earnings growth (tariff refunds and FX stripped from both years);
    # the 3-year EBIT CAGR and the 2021-2025 revenue CAGR bracket it.
    growth_norm = fy2027_core_ni / fy2026_core_ni - 1.0
    ebit_cagr_3y = (377.0 / 85.1) ** (1 / 3) - 1.0
    rev_cagr_4y = (3014.0 / 724.6) ** (1 / 4) - 1.0
    # A 2026 -> 2029 EPS path anchored on the Investor Day targets
    # (revenue CHF 5.6B, adj. EBITDA 22.5%): use it as the long-run growth.
    e2029_rev = 5.6e9
    e2029_ebit = e2029_rev * 0.225 - 0.043 * e2029_rev
    e2029_core_ni = e2029_ebit * (1 - tax)
    e2029_eps = eps_usd(e2029_core_ni, shares=320e6)  # $1B buyback shrinks the count
    growth_3y = (e2029_eps / fy2026_normalised_eps_usd) ** (1 / 3) - 1.0

    peg_reported = pe_reported / (growth_3y * 100)
    peg_adjusted = pe_adjusted / (growth_3y * 100)
    peg_forward = pe_fy2027 / (growth_3y * 100)
    peg_norm = pe_fy2026_norm / (growth_norm * 100)

    # --- balance sheet, Lynch's "cash, debt, inventories" ------------------
    net_cash_chf = summary["latest_balance_chf"]["cash"] - summary["latest_balance_chf"]["lease_liabilities"]
    net_cash_usd = net_cash_chf / fx
    cash_per_share = net_cash_usd / diluted
    pe_ex_cash = (price - cash_per_share) / fy2026_normalised_eps_usd

    latest = rows[-1]
    inventory = as_float(latest, "inventory")
    inventory_ratio = inventory / as_float(latest, "revenue")
    ttm_inventory_usd = inventory / fx

    # Inventory growth vs sales growth: compare Dec-25 to the 9M-26 balance.
    inventory_growth = 495.7 / 419.8 - 1.0
    sales_growth_9m = 2613.6 / 2270.2 - 1.0

    # --- retail metrics ----------------------------------------------------
    dtc_share_2024 = 0.407  # 20-F FY2024
    dtc_share_2025 = 0.418  # 20-F FY2025
    dtc_share_9m26 = 1103.8 / 2613.6
    store_growth = STORES_FY2025["total"] / STORES_FY2024["total"] - 1.0
    sales_per_store_2025 = 3014.0e6 / STORES_FY2025["total"]  # crude, mixes channels
    sbc_ttm = ttm["sbc"]
    sbc_pct_revenue = sbc_ttm / ttm["revenue"]
    sbc_pct_adj_ni = sbc_ttm / adj_ni_ttm

    # --- "tenbagger" arithmetic -------------------------------------------
    import math

    tenbagger_years = 10
    required_cagr_10y = 10 ** (1 / tenbagger_years) - 1.0
    double_years = math.log(2) / math.log(1 + growth_3y)

    # --- Lynch fair-value bands -------------------------------------------
    # Fair P/E = growth rate (PEG 1.0). Bands on the normalised FY2027E EPS,
    # with a PEG 1.0 anchor on trailing adjusted EPS as the buy trigger.
    fair_bands = {
        "peg_0.8_fy2027": 0.8 * (growth_3y * 100) * fy2027_eps_usd,
        "peg_1.0_fy2027": 1.0 * (growth_3y * 100) * fy2027_eps_usd,
        "peg_1.2_fy2027": 1.2 * (growth_3y * 100) * fy2027_eps_usd,
        "peg_1.0_adj_ttm": (growth_3y * 100) * adjusted_ttm_eps_usd,
        "peg_0.8_adj_ttm": 0.8 * (growth_3y * 100) * adjusted_ttm_eps_usd,
    }

    # PEG matrix: fair P/E = growth rate; price = growth × EPS. Growth cases
    # bracket the management plan (16% = revenue target only, no margin gain;
    # 20% = partial margin gain; 26% = full 2029 target plus buyback).
    growth_cases = {"g16": 0.16, "g20": 0.20, "g26": 0.26}
    eps_bases = {
        "reported_ttm": reported_ttm_eps_usd,
        "adjusted_ttm": adjusted_ttm_eps_usd,
        "fy2027e_normalised": fy2027_eps_usd,
    }
    peg_matrix = {
        base: {case: round(growth * (eps * 100) / 10, 2) for case, growth in growth_cases.items()}
        for base, eps in eps_bases.items()
    }
    # fair price = PEG × growth% × EPS  -> growth(0.20) * 100 = 20 as P/E
    peg_matrix = {
        base: {case: round(growth * 100 * eps, 2) for case, growth in growth_cases.items()}
        for base, eps in eps_bases.items()
    }

    # Five-year record straight from the FY2025 20-F summary table.
    history = {
        "2021": {"revenue_chf_m": 724.6, "operating_result_chf_m": -141.1, "net_income_chf_m": -170.2,
                 "adj_ebitda_chf_m": None, "adj_eps_class_a_chf": None},
        "2022": {"revenue_chf_m": 1222.1, "operating_result_chf_m": 85.1, "net_income_chf_m": 57.7,
                 "adj_ebitda_chf_m": None, "adj_eps_class_a_chf": None},
        "2023": {"revenue_chf_m": 1792.1, "operating_result_chf_m": 180.2, "net_income_chf_m": 79.6,
                 "adj_ebitda_chf_m": 276.9, "adj_eps_class_a_chf": 0.35},
        "2024": {"revenue_chf_m": 2318.3, "operating_result_chf_m": 211.6, "net_income_chf_m": 242.3,
                 "adj_ebitda_chf_m": 387.6, "adj_eps_class_a_chf": 0.98},
        "2025": {"revenue_chf_m": 3014.0, "operating_result_chf_m": 377.0, "net_income_chf_m": 203.7,
                 "adj_ebitda_chf_m": 567.0, "adj_eps_class_a_chf": 0.81},
        "TTM_2026Q3": {"revenue_chf_m": round(ttm["revenue"] / 1e6, 1),
                        "operating_result_chf_m": round(ttm["operating_income"] / 1e6, 1),
                        "net_income_chf_m": round(ttm["net_income"] / 1e6, 1),
                        "adj_ebitda_chf_m": 599.1 + 131.0 - 436.0,
                        "adj_eps_class_a_chf": None},
    }
    price_meta = {"high_52w": 51.08, "low_52w": 26.365}
    off_high = price / price_meta["high_52w"] - 1.0
    above_low = price / price_meta["low_52w"] - 1.0

    payload = {
        "ticker": "ONON",
        "framework": "peter_lynch",
        "as_of": "2026-12-13",
        "price_usd": price,
        "fx_chf_per_usd": fx,
        "diluted_shares_m": round(diluted / 1e6, 1),
        "market_cap_usd_b": round(price * diluted / 1e9, 2),
        "category": "fast_grower",
        "growth": {
            "revenue_cagr_2021_2025": pct(rev_cagr_4y),
            "ebit_cagr_2022_2025": pct(ebit_cagr_3y),
            "normalised_eps_growth_2026e_2027e": pct(growth_norm),
            "eps_cagr_2026e_2029e_targets": pct(growth_3y),
        },
        "earnings": {
            "reported_ttm_eps_usd": round(reported_ttm_eps_usd, 2),
            "adjusted_ttm_eps_usd": round(adjusted_ttm_eps_usd, 2),
            "core_ttm_eps_usd": round(core_ttm_eps_usd, 2),
            "fy2026e_eps_usd": round(fy2026_eps_usd, 2),
            "fy2026e_normalised_eps_usd": round(fy2026_normalised_eps_usd, 2),
            "fy2027e_normalised_eps_usd": round(fy2027_eps_usd, 2),
            "fy2029e_target_eps_usd": round(e2029_eps, 2),
            "adjusted_ttm_net_income_chf_m": round(adj_ni_ttm / 1e6, 1),
            "fy2026e_adjusted_net_income_chf_m": round(fy2026_adj_ni / 1e6, 1),
        },
        "valuation": {
            "pe_reported_ttm": round(pe_reported, 1),
            "pe_adjusted_ttm": round(pe_adjusted, 1),
            "pe_core_ttm": round(pe_core, 1),
            "pe_fy2026e_normalised": round(pe_fy2026_norm, 1),
            "pe_fy2027e_normalised": round(pe_fy2027, 1),
            "peg_on_reported_ttm": round(peg_reported, 2),
            "peg_on_adjusted_ttm": round(peg_adjusted, 2),
            "peg_on_fy2027e": round(peg_forward, 2),
            "peg_on_normalised_2026e": round(peg_norm, 2),
            "pe_ex_net_cash_fy2026e": round(pe_ex_cash, 1),
        },
        "balance_sheet": {
            "net_cash_chf_m": round(net_cash_chf / 1e6, 1),
            "net_cash_usd_m": round(net_cash_usd / 1e6, 1),
            "net_cash_per_share_usd": round(cash_per_share, 2),
            "interest_bearing_debt_chf_m": 0.0,
            "inventory_chf_m": round(inventory / 1e6, 1),
            "inventory_pct_ttm_revenue": round(inventory_ratio, 4),
            "inventory_growth_yoy": round(inventory_growth, 4),
            "sales_growth_9m_yoy": round(sales_growth_9m, 4),
        },
        "retail": {
            "dtc_share_2024": dtc_share_2024,
            "dtc_share_2025": dtc_share_2025,
            "dtc_share_9m2026": round(dtc_share_9m26, 4),
            "stores_2024": STORES_FY2024,
            "stores_2025": STORES_FY2025,
            "store_growth_2024_2025": round(store_growth, 4),
            "revenue_per_store_chf_m_2025": round(sales_per_store_2025 / 1e6, 1),
        },
        "shareholder": {
            "insider_economic_pct": 0.168,
            "insider_voting_pct": 0.571,
            "largest_outside_holder": "FMR LLC 10.0% of Class A",
            "sbc_pct_revenue": round(sbc_pct_revenue, 4),
            "sbc_pct_adjusted_net_income": round(sbc_pct_adj_ni, 4),
            "buyback_authorization_usd_b": 1.0,
        },
        "tenbagger": {
            "required_cagr_for_10x_in_10y": round(required_cagr_10y, 4),
            "years_to_double_at_current_growth": round(double_years, 1),
        },
        "fair_value_bands_usd": {k: round(v, 2) for k, v in fair_bands.items()},
        "peg_matrix_usd": peg_matrix,
        "growth_cases": growth_cases,
        "history": history,
        "price_range": {
            "high_52w": price_meta["high_52w"],
            "low_52w": price_meta["low_52w"],
            "off_high": round(off_high, 4),
            "above_low": round(above_low, 4),
        },
    }

    out = DATA / "lynch.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("ONON · Peter Lynch lens")
    print(f"  price ${price:.2f}  P/E reported {pe_reported:.1f}x  adjusted {pe_adjusted:.1f}x  core {pe_core:.1f}x")
    print(f"  FY2026E EPS ${fy2026_eps_usd:.2f} (normalised ${fy2026_normalised_eps_usd:.2f}); "
          f"FY2027E ${fy2027_eps_usd:.2f}; FY2029E target ${e2029_eps:.2f}")
    print(f"  growth: 2026→2027 {growth_norm:.1%}; 2026→2029 {growth_3y:.1%}")
    print(f"  PEG: reported {peg_reported:.2f}  adjusted {peg_adjusted:.2f}  forward {peg_forward:.2f}")
    print(f"  net cash ${net_cash_usd/1e6:.0f}M (${cash_per_share:.2f}/sh); P/E ex-cash {pe_ex_cash:.1f}x")
    print(f"  fair value bands (PEG): 0.8 ${fair_bands['peg_0.8_fy2027']:.2f}, "
          f"1.0 ${fair_bands['peg_1.0_fy2027']:.2f}, 1.2 ${fair_bands['peg_1.2_fy2027']:.2f}")
    print(f"  wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
