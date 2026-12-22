"""Small helpers for reading SEC XBRL company facts.

The SEC company-facts API returns every reported value, often several times
for the same period (original filing plus comparatives). These helpers select
one consistent value per fiscal period and keep the data source auditable.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Iterable, Sequence


def load_companyfacts(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _units(
    facts: dict, tag: str, unit: str = "USD", taxonomy: str = "us-gaap"
) -> list[dict]:
    fact = facts.get("facts", {}).get(taxonomy, {}).get(tag)
    if not fact:
        return []
    return fact.get("units", {}).get(unit, [])


def _days(entry: dict) -> int | None:
    if "start" not in entry:
        return None
    start = dt.date.fromisoformat(entry["start"])
    end = dt.date.fromisoformat(entry["end"])
    return (end - start).days


def annual_series(
    facts: dict,
    tags: Sequence[str],
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> dict[str, dict]:
    """Return one annual 10-K value per fiscal year end, keyed by end date.

    Tags are tried in priority order; the first tag that has a value for a
    fiscal year wins. For duplicate periods, the latest filing wins.
    """
    result: dict[str, dict] = {}
    for tag in tags:
        for entry in _units(facts, tag, unit, taxonomy):
            if entry.get("form") not in ("10-K", "20-F") or entry.get("fp") != "FY":
                continue
            days = _days(entry)
            if days is None or not 300 <= days <= 400:
                continue
            key = entry["end"]
            existing = result.get(key)
            if existing is None or entry["filed"] > existing["filed"]:
                result[key] = entry
    return result


def instant_series(
    facts: dict,
    tags: Sequence[str],
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> dict[str, dict]:
    """Return one instant (balance-sheet) value per period end."""
    result: dict[str, dict] = {}
    for tag in tags:
        for entry in _units(facts, tag, unit, taxonomy):
            if "start" in entry:
                continue
            if entry.get("form") not in ("10-K", "10-Q", "20-F"):
                continue
            key = entry["end"]
            existing = result.get(key)
            if existing is None or entry["filed"] > existing["filed"]:
                result[key] = entry
    return result


def ytd_value(
    facts: dict,
    tags: Sequence[str],
    fiscal_start: str,
    period_end: str,
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> float:
    """Cumulative year-to-date value for a 10-Q period (e.g. 9M)."""
    for tag in tags:
        candidates = []
        for entry in _units(facts, tag, unit, taxonomy):
            if entry.get("form") != "10-Q":
                continue
            if entry.get("start") != fiscal_start or entry.get("end") != period_end:
                continue
            days = _days(entry)
            if days is None or not 250 <= days <= 290:
                continue
            candidates.append(entry)
        if candidates:
            return max(candidates, key=lambda e: e["filed"])["val"]
    raise ValueError(f"no YTD value for {tags} {fiscal_start}->{period_end}")


def latest_instant(
    facts: dict,
    tags: Sequence[str],
    as_of: str,
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> float:
    """Latest balance-sheet value at or before ``as_of``."""
    candidates = []
    for tag in tags:
        for entry in _units(facts, tag, unit, taxonomy):
            if "start" in entry:
                continue
            if entry.get("form") not in ("10-K", "10-Q", "20-F"):
                continue
            if entry["end"] <= as_of:
                candidates.append(entry)
    if not candidates:
        raise ValueError(f"no instant value for {tags} at or before {as_of}")
    return max(candidates, key=lambda e: (e["end"], e["filed"]))["val"]


def series_values(
    facts: dict,
    tags: Sequence[str],
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> dict[str, float]:
    """Sum values from multiple tags by period (used for D&A and debt components)."""
    total: dict[str, float] = {}
    for tag in tags:
        for entry in _units(facts, tag, unit, taxonomy):
            if entry.get("form") not in ("10-K", "10-Q", "20-F") or "start" in entry:
                continue
            total[entry["end"]] = total.get(entry["end"], 0.0) + entry["val"]
    return total


def ytd_first(
    facts: dict,
    tags: Sequence[str],
    fiscal_start: str,
    period_end: str,
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> float:
    """First available YTD value across fallback tags (for revenue-style tags)."""
    for tag in tags:
        try:
            return ytd_value(facts, [tag], fiscal_start, period_end, unit, taxonomy)
        except ValueError:
            continue
    raise ValueError(f"no YTD value for {tags} {fiscal_start}->{period_end}")


def ytd_available_sum(
    facts: dict,
    tags: Sequence[str],
    fiscal_start: str,
    period_end: str,
    unit: str = "USD",
    taxonomy: str = "us-gaap",
) -> float:
    """Sum all available YTD values across component tags (e.g. D&A components)."""
    values: list[float] = []
    for tag in tags:
        try:
            values.append(ytd_value(facts, [tag], fiscal_start, period_end, unit, taxonomy))
        except ValueError:
            continue
    if not values:
        raise ValueError(f"no YTD value for {tags} {fiscal_start}->{period_end}")
    return sum(values)
