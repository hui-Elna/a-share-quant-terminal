/**
 * RRG 相对轮动类型（P1 / GET /market/rotation/rrg）
 * ==================================================
 * 象限以 100 为中枢；后端固定 RRG_VERSION=1，前端只渲染，不自行推算。
 */
import type { Freshness } from './common'

export type RrgQuadrant = 'leading' | 'improving' | 'lagging' | 'weakening'

export interface RrgPoint {
  date: string
  x: number
  y: number
  quadrant: RrgQuadrant
}

export interface RrgLatest extends RrgPoint {
  /** 相对基准的 20 日超额收益（百分点） */
  excess_20d: number | null
}

export interface RrgSeries {
  code: string
  name: string
  points: RrgPoint[]
  latest: RrgLatest
}

export interface RrgMissing {
  code: string
  name: string
  reason: string
}

export interface RrgResponse {
  version: number
  as_of: string
  benchmark: string
  benchmark_name: string
  window: number
  step: number
  tail: number
  series: RrgSeries[]
  missing: RrgMissing[]
  readout: string
  caveats: string[]
  disclaimer: string
  meta: {
    index_names: Record<string, string>
    sources: Record<string, string[]>
    price_range: { start: string; end: string }
  }
  freshness: Freshness[]
}

// ============================================================
// 市场宽度（P2 / GET /market/breadth）
// ============================================================

export interface BreadthResponse {
  trade_date: string
  above_ma20_ratio: number | null
  above_ma30_ratio: number | null
  above_ma60_ratio: number | null
  above_ma120_ratio: number | null
  new_high_60_ratio: number | null
  adv_dec_ratio: number | null
  up4: number | null
  down4: number | null
  ratio5: number | null
  ratio10: number | null
  t2108: number | null
  limit_up: number | null
  limit_down: number | null
  median_pct: number | null
  up_count: number | null
  down_count: number | null
  total_count: number | null
  erp: number | null
  erp_percentile_750d: number | null
  cn_10y: number | null
  bond_equity_gap: number | null
  sample_size: number
  quality_warnings: string[]
  caveats: string[]
  disclaimer: string
  freshness: Freshness[]
}

// ============================================================
// 板块四相位（P2 / GET /market/rotation/sectors）
// ============================================================

export type SectorPhase = '强势延续' | '强势反转' | '弱势反弹' | '弱势延续'

export interface SectorRotationItem {
  code: string
  name: string
  ret_5d: number | null
  ret_20d: number | null
  excess_20d: number | null
  first_half: number | null
  second_half: number | null
  phase: SectorPhase
  pe_percentile: number | null
  pb_percentile: number | null
  dv_percentile: number | null
  crowding_score: number | null
  crowding_level: string
  composite_score: number | null
}

export interface SectorRotationResponse {
  as_of: string
  window: number
  dispersion: number | null
  pace: string
  phase_counts: Record<SectorPhase, number>
  median_first_half: number | null
  median_second_half: number | null
  items: SectorRotationItem[]
  missing: Array<{ code: string; name: string; reason: string }>
  caveats: string[]
  disclaimer: string
  meta: {
    benchmark: string
    benchmark_name: string
    sector_type: string
    item_count: number
  }
}
