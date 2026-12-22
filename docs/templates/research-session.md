# 个股深度研究会话模板

> **用途**：开始一只股票的新一轮深度分析时，把本模板复制为新会话的开场，逐节填写。回答完第 4 节的"待验证问题"、完成第 6 节的"输出清单"后，本会话即可结束并归档。
>
> **配套**：新标的先用 [new_stock.py](../../scripts/new_stock.py) 登记，再按本模板展开；方法细则见 [投资模型细则](../model.md) 与 [估值方法与假设规范](../valuation.md)。

---

## 1. 会话目标

**本次要回答的核心问题（1–3 个）**

1. `例如：2026 年 AI 资本开支是否已转化为 Cloud 收入与 backlog 增长`
2. `例如：反垄断救济对默认分发的影响是否已反映在搜索广告增速`
3. `...`

**上一轮结论与本次要验证/推翻的假设**

| 上一轮结论（来源：研究报告/建仓评估报告，日期） | 本次要验证的假设 | 验证方式 |
|---|---|---|
| `现价 $X，中性价值 $Y，安全边际 Z%` | `...` | `数据/事件` |

---

## 2. 已知信息快照

从 `watchlist/watchlist.csv` 与 `research/{ticker}/` 最新报告摘录：

| 字段 | 值 | 来源 |
|---|---|---|
| 当前价格 / 日期 | | watchlist 或最新报告 |
| 股票池 / 评分 | | watchlist |
| 中性内在价值 / 安全边际 | | 最新估值 |
| 买入价上限 | | 最新估值 |
| 上次复核日期 / 下次复核日期 | | watchlist |
| 主要待跟踪指标 | | 最新报告"跟踪清单" |

---

## 3. 数据清单

在本会话中完成（顺序执行）：

- [ ] `python scripts/new_stock.py --ticker {ticker} --name "..." --market ... --industry ...`（仅新标的）
- [ ] `python scripts/fetch_data.py {ticker} --cik <10位CIK>`（更新 SEC 数据与价格）
- [ ] 编辑 `configs/{ticker}.json`：base_revenue / net_debt / 非经营性资产 / 股本 / 三情景假设
- [ ] `python scripts/build_financials.py {ticker}`（生成财务表，需先在脚本 COMPANIES 中登记口径）
- [ ] `python scripts/run_valuation.py configs/{ticker}.json`（运行估值）
- [ ] `python scripts/render_reports.py`（刷新 HTML，若更新了报告）
- [ ] `python scripts/price_check.py`（更新价格观察清单，标记距买入价 ≤10% 的标的）

> 注意：`build_financials.py` 目前内置了 GOOGL/AMZN/NFLX/TEM/PDD/ZTS 六家的科目口径；其他新标的需先在脚本的 `COMPANIES` 中登记口径再运行。

---

## 4. 待验证问题

来自上一轮跟踪清单与本次目标，逐条回答（引用数据期间与来源）：

1. `例如：Cloud 增速是否仍 ≥25%？backlog 转化是否正常？`
   - 证据：`...`
   - 结论：`增强 / 稳定 / 削弱 / 破坏`
2. `...`
3. `...`

---

## 5. 分析步骤（引用模型）

| 步骤 | 方法 | 参考 |
|---|---|---|
| 硬性过滤 | 六个否决项逐一核对 | [model.md §2](../model.md) |
| 能力圈声明 | 利润来源、为什么能理解、不知道什么 | [model.md §2.1](../model.md) |
| 评分卡 | 五维度打分并附证据 | [model.md §3](../model.md) |
| 护城河 | 五类来源 + 趋势 + 反证 | [model.md §3.2](../model.md) |
| 财务分析 | ROIC、所有者收益、现金质量、负债 | [model.md §4](../model.md) |
| 管理层 | 资本配置检查清单 | [model.md §3.3](../model.md) |
| 估值 | 所有者收益 → 三情景 DCF → 交叉验证 | [valuation.md](../valuation.md) |
| 反方观点 | 至少三条 + pre-mortem | [建仓报告模板 §9](entry-report.md) |

---

## 6. 输出清单（会话结束前必须完成）

- [ ] `watchlist/watchlist.csv`：pool、score、内在价值区间、买入区间、thesis_status 已更新
- [ ] `configs/{ticker}.json`：假设与参数已更新
- [ ] `research/{ticker}/{date}-研究笔记.md`（或研究报告）已更新
- [ ] 需要建仓评估时：`reports/{ticker}-{date}-建仓评估报告.md`
- [ ] `python scripts/render_reports.py` 已运行，HTML 与索引已刷新
- [ ] 结论已归档：`买入 / 观察 / 放弃`，写明理由、置信度与下次复核日期

---

## 7. 退出标准

- 所有待验证问题已回答，或明确"无法回答"并说明原因；
- 输出清单全部完成；
- 结论可证伪：写清"出现什么信号说明我错了"（对应 [model.md §5.4](../model.md) 的卖出/移出条件）。

---

## 8. 归档

| 项目 | 内容 |
|---|---|
| 会话日期 | `YYYY-MM-DD` |
| 决策结论 | `买入 / 观察 / 放弃` |
| 置信度 | `高 / 中 / 低` |
| 下次复核日期 | `YYYY-MM-DD` |
| 遗留问题 | `...` |
