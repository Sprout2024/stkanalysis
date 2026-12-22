"""Three-scenario discounted cash flow (DCF) engine.

The model projects revenue, EBIT, NOPAT, D&A, capex and incremental working
capital, then discounts free cash flow to the firm (FCFF). It is deliberately
transparent: every assumption is an explicit input so reports can be audited.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Sequence

Number = float


@dataclass(frozen=True)
class Scenario:
    """Operating assumptions for one valuation scenario.

    All percentages are decimals. The tuple fields must have the same length
    (the explicit forecast horizon).
    """

    name: str
    revenue_growth: tuple[float, ...]
    ebit_margin: tuple[float, ...]
    da_pct_revenue: tuple[float, ...]
    capex_pct_revenue: tuple[float, ...]
    nwc_pct_incremental_revenue: float
    tax_rate: float

    def __post_init__(self) -> None:
        fields = {
            "revenue_growth": self.revenue_growth,
            "ebit_margin": self.ebit_margin,
            "da_pct_revenue": self.da_pct_revenue,
            "capex_pct_revenue": self.capex_pct_revenue,
        }
        lengths = {name: len(value) for name, value in fields.items()}
        if len(set(lengths.values())) != 1:
            raise ValueError(f"scenario fields must have equal length: {lengths}")
        if not lengths["revenue_growth"]:
            raise ValueError("scenario must contain at least one forecast year")
        if not 0 <= self.tax_rate < 1:
            raise ValueError("tax_rate must be in [0, 1)")
        if not -1 < self.nwc_pct_incremental_revenue < 1:
            raise ValueError("nwc_pct_incremental_revenue must be in (-1, 1)")
        for growth in self.revenue_growth:
            if growth <= -1:
                raise ValueError("revenue growth must be greater than -100%")
        for margin in self.ebit_margin:
            if margin <= 0:
                raise ValueError("ebit_margin must be positive")
        for pct in (*self.da_pct_revenue, *self.capex_pct_revenue):
            if pct < 0:
                raise ValueError("D&A and capex percentages must be non-negative")

    @classmethod
    def from_dict(cls, data: dict) -> "Scenario":
        return cls(
            name=data["name"],
            revenue_growth=tuple(data["revenue_growth"]),
            ebit_margin=tuple(data["ebit_margin"]),
            da_pct_revenue=tuple(data["da_pct_revenue"]),
            capex_pct_revenue=tuple(data["capex_pct_revenue"]),
            nwc_pct_incremental_revenue=float(data["nwc_pct_incremental_revenue"]),
            tax_rate=float(data["tax_rate"]),
        )


@dataclass(frozen=True)
class ValuationInputs:
    """Inputs shared by all scenarios for one company."""

    base_revenue: float
    shares: float
    net_debt: float
    non_operating_assets: float
    minority_interest: float
    discount_rate: float
    terminal_growth: float

    def __post_init__(self) -> None:
        if self.base_revenue <= 0:
            raise ValueError("base_revenue must be positive")
        if self.shares <= 0:
            raise ValueError("shares must be positive")
        if self.discount_rate <= self.terminal_growth:
            raise ValueError("discount_rate must exceed terminal_growth")
        if self.terminal_growth <= -1:
            raise ValueError("terminal_growth must be greater than -100%")

    @classmethod
    def from_dict(cls, data: dict) -> "ValuationInputs":
        return cls(
            base_revenue=float(data["base_revenue"]),
            shares=float(data["shares"]),
            net_debt=float(data["net_debt"]),
            non_operating_assets=float(data["non_operating_assets"]),
            minority_interest=float(data["minority_interest"]),
            discount_rate=float(data["discount_rate"]),
            terminal_growth=float(data["terminal_growth"]),
        )


@dataclass(frozen=True)
class YearProjection:
    year: int
    revenue: float
    ebit: float
    nopat: float
    da: float
    capex: float
    nwc_delta: float
    fcff: float
    discount_factor: float
    pv_fcff: float


@dataclass(frozen=True)
class DCFResult:
    scenario: str
    years: tuple[YearProjection, ...]
    enterprise_value: float
    equity_value: float
    per_share: float
    pv_fcff: float
    pv_terminal: float
    terminal_value: float
    terminal_share: float
    net_debt: float
    non_operating_assets: float
    minority_interest: float
    shares: float


def _project(base_revenue: float, scenario: Scenario) -> tuple[YearProjection, ...]:
    rows: list[YearProjection] = []
    previous_revenue = base_revenue
    for index, (growth, margin, da_pct, capex_pct) in enumerate(
        zip(
            scenario.revenue_growth,
            scenario.ebit_margin,
            scenario.da_pct_revenue,
            scenario.capex_pct_revenue,
        ),
        start=1,
    ):
        revenue = previous_revenue * (1.0 + growth)
        ebit = revenue * margin
        nopat = ebit * (1.0 - scenario.tax_rate)
        da = revenue * da_pct
        capex = revenue * capex_pct
        nwc_delta = (revenue - previous_revenue) * scenario.nwc_pct_incremental_revenue
        fcff = nopat + da - capex - nwc_delta
        rows.append(
            YearProjection(
                year=index,
                revenue=revenue,
                ebit=ebit,
                nopat=nopat,
                da=da,
                capex=capex,
                nwc_delta=nwc_delta,
                fcff=fcff,
                discount_factor=1.0,
                pv_fcff=0.0,
            )
        )
        previous_revenue = revenue
    return tuple(rows)


def evaluate(inputs: ValuationInputs, scenario: Scenario) -> DCFResult:
    """Run one scenario and bridge enterprise value to equity value per share."""
    rows = list(_project(inputs.base_revenue, scenario))
    discounted: list[YearProjection] = []
    pv_fcff = 0.0
    for index, row in enumerate(rows, start=1):
        factor = 1.0 / (1.0 + inputs.discount_rate) ** index
        pv = row.fcff * factor
        pv_fcff += pv
        discounted.append(replace(row, discount_factor=factor, pv_fcff=pv))

    final_fcff = discounted[-1].fcff
    if final_fcff <= 0:
        raise ValueError(
            f"scenario '{scenario.name}' has non-positive terminal FCF; "
            "raise margins/lower capex before valuing"
        )
    terminal_value = (
        final_fcff * (1.0 + inputs.terminal_growth)
        / (inputs.discount_rate - inputs.terminal_growth)
    )
    pv_terminal = terminal_value / (1.0 + inputs.discount_rate) ** len(discounted)
    enterprise_value = pv_fcff + pv_terminal
    equity_value = (
        enterprise_value
        - inputs.net_debt
        + inputs.non_operating_assets
        - inputs.minority_interest
    )
    return DCFResult(
        scenario=scenario.name,
        years=tuple(discounted),
        enterprise_value=enterprise_value,
        equity_value=equity_value,
        per_share=equity_value / inputs.shares,
        pv_fcff=pv_fcff,
        pv_terminal=pv_terminal,
        terminal_value=terminal_value,
        terminal_share=pv_terminal / enterprise_value,
        net_debt=inputs.net_debt,
        non_operating_assets=inputs.non_operating_assets,
        minority_interest=inputs.minority_interest,
        shares=inputs.shares,
    )


def evaluate_all(
    inputs: ValuationInputs, scenarios: Iterable[Scenario]
) -> dict[str, DCFResult]:
    """Evaluate every scenario and return results keyed by scenario name."""
    return {scenario.name: evaluate(inputs, scenario) for scenario in scenarios}


def sensitivity(
    inputs: ValuationInputs,
    scenario: Scenario,
    discount_rates: Sequence[float],
    terminal_growths: Sequence[float],
) -> list[list[float]]:
    """Per-share value table for discount-rate / terminal-growth combinations."""
    table: list[list[float]] = []
    for discount_rate in discount_rates:
        row: list[float] = []
        for terminal_growth in terminal_growths:
            if discount_rate <= terminal_growth:
                raise ValueError("discount rate must exceed terminal growth in sensitivity")
            result = evaluate(
                replace(inputs, discount_rate=discount_rate, terminal_growth=terminal_growth),
                scenario,
            )
            row.append(result.per_share)
        table.append(row)
    return table


def solve_growth_delta(
    inputs: ValuationInputs,
    scenario: Scenario,
    target_per_share: float,
    lower: float = -0.5,
    upper: float = 0.5,
    tolerance: float = 1e-6,
) -> float | None:
    """Reverse DCF: uniform growth delta (decimal) needed to justify a price.

    The delta is added to every year's revenue growth. Returns ``None`` when the
    target lies outside the search range.
    """

    def value_at(delta: float) -> float:
        adjusted = replace(
            scenario,
            revenue_growth=tuple(
                max(g + delta, -0.95) for g in scenario.revenue_growth
            ),
        )
        return evaluate(inputs, adjusted).per_share

    low_value = value_at(lower)
    high_value = value_at(upper)
    if not low_value <= target_per_share <= high_value:
        return None

    low, high = lower, upper
    for _ in range(80):
        mid = (low + high) / 2.0
        if value_at(mid) < target_per_share:
            low = mid
        else:
            high = mid
        if high - low < tolerance:
            break
    return (low + high) / 2.0


def implied_return(
    inputs: ValuationInputs,
    scenario: Scenario,
    price: float,
    upper: float = 1.0,
    tolerance: float = 1e-9,
    floor_margin: float = 0.005,
) -> float | None:
    """IRR of buying one scenario's cash flows at ``price``.

    Solving ``value(discount_rate) == price`` is equivalent to asking "what
    annual return does this price imply, given the same cash-flow path and
    terminal growth?". Returns ``None`` when the price is so high that even the
    lowest admissible rate (``terminal_growth + floor_margin``) cannot justify
    it — below that, the Gordon terminal value degenerates and the number
    stops being meaningful.
    """
    if price <= 0:
        raise ValueError("price must be positive")
    low = max(inputs.terminal_growth + floor_margin, 0.0)
    low_value = evaluate(replace(inputs, discount_rate=low), scenario).per_share
    if low_value <= price:
        return None
    high_value = evaluate(replace(inputs, discount_rate=upper), scenario).per_share
    if high_value >= price:
        return upper
    high = upper
    for _ in range(100):
        mid = (low + high) / 2.0
        if evaluate(replace(inputs, discount_rate=mid), scenario).per_share > price:
            low = mid
        else:
            high = mid
        if high - low < tolerance:
            break
    return (low + high) / 2.0
