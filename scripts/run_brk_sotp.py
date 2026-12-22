#!/usr/bin/env python3
"""Sum-of-the-parts valuation for Berkshire Hathaway (BRK.B).

Value = net investments (after float, non-operating debt and equity deferred tax)
      + non-insurance operating businesses (normalized after-tax earnings x multiple)
      + insurance underwriting (normalized after-tax earnings x multiple)
      + negative-cost float value (float x multiple)
"""
from __future__ import annotations
import json
from pathlib import Path
from investment_memo.policy import buy_price_at_buffer, price_status, required_buffer, safety_score
from investment_memo.metrics import margin_of_safety

ROOT = Path(__file__).resolve().parents[1]

def calc(cfg: dict, op_mult: float, uw_mult: float, float_mult: float) -> dict:
    s = cfg["sotp"]
    net_inv = (s["insurance_investments"] + s["corporate_cash"]
               + s["equity_method_investments"] + s["other_investments"]
               - s["insurance_float"] - s["non_operating_debt"]
               - s["equity_deferred_tax"])
    op_value = s["noninsurance_after_tax_earnings"] * op_mult
    uw_value = s["underwriting_after_tax_earnings"] * uw_mult
    float_value = s["insurance_float"] * float_mult
    total = net_inv + op_value + uw_value + float_value
    return {
        "net_investments": net_inv,
        "operating_value": op_value,
        "underwriting_value": uw_value,
        "float_value": float_value,
        "equity_value": total,
        "per_share": total / cfg["b_equivalent_shares"],
    }

def implied_irr(value: float, price: float, growth: float, years: int) -> float:
    """Annual return from buying at ``price`` when intrinsic value compounds at ``growth``."""
    terminal = value * (1.0 + growth) ** years
    return (terminal / price) ** (1.0 / years) - 1.0


def price_for_irr(value: float, growth: float, target: float, years: int) -> float:
    """Price that earns exactly ``target`` IRR if intrinsic value compounds at ``growth``."""
    return value * ((1.0 + growth) / (1.0 + target)) ** years


def main() -> None:
    cfg = json.loads((ROOT / "configs" / "BRK.json").read_text())
    price = cfg["price"]; bshares = cfg["b_equivalent_shares"]
    mcap = price * bshares
    s = cfg["sotp"]
    base = calc(cfg, s["noninsurance_multiple"], s["underwriting_multiple"], s["float_value_multiple"])
    low = calc(cfg, 12.0, 10.0, 0.5)
    high = calc(cfg, 16.0, 14.0, 1.0)
    buf = required_buffer(
        predictability=cfg["policy"]["predictability"],
        capital_profile=cfg["policy"]["capital_profile"],
        moat_score=cfg["policy"]["moat_score"],
        financial_score=cfg["policy"]["financial_score"],
    )
    center_cfg = cfg.get("valuation_center", {})
    central = float(center_cfg.get("central_per_share", base["per_share"]))
    low_anchor = float(center_cfg.get("low_per_share", low["per_share"]))
    high_anchor = float(center_cfg.get("high_per_share", high["per_share"]))
    anchor = central  # entry decisions use the central intrinsic value
    buy = buy_price_at_buffer(anchor, float(buf["required_buffer"]))
    buy_high_15 = buy_price_at_buffer(anchor, 0.15)
    buy_low_anchor_10 = buy_price_at_buffer(low_anchor, 0.10)
    mos = margin_of_safety(price, anchor)

    # --- implied-return cross-check (docs/valuation.md §7.5) -------------
    growth = float(cfg.get("intrinsic_growth", 0.08))
    hurdle = float(cfg.get("hurdle", 0.085))
    years = int(cfg.get("irr_years", 10))
    base_ps = anchor
    irr_at_price = implied_irr(base_ps, price, growth, years)
    entry_core = price_for_irr(base_ps, growth, hurdle, years)
    entry_starter = price_for_irr(base_ps, growth, hurdle - 0.005, years)
    very_high_buy = buy_price_at_buffer(base_ps, 0.10)
    price_ladder = sorted({round(p_, 2) for p_ in [price, entry_starter, entry_core, anchor, very_high_buy, buy]})
    irr_ladder = [round(implied_irr(base_ps, p_, growth, years), 4) for p_ in price_ladder]
    growth_grid = [0.08, 0.09, 0.10]
    entry_grid = [
        {"intrinsic_growth": g, "entry_price_at_hurdle": price_for_irr(base_ps, g, hurdle, years)}
        for g in growth_grid
    ]
    book = cfg.get("book_value", 763628000000)
    payload = {
        "ticker": cfg["ticker"], "company": cfg["company"], "as_of": cfg["as_of"],
        "price": price, "market_cap": mcap, "b_equivalent_shares": bshares,
        "book_value": book, "price_to_book": mcap / book,
        "model": cfg["model"],
        "sotp": {**s, "net_investments": base["net_investments"]},
        "scenarios": {
            "low": {**low, "probability": None},
            "base": {**base, "probability": None},
            "high": {**high, "probability": None},
        },
        "intrinsic_value": anchor,
        "base_margin_of_safety": mos,
        "intrinsic_anchors": {
            "conservative": low_anchor,
            "central": central,
            "high": high_anchor,
            "sotp_base": base["per_share"],
        },
        "implied_return": {
            "intrinsic_growth": growth,
            "hurdle": hurdle,
            "years": years,
            "central_intrinsic": anchor,
            "low_anchor": low_anchor,
            "high_anchor": high_anchor,
            "irr_at_current_price": irr_at_price,
            "entry_price_at_hurdle": entry_core,
            "entry_price_at_hurdle_minus_50bp": entry_starter,
            "entry_price_at_very_high_buffer": very_high_buy,
            "entry_price_at_required_buffer": buy,
            "entry_price_at_15pct_central": buy_high_15,
            "entry_price_at_10pct_conservative": buy_low_anchor_10,
            "ladder": [
                {"price": round(p_, 2), "implied_irr": i}
                for p_, i in zip(price_ladder, irr_ladder)
            ],
            "growth_sensitivity": entry_grid,
        },
        "policy": {
            **buf,
            "buy_price": buy,
            "deep_value_price": buy_price_at_buffer(low["per_share"], float(buf["required_buffer"])),
            "safety_score": safety_score(mos, float(buf["required_buffer"])),
            "price_status": price_status(price, buy),
            "implied_irr_base": irr_at_price,
            "hurdle": hurdle,
        },
        "sensitivity": {
            "noninsurance_multiples": cfg["sensitivity"]["noninsurance_multiples"],
            "underwriting_multiples": cfg["sensitivity"]["underwriting_multiples"],
            "float_value_multiples": cfg["sensitivity"]["float_value_multiples"],
        },
    }
    out = ROOT / "research" / "BRK" / "data" / "valuation.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"BRK.B @ ${price:.2f}  market cap ${mcap/1e12:.3f}T  P/B {mcap/book:.2f}x")
    print(f"  low ${low['per_share']:.2f}  base ${base['per_share']:.2f}  high ${high['per_share']:.2f}")
    print(f"  anchor central ${anchor:.2f} (low ${low_anchor:.2f} / high ${high_anchor:.2f})")
    print(f"  MOS {mos:.1%}  required buffer {buf['required_buffer']:.0%}  buy ${buy:.2f}  status {price_status(price, buy)}")
    print(f"  alt: 15% buffer on central ${buy_high_15:.2f} | 10% buffer on conservative ${buy_low_anchor_10:.2f}")
    print(f"  implied {years}y IRR at price {irr_at_price:.1%} (g={growth:.1%}, hurdle {hurdle:.1%})")
    print(f"  entry at hurdle ${entry_core:.2f} | at hurdle-0.5pp ${entry_starter:.2f} | at 10% buffer ${very_high_buy:.2f}")

if __name__ == "__main__":
    main()
