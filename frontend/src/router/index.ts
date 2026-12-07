import { createRouter, createWebHistory } from 'vue-router'
import AppLayout from '@/layouts/AppLayout.vue'
import { useAppStore } from '@/stores/app'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', name: 'login', component: () => import('@/views/LoginView.vue'), meta: { title: '登录', public: true } },
    { path: '/change-password', name: 'change-password', component: () => import('@/views/ChangePasswordView.vue'), meta: { title: '修改密码' } },
    {
      path: '/',
      component: AppLayout,
      redirect: '/home',
      children: [
        {
          path: 'finance/supplier-reconciliation',
          name: 'supplier-reconciliation',
          component: () => import('@/features/supplier-reconciliation/SupplierReconciliationView.vue'),
          meta: { title: '财务供应对账', section: '财务分析', menuCode: 'finance.reconciliation' },
        },
        { path: 'home', name: 'home', component: () => import('@/views/HomeView.vue'), meta: { title: '工作台', section: '企业数据中心' } },
        { path: 'airline-rebates/policies', name: 'airline-rebate-policies', component: () => import('@/features/airline-rebates/AirlineRebateView.vue'), meta: { title: '政策解析', section: '后返管理', menuCode: 'airline_rebates.center' } },
        { path: 'airline-rebates/tasks', name: 'airline-rebate-tasks', component: () => import('@/features/airline-rebates/AirlineRebateView.vue'), meta: { title: '任务管理', section: '后返管理', menuCode: 'airline_rebates.center' } },
        { path: 'adm', redirect: { name: 'adm-cases', query: { scope: 'mine' } } },
        { path: 'adm/workbench', redirect: (to) => ({ name: 'adm-cases', query: { ...to.query, scope: 'mine' } }) },
        { path: 'adm/analysis', name: 'adm-analysis', component: () => import('@/features/adm/AdmAnalysisView.vue'), meta: { title: 'ADM 业务分析', section: 'ADM 控制台', menuCode: 'adm.center' } },
        { path: 'adm/parsing', name: 'adm-parsing', component: () => import('@/features/adm-parsing/AdmParsingView.vue'), meta: { title: 'ADM 解析', section: 'ADM 控制台', menuCode: 'adm.center' } },
        { path: 'adm/cases', name: 'adm-cases', component: () => import('@/features/adm/AdmCenterView.vue'), meta: { title: 'ADM 任务台账', section: 'ADM 控制台', menuCode: 'adm.center' } },
        { path: 'adm/detail', redirect: '/adm/cases' },
        { path: 'adm/cases/:caseId', name: 'adm-case-detail', component: () => import('@/features/adm/AdmDetailView.vue'), meta: { title: 'ADM 详情', section: 'ADM 控制台', menuCode: 'adm.center', admDetail: true } },
        { path: 'resource-governance', redirect: '/resource-governance/gds' },
        { path: 'resource-governance/gds', name: 'gds-resource-governance', component: () => import('@/features/resource-governance/ResourceGovernancePage.vue'), meta: { title: 'GDS资源治理', section: '资源治理', menuCode: 'governance.gds', governanceLayer: 'gds' } },
        { path: 'resource-governance/ota', name: 'ota-channel-quality', component: () => import('@/features/resource-governance/ResourceGovernancePage.vue'), meta: { title: 'OTA渠道质量', section: '资源治理', menuCode: 'governance.ota', governanceLayer: 'ota' } },
        { path: 'resource-governance/route-diagnosis', name: 'gds-route-diagnosis', component: () => import('@/views/GdsRouteGovernanceView.vue'), meta: { title: '航线配置诊断', section: '资源治理', menuCode: 'gds_route.diagnosis', gdsRoutePage: 'routes' } },
        { path: 'resource-governance/whitelist', name: 'gds-route-whitelist', component: () => import('@/views/GdsRouteGovernanceView.vue'), meta: { title: '白名单管理', section: '资源治理', menuCode: 'gds_route.whitelist', gdsRoutePage: 'whitelist' } },
        { path: 'resource-governance/execution', name: 'gds-route-execution', component: () => import('@/views/GdsRouteGovernanceView.vue'), meta: { title: '治理执行', section: '资源治理', menuCode: 'gds_route.execution', gdsRoutePage: 'execution' } },
        { path: 'resource-governance/review', name: 'gds-route-review', component: () => import('@/views/GdsRouteGovernanceView.vue'), meta: { title: '治理复盘', section: '资源治理', menuCode: 'gds_route.review', gdsRoutePage: 'review' } },
        { path: 'gds-route-governance', redirect: '/resource-governance/gds' },
        { path: 'gds-route-governance/overview', redirect: '/resource-governance/gds' },
        { path: 'gds-route-governance/routes', redirect: '/resource-governance/route-diagnosis' },
        { path: 'gds-route-governance/configurations', redirect: '/resource-governance/route-diagnosis?view=configuration' },
        { path: 'gds-route-governance/quality', redirect: '/resource-governance/gds' },
        { path: 'gds-route-governance/whitelist', redirect: '/resource-governance/whitelist' },
        { path: 'gds-route-governance/events', redirect: '/resource-governance/execution' },
        { path: 'gds-route-governance/actions', redirect: '/resource-governance/execution?tab=actions' },
        { path: 'gds-route-governance/review', redirect: '/resource-governance/review' },
        { path: 'overview', name: 'overview', component: () => import('@/views/OverviewView.vue'), meta: { title: '经营总览', section: '经营总览', menuCode: 'overview' } },
        { path: 'analysis/comprehensive', name: 'comprehensive-analysis', component: () => import('@/views/ComprehensiveAnalysisLiveView.vue'), meta: { title: '综合分析', section: '业务分析', menuCode: 'analysis.comprehensive' } },
        { path: 'analysis/change-sla', redirect: { name: 'change-sla' } },
        { path: 'analysis/issue', alias: '/analysis/profit', name: 'issue-profit', component: () => import('@/views/ProfitView.vue'), meta: { title: '出票分析', section: '业务分析', menuCode: 'analysis.issue' } },
        { path: 'analysis/refund', name: 'refund-profit', component: () => import('@/views/BusinessProfitView.vue'), props: { businessType: 'refund' }, meta: { title: '退票分析', section: '业务分析', menuCode: 'analysis.refund' } },
        { path: 'analysis/change', name: 'change-sla', component: () => import('@/views/ChangeSlaView.vue'), meta: { title: '改签SLA客服看板', section: '业务分析', menuCode: 'analysis.change_sla' } },
        { path: 'analysis/change/limits', redirect: { name: 'change-sla' } },
        { path: 'analysis/ancillary', name: 'ancillary-profit', component: () => import('@/views/BusinessProfitView.vue'), props: { businessType: 'ancillary' }, meta: { title: '增值分析', section: '业务分析', menuCode: 'analysis.ancillary' } },
        { path: 'risk-analysis', name: 'risk-analysis', component: () => import('@/views/RiskMonthlyAnalysisView.vue'), meta: { title: '风控总览', section: '归档功能', menuCode: 'risk.overview' } },
        { path: 'risk-analysis/issue', name: 'risk-issue-profit', component: () => import('@/views/RiskBusinessAnalysisView.vue'), props: { businessType: 'issue' }, meta: { title: '出票利润分析', section: '归档功能', menuCode: 'risk.issue' } },
        { path: 'risk-analysis/refund', name: 'risk-refund-profit', component: () => import('@/views/RiskBusinessAnalysisView.vue'), props: { businessType: 'refund' }, meta: { title: '退票利润分析', section: '归档功能', menuCode: 'risk.refund' } },
        { path: 'risk-analysis/change', name: 'risk-change-profit', component: () => import('@/views/RiskBusinessAnalysisView.vue'), props: { businessType: 'change' }, meta: { title: '改签利润分析', section: '归档功能', menuCode: 'risk.change' } },
        { path: 'risk-analysis/errors', name: 'risk-errors', component: () => import('@/views/RiskErrorAnalysisView.vue'), meta: { title: '差错分析', section: '归档功能', menuCode: 'risk.errors' } },
        { path: 'risk-analysis/orders', name: 'risk-orders', component: () => import('@/views/RiskBusinessAnalysisView.vue'), props: { ordersOnly: true }, meta: { title: '订单明细', section: '归档功能', menuCode: 'risk.orders' } },
        { path: 'risk-followup/workbench', name: 'risk-followup-workbench', component: () => import('@/views/RiskFollowupView.vue'), meta: { title: '风控分析看板', section: '风控分析', menuCode: 'risk.verification', permission: 'risk.verification.view', followupPage: 'workbench' } },
        { path: 'risk-followup/cases', name: 'risk-followup-cases', component: () => import('@/views/RiskFollowupView.vue'), meta: { title: '案例跟进', section: '风控分析', menuCode: 'risk.verification', permission: 'risk.verification.view', followupPage: 'cases' } },
        { path: 'risk-followup/library', name: 'risk-followup-library', component: () => import('@/views/RiskFollowupView.vue'), meta: { title: '专项案例库', section: '风控分析', menuCode: 'risk.verification', permission: 'risk.verification.view', followupPage: 'library' } },
        { path: 'risk-followup/policies', name: 'risk-followup-policies', component: () => import('@/views/RiskFollowupView.vue'), meta: { title: '规章制度', section: '风控分析', menuCode: 'risk.verification', permission: 'risk.verification.view', followupPage: 'policies' } },
        { path: 'risk-verification', name: 'risk-verification', component: () => import('@/views/RiskVerificationView.vue'), meta: { title: '风控核对', section: '风控分析', menuCode: 'risk.verification', permission: 'risk.verification.view' } },
        { path: 'risk-analysis/upload', name: 'risk-upload', component: () => import('@/views/RiskUploadView.vue'), meta: { title: '数据上传', section: '归档功能', menuCode: 'risk.upload' } },
        { path: 'smart-analysis', redirect: '/smart-analysis/comprehensive' },
        { path: 'smart-analysis/comprehensive', name: 'smart-comprehensive', component: () => import('@/views/SmartComprehensiveView.vue'), meta: { title: '智能综合分析', section: '智能分析', menuCode: 'smart.comprehensive' } },
        { path: 'smart-analysis/overview', name: 'smart-overview', component: () => import('@/views/SmartOverviewView.vue'), meta: { title: '智能总览', section: '智能分析', menuCode: 'smart.overview' } },
        { path: 'smart-analysis/dimensions', name: 'smart-dimensions', component: () => import('@/views/SmartDimensionView.vue'), meta: { title: '维度分析', section: '智能分析', menuCode: 'smart.dimensions' } },
        { path: 'smart-analysis/details', name: 'smart-details', component: () => import('@/views/SmartDetailView.vue'), meta: { title: '出票明细', section: '智能分析', menuCode: 'smart.details' } },
        { path: 'smart-analysis/placement/policies', name: 'smart-placement-policies', component: () => import('@/views/SmartPlacementPolicyView.vue'), meta: { title: '投放政策', section: '智能分析', menuCode: 'smart.placement.policies' } },
        { path: 'smart-analysis/placement/orders', name: 'smart-placement-orders', component: () => import('@/views/SmartPlacementOrdersView.vue'), meta: { title: '收单情况', section: '智能分析', menuCode: 'smart.placement.orders' } },
        { path: 'smart-analysis/placement/missed-orders', name: 'smart-placement-missed-orders', component: () => import('@/views/SmartMissedOrdersView.vue'), meta: { title: '漏处理订单', section: '智能分析', menuCode: 'smart.placement.missed' } },
        { path: 'business-configuration', redirect: '/business-configuration/targets' },
        { path: 'business-configuration/targets', name: 'target-management', component: () => import('@/views/TargetManagementView.vue'), meta: { title: '目标配置', section: '业务配置', menuCode: 'business_config.targets' } },
        { path: 'business-configuration/target-progress', name: 'target-progress', component: () => import('@/views/TargetProgressView.vue'), meta: { title: '目标进度', section: '业务配置', menuCode: 'business_config.target_progress' } },
        { path: 'monitoring', redirect: to => {
          const legacyPages: Record<string, string> = { rules: 'tasks', events: 'alerts', actions: 'actions', runs: 'runs', notifications: 'notifications', diagnostic: 'diagnostics' }
          const page = legacyPages[String(to.query.tab || '')] || 'overview'
          return { path: `/monitoring/${page}`, query: page === 'overview' ? to.query : { ...to.query, tab: undefined } }
        } },
        { path: 'monitoring/overview', name: 'monitoring-overview', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '监控总览', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'overview' } },
        { path: 'monitoring/tasks', name: 'monitoring-tasks', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '监控任务', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'tasks' } },
        { path: 'monitoring/alerts', name: 'monitoring-alerts', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '预警中心', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'alerts' } },
        { path: 'monitoring/actions', name: 'monitoring-actions', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '技术工单', section: '监控中心', menuCode: 'monitor.center', permission: 'monitor.action.view', monitoringPage: 'actions' } },
        { path: 'monitoring/templates', name: 'monitoring-templates', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '规则模板', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'templates' } },
        { path: 'monitoring/runs', name: 'monitoring-runs', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '监控运行', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'runs' } },
        { path: 'monitoring/notifications', name: 'monitoring-notifications', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '通知管理', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'notifications' } },
        { path: 'monitoring/diagnostics', name: 'monitoring-diagnostics', component: () => import('@/views/MonitoringCenterView.vue'), meta: { title: '问题诊断', section: '监控中心', menuCode: 'monitor.center', monitoringPage: 'diagnostics' } },
        { path: 'problems', name: 'problems', component: () => import('@/views/ProblemsView.vue'), meta: { title: '问题中心', section: '问题中心', menuCode: 'problems' } },
        { path: 'data-assets', name: 'assets', component: () => import('@/views/AssetsView.vue'), meta: { title: '数据资产', section: '数据资产', menuCode: 'data_assets' } },
        { path: 'data-workbench', name: 'data-workbench', component: () => import('@/features/data-workbench/DataWorkbenchView.vue'), meta: { title: '数据加工工作台', section: '归档功能', menuCode: 'data_workbench' } },
        { path: 'hr-mail', name: 'hr-mail', component: () => import('@/features/hr-mail/HrMailView.vue'), meta: { title: 'HR报表邮件', section: 'HR报表邮件', menuCode: 'hr.mail' } },
        { path: 'admin/behavior', name: 'admin-behavior', component: () => import('@/views/UserBehaviorMonitorView.vue'), meta: { title: '用户行为监控', section: '系统管理', requiresAdmin: true } },
        { path: 'admin/users', name: 'admin-users', component: () => import('@/views/AdminUsersView.vue'), meta: { title: '账号管理', section: '系统管理' } },
      ],
    },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('@/views/NotFoundView.vue'), meta: { title: '页面不存在' } },
  ],
})

router.beforeEach(async (to) => {
  useAppStore().startNavigation()
  if (to.meta.public) return true
  const authStore = useAuthStore()
  if (!authStore.initialized) {
    try { await authStore.fetchMe() }
    catch { return { name: 'login', query: { redirect: to.fullPath } } }
  } else if (authStore.user) {
    try { await authStore.refreshAccessIfStale() }
    catch { return { name: 'login', query: { redirect: to.fullPath } } }
  }
  if (!authStore.user) return { name: 'login', query: { redirect: to.fullPath } }
  if (authStore.user.mustChangePassword && to.name !== 'change-password') {
    return { name: 'change-password', query: { first: '1' } }
  }
  if (to.meta.requiresAdmin && !authStore.user.isAdmin) return '/home'
  if (to.name === 'admin-users' && !authStore.canDeleteAccounts) return '/home'
  if (to.name === 'change-sla') return authStore.user.isAdmin || authStore.user.businessRoles?.some(role => role.name === '客服经理') || '/home'
  if (to.meta.menuCode && !authStore.user.isAdmin && !authStore.user.menuCodes?.includes(String(to.meta.menuCode))) return '/home'
  if (to.meta.permission && !authStore.user.isAdmin && !authStore.user.permissions?.includes(String(to.meta.permission))) return '/monitoring/overview'
  return true
})

router.afterEach((to) => {
  useAppStore().finishNavigation()
  document.title = `${String(to.meta.title ?? '页面不存在')} · 企业数据中心`
})

router.onError(() => useAppStore().finishNavigation())

export default router
