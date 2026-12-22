#!/usr/bin/env python3
"""Run the three-scenario DCF for a configured company and write a JSON result.

Usage:
    PYTHONPATH=src python scripts/run_valuation.py configs/GOOGL.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from investment_memo.dcf import (
    Scenario,
    ValuationInputs,
    evaluate,
    implied_return,
    sensitivity,
    solve_growth_delta,
)
from investment_memo.metrics import margin_of_safety
from investment_memo.policy import (
    buy_price_at_buffer,
    price_status,
    required_buffer,
    safety_score,
)

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="输出 JSON 路径（默认 research/{ticker}/data/valuation.json）",
    )
    args = parser.parse_args()

    config = json.loads(args.config.read_text(encoding="utf-8"))
    ticker = config["ticker"]
    model = config.get("model", "dcf")
    if model != "dcf":
        hint = {
            "ark_stablecoin_driver": "python scripts/run_crcl_valuation.py",
            "sotp": "python scripts/run_brk_sotp.py",
        }.get(model, "对应的专用脚本")
        raise SystemExit(
            f"{ticker} 的 config 使用自定义模型 {model!r}，不能用通用 DCF 运行；请执行：{hint}"
        )
    input_config = dict(config)
    input_config["shares"] = config.get("diluted_shares", config["shares"])
    inputs = ValuationInputs.from_dict(input_config)
    scenarios = []
    for raw in config["scenarios"]:
        data = dict(raw)
        data["tax_rate"] = config["tax_rate"]
        data["nwc_pct_incremental_revenue"] = config["nwc_pct_incremental_revenue"]
        scenarios.append(Scenario.from_dict(data))

    results = {scenario.name: evaluate(inputs, scenario) for scenario in scenarios}
    base = results["base"]

    summary_path = ROOT / "research" / ticker / "data" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    ttm = summary["ttm"]
    core_net_income = ttm["operating_income"] * (1 - config["tax_rate"])
    market_cap = config["price"] * config["shares"]
    diluted_shares = config.get("diluted_shares", config["shares"])
    operating_ev = market_cap + config["net_debt"] - config["non_operating_assets"] + config["minority_interest"]

    discount_rates = [0.075, 0.08, 0.085, 0.09, 0.095]
    terminal_growths = [0.02, 0.025, 0.03, 0.035]
    table = sensitivity(inputs, scenarios[1], discount_rates, terminal_growths)
    reverse_delta = solve_growth_delta(inputs, scenarios[1], config["price"])

    # --- pricing policy (capital profile + error buffer) -------------------
    policy_cfg = config.get("policy", {})
    if "required_margin_of_safety" in config:
        # Explicit override, used only for stress tests and legacy comparisons.
        buffer = {
            "predictability": "override",
            "effective_tier": "override",
            "error_buffer": float(config["required_margin_of_safety"]),
            "capital_profile": "override",
            "capital_premium": 0.0,
            "required_buffer": float(config["required_margin_of_safety"]),
            "quality_gate_applied": False,
        }
    else:
        buffer = required_buffer(
            predictability=policy_cfg.get("predictability", "medium"),
            capital_profile=policy_cfg.get("capital_profile", "long_term"),
            moat_score=policy_cfg.get("moat_score"),
            financial_score=policy_cfg.get("financial_score"),
        )
    required = float(buffer["required_buffer"])
    buy = buy_price_at_buffer(base.per_share, required)
    bear_buy = buy_price_at_buffer(results["bear"].per_share, required)
    mos = margin_of_safety(config["price"], base.per_share)
    irr_base = implied_return(inputs, scenarios[1], config["price"])
    irr_bull = implied_return(inputs, scenarios[2], config["price"])
    policy_payload = {
        **buffer,
        "buy_price": buy,
        "deep_value_price": bear_buy,
        "safety_score": safety_score(mos, required),
        "price_status": price_status(config["price"], buy),
        "implied_irr_base": irr_base,
        "implied_irr_bull": irr_bull,
        "hurdle": config["discount_rate"],
    }

    currency = config.get("currency", "USD")
    symbol = {"USD": "$", "GBP": "£", "GBp": "p", "HKD": "HK$", "CNY": "¥"}.get(currency, "")
    payload = {
        "ticker": ticker,
        "company": config["company"],
        "currency": currency,
        "as_of": config["as_of"],
        "price": config["price"],
        "shares": config["shares"],
        "diluted_shares": diluted_shares,
        "market_cap": market_cap,
        "net_debt": config["net_debt"],
        "non_operating_assets": config["non_operating_assets"],
        "minority_interest": config["minority_interest"],
        "operating_enterprise_value": operating_ev,
        "ttm": ttm,
        "core_net_income": core_net_income,
        "core_eps": core_net_income / diluted_shares,
        "pe_core": market_cap / core_net_income,
        "ev_to_ebit": operating_ev / ttm["operating_income"],
        "ev_to_sales": operating_ev / ttm["revenue"],
        "fcf_yield": (ttm["fcf"] / market_cap) if ttm.get("fcf") is not None else None,
        "base_margin_of_safety": mos,
        "buy_price": buy,
        "policy": policy_payload,
        "reverse_growth_delta": reverse_delta,
        "scenarios": {
            name: {
                "name": name,
                "per_share": result.per_share,
                "enterprise_value": result.enterprise_value,
                "equity_value": result.equity_value,
                "pv_fcff": result.pv_fcff,
                "pv_terminal": result.pv_terminal,
                "terminal_share": result.terminal_share,
                "scenario_input": {
                    "revenue_growth": scenario.revenue_growth,
                    "ebit_margin": scenario.ebit_margin,
                    "da_pct_revenue": scenario.da_pct_revenue,
                    "capex_pct_revenue": scenario.capex_pct_revenue,
                },
            }
            for name, result in results.items()
            for scenario in [next(s for s in scenarios if s.name == name)]
        },
        "sensitivity": {
            "discount_rates": discount_rates,
            "terminal_growths": terminal_growths,
            "table": table,
        },
    }

    output_path = args.output or Path("research") / ticker / "data" / "valuation.json"
    if not output_path.is_absolute():
        output_path = ROOT / output_path
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    def money(value: float) -> str:
        return f"{symbol}{value:.2f}" if currency != "GBp" else f"{value:.2f}p"

    def money_big(value: float) -> str:
        if currency == "GBp":
            return f"£{value/100/1e6:.1f}m"
        return f"{money(value/1e9)}B"

    print(f"{ticker} @ {money(config['price'])} ({currency})")
    print(f"  Market cap {money_big(market_cap)}  EV {money_big(operating_ev)}")
    fcf_text = f"{payload['fcf_yield']:.1%}" if payload['fcf_yield'] is not None else "N/A"
    print(f"  Core EPS {money(payload['core_eps'])}  P/E {payload['pe_core']:.1f}x  "
          f"EV/EBIT {payload['ev_to_ebit']:.1f}x  FCF yield {fcf_text}")
    for name in ("bear", "base", "bull"):
        result = results[name]
        print(f"  {name:4s}: {money(result.per_share):>10}  "
              f"EV {money_big(result.enterprise_value)}  TV share {result.terminal_share:.0%}")
    print(f"  Base margin of safety {payload['base_margin_of_safety']:.1%}")
    print(f"  Required buffer {required:.0%} ({buffer['effective_tier']}/{buffer['capital_profile']})")
    print(f"  Buy price {money(buy)}  deep value {money(bear_buy)}  status {policy_payload['price_status']}")
    if irr_base is not None:
        print(f"  Implied IRR at price: base {irr_base:.2%}  bull {irr_bull:.2%}")
    print(f"  Reverse DCF growth delta {payload['reverse_growth_delta']:+.2%}" if payload["reverse_growth_delta"] is not None else "  Reverse DCF out of range")
    print(f"  Wrote {output_path}")


if __name__ == "__main__":
    main()
