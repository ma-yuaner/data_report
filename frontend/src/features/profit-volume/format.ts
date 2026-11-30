const counts = new Intl.NumberFormat('zh-CN')
const decimals = { minimumFractionDigits: 2, maximumFractionDigits: 2 }
const amounts = new Intl.NumberFormat('zh-CN', decimals)
const yuan = new Intl.NumberFormat('zh-CN', {
  ...decimals, style: 'currency', currency: 'CNY', currencySign: 'accounting',
})

export function formatProfitVolumeCount(value: number | null | undefined) {
  return value == null ? '—' : counts.format(value)
}

export function formatProfitVolumeAmount(value: string | number | null | undefined, currency = false) {
  if (value == null || value === '') return '—'
  const amount = Number(value)
  return Number.isFinite(amount) ? (currency ? yuan : amounts).format(amount) : '—'
}
