#!/usr/bin/env python3
"""Run the ARK-style five-year probability-weighted model for a configured company.

Usage:
    PYTHONPATH=src python scripts/run_ark_valuation.py configs/SPCX.json
    PYTHONPATH=src python scripts/run_ark_valuation.py configs/TSLA.json

The model is a terminal EV/Sales valuation with explicit segment forecasts,
probability-weighted scenarios, an option-entry discount and a loss-budget
position size.  It is not the Buffett/DCF model and is not comparable to the
value score.  See docs/ark-option-model.md.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from investment_memo.ark import (
    ArkScenario,
    evaluate_scenario,
    option_metrics,
    probability_weighted,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    if config.get("model") != "ark_growth":
        raise SystemExit(f"{config.get('ticker')} 不是 ark_growth 模型：{config.get('model')!r}")

    ticker = config["ticker"]
    years = int(config.get("forecast_years", 5))
    shares = float(config.get("diluted_shares", config["shares"]))
    net_debt = float(config["net_debt"])
    non_operating_assets = float(config.get("non_operating_assets", 0.0))
    price = float(config["price"])

    scenarios = [ArkScenario.from_dict(item) for item in config["scenarios"]]
    results = {
        scenario.name: evaluate_scenario(
            scenario=scenario,
            net_debt=net_debt,
            non_operating_assets=non_operating_assets,
            shares=shares,
            years=years,
        )
        for scenario in scenarios
    }
    weighted = probability_weighted(results.values())
    base_revenue = float(config["base_revenue"])
    market_cap = price * float(config["shares"])
    operating_ev = market_cap + net_debt - non_operating_assets

    option = option_metrics(
        price=price,
        weighted_value=weighted,
        bear_value=results["bear"].per_share,
        bull_value=results["bull"].per_share,
        option_buffer=float(config.get("option_buffer", 0.25)),
        risk_budget=float(config.get("risk_budget", 0.015)),
        max_position=float(config.get("max_position", 0.03)),
        years=years,
    )

    payload = {
        "ticker": ticker,
        "company": config["company"],
        "currency": config.get("currency", "USD"),
        "as_of": config["as_of"],
        "price": price,
        "price_source": config.get("price_source", ""),
        "shares": float(config["shares"]),
        "diluted_shares": shares,
        "market_cap": market_cap,
        "net_debt": net_debt,
        "non_operating_assets": non_operating_assets,
        "operating_enterprise_value": operating_ev,
        "model": "ark_growth",
        "base_revenue": base_revenue,
        "forecast_years": years,
        "weighted_value": weighted,
        "intrinsic_value": weighted,
        "scenarios": {
            name: {
                "name": result.name,
                "probability": result.probability,
                "segment_2031": result.segment_2031,
                "enterprise_value": result.enterprise_value,
                "equity_value": result.equity_value,
                "per_share": result.per_share,
                "rationale": result.rationale,
            }
            for name, result in results.items()
        },
        "policy": {
            "framework": "ark_option",
            **option,
            "required_buffer": float(config.get("option_buffer", 0.25)),
            "implied_irr_base": option["expected_5y_irr"],
            "implied_irr_bear": (results["bear"].per_share / price) ** (1.0 / years) - 1.0,
            "implied_irr_bull": (results["bull"].per_share / price) ** (1.0 / years) - 1.0,
            "hurdle": float(config.get("hurdle", 0.15)),
        },
        "option_model": {
            "description": "probability-weighted terminal value; position capped by loss budget",
            "risk_budget": float(config.get("risk_budget", 0.015)),
            "max_position": float(config.get("max_position", 0.03)),
            "option_buffer": float(config.get("option_buffer", 0.25)),
            "bear_drawdown": option["bear_drawdown"],
            "bull_upside": option["bull_upside"],
            "asymmetry": option["asymmetry"],
        },
    }

    output = args.output or ROOT / "research" / ticker / "data" / "valuation.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"{ticker}: weighted ${weighted:,.2f}/share; price ${price:,.2f}; "
          f"buy ${option['buy_price']:,.2f}; status {option['price_status']}; "
          f"5y IRR {option['expected_5y_irr']*100:.1f}%")
    for name in ("bear", "base", "bull"):
        item = results[name]
        print(f"  {name}: {item.per_share:,.2f} (p={item.probability:.2f})")
    print(f"  bear {option['bear_drawdown']*100:.1f}% / bull {option['bull_upside']*100:.1f}%; "
          f"asymmetry {option['asymmetry']:.2f}; risk-sized position {option['position_by_risk']*100:.2f}%")
    print(f"  wrote {output}")


if __name__ == "__main__":
    main()
