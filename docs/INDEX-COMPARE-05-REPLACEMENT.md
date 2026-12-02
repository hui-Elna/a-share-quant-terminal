# 指数对比页 05「牛熊位置 × 估值」评估与替换落地方案

> 页面：`/index-compare`（指数对比 / 风格轮动）
> 区块：`05 牛熊位置 × 估值` 及以下（五条洞察、9 个术语、口径与风险）
> 评估日期：2026-12-02
> **实施状态（2026-12-02）**：P0 已落地。05 已替换为「市场状态 × 指数估值」；静态快照常量、`/market/bull-bear` 接口、`broad_valuation.py`、旧组件/Hook/类型、演示快照均已删除；前端构建、相关后端测试与页面实测（6/6 宽基有数据）通过。P1 的 RRG 已接入（`/market/rotation/rrg` + 四象限面板 + 7 项单测）；P2 的市场宽度与板块四相位已接入（`/market/breadth`、`/market/rotation/sectors`，含 14 项测试）；P3 待排期。
> 结论：**该区块的核心命题（牛熊位置 × 估值）没有可持续的业务价值，建议整体替换为数据驱动的「市场状态 × 轮动罗盘」；价格类图表可作为子模块保留。**

---

## 1. 结论摘要

1. **现状不是“估值看板”，而是一份被包装成看板的静态快照**：
   - 6 个宽基的 PE、盈利收益率、回撤、YTD、年化、波动率，全部写死在 `BROAD_INDEX_SNAPSHOT`（2026-11-13）；
   - ERP、分位、股息溢价写死在 `BROAD_ERP_SNAPSHOT`；
   - “0/6 站上 200 日线”“平均距历史高点 -35.7%”写死在 `BROAD_SUMMARY`；
   - 五条洞察、类比、9 个术语、页面上的“红利端 PE 9.14 / 成长端 PE 44.09”“6 个指数 1 年全为负”都是硬编码文案。
2. **这些数字不会随行情更新，且会与库内价格数据产生矛盾**：价格/回撤/动量来自 `market_indices`，PE/ERP/位置来自常量；时间一过，页面同时展示“最新价格”和“过期估值”，违反项目“可复现、可归因、数据新鲜度显式标注”的原则。
3. **项目内已有更好的替代数据源**：
   - 市场状态：`market_regime_daily` + `/market/overview`（五态、把握度、配置建议、7 项温度）；
   - 指数估值：`fact_sector_valuation_daily` 的 `sector_type='index'` 行 + `/compass/crowding?sector_type=index`（PE/PB/股息率 250 日分位、拥挤度）；
   - 板块轮动：`sector_score` + `fact_sector_daily.rs_20d` + `fact_sector_valuation_daily`。
4. **开源调研结论：没有可直接整模块替换的项目**。可复用的是 RRG 公式、板块四相位、宽度比率、估值分位口径；替代模块应以“复用本项目已有数据 + 复刻开源算法”为主，而不是引入新平台。
5. **推荐方案**：分三阶段落地——
   - **P0（立即）**：删除静态 05，用 `/market/overview` + `/compass/crowding?sector_type=index` 组合出“市场状态 × 指数估值”；
   - **P1**：新增 RRG 风格轮动（6 个指数 vs 沪深300）；
   - **P2**：新增板块四相位轮动面板。
6. **收益**：页面从“一次性研究报告”变成“每天可复用的决策面板”；所有数字可追溯到表/接口；删除约 1 个 600 行组件、1 个 250 行引擎、6 组常量、1 个接口和 1 个测试文件。

---

## 2. 现状盘点

### 2.1 页面结构

`frontend/src/pages/IndexComparePage.tsx` 当前结构：

| 区块 | 内容 | 数据来源 | 性质 |
|---|---|---|---|
| 01 今日读数 | R = 创业板50 ÷ 红利低波50、分位、区间 | `/market/index-compare` | 动态 |
| 02 持仓建议 | 三态目标仓位、分批纪律 | `/market/index-compare` | 动态 |
| 03 比价走势 | R 历史 + 滚动阈值 | `/market/index-compare` | 动态 |
| 04 风险提示 | 口径与免责声明 | `/market/index-compare` | 动态/静态文案 |
| **05 牛熊位置 × 估值** | 6 宽基四面板、五条洞察、9 个术语、口径 | `/market/bull-bear` + 常量 | **混合：价格动态，估值/结论静态** |

05 区块在 `IndexComparePage.tsx:432-433` 挂载：

```tsx
{/* ========== 05 牛熊位置 × 估值 ========== */}
<BullBearValuation />
```

### 2.2 05 的数据链路

```text
前端 BullBearValuation.tsx
  → useBullBearValuation()（react-query，10 分钟轮询）
  → GET /api/v1/market/bull-bear
  → build_broad_valuation(rows)
      ├─ rows：market_indices（6 个宽基收盘价，动态）
      ├─ BROAD_INDEX_MAP / BROAD_INDEX_SNAPSHOT（PE/回撤/YTD/年化/波动，静态）
      ├─ BROAD_ERP_SNAPSHOT（ERP/分位/股息溢价，静态）
      ├─ BROAD_SUMMARY（0/6 站上 200 日线、平均回撤，静态）
      └─ BROAD_KEY_NODES（2007–2026 牛熊节点，静态）
```

### 2.3 05 的展示内容

`frontend/src/components/BullBearValuation.tsx`（635 行）包含：

1. 一句话结论 + 三个大数字（位置、分化、估值锚）；
2. 四面板：
   - 长周期归一化走势（对数轴，3 年/10 年/全周期）；
   - 回撤 × 盈利收益率四象限（气泡=近 1 年波动率）；
   - 动量热力矩阵（1M/3M/6M/12M）；
   - 21 年回撤史（沪深300）+ ERP 温度计；
3. 五条洞察；
4. 9 个术语折叠卡；
5. 口径与风险 + 免责声明。

---

## 3. 业务价值评估（证据）

### 3.1 硬编码清单

| 数据/结论 | 代码位置 | 现状 | 问题 |
|---|---|---|---|
| 6 宽基 PE、盈利收益率、回撤、YTD、年化、波动率 | `backend/app/core/constants.py:99-119` | 固定为 2026-11-13 腾讯自选股快照 | 不会随财报/价格更新；财报季、调样后失真 |
| ERP、分位、股息溢价 | `backend/app/core/constants.py:120-127` | `erp=3.5698`、`percentile=78.9` 等 | 无历史序列；不能计算滚动分位 |
| 0/6 站上 200 日线、平均回撤 | `backend/app/core/constants.py:128-133` | 固定 `above_ma200=0`、`avg_drawdown=-35.7` | 没有计算逻辑；行情反转后仍显示“全部在地面以下” |
| 牛熊关键节点 | `backend/app/core/constants.py:134-143` | 2007/2008/2015/2016/2018/2021/2024/2026 | 历史事实可保留，但不能当作“当前判断” |
| 五条洞察 | `backend/app/engine/broad_valuation.py:215-221` | 固定文案（含“6 个宽基全部位于 200 日均线下方”“ERP 3.5698%”） | 与动态价格可能矛盾；不可归因 |
| 类比 | `backend/app/engine/broad_valuation.py:222-225` | 固定“体检报告”类比 | 无数据价值，占空间 |
| 页面硬编码结论 | `frontend/src/components/BullBearValuation.tsx:256-259` | “6 个指数都在地面以下，平均距历史高点 -35.7%” | 写死在 JSX，无法随数据变化 |
| 页面硬编码分化 | `frontend/src/components/BullBearValuation.tsx:271-273` | “红利端 PE 9.14、YTD +0.1%；成长端 PE 44.09、YTD -24.3%” | 同上，且与后端快照重复维护 |
| 页面硬编码动量 | `frontend/src/components/BullBearValuation.tsx:471,485` | “6 个指数 1 年全为负” | 行情变化后必然错误 |
| 页面提示 | `frontend/src/components/BullBearValuation.tsx:201-202` | “PE/ERP 快照 2026-11-13” | 明示过期，却仍作为当前看板 |
| 数据来源说明 | `frontend/src/components/BullBearValuation.tsx:628-630` | “PE/ERP 为文件硬数据快照” | 与“实时看板”定位冲突 |

### 3.2 项目自身已承认该问题

`docs/wiki/09-dependencies.md:243`：

> **硬编码快照**：`BROAD_INDEX_SNAPSHOT`、`BROAD_ERP_SNAPSHOT` 固定为 2026-11-13；时间推移后 PE/ERP 会过期；**需定期更新或改为动态计算**。

`docs/GFNA_V7_牛熊估值看板.md:22-25` 也明确写了“提示词文件硬数据”“后端常量，页面逐位展示”。

这说明 05 在立项时就是“把一份外部研究报告搬进页面”，而不是“可持续运行的分析模块”。

### 3.3 与现有页面重复且可能冲突

| 能力 | 现有页面/接口 | 05 的表现 | 冲突 |
|---|---|---|---|
| 市场状态/配置 | `DashboardPage.tsx:460` → `MarketOverview` → `/market/overview` | 05 用 0/6 站上 200 日线、平均回撤描述“位置” | 同一市场，两个结论可能相反 |
| 指数估值/拥挤度 | `/compass/crowding?sector_type=index` → `fact_sector_valuation_daily` | 05 用静态 PE/ERP | 同一指数，两个估值口径 |
| 板块轮动 | 板块页/仓位罗盘 | 05 不涉及 | 05 占用页面篇幅但不提供可执行信息 |

### 3.4 违反项目既定原则

项目 README 明确：

- “缺失数据保留 `NULL`，不补 0；数据新鲜度由前端徽标显式标注”；
- “结果可复现：每次选股都带 `run_id`、参数快照与数据版本”；
- “回测 ≠ 实盘；系统价值在于让决策过程可追溯”。

05 区块：

- 不是 `NULL`，而是**用过期快照冒充当前值**；
- 没有 `run_id`/参数/数据版本，无法复现；
- 没有声明“这是某日的研究报告”，只在角落写“数据截至 2026-11-13”。

### 3.5 评估结论

| 部分 | 是否有业务价值 | 处理建议 |
|---|---|---|
| 长周期归一化走势（价格） | 有，但只是背景信息 | 可保留为 RRG/估值面板的“长周期上下文”，不单独占一大面板 |
| 回撤史（价格） | 有，但和“当前决策”关系弱 | 可合并到“指数详情”，不放在 05 首屏 |
| 动量热力图（价格） | 有，但 RRG 表达更好 | 用 RRG 替代 |
| PE/ERP/200 日线/平均回撤（静态） | **无可持续业务价值** | 删除，改为动态估值分位/市场状态 |
| 五条洞察/类比/9 术语 | 低；文案占空间 | 改为数据驱动的 1–2 条结论 + 折叠口径 |

**最终判断**：作为“牛熊位置 × 估值”的决策模块，05 没有实际业务价值；作为“历史价格展示”的一部分，有少量参考价值。建议**整体替换**，而不是继续维护静态快照。

---

## 4. 替代方案调研

### 4.1 调研范围

详见 [OSS-SECTOR-MARKET-REFERENCE.md](./OSS-SECTOR-MARKET-REFERENCE.md)。本节只回答：“能否直接复用某个开源模块来替换 05？”

### 4.2 候选方案对比

| 方案 | 来源 | 能否直接替换 | 原因 |
|---|---|---|---|
| A. 嵌入 `bryanzhang1024/etf-dashboard-auto` | GitHub 138★ | **否** | 无许可证；静态 HTML + GitHub Actions；数据源为中证/恒生/Yahoo；与本项目 PostgreSQL/React 架构不匹配 |
| B. 嵌入 `RabeeHanna/vue-relative-rotation-chart` | GitHub 1★，MIT | **否（需重写）** | Vue 3 组件；只渲染预计算的 RRG 点；本项目是 React + Recharts；可复用交互设计 |
| C. 复用 `bankrollhunter/market-breadth` | GitHub 236★，MIT | **否（算法可复用）** | MySQL + Tushare + TA-Lib；本项目是 PostgreSQL + 自采数据；宽度公式可移植 |
| D. 复用 `dcimring/stockbee-dashboard` | GitHub 5★，无许可证 | **否（算法可复用）** | SQLite/FastAPI 单体；美股 7200 只；阈值需 A 股重校准；无许可证不能复制代码 |
| E. 复用 `mehmetoaltekin/hmm-regime-detection` | GitHub 3★，MIT | **否（研究项）** | 需要 hmmlearn；输出是概率状态，不是页面；适合做影子模型 |
| F. 复用项目内已有模块 | 本项目 | **是（推荐）** | `/market/overview` + `/compass/crowding` 已有动态数据；零新增数据源 |
| G. 自建 RRG + 板块轮动 | 本项目 + 开源公式 | **是（推荐）** | 公式简单、数据已在库；前端用现有 Recharts 即可 |

### 4.3 结论

1. **不存在“可直接拖入”的开源替代模块**：要么技术栈不匹配，要么许可证不允许，要么数据模型不同。
2. **最佳路径是 F + G**：
   - 用项目内已有动态数据替换静态估值/位置；
   - 用开源公式复刻 RRG 与板块四相位，作为新增分析能力；
   - 不引入新平台、不新增外部数据源（P0/P1），只在 P2 评估是否需要新采集。
3. **不建议**为了替换 05 而引入 Streamlit/Next.js/OpenBB 等第二套技术栈；这会破坏项目“单一事实源 + 单一前端”的架构。

---

## 5. 推荐方案：05「市场状态 × 轮动罗盘」

### 5.1 设计目标

用一屏回答三个问题，且每个数字都能追溯到表/接口：

1. **大盘现在是什么状态？**（趋势、宽度、估值、情绪）
2. **风格在往哪里轮动？**（成长/红利、大盘/小盘，RRG 四象限）
3. **板块轮动到哪一步？**（强势延续/反转、拥挤度、估值分位）

不输出买卖建议，不预测涨跌；只描述状态、位置和轮动方向。

### 5.2 信息架构

```text
05 市场状态 × 轮动罗盘
├── A. 状态条（State Strip）
│   ├── 市场阶段：五态 + 持续天数 + 把握度
│   ├── 配置建议：防御/均衡/进攻三档
│   ├── 温度：0–100 + 周变化
│   └── 宽度/估值 KPI：站上 MA20 比例、60 日新高占比、ERP 分位
├── B. 风格轮动（RRG）
│   ├── 6 个指数 vs 沪深300 的 RS-Ratio / RS-Momentum
│   ├── 四象限：Leading / Weakening / Lagging / Improving
│   ├── 尾巴：最近 8 个交易日
│   └── 降级表格：名称、x、y、象限、20 日超额
├── C. 指数估值 / 拥挤度
│   ├── 6 个宽基：PE 中位数、PE/PB/股息率 250 日分位
│   ├── 拥挤分/等级、20 日涨幅
│   └── 口径：指数成分聚合、当前成分回溯、样本不足显示“—”
├── D. 板块轮动确认（P2）
│   ├── 横截面离散度 σ + 轮动速度标签
│   ├── Top/Bottom 6 行业：5/20 日收益、超额、相位
│   └── 估值分位 + 拥挤度 + 跳转板块详情
└── E. 口径与风险（折叠）
    ├── 数据截至日、样本窗口、幸存者偏差
    └── 免责声明
```

**与旧 05 的区别**：

- 不再有“PE 绝对值 = 历史低位”的误导；
- 不再有“0/6 站上 200 日线”的静态结论；
- 所有结论由模板根据数据生成，例如：
  - `今天 6 个宽基中 {n} 个站上 MA20，ERP 处于近 {window} 日 {pct}% 分位；风格上 {leading_names} 位于 Leading 象限。`
- 没有数据时明确显示“样本不足”，不补 0。

### 5.3 数据与 API 设计

#### 5.3.1 复用现有接口（P0）

| 接口 | 用途 | 关键字段 |
|---|---|---|
| `GET /api/v1/market/overview` | 状态、配置、温度、证据 | `regime.code/label/confidence/days`、`allocation`、`thermometer.temp_score/components`、`meta.data_quality` |
| `GET /api/v1/compass/crowding?sector_type=index` | 指数估值/拥挤度 | `pe_median`、`pe_percentile`、`pb_percentile`、`dv_percentile`、`crowding_score/level`、`ret20` |
| `GET /api/v1/compass/crowding/{code}` | 单指数详情 | 同上 + `definitions` |

#### 5.3.2 新增接口（P1/P2）

**1）`GET /api/v1/market/breadth`（P1）**

```json
{
  "trade_date": "2026-12-02",
  "above_ma20_ratio": 0.61,
  "above_ma60_ratio": 0.54,
  "above_ma120_ratio": 0.47,
  "new_high_60_ratio": 0.08,
  "adv_dec_ratio": 1.32,
  "limit_up": 45,
  "limit_down": 8,
  "median_pct": 0.42,
  "erp": 3.42,
  "erp_percentile_750d": 71.2,
  "cn_10y": 2.15,
  "quality_warnings": [],
  "freshness": []
}
```

- 数据源：`fact_market_daily`（`above_ma30_ratio`、`new_high_60_ratio`、`adv_dec_ratio`、`erp`、`cn_10y`）+ `market_temperature_daily`（`above_ma20_ratio`）+ `fact_stock_daily`（MA20/60/120 聚合）。
- `erp_percentile_750d`：使用 `fact_market_daily.erp` 最近 750 个交易日滚动分位；不足 250 日返回 `null`。
- 不新增采集任务；只读现有表。

**2）`GET /api/v1/market/rotation/rrg`（P1）**

```json
{
  "as_of": "2026-12-02",
  "benchmark": "sh000300",
  "window": 20,
  "tail": 8,
  "series": [
    {
      "code": "sz399673",
      "name": "创业板50",
      "points": [
        {"date": "2026-11-21", "x": 98.2, "y": 101.4, "quadrant": "improving"},
        {"date": "2026-11-24", "x": 99.1, "y": 102.0, "quadrant": "improving"}
      ],
      "latest": {"x": 99.1, "y": 102.0, "quadrant": "improving", "excess_20d": 2.3}
    }
  ],
  "readout": "创业板50 位于 Improving 象限，相对沪深300 的 20 日超额为 +2.3pp。",
  "caveats": ["RRG 是相对强弱/动量的二维投影，不预测涨跌。"],
  "freshness": []
}
```

- 标的池：创业板50（`sz399673`）、红利低波50（`H30269`）、创业板指（`sz399006`）、中证红利（`sh000922`）、中证500（`sh000905`）、科创50（`sh000688`）。
- 基准：沪深300（`sh000300`）；可选中证全指（`sh000985`）。
- 数据源：`market_indices` 收盘价；要求基准与标的至少有 `window + tail + 30` 个共同交易日，否则返回 409 `DATA_NOT_READY`。
- **RRG 口径（`RRG_VERSION=1`）**：

  ```text
  RS   = close / benchmark_close
  RSR  = 100 + zscore(RS, window)          # window=20
  ROC  = RSR / RSR.shift(step) - 1         # step=5
  RSM  = 100 + zscore(ROC, window)
  象限：x>=100 & y>=100 = Leading；x<100 & y>=100 = Improving；
        x<100 & y<100 = Lagging；x>=100 & y<100 = Weakening
  ```

  > 口径必须在代码中固定版本并写测试夹具；不同 RRG 实现的 ROC 基准不同，不能混用。

**3）`GET /api/v1/market/rotation/sectors`（P2）**

```json
{
  "as_of": "2026-12-02",
  "window": 20,
  "dispersion": 6.4,
  "pace": "快速轮动/剧烈分化",
  "items": [
    {
      "code": "BK1036",
      "name": "半导体",
      "ret_5d": 3.2,
      "ret_20d": 8.4,
      "excess_20d": 5.1,
      "phase": "强势延续",
      "pe_percentile": 86,
      "crowding_level": "偏热"
    }
  ],
  "quality_warnings": [],
  "freshness": []
}
```

- 数据源：`fact_sector_daily`（`pct_chg`、`close`、`rs_20d`）+ `sector_score`（`composite_score`）+ `fact_sector_valuation_daily`（估值/拥挤度）+ `market_indices`（沪深300）。
- 只取 `sector_type='industry'`；概念板块可后续扩展。
- 相位算法：
  - 将窗口分为前段/后段；
  - 前段、后段收益分别按横截面中位数切分；
  - 强势延续（前高后高）、强势反转（前高后低）、弱势反弹（前低后高）、弱势延续（前低后低）；
  - `σ < 3pp` 普涨普跌、`3–6pp` 结构化、`≥6pp` 快速轮动。

#### 5.3.3 数据流

```mermaid
flowchart LR
  DB[(PostgreSQL)] --> E1[market_regime / market_temperature]
  DB --> E2[fact_market_daily]
  DB --> E3[fact_sector_valuation_daily<br/>sector_type=index]
  DB --> E4[fact_sector_daily / sector_score]
  DB --> E5[market_indices]
  E1 --> API1[/market/overview/]
  E2 --> API2[/market/breadth/]
  E3 --> API3[/compass/crowding/]
  E4 --> API4[/market/rotation/sectors/]
  E5 --> API5[/market/rotation/rrg/]
  API1 --> UI[RotationCompass]
  API2 --> UI
  API3 --> UI
  API4 --> UI
  API5 --> UI
```

### 5.4 前端设计

#### 5.4.1 组件树

```text
frontend/src/components/rotation/
├── RotationCompass.tsx        // 容器：数据编排、错误/加载/空态
├── StateStrip.tsx             // A. 状态条
├── RrgPanel.tsx               // B. RRG（P1）
├── IndexValuationPanel.tsx    // C. 指数估值/拥挤度（P0）
├── SectorRotationPanel.tsx    // D. 板块轮动（P2）
└── RotationMethodology.tsx    // E. 口径与风险（折叠）
```

`IndexComparePage.tsx` 只保留一行：

```tsx
<RotationCompass />
```

#### 5.4.2 复用现有组件

- `SectionHeader`（`components/SectionHeader.tsx`）：统一 05 标题与 hint；
- `RegimeCard` / `ThermometerCard`：P0 可直接复用其展示逻辑，或抽取内部小卡片；
- `StateViews`：`SkeletonChart`、`SkeletonKpiRow`、`ErrorState`；
- `EvidenceList`：展示“为什么”；
- `ApiError`：识别 `DATA_NOT_READY`，显示“数据准备中”。

#### 5.4.3 RRG 实现（不新增图表库）

本项目已有 `recharts`，无需引入 D3/ECharts：

- 四象限：`ReferenceArea` × 4，中心 `ReferenceLine x=100/y=100`；
- 尾巴：每个指数一条 `Line`（`dataKey` 为 x/y 序列），或用 `Scatter` + 自定义 `shape` 画渐变点；
- 当前点：`Scatter` + `LabelList`；
- 悬停：`Tooltip` 显示名称、x、y、象限、20 日超额；
- 降级：当 `series.length === 0` 或历史不足时，渲染表格（名称/RS-Ratio/RS-Momentum/象限/超额）。

**视觉规范**：

| 象限 | 位置 | 颜色 | 含义 |
|---|---|---|---|
| Leading | 右上 | 绿（`--color-up`） | 相对强、动量强 |
| Weakening | 右下 | 黄（`--color-warning`） | 相对强、动量弱 |
| Lagging | 左下 | 红（`--color-down`） | 相对弱、动量弱 |
| Improving | 左上 | 蓝（`--color-chart-1`） | 相对弱、动量强 |

- 坐标范围默认 `[96, 104]`，根据数据自适应扩展到 `[94, 106]`；
- 尾巴透明度从 0.15 到 1.0；
- 移动端隐藏尾巴，只显示当前点和表格。

#### 5.4.4 指数估值面板

| 列 | 字段 | 展示 |
|---|---|---|
| 指数 | `sector_name` | 文本 |
| PE(TTM) | `pe_median` | 数字；`null` → “—” |
| PE 分位 | `pe_percentile` | 0–100 条形；>80 红色，<20 蓝色 |
| PB 分位 | `pb_percentile` | 同上 |
| 股息率分位 | `dv_percentile` | 同上 |
| 拥挤度 | `crowding_score/level` | 分数 + 标签（偏冷/正常/偏热/过热） |
| 20 日涨幅 | `ret20` | 红涨绿跌 |

- 只展示 6 个宽基：沪深300、中证500、上证指数、创业板指、科创50、中证红利；
- 缺失的指数显示“该指数估值样本不足”，不隐藏整行；
- 底部注明：“分位窗口 250 个交易日；指数估值由当前成分股聚合，存在幸存者偏差。”

#### 5.4.5 状态条

- 市场阶段：`regime.label` + `regime.days` + 把握度环（复用 `RegimeCard` 的环）；
- 配置建议：防御/均衡/进攻三档（`allocation`）；
- 温度：`thermometer.temp_score` + 周变化；
- 宽度/估值 KPI：`above_ma20_ratio`、`new_high_60_ratio`、`erp_percentile_750d`；
- 每个 KPI 带 `title` 说明口径；
- 数据缺失时显示“—”并标注“数据准备中”。

### 5.5 文案与口径

**动态结论模板**（示例，不在代码里写死具体数字）：

```text
今天 6 个宽基中 {n_above_ma20}/6 站上 MA20；ERP 为 {erp:.2f}%，
处于近 750 个交易日 {erp_pct:.1f}% 分位。
风格上，{leading_names} 位于 Leading 象限，{lagging_names} 位于 Lagging 象限。
板块横截面离散度 {sigma:.1f}pp，属于{pace}。
```

**合规文案**：

> 以上为基于历史数据的状态描述与相对强弱展示，不构成投资建议，不预测涨跌。市场有风险，决策需谨慎。

**禁止出现的表述**：

- “处于历史低位/高位”（除非给出明确分位窗口和数值）；
- “抄底/加仓/目标点位”；
- “6 个指数全部……”（除非由数据动态计算并显示 `n/6`）。

### 5.6 降级策略

| 场景 | 行为 |
|---|---|
| `/market/overview` 无数据 | 状态条显示“市场状态数据准备中”，估值面板仍可用 |
| `/compass/crowding` 无 index 行 | 估值面板显示“指数估值快照未生成”，附 `next_action` |
| 某指数 PE 分位为 `null` | 该单元格显示“样本不足”，不补 0 |
| RRG 历史不足 | 返回 409；前端显示表格 + “历史不足，暂不绘制 RRG” |
| 板块数据滞后 | 面板显示 `as_of` 和“数据截至 X，可能滞后 2–4 天” |
| 演示模式 | 为新增接口提供 `market_rrg.json`、`market_breadth.json`、`market_sector_rotation.json` 快照 |

---

## 6. 替换实施计划

### 6.1 阶段总览

| 阶段 | 目标 | 新增依赖 | 预计改动 | 验收 |
|---|---|---|---|---|
| P0 | 删除静态 05，用现有接口组合动态面板 | 无 | 前端为主；删除后端静态模块 | 页面无硬编码估值；数据可追溯 |
| P1 | 新增 RRG + 宽度接口/面板 | 无（pandas/numpy 已有） | 后端纯函数 + 1–2 个接口 + 前端面板 | RRG 四象限单测；演示模式可用 |
| P2 | 新增板块四相位面板 | 无 | 后端纯函数 + 接口 + 前端面板 | 四相位/离散度单测；与板块页一致 |
| P3 | HMM 影子模型（可选） | `hmmlearn`（仅 research） | 独立脚本 | 与规则型 regime 对比报告 |

### 6.2 P0：删除静态 05（立即执行）

#### 删除文件

| 文件 | 原因 |
|---|---|
| `frontend/src/components/BullBearValuation.tsx` | 静态展示主体 |
| `frontend/src/hooks/useBullBearValuation.ts` | 仅该组件使用 |
| `backend/app/engine/broad_valuation.py` | 静态快照引擎 |
| `backend/tests/test_broad_valuation.py` | 随引擎删除 |
| `docs/GFNA_V7_牛熊估值看板.md` | 历史任务书，归档到 `docs/archive/` 或删除 |
| `frontend/public/demo/market_bull_bear.json` | 演示快照（118KB） |

#### 修改文件

| 文件 | 改动 |
|---|---|
| `frontend/src/pages/IndexComparePage.tsx:432-433` | 将 `<BullBearValuation />` 替换为 `<RotationCompass />` |
| `frontend/src/types/market.ts:451-530` | 删除 `BroadValuation*` 类型；新增 `RotationCompass` 相关类型 |
| `frontend/src/api/market.ts:103-104` | 删除 `fetchBullBearValuation`；新增 `fetchBreadth` / `fetchRrg`（P1） |
| `frontend/src/api/demo.ts:20` | 删除 `'/market/bull-bear'` 映射；新增新接口映射 |
| `backend/app/api/v1/market.py:534-569` | 删除 `get_bull_bear_valuation` 路由及 `build_broad_valuation` import |
| `backend/app/core/constants.py:98-143` | 删除 `BROAD_INDEX_SNAPSHOT_DATE`、`BROAD_INDEX_SNAPSHOT`、`BROAD_ERP_SNAPSHOT`、`BROAD_SUMMARY`、`BROAD_KEY_NODES`、`BROAD_INDEX_SOURCES`；**保留 `BROAD_INDEX_MAP`**（采集任务仍在用） |
| `backend/scripts/export_demo_snapshot.py:78` | 删除 `market_bull_bear.json` 导出；新增新接口导出 |
| `frontend/public/demo/manifest.json` | 如需列出新快照，补充文件名 |
| `README.md:446` | 删除 `/market/bull-bear` 行；新增新接口 |
| `docs/V5-API-CONTRACT.md:1110` | 删除 bull-bear 行；新增接口契约 |
| `docs/wiki/02-backend-api.md:139,238,339` | 更新接口列表与模块说明 |
| `docs/wiki/05-engine.md:349,472` | 删除 `broad_valuation.py` 条目 |
| `docs/wiki/07-frontend.md:279` | 删除 `BroadValuation` 类型说明 |
| `docs/wiki/09-dependencies.md:243` | 删除“硬编码快照”风险条目（问题已消除） |

> **不要删除 `BROAD_INDEX_MAP`**：`backend/app/ingest/service.py:2956`、`backend/scripts/backfill_broad_indices.py:28` 仍在用它拉取 6 个宽基日线。只删除快照类常量。

#### P0 新增

| 文件 | 内容 |
|---|---|
| `frontend/src/components/rotation/RotationCompass.tsx` | 组合 `useMarketOverview` + `fetchCompassCrowding(undefined, { sector_type: 'index' })`；渲染 StateStrip + IndexValuationPanel + Methodology。注意：`frontend/src/api/compass.ts:303` 的 `sector_type` 联合类型当前只有 `all/industry/concept`，需补 `index` |
| `frontend/src/components/rotation/StateStrip.tsx` | 复用 `RegimeCard`/`ThermometerCard` 的展示逻辑（可抽取公共子组件） |
| `frontend/src/components/rotation/IndexValuationPanel.tsx` | 6 个宽基估值表；处理 `null`/空态 |
| `frontend/src/hooks/useRotationCompass.ts` | 组合两个 query；统一 loading/error |
| `frontend/src/types/rotation.ts` | 新模块类型 |

#### P0 验收

- `rg "BROAD_INDEX_SNAPSHOT|BROAD_ERP_SNAPSHOT|BROAD_SUMMARY|BROAD_KEY_NODES|2026-11-13|PE 9.14|44.09|6 个指数 1 年全为负"` 在 `backend/ frontend/` 无命中（排除历史文档）。
- 页面 05 显示“市场状态 × 指数估值”，每块有 `trade_date`。
- `/market/bull-bear` 返回 404（路由已删除）。
- 演示模式 `npm run build:demo` 通过，页面无报错。
- 后端 `pytest` 全绿（删除 `test_broad_valuation.py` 后无引用残留）。

### 6.3 P1：RRG + 宽度

> **实施状态（2026-12-02）**：RRG 已完成——`backend/app/engine/rrg.py`、`GET /api/v1/market/rotation/rrg`、`RrgPanel.tsx`、`types/rotation.ts`，含 7 项单元/路由测试；宽度接口未包含在本轮。

#### 后端

| 文件 | 内容 |
|---|---|
| `backend/app/engine/rrg.py` | 纯函数：`compute_rrg(series, benchmark, window, tail)`；`RRG_VERSION = 1` |
| `backend/app/engine/market_breadth.py` | 纯函数：`compute_breadth(...)`；MA 站上率、4% 突破/跌破、T2108、ERP 分位 |
| `backend/app/api/v1/market.py` | 新增 `GET /market/rotation/rrg`、`GET /market/breadth` |
| `backend/tests/test_rrg.py` | 合成序列：Leading/Weakening/Lagging/Improving 各一例；平盘序列；历史不足 |
| `backend/tests/test_market_breadth.py` | 边界：空数据、全停牌、MA 不足、ERP 样本不足 |

#### 前端

| 文件 | 内容 |
|---|---|
| `frontend/src/components/rotation/RrgPanel.tsx` | 四象限 + 尾巴 + 表格降级 |
| `frontend/src/components/rotation/BreadthKpis.tsx` | 宽度/ERP KPI |
| `frontend/src/hooks/useRrg.ts` / `useBreadth.ts` | 查询封装 |
| `frontend/src/types/rotation.ts` | `RrgSeries`、`BreadthPayload` |

#### 演示

- `backend/scripts/export_demo_snapshot.py` 增加 `/api/v1/market/rotation/rrg`、`/api/v1/market/breadth`。
- `frontend/src/api/demo.ts` 增加映射。
- `frontend/public/demo/market_rrg.json`、`market_breadth.json`。

### 6.4 P2：板块四相位

> **实施状态（2026-12-02）**：已完成——`engine/sector_rotation.py`、`engine/market_breadth.py`、`GET /market/rotation/sectors`、`GET /market/breadth`、`BreadthKpis.tsx`、`SectorRotationPanel.tsx`，含 14 项测试。市场宽度接口用 SQL 聚合替代全量行拉取，实测约 1.1s；板块轮动约 0.1s。

| 文件 | 内容 |
|---|---|
| `backend/app/engine/sector_rotation.py` | `compute_sector_rotation(...)`：区间收益、超额、σ、前后段、四相位、Top5-Bottom5 |
| `backend/app/api/v1/market.py` | `GET /market/rotation/sectors` |
| `backend/tests/test_sector_rotation.py` | 四相位、σ 边界、基准对齐、缺失数据 |
| `frontend/src/components/rotation/SectorRotationPanel.tsx` | Top/Bottom 6、相位标签、估值/拥挤度、跳转 |
| `frontend/src/hooks/useSectorRotation.ts` | 查询封装 |

### 6.5 P3：HMM 影子模型（可选，不阻塞上线）

- 新增 `backend/scripts/research/hmm_regime.py`；
- 依赖 `hmmlearn`（BSD-3）放在 `requirements-research.txt`，不进入生产镜像；
- 输出：状态序列、状态收益/波动、与 `market_regime_daily` 的一致率、换手、回撤；
- 只有在样本外显著优于规则型状态机时，才考虑进入生产；否则保留为研究结论。

---

## 7. 测试与验收

### 7.1 单元测试

| 模块 | 用例 |
|---|---|
| `rrg.py` | 构造 4 条单调序列，分别落在 4 个象限；`x/y` 在 100 附近的边界；窗口不足返回空 |
| `market_breadth.py` | 全涨/全跌/平盘；MA20 不足 20 日；ERP 历史 <250 日；停牌剔除 |
| `sector_rotation.py` | 四相位各一例；σ=2.9/3.0/6.0/6.1 的标签；基准缺失；板块样本不足 |
| `IndexValuationPanel` | `null` 显示“—”；空数组显示空态；6 个指数缺 1 个时仍渲染 |

### 7.2 API 契约测试

- `GET /market/rotation/rrg`：
  - 200：`series` 长度 = 标的数，`points` 长度 ≤ `tail`；
  - 历史不足：409 `DATA_NOT_READY`，带 `next_action`；
  - `benchmark` 不在允许列表：422。
- `GET /market/breadth`：
  - 200：字段齐全，`quality_warnings` 为数组；
  - `erp` 样本不足：`erp_percentile_750d=null`，不是 0。
- `GET /market/rotation/sectors`：
  - 200：`items` 按 `excess_20d` 降序；
  - 无数据：200 + `items=[]` + `empty_reason`。

### 7.3 前端验收

- 加载态：骨架屏，不闪白；
- 错误态：`ErrorState` + 重试；
- 空态：显示“数据准备中”，不显示假数字；
- 演示模式：`npm run build:demo` 后所有面板可用；
- 响应式：375px / 768px / 1440px 三档无横向滚动；
- 可访问性：四象限颜色不是唯一编码，附文字标签；表格有 `caption`。

### 7.4 一致性验收

- 05 的市场阶段/配置与盘后分析页 `MarketOverview` 完全一致（同接口同字段）；
- 05 的指数 PE/PB/股息率分位与仓位罗盘拥挤度页一致（同接口）；
- 05 的板块相位与板块详情页的 `rs_20d`、`composite_score` 不矛盾（同源表）。

### 7.5 性能验收

- 后端：`/market/rotation/*` P95 < 300ms（本地库，单日快照）；
- 前端：首屏 < 1s（缓存命中）；RRG 8 条 × 8 点，渲染 < 100ms；
- 查询：每个接口 ≤ 5 条 SQL；禁止 N+1。

---

## 8. 风险与回滚

| 风险 | 影响 | 缓解 |
|---|---|---|
| 删除 `/market/bull-bear` 是破坏性变更 | 演示导出、旧文档、测试引用 | 同一提交内更新所有引用；`rg` 全仓检查 |
| 指数估值快照未覆盖 6 个宽基 | 估值面板缺行 | 先用“可用 N/6”展示；补跑 `index_crowding` 任务 |
| RRG 公式存在多版本 | 不同页面结论不一致 | 固定 `RRG_VERSION=1` + 单测夹具；文档写明公式 |
| 板块数据滞后/成分 partial | 相位误判 | 显示 `as_of` 与 `is_partial`；样本不足不输出相位 |
| HMM 引入新依赖 | 生产镜像变大、维护成本 | 只放 `requirements-research.txt`，不进入生产 |
| 演示快照过期 | 演示站数字错误 | 演示数据标注 `generated_at`；与生产数据分离 |

**回滚策略**：

- P0 是前端替换 + 删除静态模块，回滚 = `git revert` 单个提交；
- 若需保留旧接口一个版本，可让 `/market/bull-bear` 返回 `410 Gone` + `replacement: /market/rotation/rrg`，但本项目为内部系统，建议直接删除，避免死代码；
- 新接口与旧接口无数据依赖，回滚不影响数据库。

---

## 9. 字段映射：旧 05 → 新模块

| 旧字段 | 旧来源 | 新字段/来源 | 说明 |
|---|---|---|---|
| `indices[].pe` | `BROAD_INDEX_SNAPSHOT` | `pe_median` / `pe_percentile`（`fact_sector_valuation_daily` index 行） | 从“绝对值”改为“分位” |
| `indices[].earnings_yield` | 同上 | `1 / pe_median` 或 `fact_market_daily.earnings_yield` | 市场级用后者 |
| `indices[].drawdown` | 同上 | 由 `market_indices` 动态计算 | 保留，但标注起算日 |
| `indices[].ytd` | 同上 | 由 `market_indices` 动态计算 | 保留 |
| `indices[].annualized` | 同上 | 由 `market_indices` 动态计算（标注起算日） | 保留 |
| `indices[].volatility` | 同上 | 由 `market_indices` 动态计算（20/60 日年化） | 保留 |
| `erp.erp` | `BROAD_ERP_SNAPSHOT` | `fact_market_daily.erp` | 动态 |
| `erp.percentile` | 同上 | `fact_market_daily.erp` 750 日滚动分位 | 动态 |
| `erp.dividend_premium` | 同上 | `fact_market_daily.bond_equity_gap` | 动态 |
| `summary.above_ma200` | `BROAD_SUMMARY` | `above_ma20_ratio` + 新增 `above_ma200` 计算 | 动态 |
| `summary.avg_drawdown` | 同上 | 由 `market_indices` 动态计算 | 动态 |
| `insights` | 硬编码 | 模板 + 数据 | 不再写死 |
| `key_nodes` | 硬编码 | 保留为“历史节点”静态事实 | 仅作背景，不参与判断 |
| `required_sentence` | 硬编码 | 删除 | 由数据生成 |

---

## 10. 结论

1. **05 的核心问题不是“做得不好看”，而是“数据不真实/不更新”**：它把一份 2026-11-13 的外部研究报告固化成了页面，并用硬编码文案替用户下结论。
2. **项目已经有能力做得更好**：市场状态、指数估值/拥挤度、板块评分/估值都已入库；不需要新数据源就能替换 05。
3. **开源项目没有可直接替换的整模块**，但有可复刻的公式与设计；推荐“内部数据 + RRG/四相位算法”的组合。
4. **执行顺序明确**：P0 先删静态、上动态估值/状态；P1 加 RRG；P2 加板块轮动；P3 再做 HMM 研究。
5. **验收标准明确**：无硬编码、可追溯、有新鲜度、有降级、有一致性测试。

按本方案执行后，`/index-compare` 的 05 将从“一次性研究报告”变成“每天可复用、可解释、可回滚的轮动罗盘”，并与盘后分析页、仓位罗盘形成一致的市场视图。
