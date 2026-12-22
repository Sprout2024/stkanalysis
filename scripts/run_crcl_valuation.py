#!/usr/bin/env python3
"""ARK-style stablecoin driver valuation for Circle (CRCL).

Model: 2031 USDC supply -> net revenue (take rate) -> EBITDA -> exit EV/EBITDA
-> equity value (plus net cash) -> per-share value. Probabilities are explicit.
"""
from __future__ import annotations
import json
from pathlib import Path
from investment_memo.policy import buy_price_at_buffer, price_status, required_buffer, safety_score
from investment_memo.metrics import margin_of_safety

ROOT = Path(__file__).resolve().parents[1]

def main() -> None:
    cfg = json.loads((ROOT / "configs" / "CRCL.json").read_text())
    price = cfg["price"]; shares = cfg["shares"]; diluted = cfg["diluted_shares"]
    net_cash = cfg["net_cash"]; base_usdc = cfg["base_usdc"]; years = cfg["forecast_years"]
    mcap = price * shares; ev = mcap - net_cash

    results = {}
    for s in cfg["scenarios"]:
        usdc = base_usdc * (1 + s["usdc_cagr"]) ** years
        net_rev = usdc * s["net_take_rate"]
        ebitda = net_rev * s["ebitda_margin"]
        exit_ev = ebitda * s["exit_ev_ebitda"]
        equity = exit_ev + net_cash
        per_share = equity / diluted
        results[s["name"]] = {
            "probability": s["probability"],
            "usdc_2031": usdc,
            "net_revenue_2031": net_rev,
            "ebitda_2031": ebitda,
            "exit_enterprise_value": exit_ev,
            "equity_value": equity,
            "per_share": per_share,
        }

    base = results["base"]
    weighted = sum(r["per_share"] * r["probability"] for r in results.values())
    irr = (weighted / price) ** (1 / years) - 1
    buf = required_buffer(
        predictability=cfg["policy"]["predictability"],
        capital_profile=cfg["policy"]["capital_profile"],
        moat_score=cfg["policy"]["moat_score"],
        financial_score=cfg["policy"]["financial_score"],
    )
    buy = buy_price_at_buffer(base["per_share"], float(buf["required_buffer"]))
    mos = margin_of_safety(price, base["per_share"])

    sensitivity = []
    cagrs = [0.0, 0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35]
    multiples = [8.0, 10.0, 12.0, 15.0, 18.0, 20.0, 25.0]
    for cagr in cagrs:
        row = []
        for mult in multiples:
            usdc = base_usdc * (1 + cagr) ** years
            net_rev = usdc * 0.016
            ebitda = net_rev * 0.55
            row.append(round((ebitda * mult + net_cash) / diluted, 2))
        sensitivity.append({"usdc_cagr": cagr, "values": row})

    payload = {
        "ticker": cfg["ticker"], "company": cfg["company"], "as_of": cfg["as_of"],
        "price": price, "shares": shares, "diluted_shares": diluted,
        "market_cap": mcap, "net_cash": net_cash, "enterprise_value": ev,
        "model": cfg["model"],
        "assumptions": {
            "base_usdc": base_usdc, "years": years,
            "tax_note": "2031 EBITDA is pre-tax; exit multiple applied to EBITDA, so tax is embedded in the multiple assumption.",
        },
        "scenarios": results,
        "weighted_value": weighted,
        "implied_irr_5y": irr,
        "base_margin_of_safety": mos,
        "policy": {
            **buf,
            "buy_price": buy,
            "deep_value_price": buy_price_at_buffer(results["bear"]["per_share"], float(buf["required_buffer"])),
            "safety_score": safety_score(mos, float(buf["required_buffer"])),
            "price_status": price_status(price, buy),
            "implied_irr_base": irr,
            "hurdle": None,
        },
        "sensitivity": {
            "usdc_cagrs": cagrs, "exit_ev_ebitda": multiples,
            "rows": sensitivity,
        },
    }
    out = ROOT / "research" / "CRCL" / "data" / "valuation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"CRCL @ ${price:.2f}  EV ${ev/1e9:.2f}B")
    print(f"  bear ${results['bear']['per_share']:.2f}  base ${base['per_share']:.2f}  bull ${results['bull']['per_share']:.2f}")
    print(f"  weighted ${weighted:.2f}  5y IRR {irr:.1%}  MOS {mos:.1%}")
    print(f"  required buffer {buf['required_buffer']:.0%}  buy ${buy:.2f}  status {price_status(price, buy)}")

if __name__ == "__main__":
    main()
