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

**第四批（2026-12-12，港股）**：[腾讯（0700.HK，已建仓）](0700/2026-12-12-研究报告.md) · [SHEIN（0625.HK，2026-12-22 恢复观察）](625/2026-12-12-研究报告.md)

**第五批（2026-12-13，鞋类）**：[ONON（价值 + 林奇视角）](ONON/2026-12-13-研究报告.md) · [ONON 林奇视角](ONON/2026-12-13-研究报告-林奇视角.md) · [DECK（已移出 watchlist，归档）](DECK/2026-12-13-研究报告.md) · [DECK 林奇视角](DECK/2026-12-13-研究报告-林奇视角.md)

**第六批（2026-12-15，眼科器械 + 区域银行）**：[ALC 爱尔康（价值 DCF）](ALC/2026-12-15-研究报告.md) · [EWBC 华美银行（剩余收益 / P/B–ROE）](EWBC/2026-12-15-研究报告.md)

**第七批（2026-12-15，全球饮料/零食）**：[PEP 百事公司（价值 DCF）](PEP/2026-12-15-研究报告.md)

**第八批（2026-12-21，中国 OTA + 英国暖通）**：[TCOM 携程（价值 DCF，研究池建仓候选）](TCOM/2026-12-21-研究报告.md) · [TCOM 研究笔记](TCOM/2026-12-21-研究笔记.md) · [SRAD Stelrad（价值 DCF，观察池）](SRAD/2026-12-21-研究报告.md) · [SRAD 研究笔记](SRAD/2026-12-21-研究笔记.md)

**第九批（2026-12-22，太空平台 + 自动驾驶/机器人）**：[SPCX SpaceX（ARK 分部 SOTP + 期权型仓位，观察池）](SPCX/2026-12-22-研究报告.md) · [TSLA Tesla（ARK 概率加权 + 期权型仓位，观察池）](TSLA/2026-12-22-研究报告.md)。首次启用 [ARK 创新框架 + 长期期权型仓位模型](../docs/ark-option-model.md)，ARK 分数不可与价值分直接比较。

## 当前标的

| 标的 | 报告（HTML / Markdown） | 股票池 | 数据截止 |
|---|---|---|---|
| GOOGL | [HTML](GOOGL/2026-12-11-研究报告.html) · [Markdown](GOOGL/2026-12-11-研究报告.md) | 研究池 | 2026-09-30 |
| AMZN | [HTML](AMZN/2026-12-11-研究报告.html) · [Markdown](AMZN/2026-12-11-研究报告.md) | 观察池 | 2026-09-30 |
| NFLX | [HTML](NFLX/2026-12-14-研究报告-v1.1.html) · [Markdown](NFLX/2026-12-14-研究报告-v1.1.md)（v1.1：评分 84，基准 $58.22 / AI 轨 $61.51；2026-12-22 已建仓 400 股 @ $60，4.8%） | 持仓池 | 2026-09-30 |
| TEM | [HTML](TEM/2026-12-11-研究报告.html) · [Markdown](TEM/2026-12-11-研究报告.md)（ARK 框架 72/100，探索仓） | 观察池 | 2026-09-30 |
| PDD | [HTML](PDD/2026-12-11-研究报告.html) · [Markdown](PDD/2026-12-11-研究报告.md)（评分 86，`buy`；2026-12-22 已建仓 1,200 ADS @ $84，20.16%，仓位待复核） | 持仓池 | 2026-09-30 |
| CRCL | [HTML](CRCL/2026-12-12-研究报告.html) · [Markdown](CRCL/2026-12-12-研究报告.md)（ARK 框架 76/100，1%–2% 探索仓） | 观察池 | 2026-09-30 |
| BRK | [HTML](BRK/2026-12-12-研究报告-v1.2.html) · [Markdown](BRK/2026-12-12-研究报告-v1.2.md)（v1.2：价值 78，中枢 $535/B，买入价 $481.5） | 观察池 | 2026-09-30 |
| 0700 | [HTML](0700/2026-12-12-研究报告.html) · [Markdown](0700/2026-12-12-研究报告.md)（价值 92，中性 HK$534，买入价 HK$427.2，`buy`；**2026-12-14 建仓 100 股 @ HK$349.00 + 2026-12-22 加仓 200 股 @ HK$344.00（累计 300 股 / 均价 HK$345.67）**，[建仓记录](../positions/0700/2026-12-15-建仓记录.md) · [加仓记录](../positions/0700/2026-12-22-加仓记录.md)） | **持仓池** | 2026-09-30 |
| 625 | [HTML](625/2026-12-12-研究报告.html) · [Markdown](625/2026-12-12-研究报告.md)（价值 68，中性 HK$56.65，买入价 HK$31.16；2026-12-15 曾加入放弃池，2026-12-22 恢复观察池） | **观察池** | 2026-09-30 |
| ONON | [HTML](ONON/2026-12-13-研究报告.html) · [Markdown](ONON/2026-12-13-研究报告.md) · [林奇视角](ONON/2026-12-13-研究报告-林奇视角.md)（价值 79，中性 $41.21，买入价 $28.85；PEG 0.88–1.14；2026-12-14 建仓 100 股 @ $28.85，[建仓记录](../positions/ONON/2026-12-14-建仓记录.md)） | **持仓池** | 2026-09-30 |
| ZTS | [HTML](ZTS/2026-12-11-研究报告.html) · [Markdown](ZTS/2026-12-11-研究报告.md)（价值 81，中性 $102.77，买入价 $77.08；2026-12-15 加入放弃池/淘汰池） | 放弃池（淘汰） | 2026-09-30 |
| DECK | [HTML](DECK/2026-12-13-研究报告.html) · [Markdown](DECK/2026-12-13-研究报告.md)（价值 88，中性 $149.93，买入价 $104.95；2026-12-13 加入放弃池/淘汰池） | 放弃池（淘汰） | 2026-09-30 |
| ALC | [HTML](ALC/2026-12-15-研究报告.html) · [Markdown](ALC/2026-12-15-研究报告.md)（价值 73，中性 $78.72，买入价 $55.10，`wait`；核心 ROE 7.5%、ROIC 5.5%） | 观察池 | 2026-09-30 |
| EWBC | [HTML](EWBC/2026-12-15-研究报告.html) · [Markdown](EWBC/2026-12-15-研究报告.md)（价值 70，中枢 $116.50，买入价 $81.55，`wait`；ROTCE 17.2%、CET1 15.41%） | 观察池 | 2026-09-30 |
| PEP | [HTML](PEP/2026-12-15-研究报告.html) · [Markdown](PEP/2026-12-15-研究报告.md)（价值 77，中性 $126.76，买入价 $101.41，`wait`；核心 EPS $8.42、FCF $10.47B、ROIC 18.9%） | 观察池 | 2026-09-05 |
| TCOM | [HTML](TCOM/2026-12-21-研究报告.html) · [Markdown](TCOM/2026-12-21-研究报告.md)（价值 84，中性 $66.53，买入价 $46.57，`buy`；正常化 EBIT $2.34B、净现金+投资占市值 50.5%） | 研究池（建仓候选） | 2026-09-30 |
| SRAD | [HTML](SRAD/2026-12-21-研究报告.html) · [Markdown](SRAD/2026-12-21-研究报告.md)（价值 69，中性 191.8p，买入价 105.5p，`wait`；FY26 调整后 EBIT £28–29m） | 观察池 | 2026-06-30 |
| SPCX | [HTML](SPCX/2026-12-22-研究报告.html) · [Markdown](SPCX/2026-12-22-研究报告.md)（ARK+期权 74，加权 $151.47，期权买入价 $113.60，`wait`；Q3 收入 $14.6B、TTM FCF -$39.2B） | 观察池 | 2026-09-30 |
| TSLA | [HTML](TSLA/2026-12-22-研究报告.html) · [Markdown](TSLA/2026-12-22-研究报告.md)（ARK+期权 72，加权 $416.23，期权买入价 $312.17，`wait`；Q3 经营利润率 2.6%） | 观察池 | 2026-09-30 |

ZTS 已于 2026-12-15 加入放弃池（淘汰池）；DECK 已于 2026-12-13 加入放弃池（淘汰池）；625 曾于 2026-12-15 加入放弃池，**2026-12-22 已恢复观察池**（继续跟踪、不建仓）。ZTS/DECK 不执行建仓；研究报告、估值与建仓评估报告保留在 `research/` 与 `reports/` 作为历史档案。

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
- **ALC 为 IFRS 20-F 披露**：companyfacts 只有年度 XBRL，2026 年 9M 数字由 Q3 6-K 中期报表人工转录；正常化 EBIT = 核心经营利润 − 收购无形资产摊销（TTM $1,688M），报表经营利润含 PowerVision $402M 减值；
- **EWBC 为银行科目**：`scripts/build_ewbc_financials.py` 单独构建（净利息收入、拨备、效率率、CET1、NPL、覆盖率等），不走通用 revenue/EBIT 表；剩余收益模型 COE 9.5%（项目通用 8.5% + 银行杠杆/信用周期溢价 1pp），终值 ROE 11.5%，对终值假设敏感。
- **PEP 为 52/53 周财年 + 核心口径**：FY2025 结束于 2025-12-27，Q3 2026 结束于 2026-09-05；`build_pep_financials.py` 用实际财年结束日与 8-K 核心数据构建 TTM。`summary.ttm.operating_income` 是核心 EBIT（$15.47B），报表经营利润另存为 `reported_operating_income`；核心净利润由核心 EPS × 稀释股本推导，因此 `valuation.json` 的 `pe_core` 是 NOPAT 口径，实际核心 P/E 见报告。
- **PEP 经营租赁为估计值**：Q3 2026 资产负债表未单独 tagging 租赁负债；按 FY2025 $3.846B + 2.7% 估为 $3.95B，估值净负债含该估计。
- **TCOM 为 RMB 报表、USD 估值**：`financials.csv` 与 20-F/6-K 一致用 RMB；`summary.json` 与 `valuation.json`/`configs/TCOM.json` 按 2026-09-30 汇率 1 USD = 6.7045 RMB 折算，便于和 $42.43 的股价比较。2026 9M 数据来自 Q1/Q2/Q3 6-K（不在 XBRL），TTM CFO 用 FY2025 CFO 代理（季度 6-K 无现金流量表）。正常化 EBIT 加回 RMB5.18B SAMR 罚款；非经营性资产对战略股权打 30% 折价。
- **SRAD 无 SEC XBRL，全部手工转录**：英国 LSE 发行人，`financials.csv` 用 GBP，`summary.json`/`valuation.json` 用 GBp（与 128.0p 报价一致）。FY2026 指引来自 2026-11-27 交易更新（调整后 EBIT £28–29m）；H1 2026 FCF 为负是营运资本季节性，TTM CFO/FCF 是 FY+H1−H1 桥接，不是公司披露的法定 TTM。
- **SPCX 为手工转录 + 短历史**：2026-06-12 IPO，`financials.csv` 的 FY2023–FY2025 来自 424B4，TTM 来自 2026Q3 10-Q；2026Q4 为估计值；Apollo GPU 租赁按 pro forma 计入净负债，2026-10-24 的 $40B 租赁承诺未计入。
- **SPCX 分部收入与客户集中**：Q3 SI 收入含新的云服务合同；Customer B 占 Q3 收入 34.5%，公司未披露名称；SI 单季盈利可能含一次性/并表因素。
- **TSLA 为 XBRL 自动生成 + ARK 模型**：`scripts/build_financials.py` 已登记 TSLA；TTM 为 FY2025 + 9M26 − 9M25；2026Q4 为估计值；股本用 2026-10-15 流通股 3.953B，2025 CEO 绩效奖全部达成则约 4.38B。
- **ARK 估值不是价值内在价值**：SPCX/TSLA 的 `valuation.json` 使用 `model: ark_growth`，`intrinsic_value` = 概率加权价值，`buy_price` = 加权价值 × (1−25%)；不可与 DCF 的 `intrinsic_value` 混用。
- 深度分析一只股票时建议使用独立会话，开场复制 [深度研究会话模板](../docs/templates/research-session.md)。
