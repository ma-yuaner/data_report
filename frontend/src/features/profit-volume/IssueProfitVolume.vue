<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Drawer as ADrawer } from 'ant-design-vue'
import type { ComprehensiveDetailData, DimensionKey, FilterScope } from '@/api/comprehensive'
import { fetchProfitVolumeDetails, fetchProfitVolumeDimension, profitGroups, type Drilldown, type ProfitGroup, type ProfitMetric } from '@/api/profitVolume'
import ProfitVolumeReport from './ProfitVolumeReport.vue'
import { formatProfitVolumeAmount, formatProfitVolumeCount } from './format'

const props = defineProps<{ startDate: string; endDate: string }>()
const labels = { platform: '平台', site: '站点', airline: '航司', product: '产品', policy: '政策员', supplier: '供应商', gds: 'GDS' } as const
const keys = Object.keys(labels) as DimensionKey[]
const groups = Object.keys(profitGroups) as ProfitGroup[]
const baseScope = computed<FilterScope>(() => ({
  preset: 'custom', startDate: props.startDate, endDate: props.endDate,
  platform: '', site: '', airline: '', product: '', policy: '', supplier: '', gds: '',
}))
const drill = ref<Drilldown>()
const filters = ref<Partial<Record<DimensionKey, {value: string; label: string}>>>({})
const scope = computed<FilterScope>(() => ({ ...baseScope.value,
  ...Object.fromEntries(Object.entries(filters.value).map(([key, value]) => [key, value.value])),
}))
const open = ref(false)
const available = computed(() => keys.filter(key => !filters.value[key]))
const dimension = ref<DimensionKey>('platform')
const details = ref(false)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const total = ref<ProfitMetric>()
const rows = ref<(ProfitMetric & {value: string; label: string})[]>([])
const detailData = ref<ComprehensiveDetailData & { ticketCount: number; unrecognizedTicketRecords: number }>()
const detailColumns = [
  { key: 'ticketNumber', title: '客票号', fixed: 'left' as const, width: 155 },
  { key: 'ticketRaw', title: '源票号', width: 165 },
  { key: 'orderReference', title: '订单号', width: 145 },
  ...[['ota_cname','平台'],['ota_site_cname','站点'],['airline_code','航司'],['ticket_product_raw','产品'],
    ['policy_operator','政策员'],['supplier_name','供应商'],['gds_code','GDS']]
    .map(([key,title]) => ({key,title,width:110})),
  { key: 'segmentCount', title: '航段数', width: 90, align: 'right' as const },
  { key: 'presaleProfit', title: '售前利润（元）', width: 145, align: 'right' as const },
].map(column => ({...column,dataIndex:column.key}))
const countColumns = ['ticketCount', 'unrecognizedTicketRecords', 'segmentCount']
const moneyColumns = ['profit', 'perSegmentProfit', 'presaleProfit']
const columns = [
  { title: '维度项', dataIndex: 'label', key: 'label', width: 240 },
  { title: '可识别票数', dataIndex: 'ticketCount', key: 'ticketCount', width: 110 },
  { title: '未识别记录', dataIndex: 'unrecognizedTicketRecords', key: 'unrecognizedTicketRecords', width: 110 },
  { title: '航段数', dataIndex: 'segmentCount', key: 'segmentCount', width: 85 },
  { title: '售前利润（元）', dataIndex: 'profit', key: 'profit', width: 145 },
  { title: '单段利润（元/段）', dataIndex: 'perSegmentProfit', key: 'perSegmentProfit', width: 145 },
  { title: '操作', key: 'action', width: 110 },
].map(column => ({
  ...column,
  align: countColumns.includes(column.key) || moneyColumns.includes(column.key) ? 'right' as const : 'left' as const,
}))
function formatCell(key: string, value: string | number | null | undefined) {
  if (moneyColumns.includes(key)) return formatProfitVolumeAmount(value)
  if (countColumns.includes(key)) return formatProfitVolumeCount(value == null ? null : Number(value))
  return value ?? '—'
}
function startDrill(selection: Drilldown) {
  drill.value = selection
  filters.value = {}
  dimension.value = 'platform'
  page.value = 1
  details.value = false
  open.value = true
}
function narrow(row: {value: string; label: string}) {
  filters.value = { ...filters.value, [dimension.value]: {value: row.value, label: row.label} }
  dimension.value = available.value[0] ?? dimension.value
}
function clear(key: DimensionKey) {
  const next = {...filters.value}
  delete next[key]
  filters.value = next
  dimension.value = key
}
function changeGroup(group: ProfitGroup) {
  if (drill.value && drill.value.group !== group) drill.value = { ...drill.value, group }
}
watch(baseScope, () => { open.value = false })
watch([open, drill, scope, dimension, details, page], async (_, _old, onCleanup) => {
  const currentDrill = drill.value
  if (!open.value || !currentDrill) return
  const request = new AbortController()
  onCleanup(() => request.abort())
  loading.value = true
  error.value = ''
  try {
    if (details.value) {
      const result = await fetchProfitVolumeDetails(scope.value, currentDrill, page.value, 50, request.signal)
      if (request.signal.aborted) return
      if ('columns' in result && result.available) detailData.value = result
      else { detailData.value = undefined; error.value = result.error }
    } else {
      const result = await fetchProfitVolumeDimension(scope.value, currentDrill, dimension.value, request.signal)
      if (request.signal.aborted) return
      if (result.available) { rows.value = result.rows; total.value = result.total }
      else { rows.value = []; total.value = undefined; error.value = result.error }
    }
  } catch (failure) {
    if (!request.signal.aborted) error.value = failure instanceof Error ? failure.message : '查询失败'
  } finally {
    if (!request.signal.aborted) loading.value = false
  }
})
</script>

<template>
  <ProfitVolumeReport :scope="baseScope" scope-label="出票分析" @drill="startDrill" />
  <a-drawer v-model:open="open" :width="'min(100%, 1180px)'" :title="details ? '逐票出票明细' : '出票日维度分析'">
    <div class="drill-scope">
      <strong>{{ drill?.date }} · {{ drill && profitGroups[drill.group] }}</strong>
      <a-space v-if="keys.some(key => filters[key])" wrap :size="[6, 6]">
        <a-tag v-for="key in keys.filter(key => filters[key])" :key="key" :closable="!details" @close.prevent="clear(key)">
          {{ labels[key] }} {{ filters[key]?.label }}
        </a-tag>
      </a-space>
    </div>
    <a-alert v-if="error" type="warning" :message="error" show-icon />
    <a-spin v-else :spinning="loading">
      <template v-if="details">
        <div class="detail-toolbar">
          <a-button @click="details = false">返回维度分析</a-button>
          <span v-if="detailData">
            共 {{ formatProfitVolumeCount(detailData.ticketCount) }} 票 · {{ formatProfitVolumeCount(detailData.total) }} 条出票记录 ·
            {{ formatProfitVolumeCount(detailData.unrecognizedTicketRecords) }} 条票号待识别
          </span>
        </div>
        <a-table class="drill-table" :columns="detailColumns" :data-source="detailData?.rows ?? []" row-key="recordKey" size="small"
          :scroll="{ x: 1470, y: 480 }" :pagination="{ current: page, pageSize: 50, total: detailData?.total ?? 0, showSizeChanger: false, showTotal: (value: number) => `共 ${value} 条记录`, onChange: (value: number) => page = value }">
          <template #bodyCell="{ column, text }">{{ formatCell(column.key, text) }}</template>
        </a-table>
      </template>
      <template v-else>
        <div class="drill-controls">
          <div class="control-row">
            <span class="control-label">类别</span>
            <a-space wrap :size="[6, 6]">
              <a-button v-for="group in groups" :key="group" size="small" :type="drill?.group === group ? 'primary' : 'default'"
                :aria-pressed="drill?.group === group" @click="changeGroup(group)">{{ profitGroups[group] }}</a-button>
            </a-space>
          </div>
          <div v-if="available.length" class="control-row">
            <span class="control-label">维度</span>
            <a-space wrap :size="[6, 6]">
              <a-button v-for="key in available" :key="key" size="small" :type="dimension === key ? 'primary' : 'default'"
                :aria-pressed="dimension === key" @click="dimension = key">{{ labels[key] }}</a-button>
            </a-space>
          </div>
        </div>
        <div class="drill-overview">
          <dl v-if="total" class="drill-metrics">
            <div><dt>可识别票数</dt><dd>{{ formatProfitVolumeCount(total.ticketCount) }}</dd></div>
            <div><dt>未识别记录</dt><dd>{{ formatProfitVolumeCount(total.unrecognizedTicketRecords) }}</dd></div>
            <div><dt>航段数</dt><dd>{{ formatProfitVolumeCount(total.segmentCount) }}</dd></div>
            <div><dt>售前利润（元）</dt><dd>{{ formatProfitVolumeAmount(total.profit) }}</dd></div>
            <div><dt>单段利润（元/段）</dt><dd>{{ formatProfitVolumeAmount(total.perSegmentProfit) }}</dd></div>
          </dl>
          <a-button type="primary" :disabled="!total?.recordCount || loading" @click="page = 1; detailData = undefined; details = true">
            查看逐票明细
          </a-button>
        </div>
        <a-table v-if="available.length" class="drill-table" :columns="columns" :data-source="rows" row-key="value" size="small"
          :scroll="{ x: 945 }" :pagination="{ pageSize: 10, hideOnSinglePage: true, showSizeChanger: false }">
          <template #bodyCell="{ column, text, record }">
            <a-button v-if="column.key === 'action'" type="link" size="small" @click="narrow(record)">按此项下钻</a-button>
            <template v-else>{{ formatCell(column.key, text) }}</template>
          </template>
        </a-table>
      </template>
    </a-spin>
  </a-drawer>
</template>

<style scoped>
.drill-scope, .detail-toolbar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px 12px;
  margin-bottom: 12px;
}
.drill-scope :deep(.ant-tag) { margin-inline-end: 0; white-space: normal; overflow-wrap: anywhere; }
.drill-controls { display: grid; gap: 8px; margin-bottom: 12px; }
.control-row { display: flex; align-items: baseline; gap: 12px; }
.control-label { color: #52627a; flex: none; }
.drill-overview {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  margin-bottom: 12px;
}
.drill-metrics { display: flex; flex-wrap: wrap; gap: 8px 22px; margin: 0; }
.drill-metrics dt { color: #52627a; }
.drill-metrics dd { margin: 2px 0 0; font-weight: 600; font-variant-numeric: tabular-nums; }
.drill-table :deep(td) { font-variant-numeric: tabular-nums; }
.drill-table :deep(td:first-child) { overflow-wrap: anywhere; }
</style>
