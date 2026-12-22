#!/usr/bin/env python3
"""Residual-income (excess-return) valuation for East West Bancorp (EWBC).

Banks are valued off book value and return on equity, not off EBIT/capex:

    V0 = B0 + sum_t (ROE_t - COE) * B_(t-1) / (1+COE)^t
             + (ROE_terminal - COE) * B_T / ((COE - g) * (1+COE)^T)

Book value rolls forward with clean-surplus accounting (B_t = B_(t-1) + EPS_t
- DPS_t). The payout ratio rises linearly to the terminal-consistent level
(1 - g / ROE_terminal) so that book growth converges to terminal growth.

Cross-checks: justified P/B = (normalized ROE - g) / (COE - g), and TTM EPS
× a bank P/E anchor. The central intrinsic value is the average of the three
methods; the base residual-income value is the conservative anchor.

Usage: PYTHONPATH=src python scripts/run_ewbc_valuation.py
"""

from __future__ import annotations

import json
from pathlib import Path

from investment_memo.metrics import margin_of_safety
from investment_memo.policy import (
    buy_price_at_buffer,
    price_status,
    required_buffer,
    safety_score,
)

ROOT = Path(__file__).resolve().parents[1]


def residual_income(
    bvps: float,
    roe_path: list[float],
    terminal_roe: float,
    payout_start: float,
    coe: float,
    terminal_growth: float,
) -> dict:
    n = len(roe_path)
    terminal_payout = 1.0 - terminal_growth / terminal_roe
    book = bvps
    pv_ri = 0.0
    pv_div = 0.0
    rows = []
    for t, roe in enumerate(roe_path, start=1):
        payout = payout_start + (terminal_payout - payout_start) * (t - 1) / (n - 1)
        eps = roe * book
        dps = eps * payout
        ri = (roe - coe) * book
        pv_ri += ri / (1.0 + coe) ** t
        pv_div += dps / (1.0 + coe) ** t
        rows.append(
            {
                "year": t,
                "roe": round(roe, 4),
                "payout": round(payout, 4),
                "eps": round(eps, 2),
                "dps": round(dps, 2),
                "book_value_per_share": round(book + eps - dps, 2),
                "residual_income": round(ri, 2),
            }
        )
        book += eps - dps
    ri_terminal = (terminal_roe - coe) * book
    terminal_value = ri_terminal / (coe - terminal_growth)
    value = bvps + pv_ri + terminal_value / (1.0 + coe) ** n
    # Dividend-discount cross-check must reconcile with the RI value.
    ddm_value = pv_div + (terminal_roe - terminal_growth) * book / (coe - terminal_growth) / (
        (1.0 + coe) ** n
    )
    return {
        "per_share": value,
        "pv_residual_income": pv_ri,
        "pv_terminal_residual_income": terminal_value / (1.0 + coe) ** n,
        "terminal_book_value_per_share": book,
        "terminal_payout": terminal_payout,
        "ddm_cross_check": ddm_value,
        "rows": rows,
    }


def implied_coe(bvps, roe_path, terminal_roe, payout_start, terminal_growth, price) -> float | None:
    """Solve for the cost of equity that makes the RI value equal to ``price``."""
    low, high = 0.05, 0.20
    value_low = residual_income(bvps, roe_path, terminal_roe, payout_start, low, terminal_growth)["per_share"]
    value_high = residual_income(bvps, roe_path, terminal_roe, payout_start, high, terminal_growth)["per_share"]
    if not value_high <= price <= value_low:
        return None
    for _ in range(100):
        mid = (low + high) / 2.0
        value = residual_income(bvps, roe_path, terminal_roe, payout_start, mid, terminal_growth)["per_share"]
        if value > price:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def implied_roe_shift(bvps, roe_path, terminal_roe, payout_start, coe, terminal_growth, price) -> float | None:
    """Uniform ROE shift (decimal) that makes the model value equal ``price``."""
    low, high = -0.08, 0.08
    def value_at(delta: float) -> float:
        path = [max(r + delta, 0.0) for r in roe_path]
        return residual_income(bvps, path, max(terminal_roe + delta, 0.0), payout_start, coe, terminal_growth)["per_share"]
    if not value_at(low) <= price <= value_at(high):
        return None
    for _ in range(100):
        mid = (low + high) / 2.0
        if value_at(mid) < price:
            low = mid
        else:
            high = mid
    return (low + high) / 2.0


def main() -> None:
    cfg = json.loads((ROOT / "configs" / "EWBC.json").read_text(encoding="utf-8"))
    price = float(cfg["price"])
    shares = float(cfg["shares"])
    diluted_shares = float(cfg["diluted_shares"])
    bvps = float(cfg["book_value_per_share"])
    tbvps = float(cfg["tangible_book_value_per_share"])
    coe = float(cfg["cost_of_equity"])
    g = float(cfg["terminal_growth"])
    payout_start = float(cfg["payout_start"])

    results = {}
    for scenario in cfg["scenarios"]:
        results[scenario["name"]] = residual_income(
            bvps, scenario["roe_path"], scenario["terminal_roe"], payout_start, coe, g
        )
        results[scenario["name"]]["rationale"] = scenario["rationale"]

    # --- cross-checks ------------------------------------------------------
    normalized_roe = float(cfg["cross_check"]["normalized_roe"])
    justified_pb = (normalized_roe - g) / (coe - g)
    pb_value = justified_pb * bvps
    ttm_eps = 10.52  # TTM diluted EPS, 10-Q Q3 2026 + FY2025 bridge
    pe_anchor = float(cfg["cross_check"]["justified_pe"])
    pe_value = ttm_eps * pe_anchor
    ri_base = results["base"]["per_share"]
    central = (ri_base + pb_value + pe_value) / 3.0

    buf = required_buffer(
        predictability=cfg["policy"]["predictability"],
        capital_profile=cfg["policy"]["capital_profile"],
        moat_score=cfg["policy"]["moat_score"],
        financial_score=cfg["policy"]["financial_score"],
    )
    required = float(buf["required_buffer"])
    buy = buy_price_at_buffer(central, required)
    bear_buy = buy_price_at_buffer(results["bear"]["per_share"], required)
    mos = margin_of_safety(price, central)
    irr_base = implied_coe(
        bvps, cfg["scenarios"][1]["roe_path"], cfg["scenarios"][1]["terminal_roe"], payout_start, g, price
    )
    roe_shift = implied_roe_shift(
        bvps, cfg["scenarios"][1]["roe_path"], cfg["scenarios"][1]["terminal_roe"], payout_start, coe, g, price
    )

    sensitivity = []
    for test_coe in (0.085, 0.09, 0.095, 0.10, 0.105):
        row = {"coe": test_coe, "values": {}}
        for test_terminal in (0.105, 0.115, 0.125):
            value = residual_income(
                bvps, cfg["scenarios"][1]["roe_path"], test_terminal, payout_start, test_coe, g
            )["per_share"]
            row["values"][f"{test_terminal:.3f}"] = round(value, 2)
        sensitivity.append(row)

    payload = {
        "ticker": cfg["ticker"],
        "company": cfg["company"],
        "model": cfg["model"],
        "as_of": cfg["as_of"],
        "price": price,
        "shares": shares,
        "diluted_shares": diluted_shares,
        "market_cap": price * shares,
        "net_debt": 0,
        "non_operating_assets": 0,
        "minority_interest": 0,
        "book_value": bvps * shares,
        "tangible_book_value": tbvps * shares,
        "book_value_per_share": bvps,
        "tangible_book_value_per_share": tbvps,
        "price_to_book": price / bvps,
        "price_to_tangible_book": price / tbvps,
        "ttm_eps": ttm_eps,
        "ttm_pe": price / ttm_eps,
        "dividend_yield": 3.20 / price,
        "roe_ttm": 0.1631,
        "rotce_ttm": 0.1718,
        "scenarios": {
            name: {
                "name": name,
                "per_share": round(data["per_share"], 2),
                "pv_residual_income": round(data["pv_residual_income"], 2),
                "pv_terminal_residual_income": round(data["pv_terminal_residual_income"], 2),
                "terminal_book_value_per_share": round(data["terminal_book_value_per_share"], 2),
                "terminal_payout": round(data["terminal_payout"], 3),
                "ddm_cross_check": round(data["ddm_cross_check"], 2),
                "rationale": data["rationale"],
                "rows": data["rows"],
            }
            for name, data in results.items()
        },
        "cross_check": {
            "normalized_roe": normalized_roe,
            "justified_pb": round(justified_pb, 3),
            "pb_roe_value": round(pb_value, 2),
            "pe_anchor": pe_anchor,
            "pe_value": round(pe_value, 2),
            "residual_income_base": round(ri_base, 2),
            "central_intrinsic": round(central, 2),
        },
        "intrinsic_value": round(central, 2),
        "base_margin_of_safety": mos,
        "implied_return": {
            "coe": coe,
            "terminal_growth": g,
            "years": cfg["years"],
            "irr_at_current_price": irr_base,
            "entry_price_at_hurdle": None,
            "implied_roe_shift": roe_shift,
            "price_ladder": [
                {"label": "price", "value": price},
                {"label": "central intrinsic", "value": round(central, 2)},
                {"label": "buy @30% buffer", "value": round(buy, 2)},
                {"label": "buy @20% buffer", "value": round(buy_price_at_buffer(central, 0.20), 2)},
                {"label": "bear value", "value": round(results["bear"]["per_share"], 2)},
                {"label": "bull value", "value": round(results["bull"]["per_share"], 2)},
            ],
        },
        "policy": {
            **buf,
            "buy_price": round(buy, 2),
            "deep_value_price": round(bear_buy, 2),
            "safety_score": safety_score(mos, required),
            "price_status": price_status(price, buy),
            "implied_irr_base": irr_base,
            "hurdle": cfg["cost_of_equity"],
        },
        "sensitivity": {
            "coe": [row["coe"] for row in sensitivity],
            "terminal_roe": [0.105, 0.115, 0.125],
            "table": [[row["values"][f"{k:.3f}"] for k in (0.105, 0.115, 0.125)] for row in sensitivity],
        },
    }
    out = ROOT / "research" / "EWBC" / "data" / "valuation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"EWBC @ ${price:.2f}  market cap ${price*shares/1e9:.2f}B")
    print(f"  book ${bvps:.2f} / tangible ${tbvps:.2f}  ->  P/B {price/bvps:.2f}x, P/TBV {price/tbvps:.2f}x")
    print(
        f"  residual income: bear ${results['bear']['per_share']:.2f}  "
        f"base ${results['base']['per_share']:.2f}  bull ${results['bull']['per_share']:.2f}"
    )
    print(
        f"  cross-check: P/B-ROE ${pb_value:.2f} (justified {justified_pb:.2f}x), "
        f"P/E ${pe_value:.2f}; central ${central:.2f}"
    )
    print(f"  MOS {mos:.1%}  required buffer {required:.0%}  buy ${buy:.2f}  status {price_status(price, buy)}")
    print(f"  implied COE at price {irr_base:.2%} (hurdle {coe:.1%}); implied ROE shift {roe_shift:+.2%}")
    print(f"  Wrote {out}")


if __name__ == "__main__":
    main()
