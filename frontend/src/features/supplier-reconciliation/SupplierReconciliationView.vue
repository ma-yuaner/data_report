<template>
  <main class="finance-page">
    <PageHeader eyebrow="" title="财务供应对账" description="" />
    <a-alert v-if="loadError" type="error" show-icon :message="loadError" />
    <a-tabs v-model:active-key="tab">
      <a-tab-pane key="summary" tab="对账汇总" />
      <a-tab-pane key="aging" tab="机票账龄" />
    </a-tabs>

    <FilterPanel class="reconciliation-filters" :instant="false" @reset="reset">
      <DateRangeField v-if="tab === 'summary'" v-model:start="draft.start" v-model:end="draft.end" class="summary-date-range" label="查看日期" allow-clear />
      <label><span>对账对象</span><a-select v-model:value="draft.suppliers" mode="multiple" show-search allow-clear option-filter-prop="label" :options="supplierOptions" placeholder="全部对账对象" /></label>
      <label><span>对象类型</span><a-select v-model:value="draft.type" allow-clear :options="objectTypeOptions" placeholder="全部类型" /></label>
      <label><span>币种</span><a-select v-model:value="draft.currencies" mode="multiple" show-search allow-clear option-filter-prop="label" :options="currencyOptions" placeholder="全部币种" /></label>
      <template #actions>
        <a-button v-if="tab === 'summary'" @click="queryDay(businessDate())">今天</a-button>
        <a-button v-if="tab === 'summary'" @click="queryDay(previousDate(businessDate()))">昨天</a-button>
        <a-button type="primary" @click="query">查询</a-button>
      </template>
    </FilterPanel>

    <a-card>
      <template #title>
        <a-checkbox :checked="allSelected" :indeterminate="selectedKeys.length > 0 && !allSelected" :disabled="!selectableRows.length" @update:checked="selectAll">
          {{ tab === 'summary' ? '对账对象汇总' : '对账对象余额汇总' }}
        </a-checkbox>
      </template>
      <template #extra>
        <a-space>
          <a-button v-if="canExport" :disabled="!selectedKeys.length" :loading="exporting" @click="exportSelected">导出</a-button>
          <a-button v-if="tab === 'aging'" @click="openVoided">已作废明细</a-button>
          <a-button v-if="tab === 'aging' && canEdit" type="primary" @click="openEditor()">新增账龄记录</a-button>
        </a-space>
      </template>
      <a-segmented v-if="tab === 'summary'" v-model:value="dimension" class="dimensions" :options="dimensionOptions" @change="page = 1" />
      <a-table row-key="id" :loading="loading" :columns="visibleColumns" :data-source="visibleRows" :row-selection="rowSelection" :pagination="pagination" :scroll="{ x: tableScrollWidth }" @change="changePage">
        <template #bodyCell="{ column, record }">
          <div v-if="column.key === 'reconciliationObject'" class="object-cell"><span class="object-name" :title="record.name || record.supplier">{{ record.name || record.supplier }}</span><a-tag>{{ record.type }}</a-tag></div>
          <template v-else-if="column.key === 'action'">
            <span v-if="record.saved === false" title="快照生成后可查看明细和导出">实时余额 · 待生成快照</span>
            <a-dropdown v-else-if="tab === 'summary'" :trigger="['click']">
              <a-button type="link">查看明细 <DownOutlined /></a-button>
              <template #overlay>
                <a-menu>
                  <a-menu-item key="aging" @click="openDetails(record, 'aging')">机票账龄</a-menu-item>
                  <a-menu-item key="system" @click="openDetails(record, 'system')">系统明细</a-menu-item>
                </a-menu>
              </template>
            </a-dropdown>
            <a-button v-else type="link" @click="openDetails(record)">查看明细</a-button>
          </template>
          <template v-else-if="column.key === 'latestPeriodRange'">{{ [record.coverageStartDate, record.coverageEndDate].filter(Boolean).join(' 至 ') || '—' }}</template>
          <template v-else-if="column.key === 'paymentType'">{{ record.paymentType || '—' }}</template>
          <template v-else-if="column.key === 'entity'">{{ record.entity || '—' }}</template>
          <template v-else-if="column.key === 'purchaseTotal'">{{ record.type === '供应商' ? (record.purchaseTotal ?? (record.purchaseStatus === 'PENDING' ? '待取数' : record.purchaseStatus === 'UNALLOCATED' ? '采购待归属' : '—')) : '无需计算' }}</template>
          <template v-else-if="column.key === 'purchaseRate'">{{ record.type === '供应商' ? (record.purchaseRate ?? '—') : '无需计算' }}</template>
          <template v-else-if="column.key === 'balance'">{{ formatSummaryAmount(record.balance) }}</template>
          <template v-else-if="column.key === 'pendingOriginal'">{{ record.type === '供应商' ? formatSummaryAmount(record.estimatedOriginal) : '无需计算' }}</template>
          <template v-else-if="column.key === 'pendingCny'">{{ record.type === '供应商' ? formatSummaryAmount(record.estimatedCny) : '无需计算' }}</template>
        </template>
      </a-table>
    </a-card>

    <a-drawer :open="detail !== null && !editorOpen && !historyOpen" root-class-name="supplier-detail-drawer" :root-style="{ left: 'var(--supplier-menu-width, 232px)' }" :title="(detail?.name || detail?.supplier) + ' · ' + (detailMode === 'summary' ? '对账明细' : '账龄历史')" width="100%" @close="detail = null">
      <template v-if="detail && detailMode === 'aging' && canEdit" #extra><a-button type="primary" @click="openEditor(undefined, detail)">新增明细</a-button></template>
      <template v-if="detail">
        <p>{{ detail.name || detail.supplier }} · {{ detail.type }} · {{ detailMode === 'summary' ? '查看日期' : '余额截至' }} {{ detail.date }} · 余额 {{ detail.balance }}</p>
        <a-tabs v-if="detailMode === 'summary'" v-model:active-key="detailTab">
          <a-tab-pane key="aging" tab="账龄明细" />
          <a-tab-pane key="system" tab="系统明细" />
        </a-tabs>
        <section v-if="detailMode === 'summary' && detailTab === 'system'" class="system-detail">
          <a-empty v-if="detail.type !== '供应商'" description="当前采购明细按 ERP 供应商查询" />
          <template v-else>
            <p v-if="detail.purchaseStartDate && detail.purchaseEndDate">采购区间 {{ detail.purchaseStartDate }} 至 {{ detail.purchaseEndDate }}</p>
            <a-alert v-if="detail.purchaseStatus === 'PENDING'" type="warning" message="采购待取数" show-icon />
            <a-alert v-if="detail.purchaseStatus === 'UNALLOCATED'" type="warning" message="ERP 采购未区分汇总维度，当前组采购待归属" show-icon />
            <p v-if="purchaseResult && detail.purchaseStatus !== 'UNALLOCATED'">采购总额 {{ purchaseResult.totalAmount ?? '—' }} · 预估平均汇率 {{ purchaseResult.averageRate ?? '—' }}</p>
            <a-table size="small" :columns="purchaseColumns" :data-source="purchaseResult?.rows ?? []" :loading="purchaseLoading" :pagination="{ defaultPageSize: 30, showSizeChanger: true, showTotal }" :scroll="{ x: 1180 }" />
          </template>
        </section>
        <template v-else>
          <a-select v-if="detailMode === 'aging'" v-model:value="historyKind" allow-clear :options="kindOptions" placeholder="全部结算类型" class="history-filter" />
          <a-table row-key="id" size="small" :loading="detailLoading" :columns="historyColumns" :data-source="detailRows" :pagination="{ defaultPageSize: 30, showSizeChanger: true, pageSizeOptions: ['10', '20', '30', '50', '100'], showTotal }" :scroll="{ x: detailMode === 'summary' ? 1260 : 2100 }">
            <template #bodyCell="{ column, record }">
              <div v-if="column.key === 'reconciliationObject'" class="object-cell"><span class="object-name" :title="record.objectName || record.supplier">{{ record.objectName || record.supplier }}</span><a-tag>{{ record.objectType || objectTypeByName.get(record.supplier) }}</a-tag></div>
              <a-space v-else-if="column.key === 'flags'">
                <a-tag v-if="record.deposit">押金</a-tag><a-tag v-if="record.latestPeriod" color="blue">最新账期</a-tag>
              </a-space>
              <template v-else-if="column.key === 'period'">{{ record.periodStart && record.periodEnd ? record.periodStart + ' 至 ' + record.periodEnd : '—' }}</template>
              <a-space v-else-if="column.key === 'action'" :size="0">
                <a-button v-if="detailMode === 'aging' && canEdit" type="link" size="small" @click="openEditor(record)">修改</a-button>
                <a-button type="link" size="small" @click="openRecordHistory(record)">操作日志</a-button>
              </a-space>
            </template>
          </a-table>
        </template>
      </template>
    </a-drawer>

    <a-drawer :open="voidedOpen && !historyOpen" title="已作废机票账龄明细" root-class-name="supplier-detail-drawer"
      :root-style="{ left: 'var(--supplier-menu-width, 232px)' }" width="100%" :z-index="1100" @close="voidedOpen = false">
      <a-alert v-if="voidedError" type="error" :message="voidedError" show-icon />
      <a-table row-key="id" size="small" :loading="voidedLoading" :columns="voidedColumns"
        :data-source="voidedRows" :scroll="{ x: 2100 }" :pagination="{ defaultPageSize: 10 }">
        <template #bodyCell="{ column, record }">
          <div v-if="column.key === 'reconciliationObject'" class="object-cell"><span class="object-name" :title="record.objectName || record.supplier">{{ record.objectName || record.supplier }}</span><a-tag>{{ record.objectType || objectTypeByName.get(record.supplier) }}</a-tag></div>
          <a-space v-else-if="column.key === 'flags'">
            <a-tag v-if="record.deposit">押金</a-tag><a-tag v-if="record.latestPeriod" color="blue">最新账期</a-tag>
          </a-space>
          <template v-else-if="column.key === 'period'">{{ record.periodStart && record.periodEnd ? record.periodStart + ' 至 ' + record.periodEnd : '—' }}</template>
          <a-button v-else-if="column.key === 'history'" type="link" size="small" @click="openRecordHistory(record)">操作日志</a-button>
        </template>
      </a-table>
    </a-drawer>

    <a-drawer :open="historyOpen" :title="historyTitle" width="min(100%, 780px)" :z-index="1200" @close="historyOpen = false">
      <a-alert v-if="historyError" type="error" :message="historyError" show-icon />
      <a-spin v-else :spinning="historyLoading">
        <a-empty v-if="!historyLoading && !historyEntries.length" description="暂无操作日志" />
        <a-timeline v-else-if="historyEntries.length" class="history-timeline">
          <a-timeline-item v-for="item in historyEntries" :key="item.version" :color="item.action === 'VOID' ? 'red' : 'blue'">
            <div class="history-event">
              <strong>{{ historyActions[item.action] || item.action }}</strong>
              <span> · {{ item.actor }} · {{ item.at.replace('T', ' ').slice(0, 16) }}</span>
            </div>
            <template v-if="item.action === 'CREATE'">
              <div>{{ creationHistorySummary(item) }}</div>
              <details v-if="item.changes.length" class="history-create-details">
                <summary>查看录入详情</summary>
                <ul class="history-changes">
                  <li v-for="change in item.changes" :key="change.field">
                    {{ historyFields[change.field] || change.field }}：{{ displayHistoryValue(change.after) }}
                  </li>
                </ul>
              </details>
            </template>
            <ul v-else-if="item.changes.length" class="history-changes">
              <li v-for="change in item.changes" :key="change.field">
                <span>{{ historyFields[change.field] || change.field }}：</span>
                {{ displayHistoryValue(change.before) }} → {{ displayHistoryValue(change.after) }}
              </li>
            </ul>
          </a-timeline-item>
        </a-timeline>
      </a-spin>
    </a-drawer>

    <a-drawer :open="editorOpen" :title="editorTitle" width="min(100%, 760px)" :z-index="1020" :mask-closable="false" @close="editorOpen = false">
      <a-alert v-if="editorError" type="error" :message="editorError" show-icon class="editor-error" />
      <div class="record-classification">
        <label><span>记录类型</span><a-select v-model:value="entry.kind" :disabled="Boolean(entry.id)" :options="kindOptions" @change="changeEntryKind" /></label>
        <label v-if="!isOpening"><span><span class="required-mark" aria-hidden="true">*</span>押金（不计入余额）</span><a-radio-group v-model:value="entry.deposit" aria-label="是否为押金" aria-required="true" :options="yesNoOptions" /></label>
        <label v-if="!isOpening"><span><span class="required-mark" aria-hidden="true">*</span>最新账期（影响采购补算）</span><a-radio-group v-model:value="entry.latestPeriod" aria-label="是否为最新账期" aria-required="true" :options="yesNoOptions" /></label>
      </div>
      <fieldset class="editor-section"><legend>业务信息</legend><FormGrid>
        <label><span><span class="required-mark" aria-hidden="true">*</span>付款类型</span><a-select v-model:value="entry.paymentType" :options="paymentTypeOptions" @change="changePaymentType" /></label>
        <label><span><span class="required-mark" aria-hidden="true">*</span>对象类型</span><a-select v-model:value="entry.objectType" :options="editorTypeOptions" placeholder="请选择对象类型" @change="changeObjectType" /></label>
        <label><span><span class="required-mark" aria-hidden="true">*</span>{{ entry.objectType || '对账对象' }}</span><a-auto-complete v-model:value="entry.objectName" :disabled="!entry.objectType" :options="editorObjectOptions" :filter-option="filterObjectOption" :placeholder="entry.objectType ? '请选择或输入名称' : '请先选择对象类型'" @focus="loadReferenceNames(entry.objectType)" @select="selectObject" @blur="resolveObject" /><small v-if="entry.objectType && referenceStatus[referenceKey(entry.objectType)]">{{ referenceStatus[referenceKey(entry.objectType)] }}</small></label>
        <label><span>签约主体</span><a-input :value="entry.entity" readonly placeholder="随对账对象带出" /></label>
        <label v-if="!isOpening"><span><span class="required-mark" aria-hidden="true">*</span>{{ transfer ? '收/付款日期' : '收到账单日期' }}</span><DateField v-model="entry.settlementDate" /></label>
        <DateRangeField v-if="!isOpening" v-model:start="entry.periodStart" v-model:end="entry.periodEnd" class="summary-date-range" label="账单日期区间" allow-clear />
        <label class="form-span"><span>{{ isOpening ? '备注' : '账期备注' }}</span><a-input v-model:value="entry.note" /></label>
      </FormGrid></fieldset>
      <fieldset class="editor-section"><legend>{{ isOpening ? '余额信息' : '对账对象账单' }}</legend><FormGrid>
        <label><span>{{ entry.kind }}币种</span><a-select v-model:value="entry.currency" show-search :options="billingCurrencyOptions" placeholder="请选择币种" /></label>
        <label><span><span class="required-mark" aria-hidden="true">*</span>{{ entry.kind }}金额-原币（可为负数）</span><a-input v-model:value="entry.amount" inputmode="decimal" /></label>
        <label v-if="isPayment"><span>出具账单汇率</span><a-input :value="entry.rate" :readonly="Boolean(financeRate)" placeholder="可手工填写" @update:value="setManualRate" /><small v-if="billRateIssueTime && (financeRate || billRateCandidateSelected)">财务交易时间 {{ billRateIssueTime }}</small><small v-if="billRateHint && (!billRateCandidates.length || showBillRateCandidates)">{{ billRateHint }}</small><a-space v-if="showBillRateCandidates" wrap>
          <a-button v-for="rate in billRateCandidates" :key="rate" size="small" :type="entry.rate === rate ? 'primary' : 'default'" @click="selectBillRate(rate)">{{ rate }}</a-button>
        </a-space></label>
        <label v-if="isPayment"><span>出具账单人民币金额</span><a-input :value="convertedCny" readonly /></label>
      </FormGrid></fieldset>
      <fieldset v-if="isPayment" class="editor-section"><legend>实际付款</legend><FormGrid>
        <label><span><span class="required-mark" aria-hidden="true">*</span>实付币种</span><a-select v-model:value="entry.cashCurrency" allow-clear show-search :loading="erpCurrenciesLoading" :options="erpCurrencyOptions" placeholder="输入币种搜索并选择" @focus="loadErpCurrencies" /><small v-if="erpCurrenciesError">{{ erpCurrenciesError }}</small></label>
        <label><span><span class="required-mark" aria-hidden="true">*</span>我司实付金额（正数）</span><a-input v-model:value="entry.cashAmount" inputmode="decimal" /></label>
        <label><span>付款账户</span><a-select :value="entry.account || undefined" allow-clear show-search
          :loading="referenceStatus.cards === '正在加载 ERP 名称…'" :options="paymentAccountOptions"
          placeholder="输入付款账户搜索并选择" @focus="loadReferenceNames('信用卡')"
          @update:value="entry.account = typeof $event === 'string' ? $event : ''" />
          <small v-if="referenceStatus.cards">{{ referenceStatus.cards }}</small>
        </label>
        <label><span>我司承担手续费币种</span><a-select v-model:value="entry.feeCurrency" allow-clear show-search :loading="erpCurrenciesLoading" :options="erpCurrencyOptions" placeholder="输入币种搜索并选择" @focus="loadErpCurrencies" /></label>
        <label><span>我司承担手续费金额</span><a-input v-model:value="entry.feeAmount" inputmode="decimal" /></label>
      </FormGrid></fieldset>
      <FormGrid v-if="!isOpening"><label class="form-span"><span>财务资金管理收付款备注</span><a-input v-model:value="entry.transferNote" /></label></FormGrid>
      <template #footer>
        <a-space class="editor-actions">
          <a-button :disabled="saving" @click="editorOpen = false">取消</a-button>
          <a-button type="primary" :loading="saving" @click="save">保存记录</a-button>
        </a-space>
      </template>
    </a-drawer>
  </main>
</template>

<script setup lang="ts">
import 'dayjs/locale/zh-cn'
import { computed, reactive, ref, watch } from 'vue'
import { AutoComplete as AAutoComplete, message } from 'ant-design-vue'
import { DownOutlined } from '@ant-design/icons-vue'
import type { TableColumnsType, TableProps } from 'ant-design-vue'
import PageHeader from '@/components/PageHeader.vue'
import FilterPanel from '@/components/FilterPanel.vue'
import DateField from '@/components/DateField.vue'
import DateRangeField from '@/components/DateRangeField.vue'
import FormGrid from '@/components/FormGrid.vue'
import { ApiError, http, type ApiEnvelope } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { useComprehensiveExportStore } from '@/stores/comprehensiveExports'
import { objectTypes, type AgingRecord } from './model'

function formatSummaryAmount(value: string | number | null | undefined): string {
  if (value == null || value === '') return '—'
  const raw = String(value)
  if (/^[+-]?0(?:\.0+)?e[+-]?\d+$/i.test(raw)) return '0.00'
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(raw)
  if (!match) return raw
  const fraction = (match[3] ?? '').padEnd(3, '0')
  const cents = BigInt(match[2] + fraction.slice(0, 2)) + (fraction[2]! >= '5' ? 1n : 0n)
  const digits = String(cents).padStart(3, '0')
  const sign = cents === 0n ? '' : match[1]
  return `${sign}${digits.slice(0, -2)}.${digits.slice(-2)}`
}

type ObjectType = typeof objectTypes[number]
interface Summary {
  id: number
  supplier: string
  name: string
  type: ObjectType
  currency: string
  date: string
  balance: string
  paymentType?: string
  entity?: string
  coverageStartDate?: string | null
  coverageEndDate?: string | null
  purchaseStartDate?: string | null
  purchaseEndDate?: string | null
  purchaseTotal?: string | null
  purchaseRate?: string | null
  estimatedOriginal?: string | null
  estimatedCny?: string | null
  purchaseStatus?: 'READY' | 'PENDING' | 'NOT_APPLICABLE' | 'UNALLOCATED'
  saved?: boolean
}
interface LedgerResponse { records: AgingRecord[]; groups: Summary[] }
const ledgerPath = '/v1/finance/reconciliation'
const auth = useAuthStore()
const canEdit = computed(() => Boolean(auth.user?.isAdmin || auth.user?.permissions?.includes('finance.reconciliation.edit')))
const canExport = computed(() => Boolean(auth.user?.isAdmin || auth.user?.permissions?.includes('finance.reconciliation.export')))
const exportTasks = useComprehensiveExportStore()
const exporting = ref(false)
const tab = ref('summary')
const dimension = ref('supplier')
const detailTab = ref('aging')
const detailMode = ref('summary')
const historyKind = ref<AgingRecord['kind']>()
const detail = ref<Summary | null>(null)
interface PurchaseResult {
  totalAmount: string | null
  averageRate: string | null
  rows: { key: number; issueTime: string; otaOrderNo: string; ticketNo: string; supplier: string; amount: string | null; rate: string | null; cardName: string | null }[]
}
const purchaseResult = ref<PurchaseResult>()
const purchaseLoading = ref(false)
let purchaseRequest = 0
const purchaseColumns = [
  { title: '出票时间', dataIndex: 'issueTime', width: 170 }, { title: 'OTA 订单号', dataIndex: 'otaOrderNo', width: 160 },
  { title: '票号', dataIndex: 'ticketNo', width: 150 }, { title: '供应商', dataIndex: 'supplier', width: 200 },
  { title: '采购总额', dataIndex: 'amount', width: 130 }, { title: '出票汇率', dataIndex: 'rate', width: 130 },
  { title: '支付卡名称', dataIndex: 'cardName', width: 200 },
]
const businessDate = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Shanghai' }).format(new Date())
const records = ref<AgingRecord[]>([])
const historicalRecords = ref<AgingRecord[]>([])
const detailLoading = ref(false)
const loading = ref(false)
const saving = ref(false)
const loadError = ref('')
const summaries = ref<Summary[]>([])
const reportRows = ref<Summary[]>([])
let loadRequest = 0
const page = ref(1)
const pageSize = ref(30)
const selectedKeys = ref<number[]>([])
const initialFilter = () => ({ suppliers: [] as string[], currencies: [] as string[], type: undefined as string | undefined, start: '', end: '' })
const draft = reactive(initialFilter())
const filters = ref(initialFilter())
const objectTypeByName = computed(() => new Map(summaries.value.map(row => [row.supplier, row.type])))
const objectTypeOptions = objectTypes.map(type => ({ label: type, value: type }))
const supplierOptions = computed(() => objectTypes.map(type => ({
  label: type,
  options: [...new Map([...summaries.value, ...reportRows.value].filter(row => row.type === type).map(row => [row.supplier, row.name || row.supplier]))]
    .map(([value, label]) => ({ label, value })),
})))
const currencyOptions = computed(() => [...new Set([...summaries.value, ...reportRows.value].map(row => row.currency))].map(value => ({ value, label: value })))
const kindOptions = ['账单', '付款', '收款', '期初余额'].map(value => ({ value, label: value }))
const yesNoOptions = [{ label: '是', value: true }, { label: '否', value: false }]
const paymentTypeOptions = ['预充值', '期结付款', '信用还款'].map(value => ({ value, label: value }))
const dimensionOptions = [{ value: 'supplier', label: '按对账对象' }, { value: 'date', label: '按日期' }]
const visibleRows = computed(() => {
  const { suppliers, currencies, type, start, end } = filters.value
  const source = tab.value === 'summary' ? reportRows.value : summaries.value
  return source.filter(row => (!suppliers.length || suppliers.includes(row.supplier)) &&
    (!type || row.type === type) && (!currencies.length || currencies.includes(row.currency)) && (tab.value !== 'summary' || ((!start || row.date >= start) && (!end || row.date <= end))))
})
const selectableRows = computed(() => visibleRows.value.filter(row => row.saved !== false))
const rowSelection = computed<NonNullable<TableProps<Summary>['rowSelection']>>(() => ({
  selectedRowKeys: selectedKeys.value,
  hideSelectAll: true,
  getCheckboxProps: row => ({ disabled: row.saved === false }),
  onChange: keys => { selectedKeys.value = keys.map(Number) },
}))
const allSelected = computed(() => selectableRows.value.length > 0 && selectableRows.value.every(row => selectedKeys.value.includes(row.id)))
function selectAll(checked: boolean) {
  selectedKeys.value = checked ? selectableRows.value.map(row => row.id) : []
}
async function exportSelected() {
  if (!canExport.value || exporting.value) return
  const keys = new Set(selectedKeys.value)
  const selected = selectableRows.value.filter(row => keys.has(row.id))
    .map(({ type, supplier, currency, date }) => ({ type, supplier, currency, date }))
  const summary = tab.value === 'summary'
  if (!selected.length) {
    void message.warning('请勾选要导出的记录。')
    return
  }
  exporting.value = true
  try {
    const task = await exportTasks.createBackground(summary ? 'finance_reconciliation_summary' : 'finance_reconciliation_aging', { selected })
    void message.success(task.reused ? '已打开同一批记录的导出任务。' : '已加入统一导出任务。')
  } catch (error) {
    void message.error(error instanceof Error ? error.message : '创建财务对账导出任务失败。')
  } finally {
    exporting.value = false
  }
}
const showTotal = (total: number) => `共 ${total.toLocaleString('zh-CN')} 项`
const pagination = computed(() => ({ current: page.value, pageSize: pageSize.value, total: visibleRows.value.length, showSizeChanger: true, pageSizeOptions: ['10', '20', '30', '50', '100'], showTotal }))
const dateColumn = computed(() => ({
  title: tab.value === 'summary' ? '查看日期' : '截至日期',
  dataIndex: 'date',
  width: tab.value === 'summary' ? 126 : undefined,
}))
const supplierColumn = { title: '对账对象', key: 'reconciliationObject', width: 220 }
const currencyColumn = computed(() => ({
  title: '币种',
  dataIndex: 'currency',
  width: tab.value === 'summary' ? 84 : undefined,
}))
const visibleColumns = computed<TableColumnsType<Summary>>(() => {
  const byDate = tab.value === 'summary' && dimension.value === 'date'
  const objectColumn = tab.value === 'summary' ? { ...supplierColumn, fixed: 'left' as const } : supplierColumn
  const dimensions = tab.value === 'summary' ? [
    { title: '最新账期', key: 'latestPeriodRange', width: 230 },
    { title: '付款类型', key: 'paymentType', width: 115 },
    { title: '签约主体', key: 'entity', width: 170 },
  ] : []
  return [
    objectColumn,
    ...(byDate ? [dateColumn.value, currencyColumn.value, ...dimensions]
      : [currencyColumn.value, ...dimensions, dateColumn.value]),
    { title: '余额', key: 'balance', dataIndex: 'balance', align: 'right', width: tab.value === 'summary' ? 120 : undefined },
    ...(tab.value === 'summary' ? [
      { title: '采购总价', key: 'purchaseTotal', align: 'right' as const, width: 120 },
      { title: '预估金额-原币', key: 'pendingOriginal', align: 'right' as const, width: 142 },
      { title: '预估平均汇率', key: 'purchaseRate', align: 'right' as const, width: 142 },
      { title: '预估金额-CNY', key: 'pendingCny', align: 'right' as const, width: 145 },
    ] : []),
    { title: '操作', key: 'action', fixed: 'right', width: tab.value === 'summary' ? 124 : 100 },
  ]
})
const tableScrollWidth = computed(() => tab.value === 'summary'
  ? visibleColumns.value.reduce((width, column) => width + Number(column.width ?? 0), 48)
  : 650)
const summaryDetailColumns: TableColumnsType<AgingRecord> = [
  { title: '付款类型', dataIndex: 'paymentType' }, { title: '签约主体', dataIndex: 'entity' },
  supplierColumn, { title: '币种', dataIndex: 'currency' },
  { title: '结算类型', dataIndex: 'kind' }, { title: '收/付款日期', dataIndex: 'settlementDate' },
  { title: '录入日期', dataIndex: 'enteredDate' }, { title: '账期', key: 'period' },
  { title: '对账对象余额', dataIndex: 'amount', align: 'right' }, { title: '账期备注', dataIndex: 'note' }, { title: '标识', key: 'flags' },
]
const detailColumns: TableColumnsType<AgingRecord> = [
  ...summaryDetailColumns,
  { title: '出具账单汇率', dataIndex: 'rate' }, { title: '出具账单人民币金额', dataIndex: 'issuedCny' },
  { title: '实际结算币种', dataIndex: 'cashCurrency' }, { title: '实际结算金额', dataIndex: 'cashAmount' },
  { title: '手续费币种', dataIndex: 'feeCurrency' }, { title: '手续费金额', dataIndex: 'feeAmount' },
  { title: '结算账户', dataIndex: 'account' }, { title: '财务资金管理收付款备注', dataIndex: 'transferNote' },
]
const historyColumns = computed<TableColumnsType<AgingRecord>>(() => detailMode.value === 'summary'
  ? summaryDetailColumns
  : [...detailColumns, { title: '操作', key: 'action', fixed: 'right', width: canEdit.value ? 146 : 100 }])
type HistoryValue = string | boolean | null
interface HistoryChange { field: string; before: HistoryValue; after: HistoryValue }
interface HistoryEntry { version: number; action: string; actor: string; at: string; changes: HistoryChange[] }

const historyActions: Record<string, string> = { CREATE: '新增', UPDATE: '修改', VOID: '作废', BACKFILL: '定时补填汇率' }
const historyFields: Record<string, string> = {
  supplier: '对象标识', objectName: '对账对象', objectType: '对象类型', entity: '签约主体', currency: '币种',
  paymentType: '付款类型', note: '账期备注', cashCurrency: '实际结算币种', feeCurrency: '手续费币种',
  account: '结算账户', transferNote: '财务资金管理收付款备注', amount: '原币金额', rate: '出具账单汇率',
  issuedCny: '出具账单人民币金额', cashAmount: '实际结算金额', feeAmount: '手续费金额',
  kind: '结算类型', settlementDate: '业务日期', periodStart: '账期开始', periodEnd: '账期结束',
  enteredDate: '录入日期', deposit: '押金', latestPeriod: '最新账期', latestPeriodAt: '最新账期生效日',
  status: '状态', rateSource: '汇率来源', rateIssueTime: '财务交易时间',
}
function displayHistoryValue(value: HistoryValue) {
  if (typeof value === 'boolean') return value ? '是' : '否'
  return value || '—'
}
function creationHistorySummary(item: HistoryEntry) {
  const values = new Map(item.changes.map(change => [change.field, change.after]))
  const [whole, fraction = ''] = String(values.get('amount') ?? '').split('.')
  const decimals = fraction.replace(/0+$/, '')
  const amount = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ',') + (decimals ? `.${decimals}` : '')
  const currency = values.get('currency')
  const total = [amount, currency].filter(Boolean).join(' ')
  return [values.get('kind') ? `新增${values.get('kind')}` : '新增账龄记录',
    values.get('objectName'), total].filter(Boolean).join(' · ')
}
const historyOpen = ref(false)
const historyLoading = ref(false)
const historyError = ref('')
const historyTitle = ref('')
const historyEntries = ref<HistoryEntry[]>([])
let historyRequest = 0
async function openRecordHistory(record: AgingRecord) {
  const request = ++historyRequest
  historyOpen.value = true
  historyLoading.value = true
  historyError.value = ''
  historyTitle.value = `操作日志 · ${record.objectName || record.supplier} · #${record.id}`
  historyEntries.value = []
  try {
    const response = await http.get<ApiEnvelope<HistoryEntry[]>>(`${ledgerPath}/records/${record.id}/history`)
    if (request === historyRequest) historyEntries.value = response.data.data
  } catch (error) {
    if (request === historyRequest) historyError.value = error instanceof Error ? error.message : '操作日志加载失败。'
  } finally {
    if (request === historyRequest) historyLoading.value = false
  }
}

const voidedOpen = ref(false)
const voidedLoading = ref(false)
const voidedError = ref('')
const voidedRows = ref<AgingRecord[]>([])
const voidedColumns: TableColumnsType<AgingRecord> = [
  ...detailColumns, { title: '操作', key: 'history', fixed: 'right', width: 100 },
]
async function openVoided() {
  voidedOpen.value = true
  if (voidedLoading.value) return
  voidedError.value = ''
  voidedRows.value = []
  voidedLoading.value = true
  try {
    const response = await http.get<ApiEnvelope<AgingRecord[]>>(`${ledgerPath}/records/voided`)
    voidedRows.value = response.data.data
  } catch (error) {
    voidedError.value = error instanceof Error ? error.message : '已作废明细加载失败。'
  } finally {
    voidedLoading.value = false
  }
}
const detailRows = computed(() => {
  const group = detail.value
  if (!group) return []
  const source = detailMode.value === 'summary' ? historicalRecords.value : records.value
  return source.filter(row => row.supplier === group.supplier && row.currency === group.currency && row.objectType === group.type &&
    (detailMode.value === 'summary' || !historyKind.value || row.kind === historyKind.value))
    .sort((a, b) => b.enteredDate.localeCompare(a.enteredDate) || b.id - a.id)
})

watch(tab, reset)
async function loadData() {
  const request = ++loadRequest
  loading.value = true
  loadError.value = ''
  const { start, end } = filters.value
  try {
    if (tab.value === 'summary') {
      const reports = await http.get<ApiEnvelope<Summary[]>>(`${ledgerPath}/summaries`, {
        params: { start: start || undefined, end: end || undefined },
      })
      if (request === loadRequest) reportRows.value = reports.data.data
    } else {
      const ledger = await http.get<ApiEnvelope<LedgerResponse>>(`${ledgerPath}/records`)
      if (request !== loadRequest) return
      records.value = ledger.data.data.records
      summaries.value = ledger.data.data.groups
    }
  } catch (error) {
    if (request === loadRequest) loadError.value = error instanceof Error ? error.message : '财务对账数据加载失败。'
  } finally {
    if (request === loadRequest) loading.value = false
  }
}
function changePage(next: { current?: number; pageSize?: number }) {
  page.value = next.pageSize !== pageSize.value ? 1 : next.current ?? 1
  pageSize.value = next.pageSize ?? pageSize.value
}
function query() {
  if (tab.value === 'summary' && (Boolean(draft.start) !== Boolean(draft.end) || draft.start > draft.end)) {
    void message.warning('请填写有效的查看日期范围')
    return
  }
  filters.value = { ...draft, suppliers: [...draft.suppliers], currencies: [...draft.currencies] }
  selectedKeys.value = []
  page.value = 1
  void loadData()
}
function queryDay(day: string) {
  draft.start = day
  draft.end = day
  query()
}
function reset() {
  Object.assign(draft, initialFilter())
  query()
}
function openDetails(row: Summary, section: 'aging' | 'system' = 'aging') {
  const request = ++purchaseRequest
  purchaseResult.value = undefined
  detailMode.value = tab.value
  detail.value = row
  detailTab.value = section
  historyKind.value = undefined
  historicalRecords.value = []
  detailLoading.value = false
  purchaseLoading.value = false
  if (detailMode.value === 'summary') void loadSummaryDetails(row, request)
}

async function loadSummaryDetails(row: Summary, request: number) {
  detailLoading.value = purchaseLoading.value = true
  try {
    const result = await http.get<ApiEnvelope<{ records: AgingRecord[]; purchases: PurchaseResult }>>(
      `${ledgerPath}/summaries/${row.id}/details`,
    )
    if (request !== purchaseRequest || detail.value !== row) return
    historicalRecords.value = result.data.data.records
    const purchases = result.data.data.purchases
    purchaseResult.value = { ...purchases, rows: purchases.rows.map((item, key) => ({ ...item, key })) }
  } catch (error) {
    if (request === purchaseRequest && detail.value === row) {
      void message.error(error instanceof Error ? error.message : '对账明细加载失败。')
    }
  } finally {
    if (request === purchaseRequest) detailLoading.value = purchaseLoading.value = false
  }
}

function shiftDate(value: string, days: number) {
  const day = new Date(`${value}T00:00:00Z`)
  day.setUTCDate(day.getUTCDate() + days)
  return day.toISOString().slice(0, 10)
}
const previousDate = (value: string) => shiftDate(value, -1)

const blankEntry = () => ({
  id: 0, version: undefined as number | undefined, supplier: '', currency: '', kind: '账单' as AgingRecord['kind'], settlementDate: businessDate(),
  enteredDate: businessDate(), periodStart: '', periodEnd: '', note: '', amount: '', deposit: undefined as boolean | undefined,
  latestPeriod: undefined as boolean | undefined, paymentType: '期结付款', entity: '', rate: '', issuedCny: '', cashCurrency: '',
  cashAmount: '', account: '', feeCurrency: '', feeAmount: '', transferNote: '', latestPeriodAt: '', effectiveFrom: '',
  objectType: undefined as ObjectType | undefined, objectName: '',
})
const entry = reactive(blankEntry())
const isOpening = computed(() => entry.kind === '期初余额')
const normalizeObjectName = (name: string) => name.normalize('NFKC').replace(/\s+/gu, '').toLowerCase()
type ReferenceKey = '供应商' | 'cards'
interface ObjectReference { id: string; name: string; company: string | null; currency: string | null }
interface ObjectOption { label: string; value: string; reference?: ObjectReference }
const referenceKey = (type: ObjectType): ReferenceKey => type === '供应商' ? '供应商' : 'cards'
const referenceNames = reactive<Partial<Record<ReferenceKey, ObjectReference[]>>>({})
const referenceStatus = reactive<Partial<Record<ReferenceKey, string>>>({})
const paymentAccountOptions = computed(() => {
  const names = new Set((referenceNames.cards ?? []).map(card => card.name))
  if (entry.account) names.add(entry.account)
  return [...names].map(name => ({ label: name, value: name }))
})
async function loadReferenceNames(type: ObjectType | undefined) {
  if (!type) return
  const key = referenceKey(type)
  if (referenceNames[key] || referenceStatus[key] === '正在加载 ERP 名称…') return
  referenceStatus[key] = '正在加载 ERP 名称…'
  try {
    const response = await http.get<ApiEnvelope<ObjectReference[]>>('/v1/finance/reconciliation/objects', { params: { type } })
    referenceNames[key] = response.data.data
    referenceStatus[key] = ''
  } catch (error) {
    referenceStatus[key] = error instanceof Error ? error.message : 'ERP 名称暂不可用。'
  }
}
const editorObjectOptions = computed(() => {
  const type = entry.objectType
  if (!type) return []
  const options = new Map<string, ObjectOption>()
  for (const reference of referenceNames[referenceKey(type)] ?? []) {
    const value = type === '供应商'
      ? `erp-supplier:${reference.id}`
      : `erp-card:${reference.id}`
    options.set(value, { value, label: reference.name, reference })
  }
  return [...options.values()]
})
function filterObjectOption(input: string, option?: { label?: string }) {
  return normalizeObjectName(option?.label ?? '').includes(normalizeObjectName(input))
}
function changeObjectType() {
  Object.assign(entry, { supplier: '', objectName: '', currency: '', entity: '', rate: '' })
  void loadReferenceNames(entry.objectType)
}
const editorTypeOptions = computed(() => entry.paymentType === '信用还款'
  ? objectTypeOptions.filter(option => option.value === '信用卡') : objectTypeOptions)
function changePaymentType() {
  if (entry.paymentType === '信用还款' && entry.objectType !== '信用卡') {
    entry.objectType = '信用卡'
    changeObjectType()
  }
}
function selectObject(value: unknown) {
  const option = editorObjectOptions.value.find(item => item.value === value)
  if (!option) return
  entry.objectName = option.label
  entry.supplier = option.value
  fillSupplierFields('', option.reference)
}
function resolveObject() {
  const normalized = normalizeObjectName(entry.objectName)
  if (!entry.objectType || !normalized) {
    entry.supplier = ''
    return
  }
  const matches = editorObjectOptions.value.filter(option => normalizeObjectName(option.label) === normalized)
  if (matches.some(option => option.value === entry.supplier)) return
  if (!matches.length && entry.supplier && summaries.value.some(group => group.type === entry.objectType && group.supplier === entry.supplier && normalizeObjectName(group.name || group.supplier) === normalized)) return
  const erpMatches = matches.filter(option => option.reference)
  if (erpMatches.length > 1) {
    entry.supplier = ''
    return
  }
  const match = erpMatches[0] ?? matches[0]
  entry.objectName = match?.label ?? entry.objectName.trim()
  const key = match?.value ?? JSON.stringify([entry.objectType, normalized])
  if (key === entry.supplier) return
  entry.supplier = key
  fillSupplierFields('', match?.reference)
}
const isPayment = computed(() => entry.kind === '付款')
const transfer = computed(() => isPayment.value || entry.kind === '收款')
const isAmount = (value: string) => /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(value.trim()) && Number.isFinite(Number(value))
const convertedCny = computed(() => {
  if (!isAmount(entry.amount) || !entry.rate || Number(entry.rate) <= 0) return ''
  return (Number(entry.amount) * Number(entry.rate)).toFixed(2)
})
function changeEntryKind() {
  entry.issuedCny = ''
  changePaymentType()
}
function fillSupplierFields(preferredCurrency = '', reference?: ObjectReference) {
  const groups = summaries.value.filter(row => row.supplier === entry.supplier)
  entry.currency = reference ? (reference.currency || '') : ((groups.find(row => row.currency === preferredCurrency) ?? groups[0])?.currency ?? '')
  entry.entity = reference ? (reference.company || '') : (records.value.find(row => row.supplier === entry.supplier && row.currency === entry.currency && row.entity)?.entity ?? '')
}
const editorOpen = ref(false)
const billRateHint = ref('')
const billRateIssueTime = ref('')
const billRateCandidates = ref<string[]>([])
const billRateCandidateSelected = ref(false)
const showBillRateCandidates = computed(() => billRateCandidates.value.length > 0 && !entry.rate.trim())
let billRateController: AbortController | undefined
const billRateScope = computed(() => editorOpen.value && isPayment.value && entry.paymentType && entry.objectType && entry.supplier && entry.settlementDate
  ? { paymentType: entry.paymentType, objectType: entry.objectType, objectKey: entry.supplier, date: entry.settlementDate }
  : null)
const financeRate = ref('')
let manualRate = false
let retainedRate = ''
let retainedRateScope = ''
let lastRateScope = ''

function setManualRate(value: string) {
  if (value !== entry.rate) billRateCandidateSelected.value = false
  entry.rate = value
  manualRate = Boolean(value.trim())
}
function selectBillRate(value: string) {
  setManualRate(value)
  billRateCandidateSelected.value = true
}
async function refreshBillRate() {
  billRateController?.abort()
  const controller = new AbortController()
  billRateController = controller
  const params = billRateScope.value
  const scope = JSON.stringify(params)
  const keepManualRate = params && scope === lastRateScope && manualRate
  lastRateScope = scope
  financeRate.value = ''
  if (!keepManualRate) {
    entry.rate = scope === retainedRateScope ? retainedRate : ''
    manualRate = false
  }
  billRateCandidates.value = []
  billRateIssueTime.value = ''
  billRateCandidateSelected.value = false
  billRateHint.value = params ? '正在从财务库查询汇率…' : ''
  if (!params) return
  if (scope === retainedRateScope && retainedRate) {
    billRateHint.value = ''
    return
  }
  const retryLimit = 3
  for (let attempt = 0; attempt <= retryLimit; attempt += 1) {
    try {
      const response = await http.get<ApiEnvelope<{ rate: string | null; message: string; issueTime: string | null; candidates: string[] }>>(
        `${ledgerPath}/bill-rate`, { params, signal: controller.signal },
      )
      if (controller.signal.aborted) return
      const result = response.data.data
      if (!manualRate && result.rate) {
        financeRate.value = result.rate
        entry.rate = result.rate
      }
      billRateCandidates.value = result.candidates ?? []
      billRateIssueTime.value = result.issueTime ?? ''
      billRateHint.value = billRateCandidates.value.length ? '系统有多条汇率无法确定，可点选候选值或直接输入。' :
        result.message
      return
    } catch (error) {
      if (controller.signal.aborted) return
      const status = error instanceof ApiError ? error.status : undefined
      const retryable = status === undefined || status === 408 || status === 429 || status >= 500
      if (!retryable || attempt === retryLimit) {
        billRateHint.value = retryable
          ? '财务库查询失败，已自动重试 3 次。可以手动输入或是留空保存。'
          : `${error instanceof Error ? error.message : '财务库汇率查询失败。'} 可以手动输入或是留空保存。`
        return
      }
      billRateHint.value = `财务库查询失败，正在自动重试（${attempt + 1}/${retryLimit}）…`
      await new Promise(resolve => setTimeout(resolve, 1000 * (attempt + 1)))
      if (controller.signal.aborted) return
    }
  }
}
watch(billRateScope, () => { void refreshBillRate() })
const erpCurrencies = ref<string[]>()
const erpCurrenciesLoading = ref(false)
const erpCurrenciesError = ref('')
const erpCurrencyOptions = computed(() => (erpCurrencies.value ?? []).map(value => ({ label: value, value })))
const billingCurrencyOptions = computed(() => [...new Set([...(erpCurrencies.value ?? []), entry.currency].filter(Boolean))].map(value => ({ label: value, value })))
async function loadErpCurrencies() {
  if (erpCurrencies.value || erpCurrenciesLoading.value) return
  erpCurrenciesLoading.value = true
  erpCurrenciesError.value = ''
  try {
    const response = await http.get<ApiEnvelope<string[]>>('/v1/finance/reconciliation/currencies')
    erpCurrencies.value = response.data.data
  } catch (error) {
    erpCurrenciesError.value = error instanceof Error ? error.message : 'ERP 币种名单暂不可用。'
  } finally {
    erpCurrenciesLoading.value = false
  }
}
watch(editorOpen, active => { if (active) void loadErpCurrencies() })
const editorTitle = ref('新增账龄记录')
const editorError = ref('')
function openEditor(row?: AgingRecord, group?: Summary) {
  if (!canEdit.value) return
  Object.assign(entry, blankEntry(), row ?? { supplier: group?.supplier ?? '' })
  retainedRate = row?.rate ?? ''
  retainedRateScope = row ? JSON.stringify({ paymentType: row.paymentType, objectType: row.objectType,
    objectKey: row.supplier, date: row.settlementDate }) : ''
  lastRateScope = ''
  manualRate = false
  const target = group ?? summaries.value.find(item => item.supplier === entry.supplier)
  entry.objectType = row?.objectType ?? target?.type
  entry.objectName = row?.objectName ?? target?.name ?? target?.supplier ?? ''
  void loadReferenceNames(entry.objectType)
  if (!row && group) fillSupplierFields(group.currency)
  editorTitle.value = row ? '修改明细' : group ? '新增明细' : '新增账龄记录'
  editorError.value = ''
  editorOpen.value = true
}
async function save() {
  if (saving.value) return
  if (!canEdit.value) {
    editorError.value = '当前账号没有录入和修改账龄的权限。'
    return
  }
  if (entry.objectType && !referenceNames[referenceKey(entry.objectType)]) {
    editorError.value = '请先加载 ERP 对账对象名单，以核对名称是否重复。'
    void loadReferenceNames(entry.objectType)
    return
  }
  resolveObject()
  if (entry.paymentType === '信用还款' && entry.objectType !== '信用卡') {
    editorError.value = '信用还款的对账对象只能是信用卡。'
    return
  }
  if (entry.objectType && !entry.supplier && entry.objectName.trim()) {
    editorError.value = '存在同名对账对象，请从列表选择具体对象。'
    return
  }
  const assignedType = objectTypeByName.value.get(entry.supplier)
  if (entry.supplier.startsWith('erp-card:') && assignedType && assignedType !== entry.objectType) {
    editorError.value = `这张卡片已归为「${assignedType}」，请核对对象类型。`
    return
  }
  const opening = isOpening.value
  if (!entry.paymentType || !entry.objectType || !entry.supplier || !entry.currency || !isAmount(entry.amount) ||
      (!opening && !entry.settlementDate)) {
    editorError.value = opening ? '请选择付款类型、对象类型、对账对象和币种，并填写有效的原币余额。' :
      '请填写付款类型、对象类型、对账对象、币种、日期及有效的原币金额。'
    return
  }
  if (!opening && (entry.deposit === undefined || entry.latestPeriod === undefined)) {
    editorError.value = '请分别确认是否为押金、是否为最新账期。'
    return
  }
  const row = { ...entry, amount: entry.amount.trim(), rate: entry.rate.trim(),
    useFinanceRate: Boolean(financeRate.value), deposit: entry.deposit, latestPeriod: entry.latestPeriod }
  if (!opening && (Boolean(row.periodStart) !== Boolean(row.periodEnd) || row.periodStart > row.periodEnd || (row.latestPeriod && !row.periodEnd))) {
    editorError.value = '请填写有效的账期起止日期。'
    return
  }
  if (isPayment.value) {
    if (!row.cashCurrency || !isAmount(row.cashAmount) || Number(row.cashAmount) <= 0) {
      editorError.value = '请选择实付币种，实付金额须为正数。'
      return
    }
    if (Boolean(row.feeCurrency) !== Boolean(row.feeAmount.trim()) || (row.feeCurrency && (!isAmount(row.feeAmount) || Number(row.feeAmount) < 0))) {
      editorError.value = '请同时填写手续费币种和非负金额。'
      return
    }
    row.issuedCny = convertedCny.value
  }
  if (!Number.isSafeInteger(Math.round(Number(row.amount) * 100))) {
    editorError.value = '原币金额超出可计算范围。'
    return
  }
  const payload = opening ? {
    version: row.version, kind: row.kind, paymentType: row.paymentType, objectType: row.objectType, supplier: row.supplier,
    objectName: row.objectName, entity: row.entity, currency: row.currency, amount: row.amount, note: row.note,
  } : row
  saving.value = true
  editorError.value = ''
  try {
    const response = row.id
      ? await http.patch<ApiEnvelope<AgingRecord>>(`${ledgerPath}/records/${row.id}`, payload)
      : await http.post<ApiEnvelope<AgingRecord>>(`${ledgerPath}/records`, payload)
    const saved = response.data.data
    const originalKind = historyKind.value
    editorOpen.value = false
    await loadData()
    const group = summaries.value.find(item => item.supplier === saved.supplier && item.currency === saved.currency && item.type === saved.objectType)
    if (group && !loadError.value) {
      openDetails(group)
      if (row.id) historyKind.value = originalKind
    }
    void message.success('账龄记录已保存。')
  } catch (error) {
    editorError.value = error instanceof Error ? error.message : '保存账龄记录失败。'
    void refreshBillRate()
  } finally {
    saving.value = false
  }
}
void loadData()
</script>

<style scoped>
.finance-page { padding: 24px; }
.history-timeline { padding-top: 8px; }
.history-event { margin-bottom: 4px; overflow-wrap: anywhere; }
.history-changes { margin: 0; padding: 0; list-style: none; line-height: 1.7; overflow-wrap: anywhere; }
.history-changes li { white-space: pre-wrap; }
.history-create-details { margin-top: 4px; }
.history-create-details summary { color: var(--platform-primary, #2475ad); cursor: pointer; width: fit-content; }
.summary-date-range {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr);
  gap: 6px 8px;
}
.summary-date-range :deep(.range-label) {
  grid-column: 1 / -1;
  font-weight: 500;
}
.summary-date-range :deep(.shared-date-field) { min-width: 0; width: 100%; }
.finance-page :deep(.filter-fields:has(.summary-date-range)) {
  grid-template-columns: minmax(268px, 1.4fr) repeat(3, minmax(0, 1fr));
}
.dimensions, .history-filter { margin-bottom: 12px; }
.history-filter { min-width: 155px; }
.required-mark { color: #cf1322; margin-inline-end: 4px; }
.editor-error { margin-bottom: 16px; }
.record-classification { display: grid; grid-template-columns: minmax(120px, 1fr) repeat(2, minmax(0, 1fr)); gap: 12px; padding: 12px; background: var(--platform-background, #f5f8fb); border-radius: 8px; }
.record-classification label { display: grid; gap: 6px; min-width: 0; align-content: start; }
.record-classification :deep(.ant-radio-group) { min-height: 32px; display: flex; align-items: center; flex-wrap: wrap; }
.object-name { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.object-cell { display: grid; gap: 4px; justify-items: start; min-width: 0; }
.object-cell .object-name { max-width: 100%; }
.finance-page :deep(.ant-table-thead > tr > th) { white-space: nowrap; }
:global(.supplier-detail-drawer .ant-table-thead > tr > th) { white-space: nowrap; }
.editor-actions { display: flex; justify-content: flex-end; }
.editor-section { min-width: 0; margin: 16px 0; padding: 12px; border: 1px solid var(--platform-border, #dfe7ef); border-radius: 8px; }
.editor-section legend { width: auto; margin: 0; padding: 0 6px; font-size: 14px; }
.reconciliation-filters :deep(.filter-actions > span) { display: none; }
:global(body:has(.app-sidebar.ant-layout-sider-collapsed) .supplier-detail-drawer) { --supplier-menu-width: 64px; }
@media (max-width: 980px) {
  .finance-page :deep(.filter-fields:has(.summary-date-range)) { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 760px) {
  .finance-page { padding: 12px; }
  .finance-page :deep(.filter-fields:has(.summary-date-range)) { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 520px) {
  .record-classification { grid-template-columns: minmax(0, 1fr); }
}
</style>
