#!/usr/bin/env python3
"""Build East West Bancorp (EWBC) bank financials from SEC XBRL + 10-Q.

Banks do not fit the generic revenue/EBIT/capex table: the relevant drivers are
net interest income, fee income, efficiency, credit cost and capital. This
script produces a bank-specific table (annual FY2016-FY2025 plus TTM 2026Q3)
and a summary.json used by the residual-income valuation.

TTM = FY2025 + 9M2026 - 9M2025. 2026 9M figures are from the Q3 2026 10-Q
(ewbc-20260930.htm); period-end balance-sheet items and regulatory ratios are
as of 2026-09-30. Outputs are raw USD (millions for convenient reading are
shown in the report, not in the CSV).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from investment_memo.sec import annual_series, instant_series, load_companyfacts

ROOT = Path(__file__).resolve().parents[1]
M = 1_000_000
FACTS = load_companyfacts(ROOT / "data" / "raw" / "EWBC-companyfacts.json")

# 2026 9M and 2025 9M, transcribed from the Q3 2026 10-Q (Consolidated
# Statement of Income, p.5). $ millions.
NINE_M_2026_M = {
    "net_income": 1_103.692,
    "nii": 2_074.740,
    "provision": 114.000,
    "noninterest_income": 312.901,
    "noninterest_expense": 853.979,
}
NINE_M_2025_M = {
    "net_income": 968.917,
    "nii": 1_894.805,
    "provision": 130.000,
    "noninterest_income": 278.797,
    "noninterest_expense": 785.091,
}
LATEST_M = {
    # Balance sheet / capital as of 2026-09-30 (10-Q p.4, p.63, p.89, p.91)
    "assets": 86_011.738,
    "loans_gross": 59_728.142,
    "allowance": 864.631,
    "deposits": 71_492.639,
    "equity": 9_039.762,
    "goodwill": 465.697,
    "shares": 137.020,
    "diluted_shares": 138.512,
    "bvps": 65.97,
    "tbvps": 62.55,
    "cet1": 0.154,
    "tce_ratio": 0.1002,
    "nonaccrual_loans": 174.355,
    "nonperforming_assets": 256.142,
    "npl_to_loans": 0.0029,
    "alll_to_nonaccrual": 4.96,
    # 9M 2026 reported NIM / Q3 reported NIM / ROACE / ROATCE
    "nim_9m": 0.0347,
    "nim_q3": 0.0349,
    "roace_ttm": 0.1631,
    "rotce_ttm": 0.1718,
    "dividend_per_share_2026e": 3.20,
}
FY2025_M = {"net_income": 1_325.188, "eps": 9.52, "dividends": 2.40, "cet1": 0.151}


def ann(tag: str) -> dict[str, dict]:
    return annual_series(FACTS, [tag])


def inst(tag: str) -> dict[str, dict]:
    return instant_series(FACTS, [tag])


def value(series: dict[str, dict], end: str) -> float | None:
    entry = series.get(end)
    return entry["val"] if entry else None


def build_annual_row(end: str, previous_equity: float | None) -> dict:
    net_income = value(ann("NetIncomeLoss"), end)
    nii = value(ann("InterestIncomeExpenseNet"), end)
    noninterest_income = value(ann("NoninterestIncome"), end)
    noninterest_expense = value(ann("NoninterestExpense"), end)
    provision = value(ann("ProvisionForLoanLeaseAndOtherLosses"), end)
    if provision is None:
        provision = value(ann("ProvisionForLoanAndLeaseLosses"), end)
    eps = value(annual_series(FACTS, ["EarningsPerShareDiluted"], unit="USD/shares"), end)
    dps = value(annual_series(FACTS, ["CommonStockDividendsPerShareDeclared"], unit="USD/shares"), end)
    equity = value(inst("StockholdersEquity"), end)
    assets = value(inst("Assets"), end)
    deposits = value(inst("Deposits"), end)
    loans = value(inst("FinancingReceivableExcludingAccruedInterestBeforeAllowanceForCreditLoss"), end)
    if loans is None:
        loans = value(inst("LoansAndLeasesReceivableNetReportedAmount"), end)
    allowance = value(inst("FinancingReceivableAllowanceForCreditLossExcludingAccruedInterest"), end)
    nonaccrual = value(inst("FinancingReceivableRecordedInvestmentNonaccrualStatus"), end)
    diluted_shares = value(
        annual_series(FACTS, ["WeightedAverageNumberOfDilutedSharesOutstanding"], unit="shares"), end
    )
    goodwill = value(inst("Goodwill"), end)

    average_equity = (
        (equity + previous_equity) / 2 if equity is not None and previous_equity else equity
    )
    tangible_equity = (
        equity - (goodwill or 0.0) if equity is not None else None
    )
    return {
        "period": f"FY{end[:4]}",
        "period_end": end,
        "net_income": net_income,
        "eps_diluted": eps,
        "nii": nii,
        "provision": provision,
        "noninterest_income": noninterest_income,
        "noninterest_expense": noninterest_expense,
        "revenue": (nii or 0.0) + (noninterest_income or 0.0),
        "efficiency_ratio": (
            noninterest_expense / ((nii or 0.0) + (noninterest_income or 0.0))
            if noninterest_expense is not None
            else None
        ),
        "nii_to_avg_assets": nii / assets if nii and assets else None,
        "roe": net_income / average_equity if net_income and average_equity else None,
        "roa": net_income / assets if net_income and assets else None,
        "roaa": None,
        "assets": assets,
        "loans_gross": loans,
        "allowance": allowance,
        "deposits": deposits,
        "equity": equity,
        "goodwill": goodwill,
        "tangible_equity": tangible_equity,
        "bvps": equity / diluted_shares if equity and diluted_shares else None,
        "tbvps": tangible_equity / diluted_shares if tangible_equity and diluted_shares else None,
        "shares_diluted": diluted_shares,
        "nonaccrual_loans": nonaccrual,
        "npl_to_loans": nonaccrual / loans if nonaccrual and loans else None,
        "alll_to_npl": allowance / nonaccrual if allowance and nonaccrual else None,
        "dividend_per_share": dps,
        "payout_ratio": dps / eps if dps and eps else None,
        "cet1": FY2025_M["cet1"] if end == "2025-12-31" else None,
        "dividend_yield": None,
        "pe": None,
        "ptbv": None,
        "nim_reported_9m": None,
        "nim_reported_q3": None,
        "roace_reported_ttm": None,
        "rotce_reported_ttm": None,
        "tce_ratio": None,
        "nonperforming_assets": None,
    }


def build_ttm_row(fy: dict) -> dict:
    net_income = (FY2025_M["net_income"] + NINE_M_2026_M["net_income"] - NINE_M_2025_M["net_income"]) * M
    nii = (NINE_M_2026_M["nii"] + 2_552.629 - NINE_M_2025_M["nii"]) * M
    provision = (160.000 + NINE_M_2026_M["provision"] - NINE_M_2025_M["provision"]) * M
    noninterest_income = (
        379.227 + NINE_M_2026_M["noninterest_income"] - NINE_M_2025_M["noninterest_income"]
    ) * M
    noninterest_expense = (
        1_046.396 + NINE_M_2026_M["noninterest_expense"] - NINE_M_2025_M["noninterest_expense"]
    ) * M
    equity_now = LATEST_M["equity"] * M
    equity_prev = 8_899.202 * M
    tangible_now = (LATEST_M["equity"] - LATEST_M["goodwill"]) * M
    tangible_prev = (8_899.202 - 465.697) * M
    return {
        "period": "TTM_2026Q3",
        "period_end": "2026-09-30",
        "net_income": net_income,
        "eps_diluted": (FY2025_M["eps"] + 7.97 - 6.97) * 1.0,
        "nii": nii,
        "provision": provision,
        "noninterest_income": noninterest_income,
        "noninterest_expense": noninterest_expense,
        "revenue": nii + noninterest_income,
        "efficiency_ratio": noninterest_expense / (nii + noninterest_income),
        "nii_to_avg_assets": nii / ((80_434.997 + 86_011.738) / 2 * M),
        "roe": net_income / ((equity_now + equity_prev) / 2),
        "roa": net_income / ((80_434.997 + 86_011.738) / 2 * M),
        "roaa": None,
        "assets": LATEST_M["assets"] * M,
        "loans_gross": LATEST_M["loans_gross"] * M,
        "allowance": LATEST_M["allowance"] * M,
        "deposits": LATEST_M["deposits"] * M,
        "equity": equity_now,
        "goodwill": LATEST_M["goodwill"] * M,
        "tangible_equity": tangible_now,
        "bvps": LATEST_M["bvps"],
        "tbvps": LATEST_M["tbvps"],
        "shares_diluted": LATEST_M["diluted_shares"] * M,
        "nonaccrual_loans": LATEST_M["nonaccrual_loans"] * M,
        "npl_to_loans": LATEST_M["npl_to_loans"],
        "alll_to_npl": LATEST_M["alll_to_nonaccrual"],
        "dividend_per_share": LATEST_M["dividend_per_share_2026e"],
        "payout_ratio": LATEST_M["dividend_per_share_2026e"] / ((FY2025_M["eps"] + 7.97 - 6.97)),
        "cet1": LATEST_M["cet1"],
        "dividend_yield": None,
        "pe": None,
        "ptbv": None,
        "nim_reported_9m": LATEST_M["nim_9m"],
        "nim_reported_q3": LATEST_M["nim_q3"],
        "roace_reported_ttm": LATEST_M["roace_ttm"],
        "rotce_reported_ttm": LATEST_M["rotce_ttm"],
        "tce_ratio": LATEST_M["tce_ratio"],
        "nonperforming_assets": LATEST_M["nonperforming_assets"] * M,
    }


def main() -> None:
    years = [f"{year}-12-31" for year in range(2016, 2026)]
    rows = []
    previous_equity = 3_122.950 * M  # 2015 year-end equity, for the 2016 average
    for end in years:
        row = build_annual_row(end, previous_equity)
        rows.append(row)
        previous_equity = row["equity"]
    ttm = build_ttm_row(rows[-1])

    output_dir = ROOT / "research" / "EWBC" / "data"
    output_dir.mkdir(parents=True, exist_ok=True)
    with open(output_dir / "financials.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        for row in [*rows, ttm]:
            writer.writerow(
                {
                    key: (
                        ""
                        if value is None
                        else round(value) if isinstance(value, float) and abs(value) >= 1e5
                        else round(value, 8) if isinstance(value, float)
                        else value
                    )
                    for key, value in row.items()
                }
            )

    summary = {
        "ticker": "EWBC",
        "company": "East West Bancorp, Inc.",
        "cik": "0001069157",
        "as_of": "2026-09-30",
        "source": "SEC XBRL company facts (10-K/10-Q) + Q3 2026 10-Q transcription",
        "ttm": {key: ttm[key] for key in (
            "net_income", "eps_diluted", "nii", "provision", "noninterest_income",
            "noninterest_expense", "revenue", "efficiency_ratio", "roe", "roa",
        )},
        "reported": {
            "nim_9m": LATEST_M["nim_9m"],
            "nim_q3": LATEST_M["nim_q3"],
            "roace_ttm": LATEST_M["roace_ttm"],
            "rotce_ttm": LATEST_M["rotce_ttm"],
            "tce_ratio": LATEST_M["tce_ratio"],
            "cet1": LATEST_M["cet1"],
        },
        "latest_balance": {
            "assets": LATEST_M["assets"] * M,
            "loans_gross": LATEST_M["loans_gross"] * M,
            "allowance": LATEST_M["allowance"] * M,
            "deposits": LATEST_M["deposits"] * M,
            "equity": LATEST_M["equity"] * M,
            "goodwill": LATEST_M["goodwill"] * M,
            "tangible_equity": (LATEST_M["equity"] - LATEST_M["goodwill"]) * M,
            "shares": LATEST_M["shares"] * M,
            "diluted_shares": LATEST_M["diluted_shares"] * M,
            "bvps": LATEST_M["bvps"],
            "tbvps": LATEST_M["tbvps"],
            "nonaccrual_loans": LATEST_M["nonaccrual_loans"] * M,
            "nonperforming_assets": LATEST_M["nonperforming_assets"] * M,
            "alll_to_nonaccrual": LATEST_M["alll_to_nonaccrual"],
            "aoci": -905.695 * M,  # 10-Q p.4: mostly AFS unrealized losses after rate rise
        },
        "eps_cagr_fy2016_fy2025": (FY2025_M["eps"] / 2.97) ** (1 / 9) - 1.0,
        "net_income_cagr_fy2016_fy2025": (
            FY2025_M["net_income"] / 431.677
        ) ** (1 / 9) - 1.0,
        "data_note": (
            "2026 9M/TTM figures are transcribed from the Q3 2026 10-Q; annual figures "
            "come from SEC XBRL. ROE uses average of beginning/ending equity; "
            "nii_to_avg_assets is an approximation (total assets, not earning assets) "
            "and should not be confused with the reported net interest margin."
        ),
    }
    with open(output_dir / "summary.json", "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"EWBC: wrote {output_dir}/financials.csv and summary.json")
    print(
        f"  TTM net income ${ttm['net_income']/1e9:.3f}B, EPS ${ttm['eps_diluted']:.2f}, "
        f"NII ${ttm['nii']/1e9:.2f}B, efficiency {ttm['efficiency_ratio']:.1%}, "
        f"ROE {ttm['roe']:.1%}, BVPS ${ttm['bvps']:.2f}, TBVPS ${ttm['tbvps']:.2f}"
    )


if __name__ == "__main__":
    main()
