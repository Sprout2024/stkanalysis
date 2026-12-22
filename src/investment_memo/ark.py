"""ARK-style five-year probability-weighted valuation and option sizing.

This module is deliberately separate from the Buffett/DCF policy in
``investment_memo.dcf`` and ``investment_memo.policy``.  It implements the
framework documented in ``docs/ark-option-model.md``:

* a forecast horizon (default five years) and a terminal EV/Sales multiple;
* optional segment-level forecasts for conglomerates;
* probability-weighted value and implied IRR;
* an "option entry" price (weighted value less an explicit option discount);
* position sizing from a fixed loss budget, capped by a hard position limit.

All inputs are plain numbers in the reporting currency.  ``net_debt`` follows
the project convention: positive = debt, negative = net cash.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True)
class SegmentForecast:
    name: str
    base_revenue: float
    revenue_cagr: float
    exit_ev_sales: float

    @classmethod
    def from_dict(cls, data: dict) -> "SegmentForecast":
        return cls(
            name=str(data["name"]),
            base_revenue=float(data["base_revenue"]),
            revenue_cagr=float(data["revenue_cagr"]),
            exit_ev_sales=float(data["exit_ev_sales"]),
        )


@dataclass(frozen=True)
class ArkScenario:
    name: str
    probability: float
    segments: tuple[SegmentForecast, ...]
    rationale: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "ArkScenario":
        return cls(
            name=str(data["name"]),
            probability=float(data["probability"]),
            segments=tuple(SegmentForecast.from_dict(item) for item in data["segments"]),
            rationale=str(data.get("rationale", "")),
        )


@dataclass(frozen=True)
class ArkResult:
    name: str
    probability: float
    segment_2031: dict[str, float]
    enterprise_value: float
    equity_value: float
    per_share: float
    rationale: str


def evaluate_scenario(
    *,
    scenario: ArkScenario,
    net_debt: float,
    non_operating_assets: float,
    shares: float,
    years: int = 5,
) -> ArkResult:
    """Value one scenario as 2031 revenue x exit EV/Sales plus the balance sheet.

    ``segment_2031`` is the terminal revenue for each segment; it is retained
    in the result so reports and tests can show the arithmetic.
    """
    if shares <= 0:
        raise ValueError("shares must be positive")
    if years <= 0:
        raise ValueError("years must be positive")
    terminal_revenue = {
        segment.name: segment.base_revenue * (1.0 + segment.revenue_cagr) ** years
        for segment in scenario.segments
    }
    enterprise_value = sum(
        terminal_revenue[segment.name] * segment.exit_ev_sales
        for segment in scenario.segments
    )
    equity_value = enterprise_value - net_debt + non_operating_assets
    return ArkResult(
        name=scenario.name,
        probability=scenario.probability,
        segment_2031=terminal_revenue,
        enterprise_value=enterprise_value,
        equity_value=equity_value,
        per_share=equity_value / shares,
        rationale=scenario.rationale,
    )


def probability_weighted(results: Iterable[ArkResult]) -> float:
    """Sum of per-share values weighted by probability."""
    items = list(results)
    if not items:
        raise ValueError("at least one scenario is required")
    total_probability = sum(item.probability for item in items)
    if abs(total_probability - 1.0) > 1e-9:
        raise ValueError(f"scenario probabilities must sum to 1, got {total_probability}")
    return sum(item.per_share * item.probability for item in items)


def implied_return(current_price: float, terminal_value: float, years: int = 5) -> float:
    """Annualised return from the current price to a probability-weighted value."""
    if current_price <= 0:
        raise ValueError("current_price must be positive")
    return (terminal_value / current_price) ** (1.0 / years) - 1.0


def price_status(price: float, buy_price: float) -> str:
    if price <= buy_price:
        return "buy"
    if price <= buy_price * 1.10:
        return "close"
    return "wait"


def option_metrics(
    *,
    price: float,
    weighted_value: float,
    bear_value: float,
    bull_value: float,
    option_buffer: float,
    risk_budget: float,
    max_position: float,
    years: int = 5,
) -> dict:
    """Entry price, payoff asymmetry and option-style position sizing.

    The position is sized so that a -100% bear-case drawdown costs at most
    ``risk_budget`` of the portfolio.  ``max_position`` is a hard cap.
    """
    if price <= 0:
        raise ValueError("price must be positive")
    if not 0.0 <= option_buffer < 1.0:
        raise ValueError("option_buffer must be in [0, 1)")
    if risk_budget < 0 or max_position < 0:
        raise ValueError("risk_budget and max_position must be non-negative")

    buy_price = weighted_value * (1.0 - option_buffer)
    bear_drawdown = bear_value / price - 1.0
    bull_upside = bull_value / price - 1.0
    downside = abs(min(bear_drawdown, -1e-12))
    asymmetry = bull_upside / downside if downside else float("inf")
    position_by_risk = min(max_position, risk_budget / downside)
    expected_irr = implied_return(price, weighted_value, years)
    return {
        "option_buffer": option_buffer,
        "buy_price": buy_price,
        "price_status": price_status(price, buy_price),
        "bear_drawdown": bear_drawdown,
        "bull_upside": bull_upside,
        "asymmetry": asymmetry,
        "risk_budget": risk_budget,
        "max_position": max_position,
        "position_by_risk": position_by_risk,
        "expected_5y_irr": expected_irr,
        "expected_return_multiple": weighted_value / price,
    }
