import { http, type ApiEnvelope } from './http'

export type BusinessKey = 'issue' | 'refund' | 'change' | 'ancillary'
export type DimensionKey = 'platform' | 'site' | 'airline' | 'product' | 'policy' | 'supplier' | 'gds'
export type ComprehensiveDimensionKey = DimensionKey | 'passengerType' | 'cabinClass'
export type ComparisonSortKey = 'segments' | 'profit'
export interface Metric {
  count: number | null
  segmentCount: number | null
  segmentMissingCount: number
  profit: string | null
  perSegmentProfit: string | null
  knownProfit: string | null
  profitMissingCount: number
  productMissingCount: number
}
export type Metrics = Record<BusinessKey, Metric>
export interface DimensionRow {
  key: string
  value: string
  name: string
  metrics: Metrics
  totalProfit: string | null
}
export interface ComprehensiveData {
  source: string
  available: boolean
  extendedFiltersReady?: boolean
  issueFiltersReady?: boolean
  error: string
  period: { startDate: string; endDate: string }
  coverage: { missingDays: string[]; availableDays: string[]; updatedAt: string }
  metrics: Metrics
  totalProfit: string | null
  trend: { period: string; metrics: Metrics; totalProfit: string | null }[]
  comparison: DimensionRow[]
  options: Record<ComprehensiveDimensionKey, { label: string; value: string }[]>
  notes: string[]
}
export interface FilterScope {
  preset: string
  startDate: string
  endDate: string
  platform: string
  site: string
  airline: string
  product: string
  policy: string
  supplier: string
  gds: string
  passengerType?: string
  cabinClass?: string
}
export const isIssueScope = (scope: FilterScope) => Boolean(scope.passengerType || scope.cabinClass)
export type ComprehensiveDetailValueType = 'text' | 'date' | 'datetime' | 'count' | 'money'
export interface ComprehensiveDetailColumn {
  key: string
  title: string
  valueType: ComprehensiveDetailValueType
  width: number
}
export type ComprehensiveDetailRow = { recordKey: string } & Record<string, string | number | null>
export interface ComprehensiveDetailData {
  available: boolean
  error: string
  source: string
  business: { key: BusinessKey; label: string }
  period: { startDate: string; endDate: string }
  columns: ComprehensiveDetailColumn[]
  page: number
  pageSize: number
  total: number
  totals?: { ticketCount: number; estimatedProfit: string | null }
  rows: ComprehensiveDetailRow[]
}
export interface ComprehensiveDiagnosisData {
  source: string
  available: boolean
  error: string
  current: ComprehensiveData
  previous: Pick<ComprehensiveData, 'available' | 'error' | 'period' | 'coverage' | 'metrics' | 'totalProfit'>
  changes: {
    totalProfit: string | null
    metrics: Record<BusinessKey, { count: number | null; profit: string | null }>
  }
  notes: string[]
}
export async function fetchComprehensive(scope: FilterScope, groupBy: ComprehensiveDimensionKey, sortBy: ComparisonSortKey = 'segments'): Promise<ComprehensiveData> {
  const { preset: _preset, ...params } = scope
  const response = await http.get<ApiEnvelope<ComprehensiveData>>('/v1/analysis/comprehensive', { params: { ...params, groupBy, sortBy } })
  if (!response.data.success) throw new Error(response.data.message)
  return response.data.data
}
export async function fetchComprehensiveDiagnosis(scope: FilterScope, groupBy: ComprehensiveDimensionKey): Promise<ComprehensiveDiagnosisData> {
  const { preset: _preset, ...params } = scope
  const response = await http.get<ApiEnvelope<ComprehensiveDiagnosisData>>('/v1/analysis/comprehensive/diagnosis', { params: { ...params, groupBy } })
  if (!response.data.success) throw new Error(response.data.message)
  return response.data.data
}
export async function fetchComprehensiveDetails(scope: FilterScope, businessType: BusinessKey, page = 1, pageSize = 50, segmentProfitOrder?: 'asc' | 'desc'): Promise<ComprehensiveDetailData> {
  const { preset: _preset, ...params } = scope
  const response = await http.get<ApiEnvelope<ComprehensiveDetailData>>('/v1/analysis/comprehensive/details', { params: { ...params, businessType, page, pageSize, segmentProfitOrder } })
  if (!response.data.success) throw new Error(response.data.message)
  return response.data.data
}
