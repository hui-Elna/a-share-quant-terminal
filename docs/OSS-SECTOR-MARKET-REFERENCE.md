# 开源板块分析 / 大盘方向分析 · 接入参考清单

> 检索平台：GitHub（REST Search API）
> 检索日期：2026-12-02（星标数为当日快照）
> 适用项目：A-Share Quant Terminal（GFNA，FastAPI + PostgreSQL + React）
> 范围约束：**仅板块分析、大盘整体方向分析**；排除所有个股分析、个股买卖点、个股选股类项目

---

## 0. 结论摘要

1. **没有可直接整模块拖入本项目的开源方案**。入选项目要么是 Python 计算脚本（无 UI、数据模型不同），要么是 Vue/Streamlit 可视化（技术栈不匹配），要么缺少许可证（只能参考方法论，不能复制代码）。
2. **可复用的是算法与口径**，共筛选出 **16 个**项目，其中 **8 个为 P1/P2 高价值候选**，按能力分为四类：
   - 板块轮动：行业收益/超额、横截面离散度、四相位分类、动量 Top-K；
   - 大盘方向：市场宽度（MA 站上率、4% 突破/跌破、T2108）、状态机、HMM/ML 状态识别；
   - 估值性价比：PE/PB 十年分位、回撤、股息率、ERP；
   - 轮动可视化：RRG（Relative Rotation Graph）的 RS-Ratio / RS-Momentum 与四象限。
3. **对本项目优先级最高的 4 个参考**：
   - `bankrollhunter/market-breadth`（MIT）：A 股宽度口径与 BAIS 指标；
   - `eason2026/market-style-sector-profiler`（无许可证）：31 个申万一级行业四相位与离散度；
   - `deeleeramone/RRG-Dashboard` + `An0n1mity/RRGPy`（MIT / 无许可证）：RRG 公式与可视化；
   - `bryanzhang1024/etf-dashboard-auto`（无许可证）：估值分位/回撤口径与看板信息结构。
4. **建议接入顺序**：RRG（P1）→ 板块四相位（P2）→ 宽度比率（P2）→ HMM 影子模型（P3，仅研究）。
5. **许可证红线**：MIT/BSD/Apache-2.0 项目可移植代码（保留版权声明）；`license=NONE` 的项目**只能复刻公开方法论，不得复制源码**。

---

## 1. 筛选口径

### 1.1 纳入范围

| 维度 | 纳入标准 |
|---|---|
| 分析对象 | 行业/板块/概念、宽基指数、全市场宽度、市场状态（牛熊/震荡） |
| 输出形态 | 可计算的指标、状态分类、轮动排名、估值分位、可视化组件 |
| 工程可用性 | 有可读源码；有 README 说明口径；非纯 prompt/文章仓库 |
| 数据可迁移 | 方法能映射到本项目已有的 PostgreSQL 表（个股日线、板块日线、指数日线、估值快照） |
| 时效 | 近 24 个月有更新，或方法论经典且实现完整（如 RRG、Stockbee） |

### 1.2 排除范围

| 排除类型 | 典型项目 | 排除理由 |
|---|---|---|
| 个股选股/个股评分 | `xang1234/stock-screener`、`oficcejo/aiagents-stock`、`rancy777/quantdash-ai-stock`、`zubair-trabzada/ai-trading-claude` | 用户明确要求排除个股分析；且与本项目 `strategy/` 的选股层重叠 |
| 个股买卖点/缠论 | `tomcat123a/-chanlun` | 个股交易信号，不是板块/大盘方向 |
| 纯数据源/爬虫 | `akshare`、`tushare` 封装类 | 本项目已有采集层，不需要重复接入 |
| 无代码/纯观点 | 仅有 README、文章、图片的仓库 | 无法复用实现 |
| 市场不匹配且不可迁移 | 美股 VIX 专用、加密货币、外汇 HFT | 标的、交易制度、数据频率差异过大 |
| 全栈个股平台 | `microsoft/qlib`、`zvtvz/zvt` | 以个股 alpha/选股为核心；仅可借鉴工程结构，不进入本清单 |

> 说明：`je-suis-tm/quant-trading`（11.4k★，Apache-2.0）虽然质量高，但仓库内容以个股/期权/统计套利策略为主，没有板块轮动或大盘状态模块，因此不纳入。

### 1.3 复用等级定义

| 等级 | 定义 | 许可证要求 | 本项目处理方式 |
|---|---|---|---|
| **L1 代码级复用** | 可直接移植函数/类，改数据访问层即可 | MIT / BSD / Apache-2.0 | 复制并保留版权声明，写入 `NOTICE` 或文件头 |
| **L2 算法复刻** | 公式/流程清晰，但代码栈或许可证不允许直接复制 | 任意（只读方法论） | 用本项目风格重写，补单元测试 |
| **L3 设计参考** | 只看信息架构、交互、配色 | 任意 | 不复制代码，独立实现 |
| **X 排除** | 不满足范围或质量门槛 | — | 不进入清单 |

---

## 2. 检索方法（可复现）

### 2.1 接口与参数

```text
GET https://api.github.com/search/repositories
  ?q=<关键词>+stars%3A%3E<N>
  &sort=stars&order=desc&per_page=8
Header: Accept: application/vnd.github+json
```

- 未认证搜索配额：10 次/分钟；星标与更新时间会随检索时点变化。
- 中文关键词需先做 URL 编码（PowerShell 5 直接传中文会乱码）。

### 2.2 实际执行的查询

| # | 查询 | 命中总数 | 有效候选 |
|---|---|---:|---|
| 1 | `sector rotation quant` | 26 | 2 |
| 2 | `market regime detection HMM` | 176 | 4 |
| 3 | `market breadth indicator` | 29 | 3 |
| 4 | `a-share sector momentum` | 6 | 3 |
| 5 | `market timing python backtest` | 6 | 1 |
| 6 | `行业轮动 量化` | 3 | 1 |
| 7 | `大盘 择时` | 7 | 1 |
| 8 | `指数 估值` | 73 | 1 |
| 9 | `板块 轮动` | 51 | 4 |
| 10 | `sector rotation stars:>50` | 2 | 0（均为个股/无关） |
| 11 | `market breadth stars:>50` | 5 | 2 |
| 12 | `market regime stars:>100` | 4 | 3 |
| 13 | `relative rotation graph stars:>10` | 7 | 3 |
| 14 | `市场宽度 A股` | 10 | 3 |
| 15 | `板块 强度` | 6 | 2 |
| 16 | `breadth thrust` | 6 | 1（方法论参考） |
| 17 | `market internals` | 670 | 0（关键词噪声） |

> 有效候选指通过 1.1/1.2 筛选、且 README/代码可读的项目；重复项目已去重。

---

## 3. 入选项目总表

| # | 项目 | 星标 | 许可证 | 语言/栈 | 核心定位 | 可复用点 | 等级 | 优先级 |
|---:|---|---:|---|---|---|---|---|---|
| 1 | [bankrollhunter/market-breadth](https://github.com/bankrollhunter/market-breadth) | 236 | MIT | Python / MySQL / Tushare | A 股 + 美股市场宽度 | MA 宽度、BAIS、破线/交叉/拐头、按申万行业聚合 | L1 | P2 |
| 2 | [eason2026/market-style-sector-profiler](https://github.com/eason2026/market-style-sector-profiler) | 0 | 无 | Python / pandas / HTML | 市场风格 + 31 个申万一级行业轮动 | 四相位、离散度、动量延续/反转、维度冗余检测 | L2 | P2 |
| 3 | [yansongwel/etf-quant](https://github.com/yansongwel/etf-quant) | 21 | MIT | Python / Next.js | 中国 ETF 量化平台 | 动量 Top-K 轮动、18 因子、T+1 回测、板块轮动时钟 | L1 | P2 |
| 4 | [dcimring/stockbee-dashboard](https://github.com/dcimring/stockbee-dashboard) | 5 | 无 | Python / FastAPI / SQLite | Stockbee 市场宽度 + 状态机（仅取 Market Monitor；其个股 screener 不纳入） | 4% 突破/跌破、5d/10d 比率、T2108、四档 regime | L2 | P2 |
| 5 | [mehmetoaltekin/hmm-regime-detection](https://github.com/mehmetoaltekin/hmm-regime-detection) | 3 | MIT | Python / hmmlearn | Walk-forward 高斯 HMM 状态识别 | 滚动重估、状态排序、AIC/BIC、因果前向滤波 | L1 | P3 |
| 6 | [davidxu277/alpha-timing](https://github.com/davidxu277/alpha-timing) | 114 | MIT | Python / scikit-learn | Regime 路由的交易系统 | Regime nowcaster、分状态预测器、成本感知迟滞 | L2 | P3 |
| 7 | [QuhiQuhihi/regime_model](https://github.com/QuhiQuhihi/regime_model) | 129 | 无 | Python / Jupyter | 三状态 HMM + 仓位 | 压力概率 → 目标仓位、成本/回撤对比 | L2 | P3 |
| 8 | [tubakhxn/Market-Regime-Detection-System](https://github.com/tubakhxn/Market-Regime-Detection-System) | 115 | MIT | Python | KMeans/HMM 牛熊震荡 | 滚动波动/MA/RSI 特征、三状态基线 | L1 | P3 |
| 9 | [bryanzhang1024/etf-dashboard-auto](https://github.com/bryanzhang1024/etf-dashboard-auto) | 138 | 无 | Python / 静态 HTML | 全球 ETF 估值与性价比 | PE/PB 十年分位、回撤、股息率/ROE、EVA 类型 | L2 | P1 |
| 10 | [deeleeramone/RRG-Dashboard](https://github.com/deeleeramone/RRG-Dashboard) | 45 | MIT | Python / Streamlit / OpenBB | RRG 相对轮动图 | RS 比率、12M-1M 动量、Z-Score 标准化、252/21 窗口 | L2 | P1 |
| 11 | [An0n1mity/RRGPy](https://github.com/An0n1mity/RRGPy) | 77 | 无 | Python / matplotlib | JdK RRG 指标 | RS-Ratio / RS-Momentum 公式、尾巴、四象限状态 | L2 | P1 |
| 12 | [RabeeHanna/vue-relative-rotation-chart](https://github.com/RabeeHanna/vue-relative-rotation-chart) | 1 | MIT | Vue 3 / SVG | RRG 可视化组件 | 四象限、轨迹尾巴、播放滑块、PNG/SVG 导出 | L3 | P1 |
| 13 | [hssqz/plate-rotation-skill](https://github.com/hssqz/plate-rotation-skill) | 67 | MIT | Python stdlib | A 股板块轮动分析 Skill | 真主线/妖板/接棒/让位四标签、双源交叉验证 | L2 | P3 |
| 14 | [wangjun20251978/ETF-ROTATION-PRO](https://github.com/wangjun20251978/ETF-ROTATION-PRO) | 1 | 无 | Python / GitHub Actions | ETF 三因子轮动看板 | M/V/F 三因子、大盘三档仓位、三重风控 | L2 | P3 |
| 15 | [cyhzzz/market-breadth-heatmap-skill](https://github.com/cyhzzz/market-breadth-heatmap-skill) | 51 | 无 | Python / Playwright | A 股行业 MA20 热力图 | 86 个二级行业 → 26 个一级行业聚合、热力图 | L3 | P3 |
| 16 | [hmmlearn/hmmlearn](https://github.com/hmmlearn/hmmlearn) | 3454 | BSD-3 | Python | HMM 基础库 | 高斯 HMM、前向滤波、状态序列 | L1 | P3 |

> 星标低不等于方法差：本清单优先看“口径是否可迁移”，而不是社区热度。`license=NONE` 的项目一律按 L2/L3 处理。

---

## 4. 分类详解

### 4.1 板块 / 行业轮动

#### 4.1.1 `eason2026/market-style-sector-profiler`（最贴近本项目的板块轮动方法论）

- **仓库结构**
  - `market-style-profiler/scripts/calc_style.py`：五维风格画像（大小盘、价值/成长、红利、质量、动量）。
  - `sector-rotation-profiler/scripts/calc_rotation.py`：31 个申万一级行业轮动。
  - `report_html.py`：单文件 HTML 报告；`_sources.md` 记录数据源与截至日。
- **核心算法**
  1. 区间收益：`ret = last_close / first_close - 1`，并计算相对中证全指（`sh000985`）的超额。
  2. 轮动速度：横截面收益标准差 `σ`。
     - `σ < 3pp` → 普涨普跌；
     - `3pp ≤ σ < 6pp` → 结构化行情；
     - `σ ≥ 6pp` → 快速轮动/剧烈分化。
  3. 动量延续/反转：前段 Top5 与 Bottom5 在后段的收益差；差值 ≥ 3pp 视为延续/反转信号。
  4. 四相位：前段收益 × 后段收益按中位数切分，得到
     - 强势延续、强势反转、弱势反弹、弱势延续。
  5. 冗余检测：对 `[前段, 后段, 区间, PE, PB]` 做 Pearson 相关矩阵，`|ρ| ≥ 0.7` 标红，提示维度重复。
  6. 数据新鲜度：取所有行业序列最大日期的**最小值**作为 `data_until`，不混源补数。
- **可复用实现**
  - `classify_pace(sigma)`、四相位切分、Top5-Bottom5 动量差、相关性冗余检测，均可直接改写为纯函数。
  - 项目已有 `sector_score`、`fact_sector_daily.rs_20d`、`fact_sector_valuation_daily`，不需要重新采集；只需按区间重算收益与相位。
- **适配落点**
  - 新增 `backend/app/engine/sector_rotation.py`，输入 `fact_sector_daily`（行业板块）+ `market_indices`（沪深300）+ `fact_sector_valuation_daily`。
  - 输出 `dispersion`、`pace`、`phase`、`excess`、`pe_percentile`、`crowding_level`。
- **限制**
  - 无许可证：不能复制源码；按上述公式重写。
  - 申万行业与项目当前同花顺行业口径不同，需要行业映射或直接使用项目自己的 `industry` 板块。

#### 4.1.2 `yansongwel/etf-quant`（动量轮动 + T+1 约束）

- **核心策略**（`strategies/rotation.py`）
  ```text
  每 rebalance_days 个交易日：
    mom_i = close_i,t / close_i,t-lookback - 1
    取 mom 最高的 top_k 个标的，等权持有
  信号 T 日生成，T+1 执行
  默认 lookback=20, top_k=3, rebalance_days=20
  ```
- **可复用点**
  - 参数极简（3 个），抗过拟合；适合做“风格/板块轮动信号”而不是选股。
  - 平台还提供 18 个动量/价值/波动因子、T+1 回测、9 大板块轮动时钟。
- **适配落点**
  - 不直接接入其 Next.js/Parquet 架构；把 `RotationStrategy` 的排名逻辑移植到本项目 `strategy/` 或作为 `engine/sector_rotation.py` 的排序层。
  - 用现有 `fact_sector_daily.close` 替代其 ETF 数据。
- **限制**
  - 项目本身是 ETF 平台，板块轮动只是其中一页；不能整包复用。

#### 4.1.3 `hssqz/plate-rotation-skill`（板块“形态标签”）

- **核心思想**
  - 双数据源（同花顺 + 开盘啦）交叉验证，避免单一榜单幻觉。
  - 四类标签：
    - 真主线：双源都在前列，持续性强；
    - 妖板：过去 10 天未上榜、今日突然第一；
    - 接棒：产业链上下游共振；
    - 让位/退潮：老热点资金切换。
- **可复用点**
  - 标签体系可直接作为本项目板块页的“形态判断”字段。
  - “过去 N 天是否上榜 + 今日排名”的规则简单、可审计。
- **限制**
  - 依赖外部站点数据；本项目已有同花顺板块数据，但“开盘啦”第二源需要新增采集。建议先做单源规则，第二源作为可选增强。

#### 4.1.4 `wangjun20251978/ETF-ROTATION-PRO`（三因子 + 大盘仓位）

- **三因子**
  - M 动量（40%）：近 10 日涨幅 × 60% + 近 20 日涨幅 × 40%；
  - V 相对低位（30%）：60 日价格分位，越低分越高；
  - F 资金流（30%）：5 日均量 / 20 日均量 × 50。
- **大盘三档仓位**
  - 强势 100% / 中性 50% / 弱势 20%。
- **三重风控**
  - 站上 20 日均线、20 日均线向上、3 日跌幅不超过 -5%。
- **可复用点**
  - 因子加权与“先定总仓位、再选板块”的两层结构，适合放在本项目仓位罗盘的板块层。
- **限制**
  - 无许可证；参数为作者经验值，需在本项目数据上重新校准。

### 4.2 大盘方向 / 市场状态

#### 4.2.1 `bankrollhunter/market-breadth`（A 股宽度口径最完整）

- **逐股指标**（`tools/util/analysis.py`）
  - 短/中/长均线（SMA/EMA）；
  - `cs = (close - SMA_s) / SMA_s`、`sm = (SMA_s - SMA_m) / SMA_m`、`ml = (SMA_m - SMA_l) / SMA_l`；
  - `BAIS = cs + sm + ml`（多周期乖离合成）；
  - 缺口、均线交叉、拐头（turn up）标记；
  - 量比 `vol / MA_vol`、额比 `amount / MA_amount`。
- **聚合方式**
  - 按申万行业视图聚合，输出全市场/行业宽度的破线、交叉、拐头比例。
- **适配落点**
  - 本项目已有 `fact_stock_daily`（close/pct_chg/is_limit_up）与 `fact_feature_daily`（ma20 等），可新增 `engine/market_breadth.py` 计算：
    - 站上 MA20/MA60/MA120 比例；
    - BAIS 分布；
    - 破线/拐头家数；
    - 按 `dim_stock.industry_l1` 聚合的行业宽度。
  - 不需要其 MySQL/Tushare 链路。
- **限制**
  - 依赖 TA-Lib；本项目已有 `indicators.py`，应复用自己的指标实现，避免新增依赖。

#### 4.2.2 `dcimring/stockbee-dashboard`（宽度比率 + 四档 regime，口径清晰）

> 范围说明：本项目只复用其 **Market Monitor（市场宽度）与 regime** 部分；仓库内的 momentum burst / anticipation / episodic pivot 属于个股筛选，按用户约束不纳入。

- **Market Monitor**（`pipeline/compute.py`）
  - `up4` / `down4`：当日涨跌幅 ≥ +4% / ≤ -4% 的个股数；
  - `ratio5 = sum(up4, 5d) / sum(down4, 5d)`；`ratio10` 同理；
  - `up25q` / `down25q`：65 个交易日内涨/跌幅 ≥ 25% 的个股数；
  - `up13_34` / `down13_34`：34 个交易日内涨/跌幅 ≥ 13% 的个股数；
  - `T2108`：收盘价高于 40 日均线的个股占比（%）。
- **Regime**（`pipeline/regime.py`）
  - 四档：`aggressive / normal / defensive / stand_aside`；
  - 关键阈值：`washout_r5=0.5`、`washout_t=25`、`strong_r5=1.1`、`defensive_r5=0.7`、`overbought_t=80`、`trend_days=3`；
  - 阈值用未来 SPY 收益做网格校准，并明确“样本只覆盖 861 天，需在真实熊市后重调”。
- **适配落点**
  - 把 `up4/down4` 改为 A 股口径（4% 仍可用；也可增加 5%/9.5% 分档）；
  - `T2108` 直接可用（40 日均线）；
  - Regime 阈值必须用 A 股未来收益重新校准，不能照搬美股阈值。
- **限制**
  - 无许可证：只复刻公式，不复制代码。
  - 美股宽度以 7200 只普通股为样本；A 股需剔除 ST/停牌/上市不足 60 日，保持与现有选股池一致。

#### 4.2.3 `mehmetoaltekin/hmm-regime-detection`（最严谨的 HMM 状态识别）

- **方法**
  - 高斯 HMM；walk-forward 滚动重估；
  - 状态按方差排序（低波动/高波动），避免每次训练状态编号漂移；
  - AIC/BIC 选择状态数；
  - 因果前向滤波（只用 T 日及以前数据），避免未来函数；
  - 方法参考 Parkinson 极值波动率（README 引用）。
- **可复用点**
  - 作为“影子模型”与现有规则型 `market_regime.py` 并行输出，比较稳定性与换手；
  - 其 walk-forward + 状态排序 + 信息准则流程可直接复用。
- **限制**
  - 需要 `hmmlearn`（BSD-3）；本项目当前未安装，建议放在独立 research 脚本，不进入生产依赖。
  - 3 星项目，代码成熟度有限；必须自己补测试与 OOS 验证。

#### 4.2.4 `davidxu277/alpha-timing`（Regime 路由 + 迟滞，工程化最好）

- **三段式**
  1. Regime nowcaster（RandomForest）：Bull / Bear / Sideways / Crisis；
  2. 四个分状态 GBT 预测器：预测未来 5 日超额收益；
  3. 决策层：把预测映射到 0–1 仓位，带防御偏置、波动刹车、成本感知迟滞。
- **可复用点**
  - **迟滞（hysteresis）**：当 regime 概率在阈值附近抖动时，要求连续确认或跨越更宽区间才切换，减少换手；
  - **成本感知**：把交易成本纳入状态切换收益，避免“状态很准但交易不赚钱”。
- **适配落点**
  - 不引入 sklearn 到生产；先把“迟滞 + 成本”逻辑加到现有 `market_regime.py` 的状态确认中（已有 3 日确认、5 日最短驻留，可扩展为概率/分数迟滞）。
- **限制**
  - 美股/ETF 数据，A 股需重训；模型可解释性弱于规则型状态机。

#### 4.2.5 `QuhiQuhihi/regime_model` / `tubakhxn/Market-Regime-Detection-System`（入门基线）

- `regime_model`：8 个 ETF 的三状态 HMM，输出压力概率 `p_t`，目标仓位 `1 - 0.75 p_t`；含 5bp 交易成本与回撤对比。
- `tubakhxn`：滚动波动率、MA、RSI + KMeans/HMM，分 Bull/Bear/Sideways，代码短、适合做基线。
- **可复用点**
  - “概率 → 仓位”而不是“状态 → 全仓/空仓”，比硬切换更平滑；
  - 可作为本项目仓位罗盘“预算连续调节”的补充输入。
- **限制**
  - `regime_model` 无许可证；`tubakhxn` 为 MIT 但实现较简单，适合做对照基线而不是生产模型。

### 4.3 估值 / 性价比

#### 4.3.1 `bryanzhang1024/etf-dashboard-auto`（估值分位口径最接近“替代 05 估值”）

- **指标**（`scripts/compute_metrics.py`）
  - PE/PB 分位：优先用数据源自带 `pe_percentile/pb_percentile`；否则用**近 10 年窗口**内 `(window <= current).sum() / len(window) * 100`；
  - 回撤：近 10 年滚动最高点的 `1 - price / rolling_max`；
  - 当前 PE/PB、股息率、ROE；
  - EVA 类型（估值区间标签）。
- **信息结构**
  - 20 个核心指数/ETF，一张卡片内同时给 Value（PE/PB 分位）与 Pain（回撤），并列出 ETF 代理；
  - 数据源缺失时降权而不是中断任务。
- **适配落点**
  - 本项目 V11 已有 `fact_sector_valuation_daily`（指数行，250 日分位），可直接支撑“PE/PB/股息率分位 + 拥挤度”；
  - 若要做“10 年分位”，需要新增指数估值历史采集（中证/恒生/东财），成本较高，建议二期。
- **限制**
  - 无许可证：只能参考口径与信息结构。
  - 静态站点 + GitHub Actions，不适合直接嵌入 FastAPI/React。

### 4.4 轮动可视化（RRG）

#### 4.4.1 `deeleeramone/RRG-Dashboard`（公式最清楚，MIT）

- **定义**
  - RS Ratio = 标的价格 / 基准价格；
  - RS Momentum = RS Ratio 的动量；其实现用“ trailing 12 个月收益 − 1 个月收益”；
  - 所有值做 Z-Score 标准化；
  - 默认长/短窗口 252 / 21 个交易日；
  - 四象限：Leading / Weakening / Lagging / Improving。
- **可复用点**
  - Z-Score 标准化 + 双窗口动量，适合作为本项目 RRG 的默认口径；
  - Streamlit 只用于展示，公式可移植到 pandas。
- **限制**
  - 依赖 OpenBB 数据；本项目用本地 `market_indices`，不需要 OpenBB。

#### 4.4.2 `An0n1mity/RRGPy`（JdK 原教旨公式）

- **公式**（`RRGIndicator.py`，weekly，window=14）
  ```text
  RS       = 100 * (asset / benchmark)
  RS-Ratio = 100 + (RS - SMA(RS, N)) / STD(RS, N)
  ROC      = 100 * (RS-Ratio_t / RS-Ratio_base - 1)   # base 为固定基准点
  RS-Mom   = 101 + (ROC - SMA(ROC, N)) / STD(ROC, N)
  象限：x<100 & y<100 = Lagging；x>100 & y>100 = Leading；
        x<100 & y>100 = Improving；x>100 & y<100 = Weakening
  ```
- **注意**
  - 不同实现的 ROC 基准与 `+100/+101` 常数略有差异；本项目应**固定一个版本号 + 测试夹具**，避免不同页面口径漂移。
- **限制**
  - 无许可证：只复刻公式。

#### 4.4.3 `RabeeHanna/vue-relative-rotation-chart`（UI/交互参考，MIT）

- **能力**
  - 输入预计算的 `{date, x, y, quadrant}` 序列；
  - 渲染四象限、轨迹尾巴、标签、播放滑块、PNG/SVG 导出、CSS 变量主题；
  - 明确声明“不取价、不算指标、不发信号”。
- **可复用点**
  - 交互与信息层级可直接照搬到 React：
    - 四象限背景 + 中心十字线；
    - 尾巴透明度渐变；
    - 当前点标签 + 悬停详情；
    - 时间播放/区间切换。
- **限制**
  - Vue 3 组件不能直接用于本项目 React；需要重写为 Recharts/SVG。许可证 MIT，若复制 SVG 路径逻辑需保留版权声明。

---

## 5. 与本项目架构的映射

| 能力 | 现有资产 | 缺口 | 复用项目 | 建议落点 |
|---|---|---|---|---|
| 大盘状态 | `engine/market_regime.py`、`market_regime_daily`、`/market/overview` | 概率化/迟滞/成本感知 | `davidxu277/alpha-timing`、`mehmetoaltekin/hmm-regime-detection` | 先扩展现有状态机；HMM 放 research |
| 市场宽度 | `engine/breadth.py`（涨跌家数）、`market_temperature` 7 子项 | MA 站上率、4% 突破/跌破、T2108、行业宽度 | `bankrollhunter/market-breadth`、`dcimring/stockbee-dashboard` | 新增 `engine/market_breadth.py` |
| 板块轮动 | `engine/sector_analysis.py`、`sector_score`、`fact_sector_daily.rs_20d`、`fact_sector_valuation_daily` | 横截面离散度、四相位、动量延续/反转 | `eason2026/market-style-sector-profiler`、`yansongwel/etf-quant` | 新增 `engine/sector_rotation.py` |
| 指数估值 | `compass/index_crowding.py`、`fact_sector_valuation_daily`（index 行）、`/compass/crowding?sector_type=index` | 10 年分位、ROE/EVA、ERP 分位 | `bryanzhang1024/etf-dashboard-auto` | 复用现有 250 日分位；10 年历史二期 |
| 轮动可视化 | 前端 `recharts`、`lightweight-charts` | RRG 四象限/尾巴 | `deeleeramone/RRG-Dashboard`、`An0n1mity/RRGPy`、`RabeeHanna/vue-relative-rotation-chart` | 新增 `components/RrgPanel.tsx` |
| 板块热力图 | 无 | 行业 MA20 站上率热力图 | `cyhzzz/market-breadth-heatmap-skill` | 可选，放在板块页 |
| HMM 工具 | 无 | 高斯 HMM | `hmmlearn/hmmlearn`、`mehmetoaltekin/hmm-regime-detection` | 独立 research 脚本，不进生产依赖 |

---

## 6. 可落地接入清单（按优先级）

### P0 · 零新增依赖：先把“静态估值”换成动态数据

**目标**：不引入任何新库、不新增外部数据源，先把 05 区块的核心数字变成实时数据。

| 任务 | 具体做法 | 验收 |
|---|---|---|
| 指数估值分位 | 复用 `GET /compass/crowding?sector_type=index`，取 6 个宽基的 `pe_percentile/pb_percentile/dv_percentile/crowding_score/crowding_level` | 每个数字可追溯到 `fact_sector_valuation_daily` |
| 市场状态 | 复用 `GET /market/overview` 的 `regime/allocation/thermometer` | 与盘后分析页同源同值 |
| 数据新鲜度 | 每个区块显示 `trade_date` 与 `quality_warnings` | 缺数据显示“样本不足”，不补 0 |
| 删除静态快照 | 移除 `BROAD_INDEX_SNAPSHOT`、`BROAD_ERP_SNAPSHOT`、`BROAD_SUMMARY`、`BROAD_KEY_NODES` 及前端硬编码文案 | `rg "BROAD_INDEX_SNAPSHOT|2026-11-13|PE 9.14"` 无命中 |

### P1 · RRG 风格轮动（最高性价比的新能力）

> 状态（2026-12-02）：已接入。后端 `engine/rrg.py` + `GET /market/rotation/rrg`，前端 `RrgPanel`；宽度接口未包含在本轮。

| 任务 | 具体做法 | 验收 |
|---|---|---|
| 纯函数 | `engine/rrg.py`：输入 `{code: [close]}` + benchmark，输出每个日期的 `x/y/quadrant` | 合成序列单测：四个象限各一例 |
| 口径固定 | 采用 `RS = P/B`；`RSR = 100 + zscore(RS, N)`；`ROC = RSR/RSR.shift(k)-1`；`RSM = 100 + zscore(ROC, N)`；`N=20`、`k=5`、尾巴 8 点 | 文档写清版本 `RRG_VERSION=1` |
| API | `GET /market/rotation/rrg?benchmark=sh000300&window=20&tail=8` | 200 + 字段完整；历史不足返回 409 或空数组 |
| UI | `RrgPanel.tsx`：Recharts `ScatterChart` + 尾巴 `Line`/SVG；四象限 `ReferenceArea`；移动端降级为表格 | 四象限、悬停、图例、空态 |
| Demo | 新增 `frontend/public/demo/market_rrg.json`，更新 `demo.ts` | 演示模式可用 |

### P2 · 板块四相位 + 宽度比率

> 状态（2026-12-02）：已接入。后端 `engine/sector_rotation.py` + `engine/market_breadth.py`，前端 `SectorRotationPanel` + `BreadthKpis`；宽度接口已改为 SQL 聚合，实测约 1.1s。

| 任务 | 具体做法 | 验收 |
|---|---|---|
| 板块四相位 | `engine/sector_rotation.py`：区间收益、超额、σ、前后段中位数切分、Top5-Bottom5 动量差 | 单测覆盖四相位与边界 |
| 宽度比率 | `engine/market_breadth.py`：above_ma20/60/120、4% 突破/跌破、5d/10d 比率、T2108 | SQL 只读现有表；无 TA-Lib 依赖 |
| API | `GET /market/rotation/sectors?window=20&limit=10`；`GET /market/breadth` | 响应含 `as_of`、`quality_warnings` |
| UI | `SectorRotationPanel.tsx`：Top/Bottom 6 行业、相位标签、估值分位、拥挤度 | 点击跳转板块详情 |
| 校准 | 4% 阈值、regime 阈值用 A 股 2020–2026 数据重新校准 | 记录样本区间与参数 |

### P3 · 研究项（不进入生产依赖）

| 任务 | 具体做法 | 验收 |
|---|---|---|
| HMM 影子模型 | `scripts/research/hmm_regime.py`，walk-forward 高斯 HMM，状态按方差排序 | 与规则型 regime 对比：状态一致率、换手、回撤 |
| Regime 迟滞 | 把 `davidxu277` 的迟滞/成本逻辑加到现有状态确认 | 减少无效切换，不劣化收益 |
| 板块标签 | 引入“真主线/妖板/接棒/让位”标签 | 规则可解释；双源可选 |
| 行业热力图 | 一级行业 MA20 站上率热力图 | 仅展示，不参与信号 |

---

## 7. 许可证合规

| 许可证 | 项目 | 允许动作 | 本项目义务 |
|---|---|---|---|
| MIT | market-breadth、etf-quant、hmm-regime-detection、alpha-timing、tubakhxn、RRG-Dashboard、vue-relative-rotation-chart、plate-rotation-skill | 复制、修改、商用、再分发 | 保留版权声明与许可证文本 |
| BSD-3-Clause | hmmlearn | 同上 | 保留版权声明、许可证、免责声明 |
| Apache-2.0 | 本清单未直接采用；`quant-trading` 已排除 | 复制需 NOTICE | 保留 NOTICE、标注修改 |
| 无许可证（NONE） | sector-profiler、etf-dashboard-auto、stockbee-dashboard、regime_model、RRGPy、ETF-ROTATION-PRO、breadth-heatmap | **不得复制源码** | 只复刻公开方法论，独立实现，不复制注释/变量结构 |
| NOASSERTION | quantdash-ai-stock（已排除） | 不采用 | 不引入 |

**执行规则**
1. 任何 L1 代码复制，必须在文件头写来源 URL、许可证、修改说明。
2. 任何 L2 算法复刻，不要求署名，但文档中注明方法来源，便于审计。
3. 禁止把 `license=NONE` 项目的代码直接粘贴进仓库；CI 可加 `scripts/check_license_headers.py` 做抽查。

---

## 8. 排除清单

| 项目 | 星标 | 排除理由 |
|---|---:|---|
| `xang1234/stock-screener` | 433 | 个股筛选（CANSLIM/Minervini），非板块/大盘方向 |
| `oficcejo/aiagents-stock` | 2122 | 多智能体个股分析/盯盘，包含个股买卖建议 |
| `rancy777/quantdash-ai-stock` | 179 | 看盘/复盘平台，但含策略选股与个股模块；范围不纯 |
| `zubair-trabzada/ai-trading-claude` | 347 | 个股技术/基本面/情绪分析 |
| `tomcat123a/-chanlun` | 568 | 个股缠论买卖点 |
| `microsoft/qlib` | — | 个股 alpha/选股平台；仅可借鉴工程结构 |
| `zvtvz/zvt` | — | 个股数据/选股框架 |
| `gergchen/astock-market-engine` | 24 | 主力行为/龙头识别/个股情绪 |
| `je-suis-tm/quant-trading` | 11372 | 高星但无板块/大盘状态模块；以个股、期权、统计套利为主 |
| `aaajiao/VIX-Term-Structure-Pro` | 3 | 美股 VIX 专用，A 股不可直接迁移 |
| `cowlau-art/breadth-thrust-dashboard` | 0 | S&P 1500 专用；方法论可参考，但项目本身不纳入 |
| `phuazz/breadth-thrust-etf` | 1 | 美股 ETF 专用；同上 |

---

## 9. 风险与注意事项

1. **低星项目的成熟度**：本清单多个项目 <10★，代码质量和维护无法保证；一律按“方法论参考”对待，接入前补测试。
2. **A 股制度差异**：T+1、涨跌停（10%/20%/30%）、ST、停牌、上市不足 60 日，都会改变宽度/轮动阈值；不能直接套用美股参数。
3. **幸存者偏差**：指数/板块历史分位使用当前成分回溯（`index_crowding.py` 已注明），结论必须标注。
4. **过拟合**：`stockbee` 的 regime 阈值是对 861 天 SPY 数据网格搜索的结果；A 股必须重新做 walk-forward，并保留“样本外”区间。
5. **口径漂移**：RRG 有多个变体（JdK、Z-Score、12M-1M），必须在代码中固定版本和测试夹具。
6. **LLM 输出不可审计**：`plate-rotation-skill` 等带 AI 解读的项目，数值必须由代码锁定，LLM 只做文字解释；本项目已有此原则。
7. **数据延迟**：申万/同花顺行业数据可能滞后 2–4 天；`data_until` 必须取所有序列的最小值，不混源补数。

---

## 10. 附录：检索查询原文

```text
sector rotation quant
market regime detection HMM
market breadth indicator
a-share sector momentum
market timing python backtest
sector rotation stars:>50
market breadth stars:>50
market regime stars:>100
relative rotation graph stars:>10
breadth thrust
market internals
行业轮动 量化
大盘 择时
指数 估值
板块 轮动
市场宽度 A股
板块 强度
```

> 所有查询均按 `stars` 降序取前 8 条；星标、许可证、更新时间以 2026-12-02 的 GitHub API 返回为准。
