#!/usr/bin/env python3
"""Periodic price checklist for the watchlist.

Reads ``watchlist/watchlist.csv`` and, where available, the latest valuation
JSON, refreshes live prices from Yahoo Finance, and writes:

    watchlist/price-check.md          (latest, human-readable)
    watchlist/price-check.html        (latest, printable)
    watchlist/price-checks/YYYY-MM-DD.md
    watchlist/price-checks/YYYY-MM-DD.csv

Rules:
    price <= buy price                 -> buy    (✅ 可买)
    price <= buy price * 1.10          -> close  (🔔 接近，≤10%)
    price >  buy price * 1.10          -> wait   (⏳ 等待)
    no target price yet                -> no_target

"接近买入价（≤10%）" is the separate flagged section the user asked for.

Usage:
    .venv/bin/python scripts/price_check.py
    .venv/bin/python scripts/price_check.py --no-refresh
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "src"))

from investment_memo.dcf import Scenario, ValuationInputs, implied_return

try:
    import markdown
    from render_reports import REPORT_CSS
except ImportError as exc:  # pragma: no cover - environment dependent
    raise SystemExit(
        "The 'markdown' package is required. Run `pip install -e .` first."
    ) from exc

WATCHLIST = ROOT / "watchlist" / "watchlist.csv"
POSITIONS_FILE = ROOT / "watchlist" / "positions.csv"
POSITIONS_DIR = ROOT / "positions"
RESEARCH_DIR = ROOT / "research"
OUTPUT_MD = ROOT / "watchlist" / "price-check.md"
OUTPUT_HTML = ROOT / "watchlist" / "price-check.html"
ARCHIVE_DIR = ROOT / "watchlist" / "price-checks"
TZ = ZoneInfo("Asia/Shanghai")
YAHOO_URL = (
    "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
    "?range=5d&interval=1d"
)
# Yahoo uses exchange suffixes for some share classes.
YAHOO_SYMBOL_OVERRIDES = {"BRK": "BRK-B", "BRK.B": "BRK-B"}
# Watchlist codes that differ from Yahoo symbols.
YAHOO_ALIASES = {"BRK": "BRK-B", "0700": "0700.HK", "625": "0625.HK", "SRAD": "SRAD.L"}


@dataclass
class PriceRow:
    ticker: str
    name: str
    pool: str
    price: float | None
    price_time: str
    price_source: str
    target: float | None
    target_source: str
    intrinsic: float | None
    irr: float | None
    required_buffer: float | None
    distance_pct: float | None
    mos_pct: float | None
    status: str
    flag: str
    note: str
    shares: float | None = None
    avg_cost: float | None = None
    next_add_price: float | None = None
    next_add_triggered: bool = False


def fetch_price(ticker: str) -> dict | None:
    symbol = YAHOO_ALIASES.get(ticker.upper(), ticker)
    url = YAHOO_URL.format(symbol=urllib.parse.quote(symbol))
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
        meta = data["chart"]["result"][0]["meta"]
        price = meta.get("regularMarketPrice")
        timestamp = meta.get("regularMarketTime")
        if price is None:
            return None
        if timestamp:
            price_time = datetime.fromtimestamp(timestamp, TZ).strftime("%Y-%m-%d %H:%M")
        else:
            price_time = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
        return {
            "price": float(price),
            "time": price_time,
            "source": "Yahoo Finance",
            "currency": meta.get("currency", "USD"),
        }
    except Exception:
        return None


def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def implied_irr_at_price(
    config: dict, valuation: dict, price: float | None
) -> float | None:
    """Recompute the implied IRR at the *current* price, not the report price."""
    if price is None or not config or not valuation:
        return None
    try:
        base = valuation.get("scenarios", {}).get("base", {})
        scenario_input = base.get("scenario_input", {})
        scenario = Scenario.from_dict(
            {
                "name": "base",
                **scenario_input,
                "tax_rate": config["tax_rate"],
                "nwc_pct_incremental_revenue": config["nwc_pct_incremental_revenue"],
            }
        )
        inputs = ValuationInputs(
            base_revenue=float(config["base_revenue"]),
            shares=float(valuation.get("diluted_shares", valuation["shares"])),
            net_debt=float(valuation["net_debt"]),
            non_operating_assets=float(valuation.get("non_operating_assets", 0)),
            minority_interest=float(valuation.get("minority_interest", config.get("minority_interest", 0))),
            discount_rate=float(config["discount_rate"]),
            terminal_growth=float(config["terminal_growth"]),
        )
        return implied_return(inputs, scenario, price)
    except (KeyError, TypeError, ValueError):
        return None


def valuation_buy(valuation: dict) -> float | None:
    policy_buy = parse_float(valuation.get("policy", {}).get("buy_price"))
    return policy_buy or parse_float(valuation.get("buy_price"))


def load_best_valuation(ticker: str, target: float | None) -> dict:
    """Pick the valuation variant whose buy price matches the watchlist target.

    A ticker may have several valuation files (e.g. valuation.json and
    valuation-ai.json). The watchlist target is authoritative; matching the
    policy buy price keeps intrinsic value, IRR and buffer consistent.
    """
    candidates = sorted(
        (ROOT / "research" / ticker / "data").glob("valuation*.json"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    fallback: dict = {}
    for path in candidates:
        data = load_json(path)
        if not data:
            continue
        if not fallback:
            fallback = data
        candidate_buy = valuation_buy(data)
        if target is None:
            return data
        if candidate_buy is not None and abs(candidate_buy / target - 1.0) <= 0.02:
            return data
    return fallback


def parse_float(value: object) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text in {"-", "—", "N/A"}:
        return None
    try:
        number = float(text.replace("$", "").replace(",", "").strip())
    except ValueError:
        return None
    return number if number > 0 else None


def classify(price: float, target: float) -> tuple[str, str, float]:
    distance = price / target - 1.0
    if price <= target:
        return "buy", "✅ 可买", distance * 100
    if price <= target * 1.10:
        return "close", "🔔 接近", distance * 100
    return "wait", "⏳ 等待", distance * 100


def apply_pool_status(pool: str, status: str, flag: str) -> tuple[str, str]:
    """The elimination pool is never an actionable buy/close signal."""
    if pool.strip() in {"放弃池", "淘汰池"}:
        return "pass", "⛔ 淘汰"
    return status, flag


def build_rows(refresh: bool) -> list[PriceRow]:
    with open(WATCHLIST, encoding="utf-8", newline="") as fh:
        watchlist = list(csv.DictReader(fh))
    holdings = load_holdings()

    rows: list[PriceRow] = []
    for item in watchlist:
        ticker = item["ticker"].strip()
        config = load_json(ROOT / "configs" / f"{ticker}.json")

        live = fetch_price(ticker) if refresh else None
        config_price = parse_float(config.get("price"))
        if live:
            price, price_source, price_time = live["price"], live["source"], live["time"]
        elif config_price:
            price = config_price
            price_source = "config（静态）"
            price_time = str(config.get("as_of", "—"))
        else:
            price, price_source, price_time = None, "缺失", "—"

        target = parse_float(item.get("buy_price_high"))
        target_source = "watchlist"
        valuation = load_best_valuation(ticker, target)
        if target is None:
            target = valuation_buy(valuation)
            target_source = "valuation" if target is not None else "—"

        intrinsic = None
        if valuation:
            intrinsic = parse_float(valuation.get("intrinsic_value"))
            if intrinsic is None:
                intrinsic = parse_float(
                    valuation.get("scenarios", {}).get("base", {}).get("per_share")
                )
        if intrinsic is None:
            intrinsic = parse_float(item.get("intrinsic_high"))
        irr = None
        required_buffer = None
        if valuation:
            irr = valuation.get("policy", {}).get("implied_irr_base")
            required_buffer = valuation.get("policy", {}).get("required_buffer")
        irr = implied_irr_at_price(config, valuation, price)
        if irr is None and valuation:
            stored = valuation.get("policy", {}).get("implied_irr_base")
            irr = float(stored) if isinstance(stored, (int, float)) else None
        required_buffer = (
            float(required_buffer) if isinstance(required_buffer, (int, float)) else None
        )

        if price is None:
            rows.append(
                PriceRow(ticker, item["name"], item["pool"], None, price_time, price_source,
                         target, target_source, intrinsic, irr, required_buffer,
                         None, None, "no_price", "—", "价格缺失")
            )
            continue
        if target is None:
            rows.append(
                PriceRow(ticker, item["name"], item["pool"], price, price_time, price_source,
                         None, target_source, intrinsic, irr, required_buffer,
                         None, (1 - price / intrinsic) * 100 if intrinsic else None,
                         "no_target", "—", "未完成估值/未设目标价")
            )
            continue

        status, flag, distance = classify(price, target)
        status, flag = apply_pool_status(item["pool"], status, flag)
        mos = (1 - price / intrinsic) * 100 if intrinsic else None
        rows.append(
            PriceRow(
                ticker, item["name"], item["pool"], price, price_time, price_source,
                target, target_source, intrinsic, irr, required_buffer,
                distance, mos, status, flag, "",
            )
        )

    for row in rows:
        holding = holdings.get(row.ticker)
        if not holding:
            continue
        row.shares = holding["shares"]
        row.avg_cost = holding["avg_cost"]
        record = latest_position_record(row.ticker)
        if record:
            ladder = record.get("revised_ladder") or record.get("add_ladder") or []
            row.next_add_price, row.next_add_triggered = select_next_add_price(ladder, row.price)
        else:
            row.next_add_price = None
    return rows


def sort_key(row: PriceRow) -> tuple[int, float]:
    order = {"buy": 0, "close": 1, "wait": 2, "pass": 3, "no_target": 4, "no_price": 5}
    return order.get(row.status, 9), row.distance_pct if row.distance_pct is not None else 999


EXCLUDED_POOLS = {"观察池", "放弃池", "淘汰池"}


def is_observation(row: PriceRow) -> bool:
    return row.pool.strip() == "观察池"


def is_actionable(row: PriceRow) -> bool:
    """Only research/holding names with a buy/close status are actionable."""
    return row.pool.strip() not in EXCLUDED_POOLS and row.status in {"buy", "close"}


def actionable_rows(rows: list[PriceRow]) -> list[PriceRow]:
    return [row for row in rows if is_actionable(row)]


def observation_rows(rows: list[PriceRow]) -> list[PriceRow]:
    return [row for row in rows if is_observation(row)]


def fmt_money(value: float | None, currency: str = "$") -> str:
    if value is None:
        return "—"
    return f"{value:.2f}p" if currency == "p" else f"{currency}{value:.2f}"


def currency_for(ticker: str) -> str:
    """Hong Kong codes use HKD, Stelrad uses GBp; the rest is USD."""
    if ticker == "SRAD":
        return "p"
    return "HK$" if ticker.endswith(".HK") or ticker in {"0700", "625"} else "$"


def fmt_shares(value: float | None) -> str:
    return f"{value:,.0f}" if value is not None else "—"


def parse_trigger(value: object) -> float | None:
    """Parse a ladder trigger such as ``<=330.00`` / ``≤26.00`` / ``HK$294``.

    Triggers may carry extra conditions (``<=61.51 且 Q4 清单 ≥3 条``); only the
    leading price is extracted, and those conditions still have to be met.
    """
    if value is None:
        return None
    text = str(value).strip().replace(",", "")
    for token in ("≤", "<=", "<", "HK$", "US$", "€", "£", "$"):
        text = text.replace(token, "")
    match = re.match(r"[0-9]+(?:\.[0-9]+)?", text.strip())
    return float(match.group(0)) if match else None


def load_holdings() -> dict[str, dict]:
    """Actual positions from watchlist/positions.csv (shares + average cost)."""
    try:
        with open(POSITIONS_FILE, encoding="utf-8", newline="") as fh:
            ledger = list(csv.DictReader(fh))
    except OSError:
        return {}
    holdings: dict[str, dict] = {}
    for item in ledger:
        ticker = (item.get("ticker") or "").strip()
        shares = parse_float(item.get("shares"))
        avg_cost = parse_float(item.get("avg_cost"))
        if not ticker or shares is None or avg_cost is None:
            continue
        holdings[ticker] = {
            "shares": shares,
            "avg_cost": avg_cost,
            "currency": (item.get("currency") or "").strip(),
        }
    return holdings


def latest_position_record(ticker: str) -> dict | None:
    """Newest position record (opening / add-on) that carries an add ladder."""
    directory = POSITIONS_DIR / ticker
    if not directory.is_dir():
        return None
    best: tuple[tuple[str, int, float], dict] | None = None
    for path in directory.glob("*.json"):
        data = load_json(path)
        ladder = data.get("revised_ladder") or data.get("add_ladder")
        if not ladder:
            continue
        key = (
            str(data.get("record_date") or ""),
            1 if data.get("record_type") == "position_addon" else 0,
            path.stat().st_mtime,
        )
        if best is None or key > best[0]:
            best = (key, data)
    return best[1] if best else None


def select_next_add_price(
    ladder: list[dict], price: float | None
) -> tuple[float | None, bool]:
    """Nearest planned ladder trigger below the current price.

    Returns ``(price, already_triggered)``; the flag is True when every planned
    trigger is at or above the current price, i.e. an add-on should already
    have been executed and the ladder needs a review.
    """
    triggers: list[float] = []
    for tier in ladder:
        status = str(tier.get("status") or "").lower()
        if not status.startswith(("planned", "optional")):
            continue
        trigger = parse_trigger(tier.get("trigger"))
        if trigger:
            triggers.append(trigger)
    if not triggers:
        return None, False
    below = [t for t in triggers if price is None or t < price]
    if below:
        return max(below), False
    return max(triggers), True


def holding_next_add(ticker: str, price: float | None) -> float | None:
    record = latest_position_record(ticker)
    if not record:
        return None
    ladder = record.get("revised_ladder") or record.get("add_ladder") or []
    return select_next_add_price(ladder, price)[0]


def fmt_pct(value: float | None, signed: bool = False) -> str:
    if value is None:
        return "—"
    return f"{value:+.1f}%" if signed else f"{value:.1f}%"


# Report kinds, most relevant first: the full research report beats the
# process note, which beats an alternative-framework companion report.
_REPORT_PRIORITY = (("研究报告", 0), ("研究笔记", 1))


def _report_priority(stem: str) -> int:
    """Rank report files so the main research report wins over companions."""
    if "研究报告" in stem and "林奇" not in stem:
        return 0
    if "研究笔记" in stem:
        return 1
    if "研究报告" in stem:
        return 2
    return 9


def latest_research_report(ticker: str) -> Path | None:
    """Newest research report (Markdown) for a ticker, if one exists.

    Selection order: latest date first, then the main 研究报告 over 研究笔记 /
    companion reports (e.g. 林奇视角), then the highest ``-vX.Y`` revision.
    """
    directory = RESEARCH_DIR / ticker
    if not directory.is_dir():
        return None
    dated: list[tuple[str, int, float, Path]] = []
    for path in directory.glob("*.md"):
        stem = path.stem
        match = re.match(r"^(\d{4}-\d{2}-\d{2})", stem)
        if not match:
            continue
        version_match = re.search(r"-v(\d+(?:\.\d+)?)$", stem)
        version = float(version_match.group(1)) if version_match else 0.0
        dated.append((match.group(1), _report_priority(stem), version, path))
    if not dated:
        return None
    # A dated 研究报告/研究笔记 always wins over a loose note such as 复核.
    reported = [entry for entry in dated if entry[1] <= 2]
    pool = reported or dated
    return max(pool, key=lambda entry: (entry[0], -entry[1], entry[2]))[3]


def report_href(ticker: str, link_prefix: str = "../") -> str | None:
    """Relative link (from the price-check file) to a ticker's HTML report."""
    path = latest_research_report(ticker)
    if path is None or not path.with_suffix(".html").exists():
        return None
    relative = path.with_suffix(".html").relative_to(ROOT).as_posix()
    return f"{link_prefix}{relative}"


def ticker_cell(ticker: str, link_prefix: str = "../", bold: bool = True) -> str:
    """Ticker as a Markdown link to its research report (plain text if none)."""
    label = f"[{ticker}]({report_href(ticker, link_prefix)})" if report_href(ticker, link_prefix) else ticker
    return f"**{label}**" if bold else label


def table(
    rows: list[PriceRow],
    include_note: bool = True,
    link_prefix: str = "../",
    show_holdings: bool = False,
) -> str:
    headers = ["标记", "代码", "股票池"]
    if show_holdings:
        headers += ["持仓股数", "持仓均价", "下一加仓价"]
    headers += ["现价", "买入价上限", "距买入价", "中性价值", "安全边际", "隐含 IRR", "价格时间"]
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(["---"] * len(headers)) + "|",
    ]
    for row in rows:
        cells = [
            row.flag,
            ticker_cell(row.ticker, link_prefix),
            row.pool,
        ]
        if show_holdings:
            cells += [
                fmt_shares(row.shares),
                fmt_money(row.avg_cost, currency_for(row.ticker)),
                fmt_money(row.next_add_price, currency_for(row.ticker))
                + (" ⚠" if row.next_add_triggered else ""),
            ]
        cells += [
            fmt_money(row.price, currency_for(row.ticker)),
            fmt_money(row.target, currency_for(row.ticker)),
            fmt_pct(row.distance_pct, signed=True),
            fmt_money(row.intrinsic, currency_for(row.ticker)),
            fmt_pct(row.mos_pct),
            fmt_pct(row.irr * 100 if row.irr is not None else None),
            row.price_time,
        ]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render_markdown(rows: list[PriceRow], generated_at: str, date: str, link_prefix: str = "../") -> str:
    actionable = actionable_rows(rows)
    observations = observation_rows(rows)
    wait = [
        r for r in rows
        if r.pool.strip() not in EXCLUDED_POOLS and r.status == "wait"
    ]
    passes = [r for r in rows if r.status == "pass"]
    missing = [
        r for r in rows
        if r.pool.strip() not in {"观察池", "放弃池", "淘汰池"}
        and r.status in {"no_target", "no_price"}
    ]
    actionable_sorted = sorted(actionable, key=sort_key)
    observations_sorted = sorted(observations, key=sort_key)
    wait_sorted = sorted(wait, key=sort_key)
    passes_sorted = sorted(passes, key=sort_key)
    missing_sorted = sorted(missing, key=lambda r: r.ticker)

    holdings_close = [r for r in actionable_sorted if r.pool.strip() == "持仓池"]
    research_close = [r for r in actionable_sorted if r.pool.strip() == "研究池"]
    holdings_wait = [r for r in wait_sorted if r.pool.strip() == "持仓池"]
    research_wait = [r for r in wait_sorted if r.pool.strip() == "研究池"]

    close_section = ""
    if holdings_close:
        close_section += (
            "## 🔔 持仓池：触发/接近买入价\n\n"
            + table(holdings_close, link_prefix=link_prefix, show_holdings=True)
            + "\n\n"
        )
    if research_close:
        close_section += (
            "## 🔔 研究池：触发/接近买入价\n\n"
            + table(research_close, link_prefix=link_prefix)
            + "\n\n"
        )
    if not close_section:
        close_section = "当前没有研究池/持仓池标的达到买入价或接近买入价。\n\n"

    observation_table = table(observations_sorted, link_prefix=link_prefix) if observations_sorted else "无。"
    pass_table = table(passes_sorted, link_prefix=link_prefix) if passes_sorted else "无。"
    missing_table = table(missing_sorted, link_prefix=link_prefix) if missing_sorted else "无。"

    close_summary = "、".join(
        f"{ticker_cell(r.ticker, link_prefix)}（{r.distance_pct:+.1f}%）" for r in actionable_sorted
    ) or "无（观察池不进入触发区）"
    wait_section = ""
    if research_wait:
        wait_section += (
            "## 研究池：等待\n\n"
            + table(research_wait, link_prefix=link_prefix)
            + "\n\n"
        )
    if holdings_wait:
        wait_section += (
            "## 持仓池：等待\n\n"
            + table(holdings_wait, link_prefix=link_prefix, show_holdings=True)
            + "\n\n"
        )
    valuation_sourced = [r.ticker for r in rows if r.target is not None and r.target_source == "valuation"]
    source_note = (
        "目标价来源："
        + "、".join(f"{ticker}（valuation.json）" for ticker in valuation_sourced)
        + "；其余来自 watchlist.csv。"
        if valuation_sourced
        else "目标价来源：watchlist.csv。"
    )

    return f"""# 价格对比清单（{date}）

> 生成时间：{generated_at} ｜ 价格来源：Yahoo Finance 最新收盘；失败时回退 config 静态价 ｜ 规则：现价 ≤ 买入价为 **可买**；现价高于买入价但 ≤10% 为 **接近**；其余为等待。
>
> 本清单是观察工具，不构成投资建议。{source_note}

## 本周重点

**研究池/持仓池触发**：{close_summary}

**观察池只列在“全部观察清单”**；即使价格触达买入价，也不进入接近/触发区，不作为行动信号。

| 项目 | 数量 |
|---|---:|
| 可买（研究/持仓） | {sum(1 for r in actionable if r.status == 'buy')} |
| 接近（研究/持仓） | {sum(1 for r in actionable if r.status == 'close')} |
| 观察池（全部） | {len(observations)} |
| 等待（研究/持仓） | {len(wait)} |
| 淘汰（不跟踪） | {len(passes)} |
| 未完成估值/缺价（研究/持仓） | {len(missing)} |

{close_section}## 全部观察清单（观察池）

> 观察池只在此列示；✅/🔔 仅表示价格状态，不构成行动信号。

{observation_table}

{wait_section}## ⛔ 已淘汰（不跟踪）

{pass_table}

## 未完成估值 / 缺价

{missing_table}

## 每周检查步骤

- [ ] 运行 `python scripts/price_check.py`（刷新价格）
- [ ] 查看“接近买入价”表；若有新进入 ≤10% 的标的，单独标记
- [ ] 对接近标的核对：投资逻辑是否仍成立、财报/事件是否改变假设
- [ ] 若价格 ≤ 买入价，仍需按 `docs/templates/entry-report.md` 完成复核
- [ ] 更新 `watchlist/watchlist.csv` 的 `last_review`、`notes` 与 `thesis_status`

## 规则说明

- **可买（buy）**：现价 ≤ 目标买入价上限；仍须通过报告复核与仓位约束。
- **接近（close）**：现价高于买入价但不超过 10%；进入单独标记区，优先复核。
- **等待（wait）**：现价高于买入价 10% 以上；只跟踪，不追价。
- **观察池（watch）**：只进入“全部观察清单”，不进入接近/触发区；即使价格触达，也不作为行动信号。
- **淘汰（pass）**：已进入放弃池/淘汰池，不参与可买/接近标记；保留研究档案，通常不再跟踪。
- **未完成估值**：没有目标价（尚未完成深度研究或未设目标价），不能产生买入信号。
- **持仓列只在“持仓池”分区出现**（持仓股数 / 持仓均价 / 下一加仓价）：研究池、观察池、淘汰分区的表格不显示这三列。股数与均价来自 `watchlist/positions.csv`（只记录真实成交）；下一加仓价来自 `positions/{{ticker}}/` 最新记录的加仓阶梯（严格低于现价的最高计划档位）。若档位附带条件（如财报验证），价格只是必要条件，仍需满足全部条件。若现价已低于所有计划档位，下一加仓价后显示 **⚠**，说明阶梯应已触发，需核对执行并更新记录。

历史快照：`watchlist/price-checks/{date}.md` 与 `.csv`。HTML 版本按股票池着色：研究池（蓝）、观察池（黄）、持仓池（绿）、放弃池（灰）。
"""


def pool_row_class(pool: str) -> str:
    return {
        "研究池": "pool-research",
        "观察池": "pool-watch",
        "持仓池": "pool-holding",
        "放弃池": "pool-pass",
        "淘汰池": "pool-pass",
    }.get(pool.strip(), "")


def colorize_pool_rows(html_text: str) -> str:
    """Add a CSS class to each table row based on its 股票池 cell."""
    def replace(match: re.Match[str]) -> str:
        row = match.group(1)
        for pool in ("研究池", "观察池", "持仓池", "放弃池"):
            if f"<td>{pool}</td>" in row:
                return f'<tr class="{pool_row_class(pool)}">{row}</tr>'
        return match.group(0)

    return re.sub(r"<tr>(.*?)</tr>", replace, html_text, flags=re.S)


def render_html(rows: list[PriceRow], markdown_text: str, generated_at: str, date: str) -> str:
    body = markdown.Markdown(extensions=["tables", "sane_lists"]).convert(markdown_text)
    # Strip the Markdown title; the page header carries it.
    body = body.split("</h1>", 1)[-1] if "<h1>" in body else body
    body = colorize_pool_rows(body)
    # Open research reports in a new tab so the price list stays put.
    body = re.sub(
        r'<a href="(\.\./research/[^"]+)"',
        r'<a href="\1" target="_blank" rel="noopener"',
        body,
    )
    close = actionable_rows(rows)
    close_badge = f"{len(close)} 只研究/持仓触发" if close else "暂无研究/持仓触发"
    linked = sum(1 for row in rows if report_href(row.ticker))
    link_chip = (
        f'<span class="chip">代码可点击查看研究报告（{linked}/{len(rows)}）</span>'
        if linked
        else ""
    )
    extra_css = """
.flag-buy { color: #1f6b45; font-weight: 700; }
.flag-close { color: #8a5a00; font-weight: 700; }
table td:first-child { white-space: nowrap; }

/* 代码列链接到研究报告：保持深蓝、细下划线，打印时保留可读性 */
table td a { color: var(--accent); text-decoration: none; border-bottom: 1px dotted rgba(22, 75, 120, 0.55); }
table td a:hover { border-bottom-style: solid; }
@media print { table td a { color: inherit; border-bottom: none; } }

/* 按股票池着色：研究池蓝、观察池黄、持仓池绿、放弃池灰 */
tr.pool-research td { background: #eef5fb !important; }
tr.pool-watch td { background: #fff8e8 !important; }
tr.pool-holding td { background: #eef8f1 !important; }
tr.pool-pass td { background: #f3f4f6 !important; }
tr.pool-research td:first-child { border-left: 4px solid #164b78; }
tr.pool-watch td:first-child { border-left: 4px solid #b7791f; }
tr.pool-holding td:first-child { border-left: 4px solid #1f6b45; }
tr.pool-pass td:first-child { border-left: 4px solid #8a94a6; }

.pool-legend { display: flex; flex-wrap: wrap; gap: 8px; margin: 10px 0 0; }
.pool-chip { display: inline-flex; align-items: center; gap: 5px; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; border: 1px solid var(--line); }
.pool-chip .dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; }
.pool-chip.research .dot { background: #164b78; }
.pool-chip.watch .dot { background: #b7791f; }
.pool-chip.holding .dot { background: #1f6b45; }
.pool-chip.pass .dot { background: #8a94a6; }
"""
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>价格对比清单 {date} · Investment Memo</title>
<style>{REPORT_CSS}{extra_css}</style>
</head>
<body>
<div class="page">
  <header class="report-header">
    <div class="eyebrow">Investment Memo · 价格观察清单</div>
    <h1>价格对比清单（{date}）</h1>
    <div class="meta">
      <span class="badge draft">{close_badge}</span>
      <span class="chip">生成 {generated_at}</span>
      <span class="chip">数据 Yahoo Finance / config</span>
      {link_chip}
    </div>
    <div class="pool-legend no-print">
      <span class="pool-chip research"><span class="dot"></span>研究池</span>
      <span class="pool-chip watch"><span class="dot"></span>观察池</span>
      <span class="pool-chip holding"><span class="dot"></span>持仓池</span>
      <span class="pool-chip pass"><span class="dot"></span>放弃池</span>
    </div>
    <div class="actions no-print">
      <button type="button" onclick="window.print()">打印 / 保存 PDF</button>
      <a class="button secondary" href="../reports/index.html">报告索引</a>
    </div>
  </header>
  <main>
{body}
  </main>
  <footer class="report-footer">
    <p>本清单由 <code>scripts/price_check.py</code> 自动生成。目标价与政策来自 watchlist / valuation.json。</p>
    <p>仅供观察，不构成投资建议。生成时间：{generated_at}。</p>
  </footer>
</div>
</body>
</html>
"""


def write_csv(rows: list[PriceRow], path: Path) -> None:
    fields = [
        "ticker", "name", "pool", "shares", "avg_cost", "next_add_price",
        "price", "price_time", "price_source",
        "target", "target_source", "intrinsic", "irr", "required_buffer",
        "distance_pct", "mos_pct", "status", "flag", "note",
    ]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "ticker": row.ticker,
                    "name": row.name,
                    "pool": row.pool,
                    "shares": int(row.shares) if row.shares is not None else None,
                    "avg_cost": row.avg_cost,
                    "next_add_price": row.next_add_price,
                    "price": row.price,
                    "price_time": row.price_time,
                    "price_source": row.price_source,
                    "target": row.target,
                    "target_source": row.target_source,
                    "intrinsic": row.intrinsic,
                    "irr": row.irr,
                    "required_buffer": row.required_buffer,
                    "distance_pct": row.distance_pct,
                    "mos_pct": row.mos_pct,
                    "status": row.status,
                    "flag": row.flag,
                    "note": row.note,
                }
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-refresh", action="store_true", help="不访问 Yahoo，使用 config 静态价格")
    parser.add_argument("--date", default=datetime.now(TZ).strftime("%Y-%m-%d"))
    args = parser.parse_args()

    rows = sorted(build_rows(refresh=not args.no_refresh), key=sort_key)
    generated_at = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    markdown_text = render_markdown(rows, generated_at, args.date)
    OUTPUT_MD.write_text(markdown_text, encoding="utf-8")
    OUTPUT_HTML.write_text(render_html(rows, markdown_text, generated_at, args.date), encoding="utf-8")

    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
    archive_md = ARCHIVE_DIR / f"{args.date}.md"
    archive_csv = ARCHIVE_DIR / f"{args.date}.csv"
    # The archive lives one level deeper, so report links need "../../".
    archive_text = render_markdown(rows, generated_at, args.date, link_prefix="../../")
    archive_md.write_text(archive_text, encoding="utf-8")
    write_csv(rows, archive_csv)

    close = actionable_rows(rows)
    observations = observation_rows(rows)
    print(f"价格清单已更新：{OUTPUT_HTML.relative_to(ROOT)}（{len(rows)} 只标的）")
    print(f"  研究/持仓触发：{len(close)} 只；观察池：{len(observations)} 只（只在全部观察清单）")
    for row in close:
        print(f"  {row.flag} {row.ticker}: 现价 {fmt_money(row.price, currency_for(row.ticker))}，买入价 {fmt_money(row.target, currency_for(row.ticker))}，距离 {row.distance_pct:+.1f}%")
    holdings = [row for row in rows if row.shares is not None]
    if holdings:
        detail = "；".join(
            f"{row.ticker} {fmt_shares(row.shares)} 股 @ {fmt_money(row.avg_cost, currency_for(row.ticker))}"
            f"（下一加仓 {fmt_money(row.next_add_price, currency_for(row.ticker))}）"
            for row in holdings
        )
        print(f"  持仓：{detail}")
    print(f"  历史快照：{archive_md.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
