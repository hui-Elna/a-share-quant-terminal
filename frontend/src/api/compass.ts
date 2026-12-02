/**
 * 仓位罗盘 API（V9）
 * 默认 professional；`X-Compass-Tier: free` 查看脱敏视图。
 */
import { request } from './client'
import { DEMO_MODE } from './demo'

export type CompassTier = 'free' | 'pro'
export type RegimeTier = 'attack' | 'range' | 'defense'
export type DemoState = 'attack' | 'range' | 'defense'

export interface CompassFreshnessItem {
  dataset: string
  status: string
  last_trade_date?: string | null
}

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

export interface CompassCandidate {
  rank?: number
  sector_code: string
  sector_name: string
  composite: number | null
  technical: number | null
  sentiment: number | null
  news: number | null
  sentiment_percentile: number | null
  crowding_level?: string
  etf_code?: string | null
  etf_name?: string | null
  etf_aum?: number | null
  etf_adv20?: number | null
  breadth_below_ma20?: number | null
  breadth_below_count?: number | null
  breadth_valid_members?: number | null
  reasons?: string[]
  checks?: string[]
  budget_impacts?: string[]
  tag?: string
}

export interface CompassRejected {
  sector_code: string
  sector_name: string
  composite: number | null
  reason_code: string
  reason_text: string
}

export interface CompassScenario {
  id: string
  title: string
  condition: string
  action: string
  invalid: string
  basis: string
  status: string
  evidence?: Record<string, unknown>
}

export interface CompassCheckItem {
  check_id: string
  etf_code: string
  open_gap: number | null
  recheck_gap?: number | null
  result: string
  user_action?: string | null
  final_status?: string | null
  user_override?: boolean
}

export interface CompassCheck {
  status: string
  title: string
  text: string
  items?: CompassCheckItem[]
}

export interface CompassDerivation {
  step: number
  key: string
  value: string
  note: string
}

export interface CompassToday {
  card_id: string
  trade_date: string
  rule_version: string
  signal_version: string
  regime: { state: string; tier: RegimeTier; label: string }
  temperature: { score: number | null; band: string }
  budget: CompassBudget
  candidates: CompassCandidate[]
  rejected: CompassRejected[]
  empty_reasons: { code: string; text: string; count?: number }[]
  derivation: CompassDerivation[]
  budget_history: CompassBudgetHistoryPoint[]
  check: CompassCheck
  scenarios: CompassScenario[]
  idle_days: number
  locked_scenario_ids?: string[]
  freshness: CompassFreshnessItem[]
}

export interface CompassScenarios {
  trade_date: string
  card_id: string
  scenarios: CompassScenario[]
  locked_scenario_ids: string[]
  action_priority: string | null
}

export interface CompassReview {
  sample_insufficient: boolean
  source?: string
  violations_available?: boolean
  label_rule?: string
  label_unconstrained?: string
  method_note?: string
  stats: {
    max_drawdown_rule: number | null
    max_drawdown_unconstrained: number | null
    violations_rule: number
    violations_unconstrained: number
    empty_avoidance: number | null
    missed_upside: number | null
    net_avoidance: number | null
    empty_days: number | null
  }
  chart: {
    dates: string[]
    drawdown_rule: number[]
    drawdown_unconstrained: number[]
  }
  failures: {
    date: string
    type: string
    impact_pct: number | null
    root_cause: string
    fix_version: string | null
    status: string
  }[]
  upgrade_required?: boolean
}

export interface CompassRules {
  rule_version: string
  tier_labels: Record<string, string>
  tiers: Record<string, string[]>
  promises: string[]
  not_do: string[]
  criterion: string
  scenario_ids: string[]
}

export interface CompassCrowdingItem {
  sector_code: string
  sector_name: string
  sector_type: string
  member_count: number
  valid_pe_count: number
  valid_pb_count: number
  pe_median: number | null
  pe_p25: number | null
  pe_p75: number | null
  pe_percentile: number | null
  pe_cross_percentile: number | null
  pb_median: number | null
  pb_p25: number | null
  pb_p75: number | null
  pb_percentile: number | null
  pb_cross_percentile: number | null
  dv_median: number | null
  dv_percentile: number | null
  loss_ratio: number | null
  amount_share: number | null
  amount_share_percentile: number | null
  turnover_percentile: number | null
  ret20: number | null
  ret20_percentile: number | null
  sentiment_percentile: number | null
  crowding_score: number | null
  crowding_level: string
  main_net_inflow: number | null
  main_net_inflow_5d: number | null
  etf_code: string | null
  etf_name: string | null
  etf_premium_rate: number | null
  etf_aum: number | null
  etf_adv20: number | null
}

export interface CompassCrowdingSummary {
  total: number
  hot: number
  warm: number
  normal: number
  cold: number
  insufficient: number
  pe_coverage: number | null
  pb_coverage: number | null
  amount_share_coverage?: number | null
  crowding_coverage?: number | null
}

export interface CompassCrowdingResponse {
  trade_date: string | null
  stale?: boolean
  count: number
  items: CompassCrowdingItem[]
  summary: CompassCrowdingSummary
  quality_warnings: string[]
  freshness: CompassFreshnessItem[]
  empty_reason?: string
}

export interface CompassCrowdingDefinition {
  key: string
  label: string
  note: string
}

export interface CompassCrowdingDetail {
  trade_date: string
  stale?: boolean
  sector: CompassCrowdingItem
  definitions: CompassCrowdingDefinition[]
  freshness: CompassFreshnessItem[]
}

export const CROWDING_DEFINITIONS: CompassCrowdingDefinition[] = [
  { key: 'pe_median', label: '中位 PE_TTM', note: '仅统计 PE>0 的成分股' },
  { key: 'pb_median', label: '中位 PB', note: '仅统计 PB>0 的成分股' },
  { key: 'dv_median', label: '中位股息率', note: '含 0 股息成分；越高通常越便宜' },
  { key: 'pe_percentile', label: 'PE 历史分位', note: '行业内最近 250 个交易日，样本 <60 显示为空' },
  { key: 'pe_cross_percentile', label: 'PE 横截面分位', note: '当日全部板块之间的相对位置' },
  { key: 'crowding_score', label: '交易拥挤分', note: '情绪/成交占比/换手/20日涨幅加权，不含估值' },
]

export const INDEX_CROWDING_DEFINITIONS: CompassCrowdingDefinition[] = [
  { key: 'pe_median', label: '中位 PE_TTM', note: '指数成分股 PE>0 的算术中位数，口径与板块一致' },
  { key: 'pb_median', label: '中位 PB', note: '指数成分股 PB>0 的算术中位数' },
  { key: 'dv_median', label: '中位股息率', note: '含 0 股息成分；越高通常越便宜' },
  { key: 'pe_percentile', label: 'PE 历史分位', note: '指数自身最近 250 个交易日，样本 <60 显示为空' },
  { key: 'pe_cross_percentile', label: 'PE 横截面分位', note: '当日指数池内部相对位置' },
  { key: 'crowding_score', label: '交易拥挤分', note: '情绪/成交占比/换手/20日涨幅加权，阈值同板块' },
]

function tierHeaders(tier: CompassTier): Record<string, string> | undefined {
  return tier === 'free' ? { 'X-Compass-Tier': 'free' } : undefined
}

export function fetchCompassToday(
  tradeDate?: string,
  tier: CompassTier = 'pro',
): Promise<CompassToday> {
  return request<CompassToday>('/compass/today', {
    query: { trade_date: tradeDate ?? undefined },
    headers: tierHeaders(tier),
  })
}

export function fetchCompassScenarios(tradeDate?: string): Promise<CompassScenarios> {
  return request<CompassScenarios>('/compass/scenarios', {
    query: { trade_date: tradeDate ?? undefined },
  })
}

export function fetchCompassReview(days = 252): Promise<CompassReview> {
  return request<CompassReview>('/compass/review', { query: { days } })
}

export function fetchCompassRules(): Promise<CompassRules> {
  return request<CompassRules>('/compass/rules')
}

export function fetchCompassCrowding(
  tradeDate?: string,
  query: {
    sector_type?: 'all' | 'industry' | 'concept' | 'index'
    sort?: string
    order?: 'asc' | 'desc'
    limit?: number
    offset?: number
    search?: string
  } = {},
): Promise<CompassCrowdingResponse> {
  return request<CompassCrowdingResponse>('/compass/crowding', {
    query: { trade_date: tradeDate, ...query },
  })
}

export async function fetchCompassCrowdingDetail(
  sectorCode: string,
  tradeDate?: string,
): Promise<CompassCrowdingDetail> {
  if (DEMO_MODE) {
    const data = await fetchCompassCrowdingDemo()
    const sector = data.items.find((item) => item.sector_code === sectorCode)
    if (!sector) throw new Error('演示板块不存在')
    return {
      trade_date: data.trade_date ?? '',
      stale: false,
      sector,
      definitions: sector.sector_type === 'index'
        ? INDEX_CROWDING_DEFINITIONS
        : CROWDING_DEFINITIONS,
      freshness: data.freshness,
    }
  }
  return request<CompassCrowdingDetail>(
    `/compass/crowding/${encodeURIComponent(sectorCode)}`,
    { query: { trade_date: tradeDate } },
  )
}

export async function fetchCompassCrowdingDemo(): Promise<CompassCrowdingResponse> {
  if (!DEMO_MODE) throw new Error('fetchCompassCrowdingDemo 仅用于演示模式')
  const response = await fetch('/demo/compass_crowding.json')
  if (!response.ok) throw new Error('演示拥挤度快照不存在')
  return (await response.json()) as CompassCrowdingResponse
}

export function submitCheckAction(
  checkId: string,
  action: 'DELAY' | 'DROP' | 'EXECUTED',
  idempotencyKey: string,
): Promise<{ check_id: string; final_status: string; idempotent_replay: boolean }> {
  return request(`/compass/checks/${encodeURIComponent(checkId)}/action`, {
    method: 'POST',
    body: { action },
    headers: { 'Idempotency-Key': idempotencyKey },
  })
}

/** 演示模式：直接读取三态快照，不经过 /compass/today。 */
export async function fetchCompassDemoState(state: DemoState): Promise<CompassToday> {
  if (!DEMO_MODE) throw new Error('fetchCompassDemoState 仅用于演示模式')
  const response = await fetch(`/demo/compass_today_${state}.json`)
  if (!response.ok) throw new Error(`演示快照不存在：${state}`)
  return (await response.json()) as CompassToday
}

export { DEMO_MODE }
