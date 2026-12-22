#!/usr/bin/env python3
"""GOOGL v1.1 supplement analysis.

Computes four things the main three-scenario DCF does not show explicitly:

1. Berkshire Hathaway's 13F timeline and estimated average cost (13F does
   not disclose cost basis; the estimate uses quarterly VWAPs and the
   disclosed $10bn private placement).
2. Owner earnings / normalized FCF / AI-capex incremental ROIC, so the
   capex cycle can be judged as investment rather than a pure expense.
3. YouTube and Waymo optionality values (per-share, sum-of-the-parts style).
4. Valuation lenses (8.5%/3.0%, 8.0%/3.0%, 8.0%/3.5%, 9.0%/3.0%) and the
   implied 10-year IRR at the current price and at Berkshire's cost line.

Usage:
    PYTHONPATH=src python scripts/googl_supplement.py
"""

from __future__ import annotations

import json
from pathlib import Path

from investment_memo.dcf import Scenario, ValuationInputs, evaluate, implied_return
from investment_memo.policy import buy_price_at_buffer, price_status, required_buffer

ROOT = Path(__file__).resolve().parents[1]
TICKER = "GOOGL"


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _scenario(raw: dict, tax_rate: float, nwc: float, name: str | None = None) -> Scenario:
    return Scenario(
        name=name or raw["name"],
        revenue_growth=tuple(raw["revenue_growth"]),
        ebit_margin=tuple(raw["ebit_margin"]),
        da_pct_revenue=tuple(raw["da_pct_revenue"]),
        capex_pct_revenue=tuple(raw["capex_pct_revenue"]),
        nwc_pct_incremental_revenue=nwc,
        tax_rate=tax_rate,
    )


def _irr(inputs: ValuationInputs, scenario: Scenario, price: float) -> float:
    lo, hi = 0.02, 0.20
    for _ in range(80):
        mid = (lo + hi) / 2
        value = evaluate(
            ValuationInputs(**{**inputs.__dict__, "discount_rate": mid}), scenario
        ).per_share
        if value > price:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _owner_earnings_dcf(
    oe: float, growth: float, discount: float, terminal: float, net_debt: float, nonop: float, shares: float
) -> float:
    pv = 0.0
    flow = oe
    for year in range(1, 11):
        flow *= 1.0 + growth
        pv += flow / (1.0 + discount) ** year
    pv += flow * (1.0 + terminal) / (discount - terminal) / (1.0 + discount) ** 10
    return (pv + net_debt + nonop) / shares


def _implied_oe_growth(
    oe: float, price: float, discount: float, terminal: float, net_debt: float, nonop: float, shares: float
) -> float:
    lo, hi = 0.0, 0.20
    for _ in range(80):
        mid = (lo + hi) / 2
        value = _owner_earnings_dcf(oe, mid, discount, terminal, net_debt, nonop, shares)
        if value < price:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def main() -> None:
    config = _load(ROOT / "configs" / "GOOGL-ai.json")
    valuation = _load(ROOT / "research" / TICKER / "data" / "valuation-ai.json")
    summary = _load(ROOT / "research" / TICKER / "data" / "summary.json")
    berkshire = _load(ROOT / "research" / TICKER / "data" / "berkshire-13f.json")

    price = config["price"]
    shares = config["diluted_shares"]
    net_debt = config["net_debt"]
    nonop = config["non_operating_assets"]
    tax = config["tax_rate"]
    nwc = config["nwc_pct_incremental_revenue"]

    scenarios = {
        raw["name"]: _scenario(raw, tax, nwc) for raw in config["scenarios"]
    }
    inputs = ValuationInputs(
        base_revenue=config["base_revenue"],
        shares=shares,
        net_debt=net_debt,
        non_operating_assets=nonop,
        minority_interest=config["minority_interest"],
        discount_rate=config["discount_rate"],
        terminal_growth=config["terminal_growth"],
    )

    # --- 1. valuation lenses -------------------------------------------------
    lenses = {}
    for label, discount, terminal in [
        ("policy_8.5_3.0", 0.085, 0.030),
        ("quality_8.0_3.0", 0.080, 0.030),
        ("quality_8.0_3.5", 0.080, 0.035),
        ("conservative_9.0_3.0", 0.090, 0.030),
    ]:
        local = ValuationInputs(**{**inputs.__dict__, "discount_rate": discount, "terminal_growth": terminal})
        lenses[label] = {}
        for name in ("bear", "base", "bull"):
            result = evaluate(local, scenarios[name])
            lenses[label][name] = {
                "per_share": result.per_share,
                "mos_at_current": 1.0 - price / result.per_share,
                "buy_30": result.per_share * 0.70,
                "buy_20": result.per_share * 0.80,
                "terminal_share": result.terminal_share,
                "irr_at_current": _irr(inputs, scenarios[name], price),
            }

    policy_cfg = config.get("policy", {})
    buffer = required_buffer(
        predictability=policy_cfg.get("predictability", "medium"),
        capital_profile=policy_cfg.get("capital_profile", "long_term"),
        moat_score=policy_cfg.get("moat_score"),
        financial_score=policy_cfg.get("financial_score"),
    )
    required = float(buffer["required_buffer"])

    probabilities = {"bear": 0.20, "base": 0.50, "bull": 0.30}
    expected_value = sum(
        probabilities[name] * lenses["policy_8.5_3.0"][name]["per_share"] for name in probabilities
    )
    expected = {
        "probabilities": probabilities,
        "per_share": expected_value,
        "mos_at_current": 1.0 - price / expected_value,
        "buy_at_required_buffer": buy_price_at_buffer(expected_value, required),
        "buy_30": expected_value * 0.70,
        "buy_20": expected_value * 0.80,
    }
    base_irr = implied_return(inputs, scenarios["base"], price)
    bull_irr = implied_return(inputs, scenarios["bull"], price)
    policy = {
        **buffer,
        "hurdle": config["discount_rate"],
        "base_intrinsic_value": lenses["policy_8.5_3.0"]["base"]["per_share"],
        "buy_price_at_required_buffer": buy_price_at_buffer(
            lenses["policy_8.5_3.0"]["base"]["per_share"], required
        ),
        "margin_of_safety": 1.0 - price / lenses["policy_8.5_3.0"]["base"]["per_share"],
        "implied_irr_base": base_irr,
        "implied_irr_bull": bull_irr,
        "price_status": price_status(price, buy_price_at_buffer(
            lenses["policy_8.5_3.0"]["base"]["per_share"], required
        )),
    }

    # --- 2. owner earnings / normalized FCF ---------------------------------
    core_net_income = 127.8e9
    da = 28.5e9
    maintenance_capex = 28.5e9
    working_capital = 2.0e9
    owner_earnings = core_net_income + da - maintenance_capex - working_capital
    market_cap = price * config["shares"]
    oe = {
        "core_net_income": core_net_income,
        "da": da,
        "maintenance_capex": maintenance_capex,
        "working_capital_delta": working_capital,
        "owner_earnings": owner_earnings,
        "market_cap": market_cap,
        "p_owner_earnings": market_cap / owner_earnings,
        "owner_earnings_yield": owner_earnings / market_cap,
        "dcf": {
            f"growth_{int(g*100)}pct": _owner_earnings_dcf(
                owner_earnings, g, 0.085, 0.030, net_debt, nonop, shares
            )
            for g in (0.06, 0.08, 0.10)
        },
        "implied_growth_at_current": _implied_oe_growth(
            owner_earnings, price, 0.085, 0.030, net_debt, nonop, shares
        ),
    }

    revenue_2026 = config["base_revenue"]
    revenue_2030 = 800e9
    nopat_margin = 0.355 * (1 - tax)
    steady_da = 0.11
    steady_capex = 0.15
    steady_nwc = 0.01
    normalized_fcf_margin = nopat_margin + steady_da - steady_capex - steady_nwc
    normalized = {
        "assumptions": {
            "nopat_margin": nopat_margin,
            "da_pct_revenue": steady_da,
            "capex_pct_revenue": steady_capex,
            "nwc_pct_revenue": steady_nwc,
            "fcf_margin": normalized_fcf_margin,
        },
        "normalized_fcf_2026_revenue": revenue_2026 * normalized_fcf_margin,
        "normalized_fcf_2030_revenue": revenue_2030 * normalized_fcf_margin,
        "market_cap_to_normalized_fcf_2026": market_cap / (revenue_2026 * normalized_fcf_margin),
        "normalized_fcf_yield_2026": revenue_2026 * normalized_fcf_margin / market_cap,
    }

    # --- 3. AI capex incremental ROIC ----------------------------------------
    cloud_ebit_9m = 26.533e9
    cloud_ebit_9m_prior = 8.597e9
    cloud_incremental_ebit_annual = (cloud_ebit_9m - cloud_ebit_9m_prior) * 4 / 3
    cloud_incremental_nopat = cloud_incremental_ebit_annual * (1 - tax)
    capex_annual = 132.0e9 * 4 / 3
    roic = {
        "cloud_incremental_ebit_annual": cloud_incremental_ebit_annual,
        "cloud_incremental_nopat": cloud_incremental_nopat,
        "capex_annualized": capex_annual,
        "roic_by_cloud_capex_share": {
            f"{int(share*100)}pct": cloud_incremental_nopat / (capex_annual * share)
            for share in (0.50, 0.60, 0.70, 1.00)
        },
        "backlog_implied": {
            "backlog_bn": 560.8,
            "recognized_24m_bn": 560.8 * 0.55,
            "ebit_margin": 0.35,
            "nopat": 560.8 * 0.55 * 0.35 * (1 - tax),
            "capex_2026_2027_bn": 200.0 + 233.6,
            "roic": (560.8 * 0.55 * 0.35 * (1 - tax)) / (200.0 + 233.6),
        },
    }

    # --- 4. YouTube / Waymo optionality --------------------------------------
    def youtube_uplift(ads_growth: float, subs_growth: float, horizon: int, include_subs: bool = True) -> dict:
        ads_2026, subs_2026 = 43.6e9, 20.0e9
        pv = 0.0
        for year in range(1, horizon + 1):
            ads = ads_2026 * ((1 + ads_growth) ** year - (1 + 0.09) ** year)
            subs = subs_2026 * ((1 + subs_growth) ** year - (1 + 0.15) ** year) if include_subs else 0.0
            pv += (ads * 0.40 + subs * 0.30) * (1 - tax) / (1.085 ** year)
        terminal = ((ads_2026 * ((1 + ads_growth) ** horizon - (1 + 0.09) ** horizon)) * 0.40
                    + ((subs_2026 * ((1 + subs_growth) ** horizon - (1 + 0.15) ** horizon)) * 0.30
                       if include_subs else 0.0)) * (1 - tax)
        pv += terminal * 1.03 / (0.085 - 0.03) / (1.085 ** horizon)
        return {"per_share": pv / shares, "pv": pv}

    youtube = {
        "ads_only": youtube_uplift(0.13, 0.18, 3, include_subs=False),
        "base": youtube_uplift(0.13, 0.18, 3),
        "bull": youtube_uplift(0.17, 0.20, 5),
        "note": "YouTube ads 2026E $43.6B; YouTube subscription revenue estimated at $20B (10-Q does not break out YouTube vs Google One); ads EBIT margin 40%, subs 30%, tax 20%, discount 8.5%, terminal 3%.",
    }

    def waymo_value(revenue_2030: float, margin: float, multiple: float) -> dict:
        ev = revenue_2030 * margin * multiple
        pv = ev / (1.085 ** 4)
        return {"revenue_2030_bn": revenue_2030 / 1e9, "margin": margin, "multiple": multiple,
                "ev_bn": ev / 1e9, "pv_bn": pv / 1e9, "per_share": pv / shares}

    waymo = {
        "low": waymo_value(5e9, 0.15, 20),
        "mid": waymo_value(15e9, 0.20, 25),
        "high": waymo_value(30e9, 0.25, 30),
        "probability_weighted_per_share": 0.50 * waymo_value(5e9, 0.15, 20)["per_share"]
        + 0.35 * waymo_value(15e9, 0.20, 25)["per_share"]
        + 0.15 * waymo_value(30e9, 0.25, 30)["per_share"],
        "note": "2030 revenue / EBIT margin / exit EV/EBIT; PV at 8.5% over 4 years; probability weights 50/35/15.",
    }

    optionality = {
        "youtube": youtube,
        "waymo": waymo,
        "combined_base_per_share": youtube["base"]["per_share"] + waymo["probability_weighted_per_share"],
        "combined_bull_per_share": youtube["bull"]["per_share"] + waymo["high"]["per_share"],
    }

    # --- 5. SOTP cross-check (2027E) -----------------------------------------
    sotp = {}
    for label, services_mult, cloud_mult in [("low", 15, 22), ("mid", 18, 28), ("high", 20, 32)]:
        services_rev, services_margin = 416.6e9, 0.425
        cloud_rev, cloud_margin = 165.8e9, 0.35
        other_bets_loss, corporate_cost = -7.0e9, -25.0e9
        ev = (
            services_rev * services_margin * services_mult
            + cloud_rev * cloud_margin * cloud_mult
            + other_bets_loss * 15
            + corporate_cost * 15
        )
        equity = ev - net_debt + nonop
        sotp[label] = {
            "services_multiple": services_mult,
            "cloud_multiple": cloud_mult,
            "enterprise_value": ev,
            "per_share": equity / shares,
        }

    # --- 6. Berkshire cost line ----------------------------------------------
    berkshire_summary = {
        "filings": berkshire["filings"],
        "cost_scenarios": berkshire["cost_scenarios"],
        "current_price": price,
        "current_vs_mid_cost": price / berkshire["cost_scenarios"]["mid"]["avg_cost"] - 1,
    }

    # --- 7. IRR table ---------------------------------------------------------
    irr_table = {}
    for p in (200, 209, 240, 272, 290, 310, 325):
        irr_table[str(p)] = {
            "base": _irr(inputs, scenarios["base"], p),
            "bull": _irr(inputs, scenarios["bull"], p),
        }

    payload = {
        "ticker": TICKER,
        "as_of": config["as_of"],
        "price": price,
        "valuation_lenses": lenses,
        "expected_value": expected,
        "policy": policy,
        "owner_earnings": oe,
        "normalized_fcf": normalized,
        "ai_capex_roic": roic,
        "optionality": optionality,
        "sotp": sotp,
        "berkshire": berkshire_summary,
        "irr_table": irr_table,
    }
    out = ROOT / "research" / TICKER / "data" / "supplement.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    print(f"{TICKER} @ ${price:.2f}")
    print("Policy lens (8.5%/3.0%):")
    for name in ("bear", "base", "bull"):
        print(f"  {name:4s} ${lenses['policy_8.5_3.0'][name]['per_share']:8.2f}  "
              f"IRR {lenses['policy_8.5_3.0'][name]['irr_at_current']:.2%}")
    print(f"  expected ${expected['per_share']:.2f}; buy@{required:.0%} ${expected['buy_at_required_buffer']:.2f}")
    print(f"  policy: buffer {required:.0%} ({policy['effective_tier']}/{policy['capital_profile']}); "
          f"buy ${policy['buy_price_at_required_buffer']:.2f}; status {policy['price_status']}; "
          f"IRR {base_irr:.2%} vs hurdle {policy['hurdle']:.2%}")
    print(f"Owner earnings ${owner_earnings/1e9:.1f}B; P/OE {oe['p_owner_earnings']:.1f}x; "
          f"implied growth {oe['implied_growth_at_current']:.2%}")
    print(f"AI capex ROIC (60% Cloud share) {roic['roic_by_cloud_capex_share']['60pct']:.1%}")
    print(f"YouTube ads-only ${youtube['ads_only']['per_share']:.2f}/sh; base ${youtube['base']['per_share']:.2f}/sh; Waymo base ${waymo['probability_weighted_per_share']:.2f}/sh")
    print(f"SOTP mid ${sotp['mid']['per_share']:.2f}/sh")
    print(f"Berkshire mid cost ${berkshire['cost_scenarios']['mid']['avg_cost']:.2f}; "
          f"current {berkshire_summary['current_vs_mid_cost']:.1%}")
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
