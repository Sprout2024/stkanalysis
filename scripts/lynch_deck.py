#!/usr/bin/env python3
"""Peter Lynch lens for Deckers (DECK), as the contrast piece to ONON.

DECK is a March-fiscal-year US GAAP filer whose EPS history needs a split
adjustment: the diluted share count jumps from 27.8M (FY2022) to 160.1M
(FY2023), i.e. a 6-for-1 split in 2022. Pre-split EPS is divided by 6 so the
growth series is comparable. Everything else comes from committed data:

  * research/DECK/data/financials.csv
  * research/DECK/data/summary.json
  * research/DECK/data/valuation.json
  * FY2026 10-K (203 stores, buyback authorisation, EPS)
  * FY2027 Q2 8-K (guidance, DTC comp, buyback price)
  * Form 4 filings (no open-market insider purchases in the last year)

Writes research/DECK/data/lynch.json.

Usage:
    PYTHONPATH=src python scripts/lynch_deck.py
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "research" / "DECK" / "data"

SPLIT = 6.0  # 2022 6-for-1 split: 27.8M diluted -> 160.1M diluted shares


def load_rows() -> list[dict]:
    with open(DATA / "financials.csv", encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> None:
    rows = load_rows()
    summary = json.loads((DATA / "summary.json").read_text(encoding="utf-8"))
    valuation = json.loads((DATA / "valuation.json").read_text(encoding="utf-8"))

    price = valuation["price"]                    # USD
    diluted = valuation["diluted_shares"]         # 136.9M
    basic = valuation["shares"]                   # 133.7M

    fy = {row["period"]: row for row in rows if row["period"].startswith("FY")}

    def value(year: str, key: str) -> float:
        raw = fy[year].get(key)
        return float(raw) if raw not in ("", None) else 0.0

    # --- EPS history, split-adjusted ---------------------------------------
    # Reported diluted EPS: computed from net income / diluted shares for the
    # years where the 10-K does not print it; pre-split years divided by 6.
    eps = {
        "FY2018": 3.58 / SPLIT,
        "FY2019": 8.84 / SPLIT,
        "FY2020": 9.62 / SPLIT,
        "FY2021": 13.47 / SPLIT,
        "FY2022": 16.26 / SPLIT,
        "FY2023": 516.8e6 / 160.1e6,
        "FY2024": 759.6e6 / 156.3e6,
        "FY2025": 966.1e6 / 152.7e6,
        "FY2026": 1024.1e6 / 145.8e6,
    }
    ttm_eps = summary["ttm"]["net_income"] / diluted

    eps_5y_cagr = (eps["FY2026"] / eps["FY2021"]) ** (1 / 5) - 1.0
    eps_3y_cagr = (eps["FY2026"] / eps["FY2023"]) ** (1 / 3) - 1.0
    revenue_5y_cagr = (value("FY2026", "revenue") / value("FY2021", "revenue")) ** (1 / 5) - 1.0

    # --- forward EPS --------------------------------------------------------
    # FY2027 guidance: EPS $7.80-7.95 including ~$0.52 of IEEPA tariff refunds.
    fy2027_eps_guidance_mid = (7.80 + 7.95) / 2
    fy2027_eps_normalised = fy2027_eps_guidance_mid - 0.52
    forward_growth = fy2027_eps_guidance_mid / eps["FY2026"] - 1.0
    normalised_growth = fy2027_eps_normalised / eps["FY2026"] - 1.0

    pe_ttm = price / ttm_eps
    pe_fy2027 = price / fy2027_eps_guidance_mid
    pe_fy2027_norm = price / fy2027_eps_normalised

    peg_5y = pe_ttm / (eps_5y_cagr * 100)
    peg_3y = pe_ttm / (eps_3y_cagr * 100)
    peg_forward = pe_fy2027 / (forward_growth * 100)
    peg_norm = pe_fy2027_norm / (normalised_growth * 100)

    # --- balance sheet / cash ----------------------------------------------
    net_cash = summary["latest_balance"]["net_debt"] * -1  # net_debt is negative
    net_cash_per_share = net_cash / basic
    pe_ex_cash = (price - net_cash_per_share) / ttm_eps

    latest = rows[-1]
    inventory = float(latest["inventory"])
    inventory_to_sales = inventory / float(latest["revenue"])
    inventory_yoy = 860.8 / 835.6 - 1.0     # 2026-09-30 vs 2025-09-30 (8-K)
    q2_sales_yoy = 1480.6 / 1430.8 - 1.0
    dtc_comp = -0.064                        # FY2027 Q2 DTC comparable

    # --- buybacks -----------------------------------------------------------
    buyback_fy2026 = value("FY2026", "buyback")
    buyback_h1_fy2027 = 637.5e6
    buyback_remaining = 4.4e9
    remaining_pct_cap = buyback_remaining / (price * basic)
    h1_avg_price = 98.77

    # --- "tenbagger" arithmetic --------------------------------------------
    # Use the forward growth (the only number Lynch would trust for a
    # decelerating brand); the historical 25% is inflated by margin expansion.
    double_years = math.log(2) / math.log(1 + forward_growth)
    required_10x_cagr = 10 ** (1 / 10) - 1.0

    # --- PEG matrix ---------------------------------------------------------
    growth_cases = {"g5": 0.05, "g9": 0.09, "g12": 0.12, "g15": 0.15, "g25": 0.25}
    eps_bases = {"ttm": ttm_eps, "fy2027e": fy2027_eps_guidance_mid}
    peg_matrix = {
        base: {case: round(growth * 100 * eps, 2) for case, growth in growth_cases.items()}
        for base, eps in eps_bases.items()
    }

    payload = {
        "ticker": "DECK",
        "framework": "peter_lynch",
        "as_of": "2026-12-13",
        "price_usd": price,
        "shares_basic_m": round(basic / 1e6, 1),
        "shares_diluted_m": round(diluted / 1e6, 1),
        "market_cap_usd_b": round(price * basic / 1e9, 2),
        "category": "stalwart_in_transition",
        "sectors": "footwear / consumer brand",
        "epsilon": "UGG + HOKA, both consumer-visible",
        "earnings": {
            "eps_fy2021_split_adj": round(eps["FY2021"], 2),
            "eps_fy2023": round(eps["FY2023"], 2),
            "eps_fy2024": round(eps["FY2024"], 2),
            "eps_fy2025": round(eps["FY2025"], 2),
            "eps_fy2026": round(eps["FY2026"], 2),
            "eps_ttm": round(ttm_eps, 2),
            "eps_fy2027e_guidance_mid": round(fy2027_eps_guidance_mid, 2),
            "eps_fy2027e_normalised": round(fy2027_eps_normalised, 2),
        },
        "growth": {
            "eps_cagr_5y": round(eps_5y_cagr, 4),
            "eps_cagr_3y": round(eps_3y_cagr, 4),
            "revenue_cagr_5y": round(revenue_5y_cagr, 4),
            "eps_growth_fy2027e": round(forward_growth, 4),
            "eps_growth_fy2027e_normalised": round(normalised_growth, 4),
        },
        "valuation": {
            "pe_ttm": round(pe_ttm, 1),
            "pe_fy2027e": round(pe_fy2027, 1),
            "pe_fy2027e_normalised": round(pe_fy2027_norm, 1),
            "peg_on_5y_eps_cagr": round(peg_5y, 2),
            "peg_on_3y_eps_cagr": round(peg_3y, 2),
            "peg_on_fy2027e": round(peg_forward, 2),
            "peg_on_fy2027e_normalised": round(peg_norm, 2),
            "pe_ex_net_cash": round(pe_ex_cash, 1),
        },
        "balance_sheet": {
            "net_cash_usd_m": round(net_cash / 1e6, 1),
            "net_cash_per_share_usd": round(net_cash_per_share, 2),
            "net_cash_pct_market_cap": round(net_cash / (price * basic), 4),
            "interest_bearing_debt_usd_m": 0.0,
            "inventory_usd_m": round(inventory / 1e6, 1),
            "inventory_pct_ttm_revenue": round(inventory_to_sales, 4),
            "inventory_yoy": round(inventory_yoy, 4),
            "q2_sales_yoy": round(q2_sales_yoy, 4),
        },
        "retail": {
            "stores_uggl": 141,
            "stores_hoka": 62,
            "stores_total": 203,
            "dtc_share_fy2026": 0.414,
            "dtc_comparable_fy2027q2": dtc_comp,
            "hoka_growth_fy2027q2": 0.068,
            "ugg_growth_fy2027q2": 0.035,
        },
        "shareholder": {
            "sbc_pct_revenue": 0.008,
            "buyback_fy2026_usd_m": round(buyback_fy2026 / 1e6, 1),
            "buyback_h1_fy2027_usd_m": round(buyback_h1_fy2027 / 1e6, 1),
            "buyback_remaining_usd_b": 4.4,
            "buyback_remaining_pct_cap": round(remaining_pct_cap, 4),
            "h1_fy2027_avg_price": h1_avg_price,
            "insider_open_market_purchases": "none in Form 4s reviewed (code A grants only)",
            "dividend": 0.0,
        },
        "tenbagger": {
            "required_cagr_for_10x_in_10y": round(required_10x_cagr, 4),
            "years_to_double_at_forward_growth": round(double_years, 1),
        },
        "peg_matrix_usd": peg_matrix,
        "growth_cases": growth_cases,
        "history": {
            "FY2021": {"revenue_usd_m": round(value("FY2021", "revenue") / 1e6, 1),
                        "operating_margin": round(value("FY2021", "operating_margin"), 4),
                        "eps_split_adj": round(eps["FY2021"], 2)},
            "FY2023": {"revenue_usd_m": round(value("FY2023", "revenue") / 1e6, 1),
                        "operating_margin": round(value("FY2023", "operating_margin"), 4),
                        "eps": round(eps["FY2023"], 2)},
            "FY2024": {"revenue_usd_m": round(value("FY2024", "revenue") / 1e6, 1),
                        "operating_margin": round(value("FY2024", "operating_margin"), 4),
                        "eps": round(eps["FY2024"], 2)},
            "FY2025": {"revenue_usd_m": round(value("FY2025", "revenue") / 1e6, 1),
                        "operating_margin": round(value("FY2025", "operating_margin"), 4),
                        "eps": round(eps["FY2025"], 2)},
            "FY2026": {"revenue_usd_m": round(value("FY2026", "revenue") / 1e6, 1),
                        "operating_margin": round(value("FY2026", "operating_margin"), 4),
                        "eps": round(eps["FY2026"], 2)},
            "TTM": {"revenue_usd_m": round(summary["ttm"]["revenue"] / 1e6, 1),
                    "operating_margin": round(summary["operating_margin"], 4),
                    "eps": round(ttm_eps, 2)},
        },
        "price_range": {
            "high_52w": 122.29,
            "low_52w": 74.13,
            "off_high": round(price / 122.29 - 1.0, 4),
            "above_low": round(price / 74.13 - 1.0, 4),
        },
        "judgement": {
            "fair_value_at_9pct_growth": round(9 * ttm_eps, 2),
            "fair_value_at_12pct_growth": round(12 * ttm_eps, 2),
            "lynch_buy_peg_0_8_at_9pct": round(0.8 * 9 * ttm_eps, 2),
            "dcf_buy_price_for_contrast": valuation["policy"]["buy_price"],
            "dcf_base_value_for_contrast": valuation["scenarios"]["base"]["per_share"],
        },
    }

    out = DATA / "lynch.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print("DECK · Peter Lynch lens")
    print(f"  price ${price:.2f}  P/E TTM {pe_ttm:.1f}x  FY2027E {pe_fy2027:.1f}x "
          f"(normalised {pe_fy2027_norm:.1f}x)")
    print(f"  EPS: FY2021 ${eps['FY2021']:.2f} -> FY2026 ${eps['FY2026']:.2f} "
          f"(5y CAGR {eps_5y_cagr:.1%}); FY2027E ${fy2027_eps_guidance_mid:.2f} "
          f"(+{forward_growth:.1%})")
    print(f"  PEG: 5y {peg_5y:.2f}  3y {peg_3y:.2f}  forward {peg_forward:.2f}  "
          f"normalised {peg_norm:.2f}")
    print(f"  net cash ${net_cash/1e6:.0f}M (${net_cash_per_share:.2f}/sh, "
          f"{net_cash/(price*basic):.1%} of cap); P/E ex-cash {pe_ex_cash:.1f}x")
    print(f"  fair value: 9% growth ${9*ttm_eps:.2f}, 12% growth ${12*ttm_eps:.2f}; "
          f"DCF base ${valuation['scenarios']['base']['per_share']:.2f}")
    print(f"  wrote {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
