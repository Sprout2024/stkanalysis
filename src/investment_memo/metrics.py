"""Financial metric helpers.

All functions operate on plain numbers in a single currency. Percentages are
expressed as decimals (0.30 = 30%) unless a function name says otherwise.
"""

from __future__ import annotations


def cagr(begin: float, end: float, years: float) -> float:
    """Compound annual growth rate from ``begin`` to ``end`` over ``years``."""
    if begin <= 0 or end <= 0:
        raise ValueError("begin and end must be positive")
    if years <= 0:
        raise ValueError("years must be positive")
    return (end / begin) ** (1.0 / years) - 1.0


def ttm(fy_value: float, prior_ytd: float, current_ytd: float) -> float:
    """Trailing-twelve-month value from a fiscal year and two year-to-date values.

    ``ttm = FY + current YTD - prior-year YTD``.
    """
    return fy_value + current_ytd - prior_ytd


def free_cash_flow(cfo: float, capex: float) -> float:
    """Operating cash flow less capital expenditure."""
    return cfo - capex


def owner_earnings(
    net_income: float,
    depreciation_amortization: float,
    maintenance_capex: float,
    working_capital_delta: float,
) -> float:
    """Buffett-style owner earnings.

    ``net income + D&A - maintenance capex - incremental working capital``.
    Capital expenditure above maintenance is treated as growth investment and
    therefore not deducted here.
    """
    if maintenance_capex < 0:
        raise ValueError("maintenance_capex must be non-negative")
    return net_income + depreciation_amortization - maintenance_capex - working_capital_delta


def cash_conversion(cfo: float, net_income: float) -> float:
    """Operating cash flow divided by net income."""
    if net_income == 0:
        raise ValueError("net_income must be non-zero")
    return cfo / net_income


def invested_capital(
    equity: float,
    total_debt: float,
    cash_and_investments: float,
    non_operating_assets: float = 0.0,
    minority_interest: float = 0.0,
) -> float:
    """Operating invested capital.

    Equity plus debt plus minority interest, less cash/investments and
    non-operating assets. Financial firms need a different definition.
    """
    capital = equity + total_debt + minority_interest - cash_and_investments - non_operating_assets
    if capital <= 0:
        raise ValueError("invested capital must be positive")
    return capital


def roic(nopat: float, capital: float) -> float:
    """Return on invested capital."""
    if capital <= 0:
        raise ValueError("capital must be positive")
    return nopat / capital


def net_debt(total_debt: float, cash_and_investments: float) -> float:
    """Net debt; a negative value means net cash."""
    return total_debt - cash_and_investments


def margin_of_safety(price: float, intrinsic_value: float) -> float:
    """Discount of price to intrinsic value: ``1 - price / intrinsic``."""
    if intrinsic_value <= 0:
        raise ValueError("intrinsic_value must be positive")
    return 1.0 - price / intrinsic_value


def buy_price(intrinsic_value: float, required_margin_of_safety: float = 0.30) -> float:
    """Maximum buy price for a required margin of safety."""
    if intrinsic_value <= 0:
        raise ValueError("intrinsic_value must be positive")
    if not 0 <= required_margin_of_safety < 1:
        raise ValueError("required_margin_of_safety must be in [0, 1)")
    return intrinsic_value * (1.0 - required_margin_of_safety)


def gordon_growth_value(fcf: float, discount_rate: float, growth_rate: float) -> float:
    """Perpetual-growth value of a normalized cash flow."""
    if fcf <= 0:
        raise ValueError("fcf must be positive")
    if discount_rate <= growth_rate:
        raise ValueError("discount_rate must exceed growth_rate")
    return fcf * (1.0 + growth_rate) / (discount_rate - growth_rate)


def implied_growth(ev: float, fcf: float, discount_rate: float) -> float:
    """Growth implied by a perpetual-growth multiple, for reverse DCF sanity checks."""
    if ev <= 0 or fcf <= 0:
        raise ValueError("ev and fcf must be positive")
    return discount_rate - fcf / ev
