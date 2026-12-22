"""Capital-profile aware pricing policy.

The model separates two ideas that used to be conflated:

* **Hurdle (required return)** — the discount rate used to value the
  business. Buying at fair value should earn roughly the discount rate.
* **Safety buffer** — a discount to intrinsic value whose job is to absorb
  *estimation error*. It is not there to manufacture extra return, and it is
  not a substitute for business quality.

The legacy model demanded a flat 30% margin of safety for every business.
That number implicitly bundled two very different risks: (a) the chance that
our estimate of the future is wrong, and (b) the chance that we are forced to
sell at the wrong time (redemptions, stop-losses, short review cycles).
Permanent capital does not carry (b), so the buffer is tiered by 10-year
predictability and topped up only when the capital itself is not permanent.

The legacy 30% remains the default for unspecified companies, because
``medium`` predictability (25%) + ``long_term`` capital (5%) = 30%.
"""

from __future__ import annotations

PREDICTABILITY_BUFFERS: dict[str, float] = {
    # 10-year predictability score 4/4: demand, competition, technology and
    # regulation are all boringly stable.
    "very_high": 0.10,
    # 3/4: strong moat, but technology or regulation can still move the story.
    "high": 0.15,
    # 2/4: cyclical, competitive or fast-changing.
    "medium": 0.25,
    # <=1/4: early stage, turnaround or unproven business model.
    "low": 0.40,
}

CAPITAL_PREMIUMS: dict[str, float] = {
    # No redemptions, no leverage, no stop-loss, 10+ year horizon, and the
    # holder can sit through a 50% drawdown without being forced to sell.
    "permanent": 0.0,
    # 3-10 year horizon with annual reviews, but no forced selling.
    "long_term": 0.05,
    # Redemptions, mandates, stop-losses or a one-year scorecard.
    "redeemable": 0.10,
}

# Minimum moat / financial-quality scores required to *claim* a tight buffer.
# If the evidence is not there, the buffer moves one tier wider.
QUALITY_GATES: dict[str, tuple[int, int]] = {
    "very_high": (23, 24),
    "high": (21, 22),
    "medium": (18, 20),
    "low": (0, 0),
}

_TIER_ORDER = ("very_high", "high", "medium", "low")


def widen_tier(predictability: str, steps: int = 1) -> str:
    """Move a predictability tier wider by ``steps`` (clamped at ``low``)."""
    if predictability not in _TIER_ORDER:
        raise ValueError(f"unknown predictability tier: {predictability!r}")
    index = _TIER_ORDER.index(predictability) + steps
    return _TIER_ORDER[min(index, len(_TIER_ORDER) - 1)]


def effective_tier(
    predictability: str,
    moat_score: int | None = None,
    financial_score: int | None = None,
) -> str:
    """Widen the tier when the quality evidence cannot support the claim."""
    if predictability not in _TIER_ORDER:
        raise ValueError(f"unknown predictability tier: {predictability!r}")
    if moat_score is None and financial_score is None:
        return predictability
    moat_min, financial_min = QUALITY_GATES[predictability]
    moat_ok = moat_score is None or moat_score >= moat_min
    financial_ok = financial_score is None or financial_score >= financial_min
    return predictability if (moat_ok and financial_ok) else widen_tier(predictability)


def required_buffer(
    predictability: str,
    capital_profile: str = "long_term",
    moat_score: int | None = None,
    financial_score: int | None = None,
) -> dict[str, object]:
    """Return the full buffer stack: error buffer + capital premium."""
    if capital_profile not in CAPITAL_PREMIUMS:
        raise ValueError(f"unknown capital profile: {capital_profile!r}")
    tier = effective_tier(predictability, moat_score, financial_score)
    error_buffer = PREDICTABILITY_BUFFERS[tier]
    capital_premium = CAPITAL_PREMIUMS[capital_profile]
    total = error_buffer + capital_premium
    if total >= 1.0:
        raise ValueError("required buffer must be below 100%")
    return {
        "predictability": predictability,
        "effective_tier": tier,
        "error_buffer": error_buffer,
        "capital_profile": capital_profile,
        "capital_premium": capital_premium,
        "required_buffer": total,
        "quality_gate_applied": tier != predictability,
    }


def buy_price_at_buffer(intrinsic_value: float, buffer: float) -> float:
    """Buy price = intrinsic value × (1 − required buffer)."""
    if not 0.0 <= buffer < 1.0:
        raise ValueError("buffer must be in [0, 1)")
    if intrinsic_value <= 0:
        raise ValueError("intrinsic_value must be positive")
    return intrinsic_value * (1.0 - buffer)


def safety_score(margin_of_safety: float, required: float) -> int:
    """Valuation scorecard points (0-15) for the safety-margin sub-item."""
    if required <= 0:
        raise ValueError("required buffer must be positive")
    if margin_of_safety >= required:
        return 15
    if margin_of_safety >= required - 0.05:
        return 8
    if margin_of_safety > 0:
        return 4
    return 0


def price_status(price: float, buy_price: float) -> str:
    """Classify the price against the buy price for the decision log."""
    if price <= buy_price:
        return "buy"
    if price <= buy_price * 1.10:
        return "close"
    return "wait"


def describe(price: float, intrinsic_value: float, buffer: dict[str, object]) -> dict[str, object]:
    """One-shot summary used by reports and the valuation script."""
    required = float(buffer["required_buffer"])
    buy = buy_price_at_buffer(intrinsic_value, required)
    mos = 1.0 - price / intrinsic_value
    return {
        "price": price,
        "intrinsic_value": intrinsic_value,
        "required_buffer": required,
        "buy_price_at_required_buffer": buy,
        "margin_of_safety": mos,
        "buffer_gap": mos - required,
        "safety_score": safety_score(mos, required),
        "price_status": price_status(price, buy),
    }
