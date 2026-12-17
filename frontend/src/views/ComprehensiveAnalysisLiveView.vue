<template>
  <div class="page-wrap comprehensive-page">
    <PageHeader eyebrow="BUSINESS PERFORMANCE" title="综合分析" description="从出退改增的经营结果，逐层定位平台、站点、航司、产品、供应商和最终出票GDS">
      <a-tag color="blue">实际数据 · MySQL ADS</a-tag>
    </PageHeader>
    <a-alert class="source-banner" type="info" show-icon :message="data?.source || 'MySQL · sibebid.bi_business_profit_dimension_day'"
      :description="'CNY业务估算口径 · 不代表财务结算' + (data?.coverage.updatedAt ? ' · 最近加工：' + data.coverage.updatedAt : '')" />
    <FilterPanel stacked :instant="false" :show-reset="false" :loading="loading" :hint="hasPending ? '条件已变更，点击查询后生效' : '时间与分析维度可组合筛选；GDS按最终出票系统；结束日期包含当天'" aria-label="综合分析筛选">
      <template #header><h2>统计范围</h2><span>默认今日 · 各业务按自身发生时间统计</span></template>
      <template #period>
        <a-segmented v-model:value="draft.preset" :options="periodOptions" :disabled="loading" @change="applyPreset" />
        <DateRangeField v-model:start="draft.startDate" v-model:end="draft.endDate" :disabled="loading" @change="draft.preset = 'custom'" />
      </template>
        <label v-for="dimension in dimensions" :key="dimension.key"><span>{{ dimension.label }}<small v-if="dimension.key === 'product'">平台内原值</small></span>
          <a-select v-model:value="draft[dimension.key]" :aria-label="dimension.label + '筛选'" :options="filterOptions(dimension.key)" show-search option-filter-prop="label" :disabled="loading || !dimensionReady(dimension.key)" />
        </label>
      <template #actions>
        <div><a-button data-telemetry-code="comprehensive-filter-reset" data-telemetry-name="重置筛选" :disabled="loading" @click="resetFilters"><UndoOutlined />重置</a-button><a-button type="primary" data-telemetry-code="comprehensive-filter-query" data-telemetry-name="应用筛选" data-telemetry-event="filter_apply" :loading="loading" @click="applyFilters"><SearchOutlined />查询</a-button></div>
      </template>
      <template #footer>
      <a-alert v-if="rangeError" class="range-error" type="error" show-icon :message="rangeError" />
      <a-alert v-if="data?.available && !data.issueFiltersReady" class="range-error" type="info" show-icon message="所选日期尚未同步乘客类型和舱等" />
      <a-alert v-if="data?.available && !data.extendedFiltersReady" class="range-error" type="info" show-icon message="供应商与GDS筛选待数据升级" description="所选日期须完成V3汇总及同步后启用；GDS须取最终出票系统，不以原预定系统代替。现有筛选仍可使用。" />
      </template>
    </FilterPanel>
    <div class="applied-scope"><strong>{{ applied.startDate }} 至 {{ applied.endDate }}</strong>
      <div><a-tag v-if="isIssueScope(applied)" color="blue">出票范围</a-tag><a-tag v-if="!scopeItems.length" color="blue">全部范围</a-tag><a-tag v-for="item in scopeItems" :key="item.key" color="blue" :closable="!loading" @close="removeDimension(item.key)">{{ item.label }}：{{ optionLabel(item.key, applied[item.key]) }}</a-tag></div>
    </div>
    <a-alert v-if="isIssueScope(applied)" class="range-error" type="info" show-icon message="乘客类型和舱等仅用于主页面；下钻与下载沿用原有筛选条件。" />
    <a-alert v-if="error" class="range-error" type="error" show-icon :message="error" />
    <a-alert v-if="hasMissingProfit" class="range-error" type="warning" show-icon message="所选范围存在缺失利润；完整利润和合计显示为 —，已知金额不冒充完整利润。" />
    <a-spin :spinning="loading" tip="正在读取MySQL ADS数据">
      <div class="summary-grid">
        <section class="summary-total" :data-total-profit="data?.totalProfit ?? undefined"><span>总业务估算利润</span><strong>{{ money(data?.totalProfit) }}<em v-if="data?.totalProfit != null">元</em></strong><p>{{ isIssueScope(applied) ? "当前筛选仅含出票" : "出票 + 退票 + 改签 + 增值" }}</p><small>CNY · 不含风控核对区重复汇总</small></section>
        <section v-for="business in activeBusinesses" :key="business.key" class="business-card" :style="{ '--business-color': business.color }">
          <div class="business-heading">{{ business.label }}利润</div><strong :class="{ negative: isNegative(metric(business.key)?.profit) }" :data-profit="metric(business.key)?.profit ?? undefined">{{ money(metric(business.key)?.profit) }}<em v-if="metric(business.key)?.profit != null">元</em></strong>
          <div class="business-count"><span>{{ business.countLabel }}</span><b :data-count="metric(business.key)?.count ?? undefined">{{ count(metric(business.key)?.count) }}</b></div>
          <div v-if="business.key === 'issue'" class="business-count segment-count"><span>航段数</span><b :data-segment-count="metric(business.key)?.segmentCount ?? undefined">{{ count(metric(business.key)?.segmentCount) }}</b></div>
          <p v-if="metric(business.key)?.profitMissingCount" class="missing-note">缺失 {{ count(metric(business.key)?.profitMissingCount) }} 票 · 已知 {{ money(metric(business.key)?.knownProfit) }} 元</p>
          <p v-if="business.key === 'issue' && metric(business.key)?.segmentMissingCount" class="missing-note">航段缺失 {{ count(metric(business.key)?.segmentMissingCount) }} 票</p>
          <p v-if="metric(business.key)?.productMissingCount" class="missing-note">待补充产品 {{ count(metric(business.key)?.productMissingCount) }} 票</p>
          <button type="button" class="business-link" :disabled="!available || loading" @click="openDetail(business.key)">查看明细<ArrowRightOutlined /></button>
        </section>
      </div>
      <div class="charts-grid">
        <a-card :bordered="false" class="analysis-panel"><template #title><div class="panel-title"><span>经营利润趋势</span><small>按业务日 · 元</small></div></template>
          <BaseChart v-if="available" :option="trendOption" chart-label="出退改增利润及合计趋势" /><a-empty v-else description="数据未就绪，请检查时间范围或清洗结果" />
        </a-card>
        <a-card :bordered="false" class="analysis-panel"><template #title>四类业务利润构成</template>
          <BaseChart v-if="available" :option="compositionOption" chart-label="四类业务利润构成" /><a-empty v-else description="不使用演示数据填补查询结果" />
          <p class="composition-note">利润可以合计；四类业务数量分别列示，不合并为总票数。缺失利润不画成零值。</p>
        </a-card>
      </div>
      <a-card :bordered="false" class="analysis-panel comparison-panel"><template #title>维度经营对比</template>
        <div class="comparison-toolbar">
          <a-segmented v-model:value="groupDimension" :options="dimensionOptions" :disabled="loading" @change="changeGroup" />
          <div class="comparison-sort"><span>排序</span><a-select v-model:value="comparisonSort" :options="sortOptions" :disabled="loading" @change="changeSort" /></div>
        </div>
        <a-table class="dimension-table" :columns="comparisonColumns" :data-source="data?.comparison || []" row-key="key" :pagination="{ pageSize: 20, showSizeChanger: true }" :scroll="{ x: 1240 }" :locale="{ emptyText: available ? '所选条件没有业务数据' : '中间层数据未就绪' }">
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'name'"><strong>{{ record.name }}</strong></template>
            <template v-else-if="isBusinessKey(column.key)"><div class="metric-cell"><strong :class="{ negative: isNegative(record.metrics[column.key].profit) }">{{ money(record.metrics[column.key].profit) }}<small> 元</small></strong><span>{{ count(record.metrics[column.key].count) }} 票</span><span v-if="column.key === 'issue'">{{ count(record.metrics.issue.segmentCount) }} 航段</span><span v-if="column.key === 'issue'">{{ money(record.metrics.issue.perSegmentProfit) }}{{ record.metrics.issue.perSegmentProfit == null ? '' : ' 元' }}</span><span v-if="record.metrics[column.key].profitMissingCount">缺失利润 {{ count(record.metrics[column.key].profitMissingCount) }} 票</span><span v-if="column.key === 'issue' && record.metrics.issue.segmentMissingCount" class="metric-missing">航段缺失 {{ count(record.metrics.issue.segmentMissingCount) }} 票</span></div></template>
            <template v-else-if="column.key === 'total'"><strong :class="{ negative: isNegative(record.totalProfit) }">{{ money(record.totalProfit) }} 元</strong></template>
            <template v-else-if="column.key === 'action'"><a-button type="link" size="small" data-telemetry-code="comprehensive-diagnosis-open" data-telemetry-name="分析此项" data-telemetry-event="drilldown_open" @click="openDiagnosis(record)">分析此项</a-button><a-button type="link" size="small" data-telemetry-code="comprehensive-daily-open" data-telemetry-name="日汇总" data-telemetry-event="detail_open" @click="openDetail(undefined, record)">日汇总</a-button></template>
          </template>
          <template #footer><div class="comparison-footer"><span>当前范围共 {{ data?.comparison.length || 0 }} 个{{ groupLabel }} · 分页仅影响显示，不截取总额</span><span>合计利润：{{ money(data?.totalProfit) }} 元</span></div></template>
        </a-table>
      </a-card>
    </a-spin>
    <div class="handoff-note"><InfoCircleOutlined /><div><strong>口径与数据边界</strong><p v-for="note in data?.notes || []" :key="note">{{ note }}</p></div></div>
    <a-drawer v-model:open="workspaceOpen" :title="workspaceTitle" :width="'min(1280px, 100vw)'" :body-style="{ padding: 0, overflow: 'hidden' }" @after-open-change="handleWorkspaceOpenChange">
      <div ref="workspaceBodyRef" class="analysis-workspace-body">
        <div class="workspace-nav">
          <a-button v-if="workspaceCanGoBack" type="text" class="workspace-back" @click="goBackWorkspace"><ArrowLeftOutlined />返回上一层</a-button>
          <span v-else class="workspace-origin">经营分析下钻</span>
          <div class="workspace-steps" aria-label="分析下钻进度">
            <span v-for="(step, index) in workspaceSteps" :key="step.key" :class="{ active: step.key === workspaceView, completed: index < workspaceStepIndex }"><i>{{ index + 1 }}</i>{{ step.label }}</span>
          </div>
        </div>
        <div class="workspace-content">
          <template v-if="workspaceView === 'diagnosis'">
            <a-alert class="workspace-alert" type="info" show-icon message="经营诊断 V1" description="基于当前ADS结果做等长上期对比与维度定位；只说明数据变化，不自动认定原因、责任或财务结算结果。" />
            <div class="drawer-scope diagnosis-scope"><strong>{{ diagnosisData?.current.period.startDate || diagnosisScope.startDate }} 至 {{ diagnosisData?.current.period.endDate || diagnosisScope.endDate }}</strong><p>{{ diagnosisScopeText }}</p></div>
            <a-alert v-if="diagnosisError" class="range-error" type="error" show-icon :message="diagnosisError" />
            <a-spin :spinning="diagnosisLoading" tip="正在生成经营诊断">
              <template v-if="diagnosisData?.available">
                <div class="diagnosis-summary-grid">
                  <section><span>本期总业务估算利润</span><strong :class="{ negative: isNegative(diagnosisData.current.totalProfit) }">{{ money(diagnosisData.current.totalProfit) }}<em> 元</em></strong><small>{{ diagnosisData.current.period.startDate }} 至 {{ diagnosisData.current.period.endDate }}</small></section>
                  <section><span>上期总业务估算利润</span><strong :class="{ negative: isNegative(diagnosisData.previous.totalProfit) }">{{ money(diagnosisData.previous.totalProfit) }}<em v-if="diagnosisData.previous.totalProfit != null"> 元</em></strong><small>{{ diagnosisData.previous.period.startDate }} 至 {{ diagnosisData.previous.period.endDate }}</small></section>
                  <section><span>利润变化</span><strong :class="changeClass(diagnosisData.changes.totalProfit)">{{ signedMoney(diagnosisData.changes.totalProfit) }}<em v-if="diagnosisData.changes.totalProfit != null"> 元</em></strong><small>本期减上期 · 上期不完整时不计算</small></section>
                </div>
                <a-alert class="diagnosis-insight" type="warning" show-icon message="数据诊断提示" :description="diagnosisInsight" />
                <div class="diagnosis-business-grid">
                  <section v-for="business in businesses" :key="business.key" :style="{ '--business-color': business.color }">
                    <div><strong>{{ business.label }}</strong><span>{{ count(diagnosisData.current.metrics[business.key].count) }} 票<template v-if="business.key === 'issue'"> · {{ count(diagnosisData.current.metrics.issue.segmentCount) }} 航段</template></span></div>
                    <b :class="{ negative: isNegative(diagnosisData.current.metrics[business.key].profit) }">{{ money(diagnosisData.current.metrics[business.key].profit) }} 元</b>
                    <p>上期 {{ count(diagnosisData.previous.metrics[business.key].count) }} 票 · {{ money(diagnosisData.previous.metrics[business.key].profit) }} 元</p>
                    <small :class="changeClass(diagnosisData.changes.metrics[business.key].profit)">利润变化 {{ signedMoney(diagnosisData.changes.metrics[business.key].profit) }} 元 · 票数 {{ signedCount(diagnosisData.changes.metrics[business.key].count) }}</small>
                  </section>
                </div>
                <a-card :bordered="false" class="analysis-panel diagnosis-dimension-panel">
                  <template #title><div class="panel-title"><span>继续定位问题维度</span><small>当前利润较低项优先 · 每页10项，完整展示</small></div></template>
                  <template #extra><a-button type="primary" ghost @click="openDiagnosisDaily">查看当前诊断日汇总</a-button></template>
                  <div v-if="diagnosisGroupOptions.length" class="comparison-toolbar"><a-segmented v-model:value="diagnosisGroup" :options="diagnosisGroupOptions" :disabled="diagnosisLoading" @change="changeDiagnosisGroup" /><span>选择下一维度，或点击某项继续缩小范围</span></div>
                  <a-alert v-else type="success" show-icon message="可用维度已全部限定" description="可查看当前诊断日汇总，并继续下钻出退改增宽表订单。" />
                  <a-table v-if="diagnosisGroupOptions.length" class="dimension-table" :columns="diagnosisColumns" :data-source="diagnosisRows" row-key="key" :pagination="diagnosisPagination" :scroll="{ x: 1050 }" :locale="{ emptyText: '当前条件在该维度下没有可分析数据' }" @change="changeDiagnosisPage">
                    <template #bodyCell="{ column, record }">
                      <template v-if="column.key === 'name'"><strong>{{ record.name }}</strong></template>
                      <template v-else-if="isBusinessKey(column.key)"><div class="metric-cell"><strong :class="{ negative: isNegative(record.metrics[column.key].profit) }">{{ money(record.metrics[column.key].profit) }}<small> 元</small></strong><span>{{ count(record.metrics[column.key].count) }} 票</span><span v-if="column.key === 'issue'">{{ count(record.metrics.issue.segmentCount) }} 航段</span><span v-if="column.key === 'issue'">{{ money(record.metrics.issue.perSegmentProfit) }}{{ record.metrics.issue.perSegmentProfit == null ? '' : ' 元' }}</span><span v-if="column.key === 'issue' && record.metrics.issue.segmentMissingCount" class="metric-missing">航段缺失 {{ count(record.metrics.issue.segmentMissingCount) }} 票</span></div></template>
                      <template v-else-if="column.key === 'total'"><strong :class="{ negative: isNegative(record.totalProfit) }">{{ money(record.totalProfit) }} 元</strong></template>
                      <template v-else-if="column.key === 'action'"><a-button type="link" size="small" @click="continueDiagnosis(record)">继续分析</a-button><a-button type="link" size="small" @click="openDiagnosisDetail(record)">查看明细</a-button></template>
                    </template>
                  </a-table>
                </a-card>
                <div class="diagnosis-notes"><p v-for="note in diagnosisData.notes" :key="note">{{ note }}</p></div>
              </template>
              <a-empty v-else-if="!diagnosisLoading" description="当前范围无法生成经营诊断" />
            </a-spin>
          </template>

          <template v-else-if="workspaceView === 'daily'">
            <a-alert class="workspace-alert" type="info" show-icon message="真实日汇总" description="保留当前时间和维度条件；可直接下载所选期间的订单明细，也可选择某一天继续查看订单。" />
            <div class="drawer-scope daily-scope"><div><span>统计期间</span><strong>{{ drawerFilterScope.startDate }} 至 {{ drawerFilterScope.endDate }}</strong></div><p>{{ drawerScope }}</p></div>
            <a-alert v-if="drawerError" class="range-error" type="error" :message="drawerError" show-icon />
            <div class="daily-table-toolbar">
              <strong>日汇总明细</strong>
              <div class="daily-download-actions"><label><span>业务类型</span><a-select v-model:value="drawerBusiness" :options="dailyBusinessOptions" :disabled="drawerLoading" /></label><a-button v-if="canExport" type="primary" :disabled="drawerLoading || !drawerData?.available || Boolean(drawerError)" @click="downloadDialogOpen = true"><DownloadOutlined />下载明细</a-button></div>
            </div>
            <a-table class="daily-detail-table" size="middle" :loading="drawerLoading" :columns="drawerColumns" :data-source="drawerRows" row-key="key" :pagination="{ pageSize: 20, hideOnSinglePage: true }" :scroll="{ x: 650 }">
              <template #bodyCell="{ column, record }">
                <template v-if="column.key === 'business'"><span class="business-pill" :style="{ '--business-color': businessColor(record.businessKey) }">{{ record.label }}</span></template>
                <template v-else-if="column.key === 'count'"><strong>{{ count(record.count) }}</strong><small> 票</small></template>
                <template v-else-if="column.key === 'segments'">{{ record.businessKey === 'issue' ? count(record.segmentCount) + ' 航段' : '—' }}</template>
                <template v-else-if="column.key === 'profit'"><strong :class="{ negative: isNegative(record.profit) }">{{ money(record.profit) }}</strong><small> 元</small></template>
                <template v-else-if="column.key === 'action'"><a-button type="link" size="small" @click="openWideDetail(record)">查看订单明细<ArrowRightOutlined /></a-button></template>
              </template>
            </a-table>
          </template>

          <template v-else>
            <a-alert class="workspace-alert" type="info" show-icon :message="detailData?.source || 'MySQL宽表明细'" description="仅展示源表真实存在的字段；关键信息靠前，业务备注置后。" />
            <div class="drawer-scope detail-scope"><div><span>业务日期</span><strong>{{ detailDate }}</strong><p>{{ detailScopeText }}</p></div><div class="detail-actions">
              <label v-if="detailBusiness === 'ancillary'">
                <span>产品类型</span>
                <a-select v-model:value="ancillaryTypes" mode="multiple" allow-clear placeholder="全部类型"
                  :max-tag-count="1" :options="ancillaryOptions" class="ancillary-types"
                  :disabled="detailLoading" @change="changeAncillaryTypes" />
              </label>
              <label><span>查看宽表</span><a-select v-model:value="detailBusiness" :options="businessOptions" :disabled="detailLoading" @change="changeDetailBusiness" /></label><a-button v-if="canExport" type="primary" :loading="exportCreating" :disabled="detailLoading || !detailData?.available || !detailData.total" @click="requestExport"><DownloadOutlined />导出全部 {{ count(detailData?.total || 0) }} 条</a-button></div></div>
            <a-alert v-if="detailError" class="range-error" type="error" :message="detailError" show-icon />
            <a-table class="wide-detail-table" size="small" :loading="detailLoading" :columns="detailColumns" :data-source="detailData?.rows || []" row-key="recordKey"
              :pagination="detailPagination" :sticky="detailSticky"
              :scroll="{ x: detailTableWidth, y: 'calc(100vh - 390px)' }" @change="changeDetailTable">
              <template v-if="detailBusiness === 'ancillary' && detailData?.available && detailData.total && detailData.totals && !detailLoading && !detailError" #summary>
                <a-table-summary fixed="bottom">
                  <a-table-summary-row>
                    <a-table-summary-cell v-for="(column, index) in detailColumns" :key="column.key" :index="index">
                      <strong v-if="index === 0" title="当前筛选条件下的全部明细">合计</strong>
                      <strong v-else-if="column.key === 'ticketCount'">{{ count(detailData.totals.ticketCount) }}</strong>
                      <strong v-else-if="column.key === 'estimatedProfit'" :class="{ negative: isNegative(detailData.totals.estimatedProfit) }">
                        {{ detailData.totals.estimatedProfit == null ? '—' : money(detailData.totals.estimatedProfit) + ' 元' }}
                      </strong>
                    </a-table-summary-cell>
                  </a-table-summary-row>
                </a-table-summary>
              </template>
              <template #bodyCell="{ column, record }">
                <span :class="{ negative: column.valueType === 'money' && isNegative(detailValue(record, column.key)), 'key-value': ['otaOrderNo', 'issueTicketNo', 'changeOrderNo'].includes(column.key) }">
                  {{ formatDetailValue(record, column.key, column.valueType) }}
                </span>
              </template>
            </a-table>
          </template>
        </div>
      </div>
    </a-drawer>
    <ComprehensiveDetailDownloadDialog v-model:open="downloadDialogOpen" :scope="drawerFilterScope" :scope-label="drawerScope" :business="drawerBusiness" />
  </div>
</template>

<script setup lang="ts">
import { formatDateTimeDisplay, isDateTimeField } from '@/utils/dateTimeDisplay'
import { computed, onMounted, ref } from 'vue'
import { Drawer as ADrawer, Empty as AEmpty, Modal, message } from 'ant-design-vue'
import { ArrowLeftOutlined, ArrowRightOutlined, DownloadOutlined, InfoCircleOutlined, SearchOutlined, UndoOutlined } from '@ant-design/icons-vue'
import type { EChartsCoreOption } from 'echarts/core'
import PageHeader from '@/components/PageHeader.vue'
import FilterPanel from '@/components/FilterPanel.vue'
import DateRangeField from '@/components/DateRangeField.vue'
import ComprehensiveDetailDownloadDialog from '@/components/ComprehensiveDetailDownloadDialog.vue'
import type { TableProps } from 'ant-design-vue'
import BaseChart from '@/components/BaseChart.vue'
import { fetchComprehensive, fetchComprehensiveDiagnosis, fetchComprehensiveDetails, isIssueScope, type BusinessKey, type ComparisonSortKey, type ComprehensiveData, type ComprehensiveDiagnosisData, type ComprehensiveDetailData, type ComprehensiveDetailRow, type ComprehensiveDetailValueType, type ComprehensiveDimensionKey as DimensionKey, type DimensionRow, type FilterScope } from '@/api/comprehensive'
import { useAuthStore } from '@/stores/auth'
import { useComprehensiveExportStore } from '@/stores/comprehensiveExports'

const authStore = useAuthStore()
const exportStore = useComprehensiveExportStore()
const canExport = computed(() => Boolean(authStore.user?.isAdmin) || Boolean(authStore.user?.permissions?.includes('analysis.comprehensive.export')))

const businesses: { key: BusinessKey; label: string; countLabel: string; color: string }[] = [
  { key: 'issue', label: '出票', countLabel: '出票数', color: '#397cf6' },
  { key: 'refund', label: '退票', countLabel: '退票数', color: '#efab45' },
  { key: 'change', label: '改签', countLabel: '改签数', color: '#8570cf' },
  { key: 'ancillary', label: '增值', countLabel: '增值购买数', color: '#3aada0' },
]
const businessOptions = businesses.map(business => ({ label: `${business.label}宽表`, value: business.key }))
const dailyBusinessOptions = [{ label: '全部业务', value: '' }, ...businesses.map(business => ({ label: business.label, value: business.key }))]
const dimensions: { key: DimensionKey; label: string }[] = [{ key: 'platform', label: '平台' }, { key: 'site', label: '站点' }, { key: 'airline', label: '航司' }, { key: 'product', label: '产品' }, { key: 'policy', label: '政策员' }, { key: 'supplier', label: '供应商' }, { key: 'gds', label: 'GDS系统' }, { key: 'passengerType', label: '乘客类型' }, { key: 'cabinClass', label: '舱等' }]
const issueDimensions: DimensionKey[] = ['passengerType', 'cabinClass']
const groupDimensions = dimensions.filter(dimension => !issueDimensions.includes(dimension.key))
function dimensionReady(key: DimensionKey) {
  if (issueDimensions.includes(key)) return Boolean(data.value?.issueFiltersReady)
  return !['supplier', 'gds'].includes(key) || Boolean(data.value?.extendedFiltersReady)
}
const periodOptions = [{ label: '今日', value: 'today' }, { label: '昨日', value: 'yesterday' }, { label: '本月', value: 'month' }, { label: '本年', value: 'year' }, { label: '自定义', value: 'custom' }]
// Calendar dates always use the company's UTC+8 business timezone.
function businessToday() { return new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Shanghai' }) }
function todayScope(): FilterScope { const day = businessToday(); return { preset: 'today', startDate: day, endDate: day, platform: '', site: '', airline: '', product: '', policy: '', supplier: '', gds: '', passengerType: '', cabinClass: '' } }
const draft = ref<FilterScope>(todayScope())
const applied = ref<FilterScope>({ ...draft.value })
const groupDimension = ref<DimensionKey>('platform')
const comparisonSort = ref<ComparisonSortKey>('segments')
const sortOptions: { label: string; value: ComparisonSortKey }[] = [{ label: '航段数降序', value: 'segments' }, { label: '出票利润降序', value: 'profit' }]
const data = ref<ComprehensiveData>()
const loading = ref(false)
const rangeError = ref('')
const error = ref('')
let requestId = 0
const available = computed(() => Boolean(data.value?.available))
const metric = (key: BusinessKey) => data.value?.metrics[key]
const hasPending = computed(() => JSON.stringify(draft.value) !== JSON.stringify(applied.value))
const activeBusinesses = computed(() => businesses.filter(b => !isIssueScope(applied.value) || b.key === 'issue'))
const scopeItems = computed(() => dimensions.filter(d => applied.value[d.key]))
const hasMissingProfit = computed(() => businesses.some(b => (metric(b.key)?.profitMissingCount || 0) > 0))
const groupLabel = computed(() => dimensions.find(d => d.key === groupDimension.value)!.label)
const dimensionOptions = computed(() => groupDimensions.filter(d => dimensionReady(d.key)).map(d => ({ label: '按' + d.label, value: d.key })))
const formatter = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const money = (amount: string | number | null | undefined) => amount == null ? '—' : formatter.format(Number(amount))
const count = (amount: number | null | undefined) => amount == null ? '—' : new Intl.NumberFormat('zh-CN').format(amount)
const isNegative = (amount: string | number | null | undefined) => amount != null && Number(amount) < 0
const signedMoney = (amount: string | null | undefined) => amount == null ? '—' : `${Number(amount) > 0 ? '+' : ''}${money(amount)}`
const signedCount = (amount: number | null | undefined) => amount == null ? '—' : `${amount > 0 ? '+' : ''}${count(amount)}`
const changeClass = (amount: string | null | undefined) => ({ positive: amount != null && Number(amount) > 0, negative: amount != null && Number(amount) < 0 })
const chartNumber = (amount: string | null | undefined) => amount == null ? null : Number(amount)
const isBusinessKey = (key: unknown): key is BusinessKey => businesses.some(b => b.key === key)
const teamFiveOption = { label: '五部人员', value: 'team-five' }
const filterOptions = (key: DimensionKey) => [
  { label: '全部' + dimensions.find(d => d.key === key)!.label, value: '' },
  ...(key === 'policy' ? [teamFiveOption] : []),
  ...(data.value?.options[key] || []),
]
function optionLabel(key: DimensionKey, value?: string) { if (!value) return ''; return filterOptions(key).find(o => o.value === value)?.label || JSON.parse(value).filter(Boolean).join(' · ') || '未知' }
function drilldownScope(scope: FilterScope): FilterScope {
  const { passengerType: _passengerType, cabinClass: _cabinClass, ...rest } = scope
  return rest
}
function scopeText(scope: FilterScope) { return dimensions.filter(dimension => scope[dimension.key]).map(dimension => `${dimension.label}：${optionLabel(dimension.key, scope[dimension.key])}`).join(' · ') || '全部范围' }

type WorkspaceView = 'diagnosis' | 'daily' | 'detail'
const workspaceOpen = ref(false)
const workspaceView = ref<WorkspaceView>('diagnosis')
const workspaceHistory = ref<WorkspaceView[]>([])
const workspaceBodyRef = ref<HTMLElement | null>(null)
const workspaceSteps: { key: WorkspaceView; label: string }[] = [
  { key: 'diagnosis', label: '经营诊断' },
  { key: 'daily', label: '日汇总' },
  { key: 'detail', label: '宽表明细' },
]
const workspaceStepIndex = computed(() => workspaceSteps.findIndex(step => step.key === workspaceView.value))
const workspaceCanGoBack = computed(() => workspaceHistory.value.length > 0)
const detailSticky = { offsetHeader: 0, offsetScroll: 12, getContainer: () => workspaceBodyRef.value || document.body }
function showWorkspace(view: WorkspaceView, reset = false) {
  if (reset || !workspaceOpen.value) workspaceHistory.value = []
  else if (workspaceView.value !== view) workspaceHistory.value.push(workspaceView.value)
  workspaceView.value = view
  workspaceOpen.value = true
  requestAnimationFrame(() => workspaceBodyRef.value?.scrollTo({ top: 0, behavior: 'smooth' }))
}
function goBackWorkspace() {
  const previous = workspaceHistory.value.pop()
  if (!previous) { workspaceOpen.value = false; return }
  workspaceView.value = previous
  requestAnimationFrame(() => workspaceBodyRef.value?.scrollTo({ top: 0, behavior: 'smooth' }))
}
function handleWorkspaceOpenChange(open: boolean) {
  if (!open) workspaceHistory.value = []
}

const diagnosisLoading = ref(false)
const diagnosisError = ref('')
const diagnosisData = ref<ComprehensiveDiagnosisData>()
const diagnosisScope = ref<FilterScope>(todayScope())
const diagnosisGroup = ref<DimensionKey>('platform')
const diagnosisPage = ref(1)
const diagnosisTitle = ref('经营诊断')
let diagnosisRequestId = 0
const diagnosisGroupOptions = computed(() => groupDimensions.filter(dimension => !diagnosisScope.value[dimension.key] && dimensionReady(dimension.key)).map(dimension => ({ label: '按' + dimension.label, value: dimension.key })))
const diagnosisScopeText = computed(() => dimensions.filter(dimension => diagnosisScope.value[dimension.key]).map(dimension => `${dimension.label}：${optionLabel(dimension.key, diagnosisScope.value[dimension.key])}`).join(' → ') || '全部范围')
const diagnosisRows = computed(() => [...(diagnosisData.value?.current.comparison || [])].sort((left, right) => {
  if (left.totalProfit == null) return right.totalProfit == null ? left.name.localeCompare(right.name, 'zh-CN') : 1
  if (right.totalProfit == null) return -1
  return Number(left.totalProfit) - Number(right.totalProfit) || left.name.localeCompare(right.name, 'zh-CN')
}))
const diagnosisPagination = computed(() => ({
  current: diagnosisPage.value,
  pageSize: 10,
  total: diagnosisRows.value.length,
  hideOnSinglePage: true,
  showSizeChanger: false,
  showTotal: (total: number) => `共 ${count(total)} 项`,
}))
const diagnosisInsight = computed(() => {
  const result = diagnosisData.value
  if (!result?.available) return result?.error || '当前范围无法生成诊断。'
  if (!result.previous.available) return `本期数据可用，但${result.previous.error || '上期数据覆盖不完整'}，暂不计算期间变化。`
  if (result.changes.totalProfit == null) return '本期或上期存在缺失利润，不能计算完整利润变化；请先处理数据完整性。'
  const total = Number(result.changes.totalProfit)
  const direction = total > 0 ? `增加 ${money(result.changes.totalProfit)} 元` : total < 0 ? `减少 ${money(Math.abs(total))} 元` : '持平'
  const changed = businesses.map(business => ({ business, value: result.changes.metrics[business.key].profit })).filter(item => item.value != null)
  const declines = changed.filter(item => Number(item.value) < 0).sort((left, right) => Number(left.value) - Number(right.value))
  const growth = changed.filter(item => Number(item.value) > 0).sort((left, right) => Number(right.value) - Number(left.value))
  const focus = declines[0]
    ? `四类业务中${declines[0].business.label}利润下降最多（${signedMoney(declines[0].value)} 元）。`
    : growth[0]
      ? `四类业务中${growth[0].business.label}利润增长最多（${signedMoney(growth[0].value)} 元）。`
      : '四类业务利润均与上期持平。'
  return `本期总业务估算利润较等长上期${direction}。${focus}该提示只描述数据变化，不代表已经确认业务原因。`
})

async function load(scope: FilterScope) {
  const id = ++requestId
  applied.value = { ...scope }
  const group = groupDimension.value
  loading.value = true
  error.value = ''
  data.value = undefined
  workspaceOpen.value = false
  workspaceHistory.value = []
  drawerRequestId++
  diagnosisRequestId++
  try {
    const result = await fetchComprehensive(scope, group, comparisonSort.value)
    if (id !== requestId) return
    data.value = result
    error.value = result.error
  } catch (failure) {
    if (id === requestId) error.value = failure instanceof Error ? failure.message : '综合分析查询失败'
  } finally { if (id === requestId) loading.value = false }
}
function applyFilters() {
  const first = Date.parse(draft.value.startDate)
  const last = Date.parse(draft.value.endDate)
  if (!Number.isFinite(first) || !Number.isFinite(last) || last < first || last - first > 365 * 86400000) { rangeError.value = '请选择有效日期，结束日期不能早于开始日期，单次不能超过366天。'; return }
  rangeError.value = ''
  void load({ ...draft.value })
}
function applyPreset(value: string | number) {
  const preset = String(value)
  if (preset === 'custom') return
  const today = businessToday()
  let start = today, end = today
  if (preset === 'yesterday') { start = new Date(Date.parse(today) - 86400000).toISOString().slice(0, 10); end = start }
  if (preset === 'month') start = today.slice(0, 7) + '-01'
  if (preset === 'year') start = today.slice(0, 4) + '-01-01'
  draft.value = { ...draft.value, preset, startDate: start, endDate: end }
  applyFilters()
}
function resetFilters() { draft.value = todayScope(); groupDimension.value = 'platform'; comparisonSort.value = 'segments'; applyFilters() }
function removeDimension(key: DimensionKey) { draft.value = { ...applied.value, [key]: '' }; applyFilters() }
function changeGroup() { void load({ ...applied.value }) }
function changeSort() { void load({ ...applied.value }) }
function nextDiagnosisGroup(scope: FilterScope, fallback: DimensionKey) {
  return groupDimensions.find(dimension => !scope[dimension.key] && dimensionReady(dimension.key))?.key || fallback
}
async function loadDiagnosis() {
  const id = ++diagnosisRequestId
  diagnosisPage.value = 1
  diagnosisLoading.value = true
  diagnosisError.value = ''
  diagnosisData.value = undefined
  try {
    const result = await fetchComprehensiveDiagnosis(diagnosisScope.value, diagnosisGroup.value)
    if (id !== diagnosisRequestId) return
    diagnosisData.value = result
    diagnosisError.value = result.error
  } catch (failure) {
    if (id === diagnosisRequestId) diagnosisError.value = failure instanceof Error ? failure.message : '经营诊断查询失败'
  } finally { if (id === diagnosisRequestId) diagnosisLoading.value = false }
}
function changeDiagnosisPage(pagination: { current?: number }) {
  diagnosisPage.value = pagination.current || 1
}
function openDiagnosis(row: DimensionRow) {
  const selectedDimension = groupDimension.value
  diagnosisScope.value = { ...drilldownScope(applied.value), [selectedDimension]: row.value }
  diagnosisGroup.value = nextDiagnosisGroup(diagnosisScope.value, selectedDimension)
  diagnosisTitle.value = `${row.name} · 经营诊断`
  showWorkspace('diagnosis', true)
  void loadDiagnosis()
}
function changeDiagnosisGroup() { void loadDiagnosis() }
function continueDiagnosis(row: DimensionRow) {
  const selectedDimension = diagnosisGroup.value
  diagnosisScope.value = { ...diagnosisScope.value, [selectedDimension]: row.value }
  diagnosisGroup.value = nextDiagnosisGroup(diagnosisScope.value, selectedDimension)
  diagnosisTitle.value = `${row.name} · 经营诊断`
  void loadDiagnosis()
}
const comparisonColumns = computed(() => [
  { title: groupLabel.value, key: 'name', width: 170, fixed: 'left' as const },
  ...activeBusinesses.value.map(b => ({ title: b.key === 'issue' ? '出票利润 / 票数 / 航段 / 单段利润' : b.label + '利润 / 票数', key: b.key, width: b.key === 'issue' ? 235 : 165 })),
  { title: '合计利润', key: 'total', width: 145 },
  { title: '继续分析', key: 'action', width: 160, fixed: 'right' as const },
])
const diagnosisColumns = computed(() => [
  { title: dimensions.find(dimension => dimension.key === diagnosisGroup.value)?.label || '维度', key: 'name', width: 170, fixed: 'left' as const },
  ...businesses.map(business => ({ title: business.key === 'issue' ? '出票利润 / 票数 / 航段 / 单段利润' : business.label + '利润 / 票数', key: business.key, width: business.key === 'issue' ? 235 : 155 })),
  { title: '合计利润', key: 'total', width: 140 },
  { title: '下钻', key: 'action', width: 170, fixed: 'right' as const },
])
const trendOption = computed<EChartsCoreOption>(() => ({
  animation: false, color: activeBusinesses.value.map(b => b.color), tooltip: { trigger: 'axis', valueFormatter: (value: number) => money(value) + ' 元' },
  legend: { top: 0, left: 0, itemWidth: 12, itemHeight: 8 }, grid: { left: 60, right: 18, top: 48, bottom: 36 },
  xAxis: { type: 'category', data: data.value?.trend.map(row => row.period) || [] }, yAxis: { type: 'value', name: '利润 / 元' },
  series: [...activeBusinesses.value.map(b => ({ name: b.label, type: 'bar' as const, barMaxWidth: 18, data: data.value?.trend.map(row => chartNumber(row.metrics[b.key].profit)) || [] })), { name: '合计', type: 'line', connectNulls: false, itemStyle: { color: '#263d63' }, data: data.value?.trend.map(row => chartNumber(row.totalProfit)) || [] }],
}))
const compositionOption = computed<EChartsCoreOption>(() => ({
  animation: false, tooltip: { trigger: 'axis', valueFormatter: (value: number) => money(value) + ' 元' },
  grid: { left: 45, right: 25, top: 28, bottom: 35 }, xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: activeBusinesses.value.map(b => b.label) },
  series: [{ type: 'bar', barMaxWidth: 18, data: activeBusinesses.value.map(b => ({ value: chartNumber(metric(b.key)?.profit), itemStyle: { color: b.color, borderRadius: 3 } })) }],
}))
const drawerLoading = ref(false)
const drawerError = ref('')
const drawerData = ref<ComprehensiveData>()
const drawerBusiness = ref<BusinessKey | ''>('')
const drawerTitle = ref('日汇总明细')
const drawerScope = ref('')
const drawerFilterScope = ref<FilterScope>(todayScope())
const downloadDialogOpen = ref(false)
let drawerRequestId = 0
async function openDailySummary(scope: FilterScope, title: string, business?: BusinessKey, cached?: ComprehensiveData, group: DimensionKey = groupDimension.value, resetNavigation = false) {
  const id = ++drawerRequestId
  drawerBusiness.value = business || ''
  drawerData.value = cached
  drawerError.value = cached?.error || ''
  drawerLoading.value = !cached
  drawerFilterScope.value = { ...scope }
  drawerTitle.value = title
  drawerScope.value = scopeText(scope)
  showWorkspace('daily', resetNavigation)
  if (cached) return
  try {
    const result = await fetchComprehensive(scope, group, comparisonSort.value)
    if (id === drawerRequestId) { drawerData.value = result; drawerError.value = result.error }
  } catch (failure) { if (id === drawerRequestId) drawerError.value = failure instanceof Error ? failure.message : '日汇总查询失败' }
  finally { if (id === drawerRequestId) drawerLoading.value = false }
}
function openDiagnosisDaily() {
  if (!diagnosisData.value?.current) return
  void openDailySummary(
    { ...diagnosisScope.value },
    `${diagnosisTitle.value.replace(' · 经营诊断', '')} · 出退改增日汇总`,
    undefined,
    diagnosisData.value.current,
    diagnosisGroup.value,
  )
}
function openDiagnosisDetail(row: DimensionRow) {
  const scope = { ...diagnosisScope.value, [diagnosisGroup.value]: row.value }
  void openDailySummary(scope, `${row.name} · 出退改增日汇总`, undefined, undefined, diagnosisGroup.value)
}
function openDetail(business?: BusinessKey, row?: DimensionRow) {
  const scope = { ...drilldownScope(applied.value), ...(row ? { [groupDimension.value]: row.value } : {}) }
  const title = (row?.name || '当前范围') + ' · ' + (businesses.find(b => b.key === business)?.label || '出退改增') + '日汇总'
  const cached = row || isIssueScope(applied.value) ? undefined : data.value
  void openDailySummary(scope, title, business, cached, groupDimension.value, true)
}
const drawerRows = computed(() => drawerData.value?.available ? drawerData.value.trend.flatMap(day => businesses.filter(b => !drawerBusiness.value || b.key === drawerBusiness.value).map(b => ({ key: day.period + b.key, date: day.period, businessKey: b.key, label: b.label, ...day.metrics[b.key] }))) : [])
const drawerColumns = [{ title: '业务日', dataIndex: 'date', width: 120 }, { title: '业务', key: 'business', width: 90 }, { title: '票数', key: 'count', width: 110 }, { title: '出票航段数', key: 'segments', width: 120 }, { title: '业务估算利润', key: 'profit', width: 170 }, { title: '', key: 'action', width: 150, fixed: 'right' as const }]
function businessColor(key: BusinessKey) { return businesses.find(business => business.key === key)?.color || '#397cf6' }
const detailLoading = ref(false)
const detailError = ref('')
const detailData = ref<ComprehensiveDetailData>()
const detailBusiness = ref<BusinessKey>('issue')
const detailDate = ref('')
const detailTitle = ref('宽表业务明细')
const workspaceTitle = computed(() => workspaceView.value === 'diagnosis' ? diagnosisTitle.value : workspaceView.value === 'daily' ? drawerTitle.value : detailTitle.value)
const detailPage = ref(1)
const detailPageSize = ref(50)
const detailProfitOrder = ref<'ascend' | 'descend' | null>(null)
const detailFilterScope = ref<FilterScope>(todayScope())
const detailScopeText = ref('全部范围')
const exportCreating = ref(false)
const detailPagination = computed(() => ({ current: detailPage.value, pageSize: detailPageSize.value, total: detailData.value?.total || 0, showSizeChanger: true, pageSizeOptions: ['20', '50', '100'], showTotal: (total: number) => `共 ${count(total)} 条` }))
let detailRequestId = 0
const detailColumns = computed(() => (detailData.value?.columns || []).map((column, index) => ({
  ...column,
  dataIndex: column.key,
  fixed: index === 0 ? 'left' as const : undefined,
  ellipsis: column.valueType === 'text' ? { showTitle: true } : false,
  ...(column.key === 'singleSegmentProfit' && { sorter: true, sortOrder: detailProfitOrder.value }),
})))
const detailTableWidth = computed(() => detailColumns.value.reduce((total, column) => total + column.width, 0))
function detailValue(record: ComprehensiveDetailRow, key: string) { return record[key] }
function formatDetailValue(record: ComprehensiveDetailRow, key: string, valueType: ComprehensiveDetailValueType) {
  const value = detailValue(record, key)
  if (value == null || value === '') return '—'
  if (valueType === 'money') return `${money(value)} 元`
  if (valueType === 'count') return count(Number(value))
  if (isDateTimeField(key)) return formatDateTimeDisplay(value)
  return String(value)
}
type DailyRow = { date: string; businessKey: BusinessKey; label: string }
const ancillaryTypes = ref<string[]>([])
const ancillaryOptions = [
  { value: 'seat', label: '选座' }, { value: 'checkin', label: '值机' },
  { value: 'baggage', label: '行李' }, { value: 'meal', label: '餐食' },
]
function changeAncillaryTypes() {
  detailPage.value = 1
  detailData.value = undefined
  void loadWideDetail()
}
function wideDetailScope() {
  return {
    ...detailFilterScope.value, preset: 'custom', startDate: detailDate.value, endDate: detailDate.value,
    ancillaryTypes: detailBusiness.value === 'ancillary' && ancillaryTypes.value.length
      ? ancillaryTypes.value.join(',') : undefined,
  }
}
async function loadWideDetail() {
  const id = ++detailRequestId
  detailLoading.value = true
  detailError.value = ''
  try {
    const scope = wideDetailScope()
    const profitOrder = detailProfitOrder.value
    const result = await fetchComprehensiveDetails(
      scope, detailBusiness.value, detailPage.value, detailPageSize.value,
      profitOrder ? (profitOrder === 'ascend' ? 'asc' : 'desc') : undefined,
    )
    if (id !== detailRequestId) return
    detailData.value = result
    detailError.value = result.error
  } catch (failure) {
    if (id === detailRequestId) detailError.value = failure instanceof Error ? failure.message : '宽表明细查询失败'
  } finally { if (id === detailRequestId) detailLoading.value = false }
}
function openWideDetail(row: DailyRow) {
  ancillaryTypes.value = []
  detailBusiness.value = row.businessKey
  detailDate.value = row.date
  detailFilterScope.value = { ...drawerFilterScope.value }
  detailScopeText.value = drawerScope.value
  detailTitle.value = `${row.date} · ${row.label}宽表明细`
  detailPage.value = 1
  detailProfitOrder.value = null
  detailData.value = undefined
  showWorkspace('detail')
  void loadWideDetail()
}
function changeDetailBusiness() {
  ancillaryTypes.value = []
  detailPage.value = 1
  detailProfitOrder.value = null
  detailData.value = undefined
  detailTitle.value = `${detailDate.value} · ${businesses.find(business => business.key === detailBusiness.value)?.label || ''}宽表明细`
  void loadWideDetail()
}
const changeDetailTable: NonNullable<TableProps<ComprehensiveDetailRow>['onChange']> = (pagination, _filters, sorter, extra) => {
  if (extra.action === 'sort' && !Array.isArray(sorter)) {
    detailProfitOrder.value = sorter.order ?? null
    detailPage.value = 1
    void loadWideDetail()
    return
  }
  const nextSize = pagination.pageSize || detailPageSize.value
  detailPage.value = nextSize === detailPageSize.value ? pagination.current || 1 : 1
  detailPageSize.value = nextSize
  void loadWideDetail()
}
async function createDetailExport() {
  exportCreating.value = true
  try {
    const scope = wideDetailScope()
    const task = await exportStore.create(scope, detailBusiness.value)
    message.success(task.reused ? '相同条件的任务正在进行，已打开任务进度' : '导出任务已创建')
  } catch (failure) {
    message.error(failure instanceof Error ? failure.message : '导出任务创建失败')
  } finally { exportCreating.value = false }
}
function requestExport() {
  const total = detailData.value?.total || 0
  if (total > 500_000) { message.error('当前数据超过 500,000 条，请缩小筛选范围后再导出'); return }
  if (total > 300_000) {
    Modal.confirm({
      title: `确认导出 ${count(total)} 条数据？`,
      content: '数据量较大，任务将在后台执行；切换页面不会中断，可随时在“导出任务”中取消。',
      okText: '继续导出', cancelText: '返回', onOk: createDetailExport,
    })
    return
  }
  void createDetailExport()
}
onMounted(() => { void load({ ...draft.value }) })
</script>

<style scoped>
.comprehensive-page { padding-bottom: 32px; }
.source-banner, .range-error { margin-bottom: 16px; border-radius: 10px; }
.comparison-toolbar, .comparison-footer, .panel-title { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.comparison-toolbar > span, .panel-title small { color: #69768a; font-size: 12px; }
.applied-scope { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin: 15px 1px; flex-wrap: wrap; color: #526079; font-size: 12px; }
.summary-grid { display: grid; grid-template-columns: 1.2fr repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 16px; }
.summary-total { padding: 20px; min-width: 0; border-radius: 12px; color: #fff; background: linear-gradient(135deg, #183359, #2b67bf); }
.summary-total > span { color: #d2e2fb; font-size: 12px; }
.summary-total strong, .business-card > strong { display: block; margin: 20px 0 16px; font-size: clamp(18px, 1.8vw, 29px); letter-spacing: -.035em; white-space: nowrap; }
.summary-total em, .business-card em { margin-left: 5px; font-size: 12px; font-weight: 400; font-style: normal; }
.summary-total p, .summary-total small { color: #cbddf6; font-size: 12px; }
.business-card { min-width: 0; padding: 18px 16px 10px; border: 1px solid #e4e9f0; border-top: 3px solid var(--business-color); border-radius: 12px; background: #fff; }
.business-heading { color: #56657d; font-size: 12px; }
.business-card > strong { color: #26354c; font-size: clamp(18px, 1.55vw, 24px); }
.business-count { display: flex; justify-content: space-between; gap: 6px; padding-top: 11px; border-top: 1px solid #edf0f5; color: #919bac; font-size: 12px; }
.business-count b { color: #5a6a83; font-size: 12px; }
.segment-count { margin-top: 7px; padding-top: 0; border-top: 0; }
.business-link { width: 100%; margin-top: 9px; padding: 4px 0; display: flex; justify-content: space-between; border: 0; background: none; color: #728ba9; font: inherit; font-size: 12px; cursor: pointer; }
.business-link:disabled { color: #b9c1cd; cursor: not-allowed; }
.charts-grid { display: grid; grid-template-columns: minmax(0, 1.65fr) minmax(0, 1fr); gap: 16px; margin-bottom: 16px; }
.analysis-panel { min-width: 0; border: 1px solid #e4e9f0; border-radius: 12px; }
.analysis-panel :deep(.ant-card-head) { min-height: 56px; padding: 0 20px; border-color: #edf0f5; font-size: 14px; color: #2e3c52; }
.analysis-panel :deep(.ant-card-body) { padding: 16px 20px; }
.charts-grid :deep(.base-chart) { min-height: 280px; height: 280px; }
.charts-grid :deep(.ant-empty) { min-height: 230px; display: flex; flex-direction: column; justify-content: center; }
.composition-note, .missing-note { color: #97a2b3; font-size: 12px; line-height: 1.7; }
.missing-note { color: #b88635; margin: 8px 0; }
.comparison-toolbar { margin-bottom: 17px; flex-wrap: wrap; }
.comparison-sort { display: flex; align-items: center; gap: 8px; color: #69768a; font-size: 12px; }
.comparison-sort :deep(.ant-select) { width: 150px; }
.dimension-table :deep(.ant-table-thead > tr > th) { color: #7b8799; font-size: 12px; font-weight: 500; background: #f8fafc; }
.dimension-table :deep(.ant-table-cell) { padding: 15px 12px; font-size: 12px; }
.metric-cell { display: grid; gap: 6px; }
.metric-cell span { color: #9ca7b7; font-size: 12px; }
.metric-cell .metric-missing { color: #b88635; }
.comparison-footer { flex-wrap: wrap; color: #69768a; font-size: 12px; }
.handoff-note { display: flex; gap: 10px; padding: 18px 2px; color: #8293a9; font-size: 12px; line-height: 1.7; }
.handoff-note p { margin: 5px 0; }
.diagnosis-scope { padding: 13px 15px; border: 1px solid #e5eaf1; border-radius: 10px; background: #f7f9fc; }
.diagnosis-scope p { margin: 5px 0 0; color: #718097; }
.diagnosis-summary-grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
.diagnosis-summary-grid section { padding: 17px; border: 1px solid #e4e9f0; border-radius: 11px; background: #fff; }
.diagnosis-summary-grid span, .diagnosis-summary-grid small { display: block; color: #7f8ba0; font-size: 12px; }
.diagnosis-summary-grid strong { display: block; margin: 11px 0 8px; color: #26354c; font-size: 23px; white-space: nowrap; }
.diagnosis-summary-grid em { margin-left: 4px; font-size: 12px; font-style: normal; font-weight: 400; }
.diagnosis-insight { margin-bottom: 14px; border-radius: 10px; }
.diagnosis-business-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 14px; }
.diagnosis-business-grid section { min-width: 0; padding: 15px; border: 1px solid #e4e9f0; border-top: 3px solid var(--business-color); border-radius: 10px; background: #fff; }
.diagnosis-business-grid section > div { display: flex; justify-content: space-between; gap: 8px; color: #58677e; font-size: 12px; }
.diagnosis-business-grid section > div span { color: #8c98aa; }
.diagnosis-business-grid b { display: block; margin: 13px 0 9px; color: #26354c; font-size: 18px; white-space: nowrap; }
.diagnosis-business-grid p, .diagnosis-business-grid small { display: block; margin: 5px 0 0; color: #8c98aa; font-size: 12px; line-height: 1.6; }
.diagnosis-dimension-panel { margin-bottom: 14px; }
.diagnosis-notes { padding: 0 2px; color: #69768a; font-size: 12px; line-height: 1.7; }
.diagnosis-notes p { margin: 4px 0; }
.positive { color: #278a68 !important; }
.negative { color: #c34b5b !important; }
.analysis-workspace-body { height: 100%; overflow: auto; overscroll-behavior: contain; background: #f7f9fc; }
.workspace-nav { position: sticky; top: 0; z-index: 8; min-height: 58px; padding: 10px 24px; display: flex; align-items: center; justify-content: space-between; gap: 18px; border-bottom: 1px solid #e8edf4; background: rgb(255 255 255 / 96%); backdrop-filter: blur(10px); }
.workspace-back { flex: none; margin-left: -10px; color: #51647e; }
.workspace-origin { flex: none; color: #7d8ca1; font-size: 12px; }
.workspace-steps { display: flex; align-items: center; justify-content: flex-end; gap: 8px; overflow-x: auto; }
.workspace-steps span { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border-radius: 999px; color: #98a4b5; font-size: 12px; white-space: nowrap; transition: .2s ease; }
.workspace-steps i { width: 20px; height: 20px; display: inline-grid; place-items: center; border-radius: 50%; background: #edf1f6; color: #8997aa; font-size: 12px; font-style: normal; }
.workspace-steps span.completed { color: #55739d; }
.workspace-steps span.completed i { color: #fff; background: #8ca6c8; }
.workspace-steps span.active { color: #2059a6; background: #edf5ff; font-weight: 600; }
.workspace-steps span.active i { color: #fff; background: #397cf6; }
.workspace-content { min-height: 100%; padding: 20px 24px 32px; }
.workspace-alert { margin-bottom: 14px; border-radius: 10px; }
.drawer-scope { margin: 0 0 16px; color: #586b86; font-size: 12px; }
.detail-scope { display: flex; align-items: center; justify-content: space-between; gap: 18px; }
.detail-scope > div { min-width: 0; }
.detail-scope > div > span, .daily-scope span { display: block; margin-bottom: 5px; color: #98a4b5; font-size: 12px; }
.detail-scope label { flex: none; display: flex; align-items: center; gap: 8px; color: #64728a; font-size: 12px; }
.detail-scope :deep(.ant-select.ancillary-types) { width: 180px; }
.wide-detail-table :deep(.ant-table-summary td) { background: var(--platform-surface-subtle, #f0f6fc); }
.detail-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.daily-download-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; }
.detail-scope :deep(.ant-select) { width: 132px; }
.daily-scope, .detail-scope { padding: 14px 16px; border: 1px solid #e3e9f1; border-radius: 11px; background: #fff; box-shadow: 0 5px 18px rgb(41 61 91 / 4%); }
.daily-scope { display: flex; align-items: center; justify-content: space-between; gap: 18px; }
.daily-scope p, .detail-scope p { margin: 5px 0 0; color: #7a899f; line-height: 1.6; }
.daily-table-toolbar { min-height: 52px; padding: 10px 14px; display: flex; align-items: center; justify-content: space-between; gap: 16px; border: 1px solid #e4e9f0; border-bottom: 0; border-radius: 12px 12px 0 0; background: #fff; }
.daily-table-toolbar > strong { color: #435168; font-size: 13px; }
.daily-table-toolbar label { display: flex; align-items: center; gap: 9px; color: #7a899f; font-size: 12px; }
.daily-table-toolbar :deep(.ant-select) { width: 132px; }
.business-pill { --business-color: #397cf6; display: inline-flex; align-items: center; gap: 6px; color: #3e4f67; font-weight: 600; }
.business-pill::before { width: 7px; height: 7px; border-radius: 50%; background: var(--business-color); content: ''; }
.daily-detail-table, .wide-detail-table { overflow: hidden; border: 1px solid #e4e9f0; border-radius: 12px; background: #fff; }
.daily-table-toolbar + .daily-detail-table { border-radius: 0 0 12px 12px; }
.daily-detail-table :deep(.ant-table-thead > tr > th), .wide-detail-table :deep(.ant-table-thead > tr > th) { color: #69778c; font-size: 12px; font-weight: 600; background: #f5f8fc; }
.daily-detail-table :deep(.ant-table-tbody > tr > td), .wide-detail-table :deep(.ant-table-tbody > tr > td) { color: #435168; border-color: #edf1f5; }
.daily-detail-table :deep(.ant-table-tbody > tr:hover > td), .wide-detail-table :deep(.ant-table-tbody > tr:hover > td) { background: #f7faff; }
.wide-detail-table :deep(.ant-table-cell-fix-left) { background: #fbfcfe; }
.wide-detail-table :deep(.ant-table-sticky-scroll) { z-index: 7; height: 12px !important; border-top: 1px solid #dfe6ef; border-radius: 0 0 10px 10px; background: rgb(246 249 253 / 98%); box-shadow: 0 -5px 14px rgb(31 51 78 / 8%); }
.wide-detail-table :deep(.ant-table-sticky-scroll-bar) { height: 8px !important; border-radius: 999px; background: #8096b4; }
.key-value { color: #244c83; font-weight: 600; font-variant-numeric: tabular-nums; }
@media (max-width: 1200px) { .summary-grid { grid-template-columns: repeat(4, minmax(0, 1fr)); } .summary-total { grid-column: 1 / -1; } }
@media (max-width: 900px) { .summary-grid, .diagnosis-summary-grid, .diagnosis-business-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } .charts-grid { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 560px) { .business-card { padding-inline: 12px; } .analysis-panel :deep(.ant-card-body) { padding: 14px 12px; } .diagnosis-summary-grid, .diagnosis-business-grid { grid-template-columns: 1fr; } .workspace-nav { align-items: flex-start; padding: 10px 14px; flex-direction: column; } .workspace-steps { width: 100%; justify-content: flex-start; } .workspace-content { padding: 14px 12px 24px; } .daily-scope, .detail-scope { align-items: flex-start; flex-direction: column; } .daily-table-toolbar { align-items: flex-start; flex-direction: column; } .daily-table-toolbar label, .daily-table-toolbar :deep(.ant-select) { width: 100%; } }
</style>
