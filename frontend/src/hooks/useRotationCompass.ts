/**
 * 05 市场状态 × 指数估值（P0）
 * =============================
 * 复用两个已有接口，不新增后端：
 *  - /market/overview：五态状态、配置建议、一周温度；
 *  - /compass/crowding?sector_type=index：指数 PE/PB/股息率分位与拥挤度。
 */
import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import {
  fetchCompassCrowding,
  fetchCompassCrowdingDemo,
  type CompassCrowdingResponse,
} from '../api/compass'
import { DEMO_MODE } from '../api/demo'
import { fetchBreadth, fetchRrg, fetchSectorRotation } from '../api/market'
import type {
  BreadthResponse,
  RrgResponse,
  SectorRotationResponse,
} from '../types/rotation'
import { useMarketOverview } from './useMarketOverview'

export function useIndexCrowding() {
  return useQuery<CompassCrowdingResponse>({
    queryKey: ['rotation-compass', 'index-crowding'],
    queryFn: () => (
      DEMO_MODE
        ? fetchCompassCrowdingDemo()
        : fetchCompassCrowding(undefined, { sector_type: 'index', limit: 200 })
    ),
    staleTime: 60_000,
    retry: false,
  })
}

export function useRrg() {
  return useQuery<RrgResponse>({
    queryKey: ['rotation-compass', 'rrg'],
    queryFn: () => fetchRrg(),
    staleTime: 5 * 60 * 1000,
    refetchInterval: 10 * 60 * 1000,
    retry: false,
  })
}

export function useBreadth() {
  return useQuery<BreadthResponse>({
    queryKey: ['rotation-compass', 'breadth'],
    queryFn: () => fetchBreadth(),
    staleTime: 5 * 60 * 1000,
    refetchInterval: 10 * 60 * 1000,
    retry: false,
  })
}

export function useSectorRotation() {
  return useQuery<SectorRotationResponse>({
    queryKey: ['rotation-compass', 'sectors'],
    queryFn: () => fetchSectorRotation(),
    staleTime: 5 * 60 * 1000,
    refetchInterval: 10 * 60 * 1000,
    retry: false,
  })
}

export function useRotationCompass(tradeDate?: string) {
  const overview = useMarketOverview(tradeDate)
  const crowding = useIndexCrowding()
  const rrg = useRrg()
  const breadth = useBreadth()
  const sectorRotation = useSectorRotation()

  const indexItems = useMemo(
    () => (crowding.data?.items ?? []).filter((item) => item.sector_type === 'index'),
    [crowding.data],
  )

  return { overview, crowding, rrg, breadth, sectorRotation, indexItems }
}
