#!/usr/bin/env python3
"""Build the Stelrad Group (SRAD) financial table from annual/interim reports.

Stelrad is a UK-listed (LSE: SRAD) radiator manufacturer. It does not file with
the SEC, so there is no XBRL feed: every figure below is transcribed from the
audited annual reports (FY2020-FY2025), the FY2025 preliminary announcement, the
H1 2026 interim report and the November 2026 trading update.

The table is in GBP millions. TTM = FY2025 + H1 2026 - H1 2025. The DCF uses
"adjusted operating profit" (before exceptional items and amortisation of
customer relationships) as EBIT; statutory operating profit and exceptionals
are kept separately so the 2025 Radiators SpA impairment stays visible.

Outputs: research/SRAD/data/financials.csv and summary.json (GBP).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Audited annual figures, GBP millions. Sources: Annual Report 2021 (FY2020/21),
# Annual Report 2022 (FY2021/22), Annual Report 2023 (FY2022/23), Annual Report
# 2024 (FY2023/24), Annual Report 2025 (FY2024/25) and the FY2025 preliminary
# announcement (13 March 2026).
ANNUAL = {
    2020: dict(
        revenue=196.565, gross_profit=57.193, operating_income=19.524,
        adjusted_operating_income=15.623, net_income=8.699, adjusted_net_income=5.66,
        eps=6.83, adjusted_eps=4.44, cfo=26.242, capex=8.640, da=7.921,
        fcf_company=12.5, equity=9.401, cash=20.083, debt=89.132,
        net_debt_before_leases=58.555, dividends_per_share=0.00,
        exceptional_items=0.0,
    ),
    2021: dict(
        revenue=272.285, gross_profit=80.006, operating_income=26.559,
        adjusted_operating_income=33.169, net_income=14.660, adjusted_net_income=21.56,
        eps=11.51, adjusted_eps=16.92, cfo=21.455, capex=8.646, da=7.409,
        fcf_company=18.2, equity=26.912, cash=15.563, debt=64.659,
        net_debt_before_leases=40.937, dividends_per_share=0.96,
        exceptional_items=9.589,
    ),
    2022: dict(
        revenue=316.315, gross_profit=80.067, operating_income=22.628,
        adjusted_operating_income=34.0, net_income=4.309, adjusted_net_income=24.35,
        eps=3.38, adjusted_eps=19.11, cfo=26.596, capex=9.835, da=9.863,
        fcf_company=17.2, equity=51.449, cash=22.641, debt=100.033,
        net_debt_before_leases=68.406, dividends_per_share=7.64,
        exceptional_items=1.809,
    ),
    2023: dict(
        revenue=308.193, gross_profit=86.850, operating_income=26.681,
        adjusted_operating_income=29.3, net_income=15.424, adjusted_net_income=17.35,
        eps=12.11, adjusted_eps=13.62, cfo=33.573, capex=7.093, da=12.072,
        fcf_company=17.8, equity=55.195, cash=21.442, debt=90.696,
        net_debt_before_leases=60.420, dividends_per_share=7.64,
        exceptional_items=2.466,
    ),
    2024: dict(
        revenue=290.577, gross_profit=88.960, operating_income=31.385,
        adjusted_operating_income=31.522, net_income=16.518, adjusted_net_income=16.63,
        eps=12.97, adjusted_eps=13.05, cfo=25.413, capex=5.961, da=12.160,
        fcf_company=9.6, equity=57.593, cash=18.633, debt=85.541,
        net_debt_before_leases=59.7, dividends_per_share=7.79,
        exceptional_items=0.0,
    ),
    2025: dict(
        revenue=279.598, gross_profit=86.271, operating_income=17.477,
        adjusted_operating_income=32.471, net_income=0.844, adjusted_net_income=16.66,
        eps=0.66, adjusted_eps=13.08, cfo=34.140, capex=5.250, da=11.723,
        fcf_company=20.5, equity=53.380, cash=18.978, debt=76.990,
        net_debt_before_leases=51.2, dividends_per_share=8.09,
        exceptional_items=14.925,
    ),
}

# H1 2026 and H1 2025, GBP millions. Sources: H1 2026 interim report (7 August
# 2026): income statement p.18, finance review p.8-13, balance sheet p.20,
# net-debt reconciliation p.33.
H1_2026 = dict(
    revenue=124.005, gross_profit=43.571, operating_income=15.670,
    adjusted_operating_income=16.702, net_income=8.658, adjusted_net_income=9.5,
    eps=6.80, adjusted_eps=7.43, cfo=7.2, capex=3.5, da=5.748,
    fcf_company=-0.2, equity=54.684, cash=17.576, debt=81.077,
    net_debt_before_leases=57.524, net_debt_including_leases=64.095,
    lease_liabilities=6.571, dividends_per_share=3.19, exceptional_items=1.028,
)
H1_2025 = dict(
    revenue=136.475, gross_profit=42.484, operating_income=3.844,
    adjusted_operating_income=15.9, net_income=-3.445, adjusted_net_income=8.2,
    eps=-2.71, adjusted_eps=6.41, cfo=9.6, capex=3.7, da=5.911,
    fcf_company=1.8, equity=51.321, cash=17.572, debt=90.223,
    net_debt_before_leases=64.815, net_debt_including_leases=73.144,
    lease_liabilities=8.329, dividends_per_share=3.04, exceptional_items=12.001,
)
# November 2026 trading update: FY2026 adjusted operating profit guided to
# GBP28-29m (consensus GBP33.9m); year-end leverage c.1.3x.
FY2026_GUIDANCE = dict(adjusted_operating_income=28.5, leverage=1.3)

SHARES = 127.4  # million; basic weighted average, unchanged in H1 2026
DILUTED_SHARES = 127.8


def add_annual_row(year: int, data: dict) -> dict:
    revenue = data["revenue"]
    return {
        "period": f"FY{year}",
        "period_end": f"{year}-12-31",
        "revenue": revenue * 1e6,
        "revenue_growth": None,
        "gross_profit": data["gross_profit"] * 1e6,
        "gross_margin": data["gross_profit"] / revenue,
        "operating_income": data["operating_income"] * 1e6,
        "operating_margin": data["operating_income"] / revenue,
        "adjusted_operating_income": data["adjusted_operating_income"] * 1e6,
        "adjusted_operating_margin": data["adjusted_operating_income"] / revenue,
        "net_income": data["net_income"] * 1e6,
        "net_margin": data["net_income"] / revenue,
        "adjusted_net_income": data["adjusted_net_income"] * 1e6,
        "eps_pence": data["eps"],
        "adjusted_eps_pence": data["adjusted_eps"],
        "cfo": data["cfo"] * 1e6,
        "capex": data["capex"] * 1e6,
        "fcf_simple": (data["cfo"] - data["capex"]) * 1e6,
        "fcf_company": data["fcf_company"] * 1e6,
        "da": data["da"] * 1e6,
        "equity": data["equity"] * 1e6,
        "cash": data["cash"] * 1e6,
        "total_debt": data["debt"] * 1e6,
        "net_debt_before_leases": data["net_debt_before_leases"] * 1e6,
        "dividends_per_share_pence": data["dividends_per_share"],
        "exceptional_items": data["exceptional_items"] * 1e6,
        "roce": data["adjusted_operating_income"] / (data["equity"] + data["net_debt_before_leases"]),
        "shares": SHARES * 1e6,
    }


def build_ttm_row(fy2025: dict) -> dict:
    def ttm(key: str) -> float:
        return fy2025[key] + H1_2026[key] * 1e6 - H1_2025[key] * 1e6

    revenue = ttm("revenue")
    gross_profit = ttm("gross_profit")
    operating_income = ttm("operating_income")
    adjusted_operating_income = ttm("adjusted_operating_income")
    net_income = ttm("net_income")
    adjusted_net_income = ttm("adjusted_net_income")
    cfo = ttm("cfo")
    capex = ttm("capex")
    fcf_simple = cfo - capex
    fcf_company = ttm("fcf_company")
    da = ttm("da")
    equity = H1_2026["equity"] * 1e6
    cash = H1_2026["cash"] * 1e6
    debt = H1_2026["debt"] * 1e6
    return {
        "period": "TTM_2026H1",
        "period_end": "2026-06-30",
        "revenue": revenue,
        "revenue_growth": None,
        "gross_profit": gross_profit,
        "gross_margin": gross_profit / revenue,
        "operating_income": operating_income,
        "operating_margin": operating_income / revenue,
        "adjusted_operating_income": adjusted_operating_income,
        "adjusted_operating_margin": adjusted_operating_income / revenue,
        "net_income": net_income,
        "net_margin": net_income / revenue,
        "adjusted_net_income": adjusted_net_income,
        "eps_pence": net_income / (SHARES * 1e6) * 100,
        "adjusted_eps_pence": adjusted_net_income / (SHARES * 1e6) * 100,
        "cfo": cfo,
        "capex": capex,
        "fcf_simple": fcf_simple,
        "fcf_company": fcf_company,
        "da": da,
        "equity": equity,
        "cash": cash,
        "total_debt": debt,
        "net_debt_before_leases": H1_2026["net_debt_before_leases"] * 1e6,
        "net_debt_including_leases": H1_2026["net_debt_including_leases"] * 1e6,
        "lease_liabilities": H1_2026["lease_liabilities"] * 1e6,
        "dividends_per_share_pence": 3.19,
        "exceptional_items": 0.0,
        "roce": adjusted_operating_income / (equity + H1_2026["net_debt_including_leases"] * 1e6),
        "shares": SHARES * 1e6,
    }


def main() -> None:
    rows = [add_annual_row(year, data) for year, data in sorted(ANNUAL.items())]
    previous_revenue = None
    for row in rows:
        if previous_revenue:
            row["revenue_growth"] = row["revenue"] / previous_revenue - 1.0
        previous_revenue = row["revenue"]
    ttm = build_ttm_row(rows[-1])

    output_dir = ROOT / "research" / "SRAD" / "data"
    output_dir.mkdir(parents=True, exist_ok=True)
    fields = list(rows[0].keys())
    for key in ("net_debt_including_leases", "lease_liabilities"):
        if key not in fields:
            fields.insert(fields.index("net_debt_before_leases") + 1, key)
    with open(output_dir / "financials.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in [*rows, ttm]:
            writer.writerow({key: ("" if row.get(key) is None else row.get(key)) for key in fields})

    net_debt_incl = ttm["net_debt_including_leases"]
    # Valuation inputs are expressed in pence (GBp) so the LSE quote, the
    # per-share DCF value and the generic runner all use one unit. The financial
    # table remains in GBP.
    p = 100.0
    summary = {
        "ticker": "SRAD",
        "company": "Stelrad Group plc",
        "as_of": "2026-06-30",
        "source": (
            "Stelrad Group plc Annual Reports 2021-2025, FY2025 preliminary announcement, "
            "H1 2026 interim report, November 2026 trading update; price: FT/LSE quote 2026-12-18"
        ),
        "currency": "GBp",
        "reporting_currency": "GBP",
        "price_pence": 128.0,
        "ttm": {
            "revenue": ttm["revenue"] * p,
            "gross_profit": ttm["gross_profit"] * p,
            # ``operating_income`` is adjusted operating profit for the DCF.
            "operating_income": ttm["adjusted_operating_income"] * p,
            "reported_operating_income": ttm["operating_income"] * p,
            "net_income": ttm["net_income"] * p,
            "adjusted_net_income": ttm["adjusted_net_income"] * p,
            "cfo": ttm["cfo"] * p,
            "capex": ttm["capex"] * p,
            "fcf": ttm["fcf_company"] * p,
            "fcf_simple": ttm["fcf_simple"] * p,
            "da": ttm["da"] * p,
        },
        "latest_balance": {
            "equity": ttm["equity"] * p,
            "cash": ttm["cash"] * p,
            "debt": ttm["total_debt"] * p,
            "lease_liabilities": ttm["lease_liabilities"] * p,
            "net_debt_before_leases": ttm["net_debt_before_leases"] * p,
            "net_debt": net_debt_incl * p,
            "minority_interest": 0.0,
        },
        "non_operating_assets": 0.0,
        "shares": SHARES * 1e6,
        "diluted_shares": DILUTED_SHARES * 1e6,
        "fy2026_guidance": {
            "adjusted_operating_income": FY2026_GUIDANCE["adjusted_operating_income"] * 1e6 * p,
            "leverage": FY2026_GUIDANCE["leverage"],
            "note": "November 2026 trading update; consensus was GBP33.9m before the warning",
        },
        "ytd_revenue_growth": H1_2026["revenue"] / H1_2025["revenue"] - 1.0,
        "revenue_cagr_fy2020_fy2025": (rows[-1]["revenue"] / rows[0]["revenue"]) ** (1 / 5) - 1.0,
        "dividend_per_share_2025_pence": 8.09,
        "normalization": (
            "ttm.operating_income is adjusted operating profit (before exceptional items "
            "and amortisation of customer relationships). The FY2025 statutory result was "
            "hit by a GBP14.9m non-cash impairment/restructuring charge (Radiators SpA and "
            "Turkish/Danish restructuring); FY2026 H1 carries a GBP1.0m Turkish redundancy "
            "charge. Both are kept separately."
        ),
        "data_note": (
            "Annual figures are manually transcribed from the audited accounts (no SEC XBRL). "
            "H1 2026 cash flow from operations is the reported GBP7.2m (after tax and interest), "
            "so TTM CFO is a simple FY+H1-H1 bridge and is not a statutory TTM figure. "
            "The company's own FCF (after tax, interest and lease payments) is shown as "
            "ttm.fcf; fcf_simple (CFO - capex) is shown for cross-checking."
        ),
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"SRAD: wrote {output_dir}/financials.csv and summary.json")
    print(
        f"  TTM revenue GBP{ttm['revenue']/1e6:.1f}m, adjusted EBIT GBP{ttm['adjusted_operating_income']/1e6:.1f}m, "
        f"adjusted net income GBP{ttm['adjusted_net_income']/1e6:.1f}m, "
        f"FCF GBP{ttm['fcf_company']/1e6:.1f}m, net debt GBP{net_debt_incl/1e6:.1f}m (valuation unit: GBp)"
    )


if __name__ == "__main__":
    main()
