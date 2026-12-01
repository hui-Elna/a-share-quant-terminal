import type { CompassCrowdingItem } from '../../api/compass'
import { crowdingTone, formatYi } from '../../lib/compass'
import { cn } from '../../lib/utils'

interface CrowdingTableProps {
  items: CompassCrowdingItem[]
  sortKey: string
  order: 'asc' | 'desc'
  onSort: (key: string) => void
  onSelect: (sectorCode: string) => void
  outputCodes: Set<string>
  rejectedCodes: Set<string>
}

const GRID = 'grid grid-cols-[minmax(150px,1.5fr)_56px_88px_48px_58px_48px_70px_86px_86px_62px_58px_84px_88px] gap-2 items-center'

function num(value: number | null | undefined, digits = 1, suffix = ''): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—'
  return `${value.toFixed(digits)}${suffix}`
}

function percentile(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${value}`
}

function ratio(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${(value * 100).toFixed(0)}%`
}

function todayTag(
  code: string,
  outputCodes: Set<string>,
  rejectedCodes: Set<string>,
): { text: string; tone: string } {
  if (outputCodes.has(code)) return { text: '输出', tone: 'text-brass' }
  if (rejectedCodes.has(code)) return { text: '未入选', tone: 'text-muted-foreground' }
  return { text: '—', tone: 'text-muted-foreground/60' }
}

function SortHeader({
  label,
  value,
  align = 'right',
  sortKey,
  order,
  onSort,
}: {
  label: string
  value: string
  align?: 'left' | 'center' | 'right'
  sortKey: string
  order: 'asc' | 'desc'
  onSort: (key: string) => void
}) {
  const active = sortKey === value
  return (
    <button
      type="button"
      onClick={() => onSort(value)}
      className={cn(
        'w-full text-[9px] tracking-[0.08em] hover:text-foreground',
        active ? 'text-foreground' : 'text-muted-foreground',
        align === 'right' && 'text-right',
        align === 'center' && 'text-center',
      )}
    >
      {label}{active ? (order === 'desc' ? ' ↓' : ' ↑') : ''}
    </button>
  )
}

export default function CrowdingTable({
  items,
  sortKey,
  order,
  onSort,
  onSelect,
  outputCodes,
  rejectedCodes,
}: CrowdingTableProps) {
  if (items.length === 0) {
    return (
      <p className="border-t border-border/70 py-8 text-center text-[12px] text-muted-foreground">
        当前筛选下没有标的。
      </p>
    )
  }

  return (
    <div>
      <div className="space-y-2 md:hidden">
        {items.map((item) => {
          const tag = item.sector_type === 'index'
            ? { text: '—', tone: 'text-muted-foreground/60' }
            : todayTag(item.sector_code, outputCodes, rejectedCodes)
          return (
            <button
              key={item.sector_code}
              type="button"
              onClick={() => onSelect(item.sector_code)}
              className="w-full border border-border/70 px-3 py-2.5 text-left transition-colors hover:bg-muted/20"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[12px] font-medium">{item.sector_name}</span>
                <span className={cn('text-[10px]', tag.tone)}>{tag.text}</span>
              </div>
              <div className="mt-1 flex items-center justify-between gap-2 text-[10px]">
                <span className={crowdingTone(item.crowding_level)}>
                  拥挤 {item.crowding_score ?? '—'} · {item.crowding_level}
                </span>
                <span className="text-muted-foreground">
                  PE {num(item.pe_median)} · PB {num(item.pb_median)}
                </span>
              </div>
            </button>
          )
        })}
      </div>

      <div className="hidden overflow-x-auto md:block">
        <div className="min-w-[1180px]">
          <div className={cn(GRID, 'border-b border-border/80 px-2 pb-2')}>
            <span className="text-[9px] tracking-[0.08em] text-muted-foreground">板块 / 指数</span>
            <span className="text-center text-[9px] tracking-[0.08em] text-muted-foreground">今日</span>
            <SortHeader label="拥挤分" value="crowding_score" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="情绪" value="sentiment_percentile" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="成交占比" value="amount_share" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="换手" value="turnover_percentile" align="center" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="20日" value="ret20" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="PE 中位" value="pe_median" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="PB 中位" value="pb_median" sortKey={sortKey} order={order} onSort={onSort} />
            <SortHeader label="股息率" value="dv_median" sortKey={sortKey} order={order} onSort={onSort} />
            <span className="text-right text-[9px] tracking-[0.08em] text-muted-foreground">亏损</span>
            <SortHeader label="5日资金" value="main_net_inflow_5d" sortKey={sortKey} order={order} onSort={onSort} />
            <span className="text-right text-[9px] tracking-[0.08em] text-muted-foreground">ETF / 样本</span>
          </div>

          {items.map((item) => {
            const tag = item.sector_type === 'index'
              ? { text: '—', tone: 'text-muted-foreground/60' }
              : todayTag(item.sector_code, outputCodes, rejectedCodes)
            return (
              <button
                key={item.sector_code}
                type="button"
                onClick={() => onSelect(item.sector_code)}
                className={cn(
                  GRID,
                  'w-full border-b border-border/60 px-2 py-2.5 text-left transition-colors hover:bg-muted/20',
                )}
              >
                <span>
                  <span className="block truncate text-[12px]">
                    {item.sector_name}
                    {item.sector_type === 'index' && (
                      <span className="ml-1.5 border border-border px-1 py-0.5 text-[8px] text-muted-foreground">
                        指数
                      </span>
                    )}
                  </span>
                  <span className="mt-0.5 block font-mono text-[9px] text-muted-foreground">
                    {item.sector_code}
                  </span>
                </span>
                <span className={cn('text-center text-[10px]', tag.tone)}>{tag.text}</span>
                <span className="text-right">
                  <span className={cn('block font-mono text-[12px]', crowdingTone(item.crowding_level))}>
                    {item.crowding_score ?? '—'}
                  </span>
                  <span className={cn('block text-[9px]', crowdingTone(item.crowding_level))}>
                    {item.crowding_level}
                  </span>
                </span>
                <span className="text-right font-mono text-[11px]">
                  {percentile(item.sentiment_percentile)}
                </span>
                <span className="text-right font-mono text-[11px]">
                  {percentile(item.amount_share_percentile)}
                </span>
                <span className="text-center font-mono text-[11px]">
                  {percentile(item.turnover_percentile)}
                </span>
                <span className="text-right">
                  <span className={cn(
                    'block font-mono text-[11px]',
                    (item.ret20 ?? 0) >= 0 ? 'text-up' : 'text-down',
                  )}>
                    {num(item.ret20, 1, '%')}
                  </span>
                  <span className="block text-[9px] text-muted-foreground">
                    分位 {percentile(item.ret20_percentile)}
                  </span>
                </span>
                <span className="text-right">
                  <span className="block font-mono text-[11px]">{num(item.pe_median)}</span>
                  <span className="block text-[9px] text-muted-foreground">
                    分位 {percentile(item.pe_percentile)}
                  </span>
                </span>
                <span className="text-right">
                  <span className="block font-mono text-[11px]">{num(item.pb_median)}</span>
                  <span className="block text-[9px] text-muted-foreground">
                    分位 {percentile(item.pb_percentile)}
                  </span>
                </span>
                <span className="text-right">
                  <span className="block font-mono text-[11px]">{num(item.dv_median, 2, '%')}</span>
                  <span className="block text-[9px] text-muted-foreground">
                    分位 {percentile(item.dv_percentile)}
                  </span>
                </span>
                <span className="text-right font-mono text-[11px]">
                  {ratio(item.loss_ratio)}
                </span>
                <span className={cn(
                  'text-right font-mono text-[11px]',
                  (item.main_net_inflow_5d ?? 0) >= 0 ? 'text-up' : 'text-down',
                )}>
                  {formatYi(item.main_net_inflow_5d)}
                </span>
                <span className="text-right">
                  <span className="block font-mono text-[10px]">{item.etf_code ?? '—'}</span>
                  <span className="block text-[9px] text-muted-foreground">
                    样本 {item.valid_pe_count}/{item.member_count}
                  </span>
                </span>
              </button>
            )
          })}
        </div>
      </div>
    </div>
  )
}
