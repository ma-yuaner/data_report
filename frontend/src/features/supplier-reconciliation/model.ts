export interface AgingRecord {
  id: number
  supplier: string
  currency: string
  kind: '账单' | '付款' | '收款' | '期初余额'
  version?: number
  settlementDate: string
  enteredDate: string
  periodStart: string
  periodEnd: string
  note: string
  amount: string
  deposit: boolean
  latestPeriod: boolean
  paymentType?: string
  entity?: string
  rate?: string
  issuedCny?: string
  cashCurrency?: string
  cashAmount?: string
  account?: string
  feeCurrency?: string
  feeAmount?: string
  transferNote?: string
  latestPeriodAt?: string
  effectiveFrom?: string
  objectType?: typeof objectTypes[number]
  objectName?: string
}

export const objectTypes = ['供应商', '信用卡', '支付宝', '虚拟卡'] as const
