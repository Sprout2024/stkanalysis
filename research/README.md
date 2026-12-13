# 研究与数据档案

本目录存放每只标的的研究报告与可复现数据。报告结论是研究记录，不构成投资建议。

## 目录结构

```text
research/{ticker}/
├── YYYY-MM-DD-研究报告.md   # 源文件：公司、护城河、财务、估值与风险
├── YYYY-MM-DD-研究报告.html # 阅读/打印格式（自动生成）
└── data/
    ├── financials.csv       # 年度与 TTM 财务表（USD）
    ├── summary.json         # TTM、最新资产负债表、CAGR 等摘要
    └── valuation.json       # 三情景 DCF、敏感性、反向 DCF 结果
```

## 生成方式

```bash
export SEC_USER_AGENT="your-name your-email@example.com"
# 新标的：登记 + configs 骨架 + research 档案（CIK 自动查询）
python scripts/new_stock.py --ticker MSFT --name "Microsoft Corporation" --market 美股 --industry "软件/云计算"
# 下载数据（新标的需 --cik，或先把它加入 scripts/fetch_data.py 的预置表）
python scripts/fetch_data.py GOOGL AMZN
python scripts/build_financials.py GOOGL AMZN
python scripts/run_valuation.py configs/GOOGL.json
python scripts/run_valuation.py configs/AMZN.json
python scripts/render_reports.py
```

未安装包时，在命令前加 `PYTHONPATH=src`。`render_reports.py` 会把 `reports/` 与 `research/{ticker}/` 下的所有 Markdown 报告渲染为 HTML，并刷新 `reports/index.html`。

**第二批初筛**：[HTML](2026-12-11-第二批标的初筛.html) · [Markdown](2026-12-11-第二批标的初筛.md)；深度研究：[NFLX](NFLX/2026-12-11-研究报告.md) · [PDD](PDD/2026-12-11-研究报告.md)（[复核 2026-12-12](PDD/2026-12-12-复核.md)） · [TEM（ARK 框架）](TEM/2026-12-11-研究报告.md) · [ZTS](ZTS/2026-12-11-研究报告.md)

**第三批（2026-12-12）**：[CRCL（ARK 稳定币框架）](CRCL/2026-12-12-研究报告.md) · [BRK.B（价值 SOTP）](BRK/2026-12-12-研究报告.md)

**第四批（2026-12-12，港股）**：[腾讯（0700.HK，买入候选）](0700/2026-12-12-研究报告.md) · [SHEIN（0625.HK，观察）](625/2026-12-12-研究报告.md)

**第五批（2026-12-13，鞋类）**：[ONON（价值 + 林奇视角）](ONON/2026-12-13-研究报告.md) · [ONON 林奇视角](ONON/2026-12-13-研究报告-林奇视角.md) · [DECK（已移出 watchlist，归档）](DECK/2026-12-13-研究报告.md) · [DECK 林奇视角](DECK/2026-12-13-研究报告-林奇视角.md)

## 当前标的

| 标的 | 报告（HTML / Markdown） | 股票池 | 数据截止 |
|---|---|---|---|
| GOOGL | [HTML](GOOGL/2026-12-11-研究报告.html) · [Markdown](GOOGL/2026-12-11-研究报告.md) | 研究池 | 2026-09-30 |
| AMZN | [HTML](AMZN/2026-12-11-研究报告.html) · [Markdown](AMZN/2026-12-11-研究报告.md) | 观察池 | 2026-09-30 |
| NFLX | [HTML](NFLX/2026-12-11-研究报告.html) · [Markdown](NFLX/2026-12-11-研究报告.md)（评分 85，`close`） | 研究池 | 2026-09-30 |
| TEM | [HTML](TEM/2026-12-11-研究报告.html) · [Markdown](TEM/2026-12-11-研究报告.md)（ARK 框架 72/100，探索仓） | 观察池 | 2026-09-30 |
| PDD | [HTML](PDD/2026-12-11-研究报告.html) · [Markdown](PDD/2026-12-11-研究报告.md)（评分 86，`buy`） | 研究池 | 2026-09-30 |
| CRCL | [HTML](CRCL/2026-12-12-研究报告.html) · [Markdown](CRCL/2026-12-12-研究报告.md)（ARK 框架 76/100，1%–2% 探索仓） | 观察池 | 2026-09-30 |
| BRK | [HTML](BRK/2026-12-12-研究报告-v1.2.html) · [Markdown](BRK/2026-12-12-研究报告-v1.2.md)（v1.2：价值 78，中枢 $535/B，买入价 $481.5） | 观察池 | 2026-09-30 |
| 0700 | [HTML](0700/2026-12-12-研究报告.html) · [Markdown](0700/2026-12-12-研究报告.md)（价值 92，中性 HK$534，买入价 HK$427.2，`buy`） | 研究池 | 2026-09-30 |
| 625 | [HTML](625/2026-12-12-研究报告.html) · [Markdown](625/2026-12-12-研究报告.md)（价值 68，中性 HK$56.65，买入价 HK$31.16，`close`） | 观察池 | 2026-09-30 |
| ONON | [HTML](ONON/2026-12-13-研究报告.html) · [Markdown](ONON/2026-12-13-研究报告.md) · [林奇视角](ONON/2026-12-13-研究报告-林奇视角.md)（价值 79，中性 $41.21，买入价 $28.85，`close`；PEG 0.88–1.14） | 观察池 | 2026-09-30 |
| DECK | [HTML](DECK/2026-12-13-研究报告.html) · [Markdown](DECK/2026-12-13-研究报告.md)（价值 88，中性 $149.93，买入价 $104.95；2026-12-13 加入放弃池/淘汰池） | 放弃池（淘汰） | 2026-09-30 |

ZTS 已于 2026-12-12 从 `watchlist.csv` 移除；DECK 已于 2026-12-13 加入放弃池（淘汰池），不执行建仓。两者的研究报告、估值与建仓评估报告保留在 `research/` 与 `reports/` 作为历史档案。

## 已知数据限制

- TTM = FY2025 + 2026 年前三季度 − 2025 年前三季度，不是公司披露的滚动 12 个月口径；
- 2019 年以前的部分资产负债表科目（Alphabet 的证券投资、债务拆分；Amazon 的融资租赁）在 XBRL 中标签不完整，历史表中的对应余额可能为空或口径不一致，做历史 ROIC 时需回到 10-K 核对；
- 价格来自 Yahoo Finance chart API，仅用于估值日锚定；除权、拆股由数据源调整；
- DECK 为 3 月财年（FY2027 = 2026-04 至 2027-03），财务表由 `scripts/build_footwear_financials.py` 生成，TTM 用 FY + H1 差额桥接；
- ONON 以 CHF 报表、美元交易：财务表保留 CHF（`financials.csv`），估值与 EPS 按 1 USD = 1.1594 CHF 折算；Class B 股份仅 1/10 经济权，估值按 Class A 等效股本；
- ONON 的 2026 年 Q1–Q3 数据来自 6-K 新闻稿（不在 SEC XBRL 中），已在脚本中逐项标注；
- 非经营性投资（Alphabet 非上市股权、Amazon 的 Anthropic/OpenAI 投资）按账面价值的 75% 计入估值，税费与流动性折价是主观假设；
- 2026 年 Q4 数据为估计值（Alphabet 按 Q4 同比 +19%、Amazon 按公司指引中值），财报发布后必须重算；
- `scripts/build_financials.py` 目前内置了 GOOGL/AMZN/NFLX/TEM/PDD/ZTS 六家的科目口径；覆盖其他新标的前需先在该脚本的 `COMPANIES` 中登记科目标签（注意：PDD 为 20-F 年度申报，无季度数据；其资本开支未披露，FCF 为空）；
- **PDD 现金口径**：XBRL 标签只覆盖部分现金/证券（2025 年末约 $25B），20-F/6-K 资产负债表的“现金及短期投资”为 2025 年末 RMB 422.3B（$60.4B）、2026Q3 RMB 455.4B（$67.9B）；研究以报表口径为准，估值对现金做 26% 折价；
- **TEM 分部收入**：本地 XBRL 未披露诊断/数据与服务的分部数字，报告中的“约三分之二/三分之一”为业务结构估算，精确数字以 10-Q 为准；
- **NFLX 订阅数**：公司自 2025 年起不再披露订阅数，engagement/会员相关判断只能用收入与第三方数据间接验证；2026Q4 为估计值；
- **CRCL/BRK 使用自定义模型**：CRCL 用 ARK 稳定币驱动模型（`scripts/run_crcl_valuation.py`），BRK 用 SOTP（`scripts/run_brk_sotp.py`），不走通用三情景 DCF；假设与底稿见 `configs/{ticker}.json` 与 `research/{ticker}/data/valuation.json`；
- **CRCL 收入质量**：2026Q3 含 ARC 代币预售一次性收入 $181.8M，剔除后收入同比 -7.7%；研究报告与估值均以剔除 ARC 的可持续收入为基准；
- **BRK 估值假设**：SOTP 中权益递延税、浮存金价值倍数、运营业务正常化利润均为显式估算，不是公司披露值；
- **港股财务表为人工整理**：0700/625 的 `data/summary.json` 与估值输入由 HKEX 年报/中报/季报原文整理，未走 SEC XBRL；腾讯报表为人民币、股价为港币，按 1 CNY = 1.1737 HKD 折算；SHEIN 报表为美元、股价为港币，按 1 USD = 7.83 HKD 折算。
- **CRCL/BRK 财务表为人工整理**：两家的 `data/` 文件（CRCL `financials.csv`、BRK `summary.json`）由 10-K/10-Q 原文整理，未走 `build_financials.py` 的 XBRL 提取；`tests/test_custom_models.py` 会校验配置与底稿的关键算术。
- 深度分析一只股票时建议使用独立会话，开场复制 [深度研究会话模板](../docs/templates/research-session.md)。
