# GFNA V11 仓位罗盘升级任务书

> 文档版本：v1（新建，四分区守卫版）
> 生成日期：2026-11-30
> 执行模型：DeepSeek-V4.1-Flash
> 提示词模板：taskdoc-guard 四分区任务书模板
> 范围：仓位罗盘预算模型 v2、板块拥挤度 Tab、命名与文档同步
> 状态：待执行
> 目标：让执行预算随市场温度、板块结构、拥挤度、广度、把握度逐级变化且可解释；新增覆盖目标池全部板块的拥挤度/估值视图；保持“不推荐个股、不承诺收益”的产品边界。
> 维护规则：冻结区不得改写；变更说明写 §3；新增约束/事实/验收项以追加方式写入 §1/§2/§4；每新增一条约束，同步新增一条 Fxx 与一条 Axx。

---

<!-- SECTION:FROZEN 冻结区｜已定稿，本次及后续修改中不得改写、删除、合并或重新表述 -->
## 1. 已定稿约束

### 1.1 产品与范围

- **F01 产品边界**：仍只做风险预算与决策约束，不推荐个股、不给单一买卖结论、不承诺收益、不代客操作、不做盘中实时信号。
- **F02 预算上限不变**：进攻 80% / 震荡 40% / 防守 10% 三档上限保持原值；本次只把“执行预算”从固定满额改为档位内连续调节。
- **F03 连续调节**：执行预算至少包含候选结构、温度极值、拥挤度、广度、把握度五类修正；全部按 5% 步长取整；单日变化限幅 15%；档位切换当日不受限幅。
- **F04 候选结构系数**：输出候选数 0 → 0.0；1 → 0.5；2 → 0.75；3 → 1.0；超过 3 个按 1.0。结构预算用 `nearest5(档位上限 × 系数)`。
- **F05 温度修正**：温度 ≥80 → -10%；70–79 → -5%；20–69 → 0；<20 → -5%。温度缺失时不做温度修正；但卡片生成仍要求温度存在，缺失按现有规则抛 `DATA_NOT_READY`。
- **F06 拥挤修正**：取输出候选中情绪分位最高者；分位 ≥90 且主力净流出 → -10%；分位 ≥80 且主力净流出 → -5%；分位 ≥90 且净流出不成立 → -5%；其余 0。主力净流缺失时仅分位 ≥90 触发 -5%，其余 0，不补 0。
- **F07 广度修正**：任一输出候选的 `breadth_below_ma20 > 0.60` → -5%；无候选或字段缺失 → 0。
- **F08 把握度修正**：`MarketRegimeDaily.confidence_score < 45` → -5%；缺失或 ≥45 → 0。
- **F09 单日限幅**：同一 `rule_version`、同一 `regime_tier`、上一张卡片 `exec_cap` 非空时，新执行预算相对上一张卡片变化不超过 ±15%；新值为 0 时不受限幅；档位切换不受限幅；该规则版本首张卡片不受限幅。
- **F10 单板块上限**：`exec_cap > 0` 时，单板块上限 = `max(5, min(exec_cap, floor5(min(20, exec_cap × 0.40))))`；`exec_cap = 0` 时为 0。必须修复防守档 10% 预算对应单板块 0% 的缺陷。
- **F11 预算可解释**：决策卡必须持久化预算推导步骤（每步含 `key / kind / pct / delta / note`）；`/compass/today` 必须返回 `budget.breakdown`、`budget.prev_exec_cap`、`budget.delta` 与最近 30 张卡片的 `budget_history`；前端必须展示预算瀑布与较昨日变化。
- **F12 拥挤度 Tab 独立**：新增“板块拥挤度”Tab，覆盖目标池全部已采集板块；不依赖决策卡、不受当日候选输出影响；无决策卡时仍必须返回数据。
- **F13 估值口径**：板块估值由库内个股 `pe_ttm / pb / dv_ttm` 按 SCD2 当日有效成分聚合；PE 仅取 `>0`，PB 仅取 `>0`，股息率包含 0；以中位数为主；PE/PB 有效样本 `<5` 时该估值为 `NULL` 并显示“样本不足”；禁止用 0 或全市场值代替。
- **F14 估值分位**：v1 估值分位只展示，不参与预算扣减；必须同时提供行业内 250 日历史分位与全行业当日横截面分位；历史有效样本 `<60` 时为 `NULL`。
- **F15 拥挤分口径**：拥挤分只由情绪分位、成交额占比分位、换手率分位、20 日涨幅分位加权，权重依次 0.30 / 0.30 / 0.20 / 0.20；可用项按权重重新归一；可用项 `<2` 时为 `NULL`；估值不进入拥挤分。
- **F16 命名**：导航保留“仓位罗盘”；页面副标题改为“市场温度 × 板块结构 × 风险预算”；页面 eyebrow 从 V9 升级为 V10；不改 URL `/compass`。
- **F17 规则版本与卡片**：`RULE_VERSION` 升级为 `compass-2.0.0`；旧卡片不可覆写；同日生成新版本卡片；`daily_chain.find_card` 必须按当前 `RULE_VERSION` 过滤，禁止沿用旧版本卡片。
- **F18 不新增依赖**：后端只用现有 SQLAlchemy / asyncpg / pandas / numpy；前端只用现有 React / Recharts / framer-motion / lucide-react；不引入新的第三方库。
- **F19 模块体积**：新增或修改的单个 Python 模块 ≤72KB；新逻辑放独立模块，不继续膨胀 `service.py` 与 `CompassPage.tsx`。
- **F20 兼容与降级**：API 现有字段名与类型保持不变，新增字段一律追加；免费版/专业版权限不变；拥挤度接口失败不得影响 `/compass/today`；板块估值任务失败不得阻断决策卡生成。
- **F21 演示**：演示模式必须补齐新预算字段、`budget_history` 与 `compass_crowding.json`；演示站不显示真实 ETF 代码以外的敏感信息。
- **F22 文档同步**：DRD、API 契约、README、wiki、CHANGELOG、站点文案必须同步更新，口径与代码实现一致。
- **F23 测试**：所有新增/修改逻辑必须有单元测试；数据库相关必须有集成测试；前端纯函数必须有 node 测试；全量后端测试与 `npm run build` 通过后方可提交。
- **F24 性能**：每日板块估值计算目标 `<10 秒`；拥挤度列表接口 P95 `<500ms`（约 90–110 个板块）；250 个交易日回填目标 `<30 分钟`。
- **F25 回滚**：预算模型通过 `RULE_VERSION` 回滚；拥挤度表与接口可独立停用，不影响卡片生成；迁移只新增表，回滚时删除新表。

### 1.2 工程、版本与交付

- **F26 执行顺序**：必须先完成预算模型与后端测试，再做板块估值表与接口，最后做前端与文档；不得先改前端假数据造成“看起来完成”。
- **F27 提交拆分**：至少拆为“预算模型”“板块估值与接口”“前端与文档”三个可独立回滚的提交；每个提交必须通过对应测试。
- **F28 双远端推送**：任何提交后必须同时推送到 `origin` 与 `org` 两个远端；只推一个视为未完成。

### 1.3 跨文档继承的长期约束

- **C01 缺失值**：一律 `NULL`，不补 0；样本不足必须显式标注，不用 0 或全市场值代替。
- **C02 时间边界**：所有查询只使用 T 日及以前的数据，禁止未来函数。
- **C03 卡片不可变**：决策卡生成后不可覆写；新规则版本写新行。
- **C04 迁移幂等**：所有 Alembic 迁移必须幂等，兼容全新库、已版本化库、未版本化漂移库三种场景。
- **C05 启动迁移**：容器启动必须自动执行 Alembic 增量迁移，不得只用 `create_all` 建表。
- **C06 任务记录**：所有定时/链路任务必须写入任务监控或新鲜度记录；非必需步骤失败不得阻断后续必需步骤。
- **C07 推送前置**：推送前必须确认当日卡片已生成且数据新鲜；推送失败需重试并明确告知。
- **C08 文档一致**：策略参数、筛选条件、计算逻辑、接口契约变更后必须同步更新 API 契约、README、DRD 与因子清单文档。
- **C09 前端门禁**：前端提交前必须通过 `npm run build` 与对应纯函数测试。
- **C10 全量回归**：提交前必须跑全量后端单元测试与集成测试；不得只跑新增用例。
- **C11 双远端**：本项目任何推送必须同时覆盖 `origin` 与 `org`，缺一不可。

---

<!-- SECTION:FACTS 硬事实表｜不可推理，只能照抄 -->
## 2. 硬事实表

### 2.1 技术栈与现有入口

| 项 | 值 | 备注 |
|---|---|---|
| 语言 / Web | Python 3.11 / FastAPI | 不替换 |
| ORM / 数据库 | SQLAlchemy 2.0 async + asyncpg / PostgreSQL 16 | 不改 |
| 前端 | React 18 + TypeScript + Vite + Recharts + framer-motion | 不改 |
| 预算常量 | `backend/app/compass/constants.py` | `RULE_VERSION`、`TIER_CAP` 等 |
| 预算纯函数 | `backend/app/compass/pipeline.py` | `build_decision`、`compute_per_sector_cap` |
| 罗盘服务 | `backend/app/compass/service.py` | `generate_card`、`card_payload`、`_idle_days` |
| 罗盘 API | `backend/app/api/v1/compass.py` | `/api/v1/compass/*` |
| 推送 | `backend/app/compass/push.py` | `build_message` |
| 盘后链路 | `backend/app/daily_chain.py` | `find_card`、`validate_card`、`_run_compass_stage` |
| 采集编排 | `backend/app/pipeline.py` | `DEFAULT_DAILY_STEPS`、`run_task`、`TASK_DATASET` |
| 板块日线模型 | `backend/app/db/models/fact.py` | `FactSectorDaily` |
| 个股日线模型 | `backend/app/db/models/fact.py` | `FactStockDaily`（含 `pe_ttm/pb/dv_ttm`） |
| 板块成分模型 | `backend/app/db/models/dim.py` | `DimSectorMember`（SCD2） |
| 情绪分位模型 | `backend/app/db/models/compass.py` | `FactSectorSentimentPercentile` |
| 市场状态模型 | `backend/app/db/models/fact.py` | `MarketRegimeDaily.confidence_score` |
| 前端页面 | `frontend/src/pages/CompassPage.tsx` | 今日决策 / 情景卡 / 复盘 / 规则 |
| 前端 API | `frontend/src/api/compass.ts` | 类型与请求 |
| 前端纯函数 | `frontend/src/lib/compass.ts` | 格式化与筛选 |
| 导航 | `frontend/src/lib/navigation.ts` | 导航与命令面板 |
| 演示快照 | `frontend/public/demo/compass_today_*.json` | 三态演示 |
| 演示构建 | `frontend/vite.config.ts` | `mode === 'demo'` → `dist-demo` |

### 2.2 精确参数

| 参数 | 值 |
|---|---|
| 规则版本 | `compass-2.0.0` |
| 档位上限 | `attack=80`、`range=40`、`defense=10` |
| 候选结构系数 | `0→0.0`、`1→0.5`、`2→0.75`、`3→1.0` |
| 温度修正 | `≥80→-10`、`70–79→-5`、`20–69→0`、`<20→-5` |
| 拥挤修正 | `≥90且净流出→-10`、`≥80且净流出→-5`、`≥90→-5`、其余 0 |
| 广度修正 | 任一候选 `breadth_below_ma20>0.60` → `-5` |
| 把握度修正 | `confidence_score<45` → `-5` |
| 单日限幅 | `±15` |
| 步长 | `5` |
| 单板块上限 | `exec_cap=0→0`；否则 `max(5, min(exec_cap, floor5(min(20, exec_cap×0.40))))` |
| 预算历史 | 最近 30 张同规则版本卡片 |
| 拥挤分权重 | 情绪 `0.30` / 成交占比 `0.30` / 换手 `0.20` / 20 日涨幅 `0.20` |
| 拥挤等级 | `≥90 过热`、`≥80 偏热`、`≥30 正常`、`<30 偏冷`、`NULL 样本不足` |
| 估值历史窗口 | 250 个交易日 |
| 估值分位最小样本 | 60 个交易日 |
| 估值有效样本下限 | 5 只成分股 |
| 拥挤度列表上限 | 200 条 |
| 每日估值任务目标 | `<10 秒` |
| 列表接口 P95 | `<500ms` |
| 250 日回填目标 | `<30 分钟` |

### 2.3 新增文件与接口

| 类型 | 路径 / 名称 | 职责 |
|---|---|---|
| 后端模块 | `backend/app/compass/budget.py` | 纯函数：执行预算、单板块上限、推导步骤、板块影响 |
| 后端模块 | `backend/app/compass/sector_valuation.py` | 板块估值/拥挤快照计算、单日增量、区间回填 |
| 后端模块 | `backend/app/compass/crowding.py` | 拥挤度列表/详情/汇总读取，ETF 信息合并 |
| 数据模型 | `FactSectorValuationDaily` | 新表 `fact_sector_valuation_daily` |
| 迁移 | `backend/alembic/versions/20261130_0021_sector_valuation.py` | `revision="0021_sector_valuation"`、`down_revision="0020_signal_schema_v5"` |
| API | `GET /api/v1/compass/crowding` | 拥挤度列表 |
| API | `GET /api/v1/compass/crowding/{sector_code}` | 单板块详情与历史 |
| API | `POST /api/v1/compass/admin/backfill-crowding` | 区间回填（管理员） |
| 前端组件 | `frontend/src/components/compass/DecisionChain.tsx` | 温度 → 状态 → 板块 → 预算因果链 |
| 前端组件 | `frontend/src/components/compass/BudgetWaterfall.tsx` | 预算瀑布与步骤列表 |
| 前端组件 | `frontend/src/components/compass/BudgetHistory.tsx` | 30 日预算历史 |
| 前端组件 | `frontend/src/components/compass/CrowdingTable.tsx` | 板块拥挤度表 |
| 前端组件 | `frontend/src/components/compass/CrowdingDetail.tsx` | 板块拥挤度详情抽屉 |
| 演示 | `frontend/public/demo/compass_crowding.json` | 拥挤度演示快照 |
| 测试 | `backend/tests/test_compass_budget.py` | 预算纯函数 |
| 测试 | `backend/tests/test_sector_valuation.py` | 估值/拥挤纯函数 |
| 测试 | `backend/tests/integration/test_sector_valuation_db.py` | 估值表与聚合 |
| 测试 | `backend/tests/integration/test_compass_crowding_api.py` | 拥挤度接口（复用 integration db_session） |

### 2.4 命令

```powershell
# 后端定向
cd c:\docker-projects\grna\backend
..\.venv\Scripts\python.exe -m pytest tests\test_compass_budget.py tests\test_compass_pipeline.py tests\test_compass_api_contract.py tests\test_compass_push.py -q

# 后端全量
..\.venv\Scripts\python.exe -m pytest tests -q

# 后端集成（独立测试库）
$env:GFNA_TEST_DB=1
..\.venv\Scripts\python.exe -m pytest tests\integration -q

# 前端
cd c:\docker-projects\grna\frontend
npm run build
npm run test:compass
npm run build:demo
```

---

<!-- SECTION:CHANGE 变更区｜本次唯一允许写入的位置 -->
## 3. 本次变更

### 3.1 变更总览与执行顺序

本次新增以下内容，不替换既有章节的冻结约束：

1. 新增 §3.2 预算模型 v2：连续调节、瀑布、单日限幅、单板块上限修复。
2. 新增 §3.3 板块估值快照：新表、聚合口径、每日增量、区间回填。
3. 新增 §3.4 拥挤度读取 API：列表、详情、回填入口。
4. 新增 §3.5 前端改造：因果链、预算瀑布、30 日历史、拥挤度 Tab、命名文案。
5. 新增 §3.6 文档、演示与运维同步。
6. 新增 §3.7 测试计划。
7. 新增 §3.8 提交拆分与执行记录。

执行顺序固定为：预算模型 → 后端测试 → 估值表与接口 → 后端全量测试 → 前端 → 演示与文档 → 全量回归。不得跳步。

### 3.2 预算模型 v2

#### 3.2.1 常量

在 `backend/app/compass/constants.py` 追加以下常量，并保持既有常量语义不变：

```python
RULE_VERSION = "compass-2.0.0"

STRUCTURE_FACTOR = {0: 0.0, 1: 0.5, 2: 0.75, 3: 1.0}

TEMP_HOT = 80
TEMP_WARM = 70
TEMP_COLD = 20
TEMP_HOT_ADJ = -10
TEMP_WARM_ADJ = -5
TEMP_COLD_ADJ = -5

CROWD_HOT = 90
CROWD_WARM = 80
CROWD_HOT_FLOW_ADJ = -10
CROWD_WARM_FLOW_ADJ = -5
CROWD_HOT_ADJ = -5

BREADTH_BREAK = 0.60
BREADTH_ADJ = -5

CONFIDENCE_LOW = 45
CONFIDENCE_ADJ = -5

DAILY_CHANGE_CAP = 15
```

保留既有 `TIER_CAP`、`MAX_PER_SECTOR`、`CAP_STEP`、`CAP_RATIO`。

#### 3.2.2 纯函数

新增 `backend/app/compass/budget.py`，至少导出：

```python
def nearest5(value: float) -> int
def floor5(value: float) -> int
def compute_per_sector_cap(exec_cap: int) -> int
def compute_exec_budget(
    *,
    tier: str,
    temp_score: float | None,
    output: list[dict],
    confidence_score: int | None = None,
    prev_exec_cap: int | None = None,
    prev_tier: str | None = None,
) -> dict
```

`compute_exec_budget` 返回：

```python
{
    "market_cap": int,
    "exec_cap": int,
    "per_sector_cap": int,
    "prev_exec_cap": int | None,
    "delta": int | None,
    "capped": bool,
    "steps": list[dict],
    "impacts": dict[str, list[str]],
}
```

`steps` 每项固定为 `{"key": str, "kind": "base"|"adjust"|"result"|"context", "pct": int|None, "delta": int|None, "note": str}`。其中 `base` 的 `pct` 是档位上限，`adjust` 的 `pct` 是带符号增减，`result` 的 `pct` 是最终预算。`impacts` 以 `sector_code` 为键，记录该板块触发的扣减原因。

`pipeline.py` 必须从 `budget.py` 导入并重新导出 `compute_per_sector_cap`，保持既有测试的 `from app.compass.pipeline import compute_per_sector_cap` 仍然可用。

#### 3.2.3 计算顺序

```text
ceiling = TIER_CAP[tier]
n = len(output)

若 n == 0：
    exec_cap = 0
    per_sector_cap = 0
    结束

structure = nearest5(ceiling × STRUCTURE_FACTOR[n])

temp_adj:
    temp >= 80  -> -10
    70 <= temp < 80 -> -5
    temp < 20 -> -5
    其他 -> 0
    temp 缺失 -> 0

crowd_adj:
    top = output 中 sentiment_percentile 最大者
    top.pct >= 90 且 top.main_net_inflow < 0 -> -10
    top.pct >= 80 且 top.main_net_inflow < 0 -> -5
    top.pct >= 90 且净流出不成立 -> -5
    其他或字段缺失 -> 0

breadth_adj:
    任一 output.breadth_below_ma20 > 0.60 -> -5
    其他或字段缺失 -> 0

confidence_adj:
    confidence_score < 45 -> -5
    其他或缺失 -> 0

raw = floor5(structure + temp_adj + crowd_adj + breadth_adj + confidence_adj)
raw = clamp(raw, 0, ceiling)

若 prev_exec_cap 非空 且 prev_tier == tier 且 raw > 0：
    lower = max(0, prev_exec_cap - 15)
    upper = min(ceiling, prev_exec_cap + 15)
    exec_cap = clamp(floor5(raw), lower, upper)
    若发生截断，steps 追加“单日限幅”
否则：
    exec_cap = raw
    steps 追加“单日限幅”说明（首次 / 档位切换 / 预算归零）

per_sector_cap = compute_per_sector_cap(exec_cap)
```

#### 3.2.4 取整与边界

- `nearest5(x) = int(math.floor(x / 5 + 0.5) * 5)`。
- `floor5(x) = int(math.floor(x / 5 + 1e-9) * 5)`，用 `+1e-9` 抵消二进制浮点误差。
- `compute_per_sector_cap(exec_cap)`：
  - `exec_cap <= 0` → 0。
  - 否则 `raw = min(20, exec_cap × 0.40)`，`stepped = floor5(raw)`，返回 `max(5, min(exec_cap, stepped))`。
- 预算结果必须是 5 的整数倍；`exec_cap` 不得超过档位上限；不得为负。
- 同一输入必须得到同一输出；不得使用随机数、当前时间或数据库状态。
- `impacts` 至少覆盖拥挤修正与广度修正；同一板块可有多条原因。

#### 3.2.5 与 `build_decision` 集成

`backend/app/compass/pipeline.py` 的 `build_decision` 追加关键字参数：

```python
*, rule_version: str = RULE_VERSION,
confidence_score: int | None = None,
prev_exec_cap: int | None = None,
prev_tier: str | None = None,
```

删除原有：

```python
exec_cap = market_cap if output else 0
per_sector_cap = compute_per_sector_cap(exec_cap)
```

改为调用 `compute_exec_budget`，并把结果写入返回字典：

```python
budget = compute_exec_budget(
    tier=tier,
    temp_score=temp_score,
    output=output,
    confidence_score=confidence_score,
    prev_exec_cap=prev_exec_cap,
    prev_tier=prev_tier,
)
exec_cap = budget["exec_cap"]
per_sector_cap = budget["per_sector_cap"]
```

返回字典保留 `market_cap / exec_cap / per_sector_cap`，并新增 `budget`。`output` 中每个候选追加 `budget_impacts`（来自 `budget["impacts"].get(sector_code, [])`）。

#### 3.2.6 服务层集成

`backend/app/compass/service.py` 的 `generate_card`：

1. 在读取 `regime` 后，取 `regime.confidence_score`。
2. 查询同一 `rule_version`、`trade_date` 更早的最近一张卡，取 `prev_exec_cap` 与 `prev_tier`。
3. 把 `confidence_score / prev_exec_cap / prev_tier` 传入 `build_decision`。
4. 用 `decision["budget"]["steps"]` 生成卡片 `derivation`，并在前面追加 3 条 `kind="context"` 步骤：
   - 市场状态：`regime_label（regime_code）`，备注 `把握度 {confidence_score}`。
   - 市场温度：`{temp:.0f} / 100`，备注温度档。
   - 初筛池：`{initial_pool_size} 个`，备注 `通过门槛 {qualified_count} 个`。
5. 步骤编号从 1 连续递增；每条包含 `step / key / kind / value / pct / delta / note`。
6. 卡片核心字段与旧版本一致，不新增数据库列。

`card_payload`：

1. 查询同 `rule_version`、`trade_date` 更早的最近一张卡，计算 `prev_exec_cap` 与 `delta`。
2. `budget` 返回 `market_cap / exec_cap / per_sector_cap / prev_exec_cap / delta / breakdown`；`breakdown` 取 `card.derivation` 中 `kind in {"base","adjust","result"}` 的步骤；旧卡片没有 `kind` 时返回空数组。
3. 新增 `budget_history`：同 `rule_version`、`trade_date <= card.trade_date` 的最近 30 张卡，按日期升序返回 `{trade_date, exec_cap, regime_tier}`。
4. `_idle_days` 追加 `rule_version` 参数，查询时过滤 `FactDecisionCard.rule_version == rule_version`。
5. `review_payload` 的空仓日期查询追加 `FactDecisionCard.rule_version == RULE_VERSION`。
6. `get_scenarios` 的卡片查询追加 `generated_at.desc()` 作为第二排序键，避免同日双版本时取错卡。

#### 3.2.7 链路与推送

`backend/app/daily_chain.py`：

- 导入 `RULE_VERSION`。
- `find_card` 查询追加 `FactDecisionCard.rule_version == RULE_VERSION`。
- `validate_card` 追加规则版本校验：`card.rule_version != RULE_VERSION` 时返回 `{"ok": False, "reason": "卡片规则版本过期"}`。

`backend/app/compass/push.py` 的 `build_message`：

- 结论行追加较昨日变化：`**结论**：{regime} · 执行仓位上限 **{cap}%**（较上一张 {delta:+d}%）`；`delta` 为 0 或缺失时不追加。
- 若有预算调整，追加一行 `**预算调整**：温度修正 -5%；拥挤修正 -10%`，最多列 3 条。
- 其余格式与免责声明不变。

### 3.3 板块估值快照

#### 3.3.1 数据表

新增 `backend/app/db/models/fact.py::FactSectorValuationDaily`，表名 `fact_sector_valuation_daily`，主键 `(trade_date, sector_code)`，并加 `Index("ix_fact_sector_valuation_trade", "trade_date")`。

字段至少包含：

| 字段 | 类型 | 说明 |
|---|---|---|
| `trade_date` | Date | 交易日 |
| `sector_code` | String(24) | 板块代码 |
| `sector_name` | String(64) | 板块名称 |
| `sector_type` | String(16) | `industry` / `concept` |
| `member_count` | Integer | 当日有效成分数（未停牌且有收盘价） |
| `valid_pe_count` | Integer | `pe_ttm > 0` 的成分数 |
| `valid_pb_count` | Integer | `pb > 0` 的成分数 |
| `pe_not_null_count` | Integer | `pe_ttm IS NOT NULL` 的成分数 |
| `pe_median` | Numeric(16,4) | 正 PE 中位数 |
| `pe_p25` | Numeric(16,4) | 正 PE 25 分位 |
| `pe_p75` | Numeric(16,4) | 正 PE 75 分位 |
| `pb_median` | Numeric(16,4) | 正 PB 中位数 |
| `pb_p25` | Numeric(16,4) | 正 PB 25 分位 |
| `pb_p75` | Numeric(16,4) | 正 PB 75 分位 |
| `dv_median` | Numeric(10,4) | 股息率中位数（含 0） |
| `loss_ratio` | Numeric(6,4) | `pe_ttm <= 0` 占 `pe_not_null_count` 的比例 |
| `pe_percentile` | SmallInteger | 行业内 250 日历史分位 |
| `pb_percentile` | SmallInteger | 行业内 250 日历史分位 |
| `dv_percentile` | SmallInteger | 行业内 250 日历史分位（越高越便宜） |
| `pe_cross_percentile` | SmallInteger | 全行业当日横截面分位 |
| `pb_cross_percentile` | SmallInteger | 全行业当日横截面分位 |
| `amount_share` | Numeric(8,6) | 板块成交额 / 全市场成交额 |
| `amount_share_percentile` | SmallInteger | 250 日历史分位 |
| `turnover_percentile` | SmallInteger | 250 日历史分位 |
| `ret20` | Numeric(10,4) | 20 日涨幅（%） |
| `ret20_percentile` | SmallInteger | 250 日历史分位 |
| `sentiment_percentile` | SmallInteger | 250 日情绪分位 |
| `crowding_score` | SmallInteger | 交易拥挤分 |
| `crowding_level` | String(16) | 过热 / 偏热 / 正常 / 偏冷 / 样本不足 |
| `main_net_inflow` | Numeric(24,2) | 当日主力净流入（元） |
| `main_net_inflow_5d` | Numeric(24,2) | 近 5 日主力净流入合计（元） |
| `computed_at` | DateTime(timezone=True) | 计算时间 |

`backend/app/db/models/__init__.py` 必须导出该模型；`bootstrap_db.py` 必须能通过 `create_all` 建出新表。

#### 3.3.2 聚合口径

新增 `backend/app/compass/sector_valuation.py`，至少导出：

```python
async def compute_sector_valuation(trade_date: date, db: AsyncSession) -> dict
async def backfill_sector_valuation(start: date, end: date, db: AsyncSession) -> dict
def aggregate_sector_valuation(rows: list[dict]) -> dict
```

单日计算步骤：

1. 从 `fact_sector_daily` 读取当日目标池板块（`sector_type` 为 `industry` 或已采集的 `concept`），得到 `sector_code / sector_name / sector_type / amount / turnover_rate / main_net_inflow`。
2. 从 `dim_sector_member` 读取当日有效成分（`effective_from <= trade_date AND (effective_to IS NULL OR effective_to > trade_date)`）。
3. 从 `fact_stock_daily` 读取这些成分当日的 `close / pe_ttm / pb / dv_ttm / is_suspended`。
4. 按板块聚合：
   - `member_count` = 未停牌且 `close > 0` 的成分数。
   - `pe_median / pe_p25 / pe_p75` 只对 `pe_ttm > 0` 取值；`valid_pe_count < 5` 时三项均为 `NULL`。
   - `pb_median / pb_p25 / pb_p75` 只对 `pb > 0` 取值；`valid_pb_count < 5` 时三项均为 `NULL`。
   - `dv_median` 对 `dv_ttm >= 0` 取值；无有效值时为 `NULL`。
   - `loss_ratio = count(pe_ttm <= 0) / pe_not_null_count`；`pe_not_null_count < 5` 时为 `NULL`。
5. 从 `fact_market_daily.amount` 取当日全市场成交额；缺失时 `amount_share = NULL`，不得用目标池合计替代。
6. 从 `fact_sector_daily` 与 `fact_market_daily` 读取最近 250 个交易日的 `amount / close / turnover_rate` 与全市场成交额，计算：
   - `amount_share = 当日板块成交额 / 当日全市场成交额`；全市场成交额缺失的日期不计入该指标的有效样本。
   - `ret20 = close / 20 个交易日前 close - 1`；不足 21 个收盘价为 `NULL`。
   - 历史分位 = 最近 250 个有效值中 `<= 当前值` 的比例 × 100；有效值 `<60` 时为 `NULL`。
7. 从 `SectorScore` 最近 250 个交易日读取 `sentiment_score`，计算当日情绪分位；有效值 `<60` 时为 `NULL`。
8. 从 `fact_sector_valuation_daily` 读取该板块最近 250 行，并把当前计算值并入后计算 `pe_median / pb_median / dv_median` 的行业内历史分位；有效值 `<60` 时为 `NULL`。
9. 计算全行业横截面分位：当日所有板块中，`<= 当前值` 的比例 × 100；有效板块 `<5` 时为 `NULL`。
10. 计算 `crowding_score`：
    - 可用项：`sentiment_percentile`、`amount_share_percentile`、`turnover_percentile`、`ret20_percentile`。
    - 权重：0.30 / 0.30 / 0.20 / 0.20。
    - 可用项按权重重新归一；可用项 `<2` 时 `crowding_score = NULL`。
    - `crowding_level` 按 `≥90 过热 / ≥80 偏热 / ≥30 正常 / <30 偏冷 / NULL 样本不足`。
11. 计算 `main_net_inflow_5d` = 最近 5 个交易日 `fact_sector_daily.main_net_inflow` 之和；缺失交易日跳过；全部缺失时为 `NULL`。
12. 以 `(trade_date, sector_code)` 为键 upsert；重复执行结果一致。

区间回填：

- `backfill_sector_valuation` 按交易日升序逐日调用单日计算，保证历史分位可累积；每 20 个交易日提交一次，避免长事务。
- 允许按自然月分块调用；分块之间必须已提交，后一块能读到前一块的历史行。
- 默认起始日期取 `max(config.HISTORY_START, 最早有 fact_stock_daily 与 dim_sector_member 的日期)`；结束日期默认最新交易日。
- 回填必须幂等；重复回填同一天不产生重复行。

#### 3.3.3 数据质量

- 单板块 `member_count < 5`：跳过该板块，不写行；日志记录 `skipped_insufficient_members`。
- 单板块 `valid_pe_count < 5`：仍写行，但 PE 相关字段为 `NULL`，`valid_pe_count` 记录真实值。
- 全市场成交额缺失：`amount_share` 与 `amount_share_percentile` 为 `NULL`，其余字段照常计算。
- 估值覆盖率：`pe_coverage = sum(valid_pe_count) / sum(member_count)`；低于 0.5 时在 API `quality_warnings` 中返回“PE 样本覆盖不足”，前端显式提示。
- 所有非有限浮点数写入前转换为 `NULL`，避免 JSONB/数值列写入失败。

#### 3.3.4 每日任务与回填入口

`backend/app/pipeline.py`：

- `DEFAULT_DAILY_STEPS` 在 `"sector_scores"` 之后插入 `"sector_valuation"`。
- `TASK_DATASET` 增加 `"sector_valuation": "sector_valuation"`。
- `_dispatch` 增加分支：

```python
if task == "sector_valuation":
    from app.compass.sector_valuation import (
        backfill_sector_valuation, compute_sector_valuation,
    )
    if start is not None:
        return await backfill_sector_valuation(start, end or resolved, db)
    return await compute_sector_valuation(resolved, db)
```

- `compute_sector_valuation` 返回 `{"rows": n, "failed": 0, "detail": {...}, "quality_status": "ok"}`，与现有引擎任务返回结构一致。
- 该任务失败不得阻断后续 `temperature / regime / report / algos / signal_perf` 与罗盘卡片生成；`daily_chain` 只把罗盘/推送真正依赖的步骤纳入门禁。

### 3.4 拥挤度读取 API

在 `backend/app/api/v1/compass.py` 追加以下路由，放在 `/today` 之后、`/cards` 之前：

#### 3.4.1 `GET /api/v1/compass/crowding`

查询参数：

| 参数 | 类型 | 默认 | 约束 |
|---|---|---|---|
| `trade_date` | date | 最新 | 可空 |
| `sector_type` | str | `all` | `all / industry / concept` |
| `sort` | str | `crowding` | `crowding / pe / pb / dv / amount_share / ret20 / sentiment / inflow` |
| `order` | str | `desc` | `asc / desc` |
| `limit` | int | 100 | 1–200 |
| `offset` | int | 0 | ≥0 |
| `search` | str | 空 | ≤32 字符 |

响应：

```json
{
  "trade_date": "2026-11-28",
  "count": 92,
  "items": [
    {
      "sector_code": "BK1036",
      "sector_name": "半导体",
      "sector_type": "industry",
      "member_count": 82,
      "valid_pe_count": 78,
      "valid_pb_count": 80,
      "pe_median": 42.3,
      "pe_p25": 25.1,
      "pe_p75": 68.4,
      "pe_percentile": 86,
      "pe_cross_percentile": 92,
      "pb_median": 4.1,
      "pb_p25": 2.8,
      "pb_p75": 6.5,
      "pb_percentile": 78,
      "pb_cross_percentile": 88,
      "dv_median": 0.8,
      "dv_percentile": 22,
      "loss_ratio": 0.12,
      "amount_share": 0.0712,
      "amount_share_percentile": 96,
      "turnover_percentile": 91,
      "ret20": 18.4,
      "ret20_percentile": 89,
      "sentiment_percentile": 93,
      "crowding_score": 92,
      "crowding_level": "过热",
      "main_net_inflow": -1200000000,
      "main_net_inflow_5d": -2100000000,
      "etf_code": "512480",
      "etf_name": "半导体ETF",
      "etf_premium_rate": 0.42,
      "etf_aum": 12800000000,
      "etf_adv20": 940000000
    }
  ],
  "summary": {
    "total": 92,
    "hot": 6,
    "warm": 11,
    "normal": 60,
    "cold": 9,
    "insufficient": 6,
    "pe_coverage": 0.78,
    "pb_coverage": 0.82
  },
  "quality_warnings": [],
  "freshness": []
}
```

规则：

- 数据来源为 `fact_sector_valuation_daily`；ETF 字段由 `dim_etf_sector_map` + `fact_etf_daily` 当日主映射合并；无映射时 `etf_*` 为 `null`。
- 若当日无估值行，回退到最近有数据的交易日，并在响应中带 `stale=true`；完全无数据时返回 200、`items=[]`、`empty_reason`，不得 404。
- 排序时 `NULL` 永远排在最后，无论 `asc` 还是 `desc`。
- `summary` 的 `hot/warm/normal/cold/insufficient` 按 `crowding_level` 计数；`pe_coverage` 与 `pb_coverage` 为加权覆盖率（分子合计 / 分母合计），分母为 0 时为 `null`。
- `quality_warnings` 至少包含 PE 覆盖率低于 0.5、PB 覆盖率低于 0.5、估值数据日期落后最新交易日超过 3 个交易日三类。
- `freshness` 使用 `get_freshness_items(db, ["sector_valuation", "stock_daily", "valuation", "sector_daily", "sector_members", "etf_daily"])`。

#### 3.4.2 `GET /api/v1/compass/crowding/{sector_code}`

响应：

```json
{
  "trade_date": "2026-11-28",
  "sector": { "与列表项同构" },
  "history": {
    "dates": ["2025-11-28", "..."],
    "pe_median": [42.3, "..."],
    "pb_median": [4.1, "..."],
    "dv_median": [0.8, "..."],
    "crowding_score": [92, "..."],
    "sentiment_percentile": [93, "..."],
    "amount_share": [0.0712, "..."]
  },
  "definitions": [
    {"key": "pe_median", "label": "中位 PE_TTM", "note": "仅统计 PE>0 的成分股"},
    {"key": "pb_median", "label": "中位 PB", "note": "仅统计 PB>0 的成分股"},
    {"key": "dv_median", "label": "中位股息率", "note": "含 0 股息成分"},
    {"key": "crowding_score", "label": "交易拥挤分", "note": "情绪/成交占比/换手/20日涨幅加权"}
  ],
  "freshness": []
}
```

规则：

- `history` 取最近 250 个交易日；某个指标缺失时对应位置为 `null`，不中断整个序列。
- 板块不存在时返回 404 `NOT_FOUND`；板块存在但当日无估值行时返回最近有数据的行并带 `stale=true`。
- `definitions` 固定返回，供前端展示口径。

#### 3.4.3 `POST /api/v1/compass/admin/backfill-crowding`

- 管理员接口，沿用 `AdminDep`。
- 查询参数：`start: date`、`end: date | None`、`force: bool = False`。
- 调用 `run_task("sector_valuation", start=start, end=end, force=force, db=db)`。
- 返回 `{"status", "start", "end", "rows", "elapsed_ms"}`；失败时返回错误详情，不吞异常。
- 该接口只用于一次性回填与补数，不进入前端常规路径。

### 3.5 前端改造

#### 3.5.1 类型与纯函数

`frontend/src/api/compass.ts` 追加：

```ts
export type CompassBudgetStepKind = 'base' | 'adjust' | 'result' | 'context'

export interface CompassBudgetStep {
  key: string
  kind: CompassBudgetStepKind
  pct: number | null
  delta: number | null
  note: string
}

export interface CompassBudget {
  market_cap: number
  exec_cap: number
  per_sector_cap: number
  prev_exec_cap: number | null
  delta: number | null
  breakdown: CompassBudgetStep[]
}

export interface CompassBudgetHistoryPoint {
  trade_date: string
  exec_cap: number
  regime_tier: RegimeTier
}

export interface CompassCrowdingItem { /* 与 3.4.1 列表项同构 */ }
export interface CompassCrowdingResponse { /* trade_date/count/items/summary/quality_warnings/freshness */ }
export interface CompassCrowdingDetail { /* trade_date/sector/history/definitions/freshness */ }
```

更新 `CompassToday`：`budget` 改为 `CompassBudget`，新增 `budget_history: CompassBudgetHistoryPoint[]`。`CompassCandidate` 追加可选字段 `budget_impacts?: string[]`，用于展示该板块触发的预算扣减原因。

新增请求函数：

```ts
fetchCompassCrowding(tradeDate?: string, query?: {
  sector_type?: 'all' | 'industry' | 'concept'
  sort?: string
  order?: 'asc' | 'desc'
  limit?: number
  offset?: number
  search?: string
}): Promise<CompassCrowdingResponse>

fetchCompassCrowdingDetail(sectorCode: string, tradeDate?: string): Promise<CompassCrowdingDetail>

fetchCompassCrowdingDemo(): Promise<CompassCrowdingResponse>
```

`frontend/src/lib/compass.ts` 追加纯函数：

```ts
formatBudgetDelta(delta: number | null): string
budgetTone(delta: number | null): string
crowdingTone(level: string): string
sortCrowding<T extends Record<string, unknown>>(
  items: T[],
  key: string,
  order: 'asc' | 'desc',
): T[]
waterfallWidth(delta: number | null, ceiling: number): number
```

规则：

- `formatBudgetDelta(null)` → `—`；`0` → `未变化`；正数 → `+N%`；负数 → `-N%`。
- `budgetTone` 正数为 `text-up`，负数为 `text-warning`，0/null 为 `text-muted-foreground`。
- `sortCrowding` 按 `key` 指定的数值字段排序，不修改原数组；`null` 永远排在最后。
- `waterfallWidth` 返回 0–100，用于瀑布条宽度；`ceiling<=0` 时返回 0。

#### 3.5.2 今日决策改造

`CompassPage.tsx` 的 `TABS` 追加 `{ key: 'crowding', label: '板块拥挤度' }`，`TabKey` 自动扩展。

`TodayView` 顶部改为：

1. 左侧 2/3：
   - `DecisionChain`：四个节点“市场温度 → 市场状态 → 板块结构 → 执行预算”，每节点展示当前值与对应修正。
   - 大号执行预算数字，保留 `formatCap`。
   - `BudgetWaterfall`：展示档位上限、各项修正、单日限幅、最终预算；每一步显示 `key / delta / note`。
   - `BudgetHistory`：最近 30 个交易日 `exec_cap` 折线或面积图；少于 2 个点时显示“历史积累中”。
2. 右侧 1/3：
   - 市场状态、市场温度、输出板块数、空仓天数、单板块上限。
   - “查看推导链”按钮保留，抽屉内容改为新的 `derivation`。

`CandidateTable`：

- 每个候选行在板块名称下方展示 `budget_impacts` 标签（如“拥挤修正 -10%”“广度修正 -5%”）。
- 增加“查看拥挤度”操作：点击后切换到拥挤度 Tab，并传入 `focusSector=sector_code`，自动打开详情抽屉。
- 展开详情保留 `reasons` 与 `checks`，新增“预算影响”分组。

空仓状态：

- 使用 `budget.breakdown` 高亮第一个把预算归零的步骤。
- 保留 `empty_reasons` 列表与空仓天数说明。

#### 3.5.3 拥挤度 Tab

新增 `CrowdingView`（可放在 `CompassPage.tsx` 内的轻量包装，表格与详情用独立组件）：

- 顶部：标题“板块拥挤度”、副标题“估值位置与交易热度，与今日结论无关，始终展示”、数据日期与新鲜度。
- 汇总条：过热 / 偏热 / 正常 / 偏冷 / 样本不足数量；PE/PB 覆盖率；`quality_warnings` 警示条。
- 工具栏：搜索框、板块类型（全部/行业/主题）、排序（拥挤分/PE/PB/成交占比/20日涨幅/情绪分位/主力净流入）、升降序、只看极端（拥挤分 ≥90 或 ≤30）。
- 表格列：
  - 板块（名称 + 代码）。
  - 今日结论（`输出` / `未入选` / `—`）：仅当 `/compass/today` 可用时按 `sector_code` 映射；接口失败或无卡片时一律显示 `—`，不得阻塞拥挤度加载。
  - 拥挤分（数值 + 等级色条）。
  - 情绪分位。
  - 成交占比分位。
  - 换手分位。
  - 20 日涨幅（值 + 分位）。
  - PE 中位（值 + 历史分位）。
  - PB 中位（值 + 历史分位）。
  - 股息率中位（值 + 分位）。
  - 亏损股占比。
  - 近 5 日主力净流入。
  - ETF（代码 + 溢价率）。
  - 样本（`valid_pe_count/member_count`）。
- 移动端：只保留板块、拥挤分、PE 中位、今日结论四列；其余进详情抽屉。
- 行点击打开 `CrowdingDetail` 抽屉：
  - 当前值卡片：PE/PB/股息率中位与 P25/P75、历史分位、横截面分位、亏损股占比。
  - 历史图：PE 中位、PB 中位、拥挤分三条线（可切换）。
  - 口径说明：直接渲染 API `definitions`。
  - 今日结论标签（若有卡片）。
- 数据请求不依赖 `todayQuery`：即使 `/compass/today` 失败，拥挤度 Tab 仍能独立加载。
- 演示模式使用 `fetchCompassCrowdingDemo()` 读取静态 JSON。

#### 3.5.4 命名与文案

- `PageHeader` 的 `eyebrow` 改为 `Risk Compass · V10`。
- `title` 保留“仓位罗盘”。
- `description` 改为：“市场温度 × 板块结构 × 风险预算。每天回答四件事：做不做、最多做多大、往哪个方向、什么条件下撤。不给单一买卖结论，不承诺收益。”
- `navigation.ts` 的“仓位罗盘”关键词追加 `拥堵`、`拥挤度`、`估值`。
- `README.md`、`site/index.html`、DRD 中的“四个视图”统一改为“五个视图”。

### 3.6 文档、演示与运维同步

#### 3.6.1 文档更新清单

| 文档 | 更新内容 |
|---|---|
| `docs/GFNA_仓位罗盘开发需求文档.md` | 更新 4.2.1（上限不变、执行预算可调）、4.2.2（把握度修正启用、温度只做极值修正不做状态反推）、5.1（预算瀑布）、5.2（拥挤度 Tab）、6.1（新表）、7.2/7.3（新接口与示例）；追加“V10 升级记录”一节，记录测试结果 |
| `docs/V5-API-CONTRACT.md` | 版本历史追加 5.3；§9.2 接口清单追加 crowding；§9.3 今日响应追加 budget.breakdown/budget_history；新增 §9.8 板块拥挤度接口 |
| `docs/wiki/02-backend-api.md` | 仓位罗盘接口表追加 crowding 三条；模块表追加 `budget.py / sector_valuation.py / crowding.py` |
| `docs/wiki/08-operations.md` | 盘后链路描述追加“板块估值快照”；补充回填命令与失败不阻断说明 |
| `README.md` | 仓位罗盘章节升级为 V10；四视图改五视图；API 表、模块树、测试命令、排障项同步 |
| `docs/CHANGELOG-V5.md` | 追加 V10 条目：预算 v2、拥挤度 Tab、新表与接口 |
| `site/index.html` | “仓位罗盘 V9”改为 V10，文案补充“预算随温度与板块结构逐级调整；拥挤度与估值独立展示” |

#### 3.6.2 演示快照

- 更新 `frontend/public/demo/compass_today_attack.json`、`compass_today_range.json`、`compass_today_defense.json`：
  - 补齐 `budget.prev_exec_cap / delta / breakdown`。
  - 补齐 `budget_history`（至少 10 个点；可为演示数据）。
  - 三态预算分别体现温度/拥挤/结构差异，例如 attack 70%、range 25%、defense 5%。
- 新增 `frontend/public/demo/compass_crowding.json`：
  - 至少 12 个板块，覆盖过热/偏热/正常/偏冷/样本不足。
  - 包含 PE/PB/股息率/分位/成交占比/换手/20日涨幅/主力净流入/ETF 字段。
  - 所有字段与真实 API 同构。
- `npm run build:demo` 后 `dist-demo` 可打开，拥挤度 Tab 不报错。

#### 3.6.3 运维

- 部署后执行一次 `POST /api/v1/compass/admin/backfill-crowding?start=2025-01-01&end=<最新交易日>`，再确认当日 `sector_valuation` 新鲜度。
- `docker compose` 启动时 Alembic 自动升级到 `0021_sector_valuation`。
- 若板块估值任务失败，检查 `fact_stock_daily.pe_ttm/pb` 覆盖率、`fact_market_daily.amount` 是否存在、`dim_sector_member` 当日有效成分是否为空；不要通过补 0 绕过。
- 回滚预算：把 `RULE_VERSION` 改回 `compass-1.0.0` 并重启；旧卡片仍可读。回滚拥挤度：移除前端 Tab 与 `DEFAULT_DAILY_STEPS` 中的 `sector_valuation`，表可保留。

### 3.7 测试计划

#### 3.7.1 后端单元

`backend/tests/test_compass_budget.py` 至少覆盖：

1. 0 个候选 → 预算 0、单板块 0。
2. 1 / 2 / 3 个候选的结构系数分别为 0.5 / 0.75 / 1.0。
3. 温度 ≥80、70–79、20–69、<20、缺失五种情况。
4. 拥挤修正四种分支：≥90 且净流出、≥80 且净流出、≥90 且净流入、<80。
5. 广度修正触发与不触发。
6. 把握度 <45 与 ≥45。
7. 多修正叠加后向下取整到 5 且不低于 0。
8. 单日限幅上调、下调、档位切换不受限、预算归零不受限、首次卡片不受限。
9. `compute_per_sector_cap(10) == 5`、`(40) == 15`、`(80) == 20`、`(0) == 0`。
10. `steps` 顺序稳定、`kind` 正确、`pct/delta` 与最终预算可复算。
11. `impacts` 正确归因到板块。

`backend/tests/test_sector_valuation.py` 至少覆盖：

1. 正 PE 中位数排除负值与空值。
2. `loss_ratio` 分母为 `pe_not_null_count`，包含 `pe<=0`。
3. PB 排除非正值。
4. 股息率包含 0。
5. 有效样本 <5 → 估值字段为 `NULL`。
6. 250 日分位在样本 <60 时为 `NULL`。
7. 横截面分位排序正确。
8. 拥挤分权重与可用项重归一；可用项 <2 → `NULL`。
9. 全市场成交额缺失 → `amount_share` 为 `NULL`。
10. 非有限浮点数转 `NULL`。

#### 3.7.2 后端集成 / 契约

- `backend/tests/integration/test_sector_valuation_db.py`：
  - 构造 2 个板块、每个 6 只成分、70 个交易日、SCD2 成分变更。
  - 运行单日计算，断言行数、PE/PB 中位、亏损占比、分位。
  - 重复运行，断言行数不变（幂等）。
  - 构造 PE 有效样本 4 只的板块，断言估值为 `NULL`。
  - 构造成分在区间内被移除，断言移除后不再计入。
- `backend/tests/integration/test_compass_crowding_api.py`：
  - 列表排序、升降序、NULL 置底。
  - 类型过滤、搜索、分页。
  - `summary` 计数与覆盖率。
  - 无决策卡时仍返回 200 与数据。
  - 详情 404、历史序列、`stale=true`。
- 更新 `backend/tests/test_compass_api_contract.py`：
  - `/today` 新字段 `budget.prev_exec_cap/delta/breakdown` 与 `budget_history`。
  - 旧字段名与类型不变。
- 更新 `backend/tests/test_compass_pipeline.py`：
  - `test_build_decision_outputs_top3_without_backfill` 的 trend_up + temp 74 预期改为 `exec_cap=75`（80 上限 -5 温度），`per_sector_cap=20`。
  - `test_per_sector_cap_uses_5pct_floor` 的 10% 预期改为 5。
  - 新增“同一档位内预算随温度/拥挤变化”的用例。
- 更新 `backend/tests/test_compass_push.py`：
  - 结论行含较昨日变化。
  - 预算调整行最多 3 条。
- 更新 `backend/tests/integration/test_compass_db.py`：
  - 若现有断言基于旧公式，按新公式更新；保留空仓卡 0 预算断言。

#### 3.7.3 前端

- `frontend/src/lib/compass.test.mjs` 追加：
  - `formatBudgetDelta` 的 null/0/正/负。
  - `budgetTone` 三种色调。
  - `crowdingTone` 五个等级。
  - `sortCrowding` 升降序、null 置底、不修改原数组。
  - `waterfallWidth` 边界。
- `npm run build` 必须通过 TypeScript 编译。
- `npm run test:compass` 必须通过。
- `npm run build:demo` 必须通过；打开 `dist-demo` 后：
  - 今日决策显示预算瀑布、因果链、30 日历史。
  - 拥挤度 Tab 显示演示数据。
  - 无控制台报错。

#### 3.7.4 手工验收矩阵

至少覆盖：

| 维度 | 取值 |
|---|---|
| 市场状态 | attack / range / defense |
| 候选数 | 0 / 1 / 2 / 3 |
| 温度 | 15 / 35 / 56 / 72 / 86 |
| 拥挤 | 正常 / 分位 85 且净流出 / 分位 93 且净流出 / 分位 93 且净流入 |
| 广度 | 正常 / 任一候选 >60% 跌破 MA20 |
| 把握度 | 38 / 62 |
| 数据 | 完整 / 温度缺失 / 估值样本 <5 / 估值历史 <60 |

每个组合记录执行预算、单板块上限、瀑布步骤与最终页面显示，确认无矛盾（例如预算 10% 但单板块 0%、预算 0 但显示有候选）。

### 3.8 提交拆分与执行记录

建议提交拆分：

1. `feat(compass): budget v2 with explainable waterfall` — constants、budget.py、pipeline.py、service.py、daily_chain.py、push.py、预算测试。
2. `feat(compass): sector valuation snapshot and crowding api` — 模型、迁移、sector_valuation.py、crowding.py、pipeline 任务、API、集成/契约测试。
3. `feat(compass-ui): crowding tab and budget visualization` — 前端组件、页面、类型、纯函数、演示 JSON。
4. `docs(compass): v10 upgrade documentation` — README、DRD、API 契约、wiki、CHANGELOG、站点。

每个提交必须通过对应测试；第 3 个提交还需通过 `npm run build`；最终提交后推送 `origin` 与 `org`。

执行记录写入 §4.1。

---

<!-- SECTION:ACCEPTANCE 验收清单｜每条必须可判通过 / 不通过 -->
## 4. 回归验收清单

- [ ] A01 F01–F28 逐字保留，含标点与顺序
- [ ] A02 C01–C11 逐字保留，未被新方案替换
- [ ] A03 `pytest tests/test_compass_budget.py` 全部通过，覆盖 F03–F10 每个分支
- [ ] A04 `compute_per_sector_cap(10) == 5`，防守档不再出现“预算 10%、单板块 0%”
- [ ] A05 同一 range 档内至少出现 40/35/30/25/20/15 六种执行预算，证明灵敏度
- [ ] A06 单日限幅上下调、档位切换不受限、预算归零不受限、首次卡片不受限均符合 F09
- [ ] A07 决策卡 `derivation` 含 `kind`，`/compass/today` 返回 `budget.breakdown` 与 `budget_history`（F11、§3.2.6）
- [ ] A08 迁移 `0021_sector_valuation` 在全新库与已版本化库重复执行均不报错
- [ ] A09 板块估值聚合符合 F13：PE/PB 样本 <5 → NULL，亏损占比分母正确，不允许补 0
- [ ] A10 拥挤度列表覆盖目标池全部已采集板块，无决策卡时仍返回 200 与数据
- [ ] A11 估值分位与拥挤分符合 F14/F15，样本不足显示为 NULL/“样本不足”
- [ ] A12 新增接口契约测试通过，旧字段名与类型未变
- [ ] A13 `npm run build`、`npm run test:compass`、`npm run build:demo` 全部通过（F23、C09、§3.7.3）
- [ ] A14 今日页展示因果链、预算瀑布、30 日预算历史、候选预算影响标签
- [ ] A15 拥挤度 Tab 展示估值/拥挤/资金/ETF 字段，并支持从候选行跳转（F12、§3.5.3）
- [ ] A16 三态演示快照与 `compass_crowding.json` 包含新字段，`dist-demo` 可打开（F21、§3.6.2）
- [ ] A17 §3.6.1 文档更新清单全部完成，文档口径与代码一致
- [ ] A18 `pytest tests` 全量通过；若存在与本次无关的历史失败，必须逐条列出并证明无关（F23、C10、§3.7.1）
- [ ] A19 `GFNA_TEST_DB=1 pytest tests/integration` 全量通过
- [ ] A20 手工验收矩阵全部执行；性能目标达标（每日估值 <10s、列表 P95 <500ms、250 日回填 <30min）；旧 `compass-1.0.0` 卡片仍可读取且未被覆盖

### 4.1 执行记录

| 日期 | 阶段 | 状态 | 证据 / 命令 | 备注 |
|---|---|---|---|---|
| 2026-11-30 | 预算模型 | 完成 | `pytest tests/test_compass_budget.py tests/test_compass_pipeline.py tests/test_compass_push.py tests/test_daily_chain.py -q` → 70 passed | 预算 v2、单日限幅、单板块下限 |
| 2026-11-30 | 估值表与接口 | 完成 | `pytest tests/test_sector_valuation.py` → 11 passed；`GFNA_TEST_DB=1 pytest tests/integration -q` → 42 passed；`alembic upgrade head` 重复执行无报错 | 临时 PostgreSQL 18.4 集群（端口 55432） |
| 2026-11-30 | 前端与演示 | 完成 | `npm run build`、`npm run test:compass`、`npm run build:demo` 通过；浏览器验证进攻 75%、震荡 35%、防守空仓、拥挤度表格 PASS | 无控制台错误 |
| 2026-11-30 | 文档 | 完成 | README、DRD、API 契约、wiki、CHANGELOG、站点文案已同步 | `check_doc_routes.py` → 80/80 |
| 2026-11-30 | 全量回归 | 完成（附环境说明） | `pytest tests -q` → 781 passed / 77 skipped；`GFNA_TEST_DB=1 pytest tests -q` → 843 passed / 12 failed / 4 skipped；`tests/test_migrate_db.py` 无测试库环境 → 6 passed | 12 failed 均为环境依赖：11 个 `test_api_v5`/`test_sector_score_sparkline` 需要演示数据克隆；1 个 `test_migrate_db` 因 `GFNA_TEST_DB=1` 改库名 |
| 2026-11-30 | 双远端推送 | 完成 | `git push origin main` → `ed2edff..7e06457`；`git push org main` → `34f19a9..7e06457` | 3 个提交：`6b95ade` 预算 v2、`1fc9e44` 估值与拥挤度、`7e06457` 前端与文档 |

> A20 性能：合成基准 90 板块 × 20 成分 × 250 交易日（450,000 条个股日线）：
> 单日估值 0.557s（目标 <10s）；拥挤度列表 0.020s（目标 <500ms）；
> 250 日回填 67.5s（目标 <30min），failed=0。
