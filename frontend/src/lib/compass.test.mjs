/**
 * 仓位罗盘纯函数单测（Node 原生 TS 支持，不新增依赖）。
 * 运行：node --test src/lib/compass.test.mjs
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import {
  budgetTone,
  clampPercent,
  crowdingTone,
  filterScenarios,
  formatBudgetDelta,
  formatCap,
  formatYi,
  pctTone,
  previewScenarios,
  sortCrowding,
  statusLabel,
  statusTone,
  waterfallWidth,
} from './compass.ts'

test('formatCap 区分空仓与正预算', () => {
  assert.equal(formatCap(40), '40%')
  assert.equal(formatCap(0), '空仓')
  assert.equal(formatCap(80), '80%')
})

test('clampPercent 处理越界与非法值', () => {
  assert.equal(clampPercent(-5), 0)
  assert.equal(clampPercent(120), 100)
  assert.equal(clampPercent(Number.NaN), 0)
})

test('情景卡状态文案与色调', () => {
  assert.equal(statusLabel('TRIGGERED'), '已触发')
  assert.equal(statusLabel('STANDING'), '生效中')
  assert.equal(statusLabel('ARMED'), '未触发')
  assert.match(statusTone('TRIGGERED'), /warning/)
})

test('情景卡筛选只按已触发/未触发分组', () => {
  const rows = [
    { id: 'SC-01', status: 'TRIGGERED' },
    { id: 'SC-02', status: 'STANDING' },
    { id: 'SC-03', status: 'ARMED' },
  ]
  assert.deepEqual(filterScenarios(rows, 'on').map((r) => r.id), ['SC-01'])
  assert.deepEqual(filterScenarios(rows, 'off').map((r) => r.id), ['SC-02', 'SC-03'])
  assert.equal(filterScenarios(rows, 'all').length, 3)
})

test('今日页预览固定优先 SC-01 / SC-03 / SC-04', () => {
  const rows = [
    { id: 'SC-05' },
    { id: 'SC-04' },
    { id: 'SC-01' },
    { id: 'SC-03' },
  ]
  assert.deepEqual(previewScenarios(rows).map((r) => r.id), ['SC-01', 'SC-03', 'SC-04'])
})

test('情绪分位色调与金额格式', () => {
  assert.match(pctTone(94), /text-up/)
  assert.match(pctTone(85), /text-warning/)
  assert.match(pctTone(null), /muted/)
  assert.equal(formatYi(1.28e10), '128.0 亿')
  assert.equal(formatYi(null), '—')
})

test('预算变化文案与色调', () => {
  assert.equal(formatBudgetDelta(null), '—')
  assert.equal(formatBudgetDelta(0), '未变化')
  assert.equal(formatBudgetDelta(5), '+5%')
  assert.equal(formatBudgetDelta(-10), '-10%')
  assert.match(budgetTone(5), /text-up/)
  assert.match(budgetTone(-5), /warning/)
  assert.match(budgetTone(0), /muted/)
})

test('拥挤等级色调', () => {
  assert.match(crowdingTone('过热'), /text-up/)
  assert.match(crowdingTone('偏热'), /warning/)
  assert.match(crowdingTone('正常'), /foreground/)
  assert.match(crowdingTone('偏冷'), /muted/)
  assert.match(crowdingTone('样本不足'), /muted/)
})

test('拥挤度排序：null 永远置底且不修改原数组', () => {
  const rows = [
    { code: 'A', crowding_score: 50 },
    { code: 'B', crowding_score: null },
    { code: 'C', crowding_score: 90 },
  ]
  const original = [...rows]
  assert.deepEqual(
    sortCrowding(rows, 'crowding_score', 'desc').map((row) => row.code),
    ['C', 'A', 'B'],
  )
  assert.deepEqual(
    sortCrowding(rows, 'crowding_score', 'asc').map((row) => row.code),
    ['A', 'C', 'B'],
  )
  assert.deepEqual(rows, original)
})

test('瀑布条宽度边界', () => {
  assert.equal(waterfallWidth(-10, 40), 25)
  assert.equal(waterfallWidth(null, 40), 0)
  assert.equal(waterfallWidth(10, 0), 0)
  assert.equal(waterfallWidth(100, 40), 100)
})
