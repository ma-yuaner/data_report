import { http } from '@/api/http'
export type ParseIssue = { code: string; path: string; message: string; level: 'error' | 'warning' }
export type ExtractedField = { name: string; value: string; segmentId?: string; quote?: string }
export type ParseTask = {
  id: string
  ownerId: string
  title: string
  version: number
  canDelete?: boolean
  isUploader?: boolean
  alreadyReceived?: boolean
  supplier?: { code: string; name: string }
  intakeNumber?: string
  intakeBlock?: string
  duplicateIntakeId?: string
  supplementPending?: boolean
  review?: { at: string; changes: { field: string; original: unknown; value: string }[] }
  locatorGroups?: { gds: string | null; pcc: string | null; pnr: string; role: string; evidence: { path: string; segmentId: string; quote: string }[] }[]
  registration?: { caseId: number; internalNo: string; sourceVersion: number; at: string; by: string }
  state: string
  saveStatus: string
  createdAt: string
  updatedAt: string
  attachmentFees?: {
    lineIndex: number
    amount: string
    currency: string | null
    label: string
    headerSegmentId: string
    rowSegmentId: string
    headerLocator: string
    rowLocator: string
  }[]
  relatedDocuments?: { number: string; segmentId: string; locator: string; ticketType: string }[]
  originalCandidate?: unknown
  validationVersion?: string
  adjustments?: { code: string; path: string; message: string }[]
  revalidationHistory?: { at: string; version: number; candidate: unknown; issues: ParseIssue[] }[]
  airlineMatch?: { sourceCode: string | null; status: string; code: string | null; name: string | null }
  stage?: string
  elapsedSeconds?: number
  attempts: number
  files: { id: string; name: string; size: number; sha256: string }[]
  segments?: { id: string; fileId: string; locator: string; text: string }[]
  candidate?: {
    schemaVersion?: string
    adm?: Record<string, string | string[] | null | undefined> & {
      number?: string | null
      airlineCode?: string | null
      currency?: string | null
      amount?: string | null
      issuedDate?: string | null
      reason?: string | null
      noticeTypes?: string[]
      attachmentReferences?: string[]
    }
    extractedFields?: ExtractedField[]
    lines?: Record<string, unknown>[]
    evidence?: { path: string; segmentId: string; quote: string }[]
    conflicts?: unknown[]
  } | null
  issues?: ParseIssue[]
  error?: { code: string; message: string } | null
  history?: { at: string; attempt: number; state: string; candidate: unknown; issues: ParseIssue[] }[]
  classification?: { status: string; matches: { reason: string; department: string }[]; requiresReview: boolean }
  model?: string
  promptVersion?: string
  usage?: { prompt_tokens: number; completion_tokens: number } | null
}
export type ParseStatus = {
  localTesting: boolean
  ai: { ready: boolean; configured: boolean; enabled: boolean; model: string }
  schemaVersion: string
  template: unknown
  canUpload: boolean
  extensions: string[]
  maxFiles: number
  maxFileBytes: number
  notice: string
}
async function data<T>(promise: Promise<{ data: { data: T } }>): Promise<T> {
  return (await promise).data.data
}
const base = '/v1/adm/parsing'
export const parsingApi = {
  pending: (search: string, page: number) => data<{ items: (ParseTask & { adm: Record<string, string | null>; warningCount: number })[]; total: number }>(http.get(`${base}/pending`, { params: { search, page } })),
  register: (task: ParseTask, form: Record<string, unknown>, confirmed: boolean) =>
    data<{ registration: NonNullable<ParseTask['registration']>; alreadyRegistered: boolean }>(http.post(`${base}/tasks/${task.id}/register`, { version: task.version, form, confirmed }, { timeout: 120000 })),
  status: () => data<ParseStatus>(http.get(`${base}/status`)),
  list: (page: number, state: string) =>
    data<{ items: ParseTask[]; total: number }>(http.get(`${base}/tasks`, { params: { page, pageSize: 20, state } })),
  detail: (id: string) => data<ParseTask>(http.get(`${base}/tasks/${id}`)),
  delete: (task: ParseTask) => data<null>(http.delete(`${base}/tasks/${task.id}`, { data: { version: task.version } })),
  upload: (files: File[], key: string, supplierCode: string, primaryIndex: number, task?: ParseTask, replace = false) => {
    const body = new FormData()
    files.forEach((file) => body.append('files', file))
    body.append('supplierCode', supplierCode)
    body.append('primaryIndex', String(primaryIndex))
    if (task) {
      body.append('version', String(task.version))
      body.append('replace', String(replace))
    }
    return data<ParseTask>(http.post(task ? `${base}/tasks/${task.id}/materials` : `${base}/tasks`, body, {
      headers: { 'Idempotency-Key': key }, timeout: 120000,
    }))
  },
  resolve: (task: ParseTask, supplierCode: string, number: string) =>
    data<ParseTask>(http.post(`${base}/tasks/${task.id}/resolve-intake`, { version: task.version, supplierCode, number })),
  confirm: (task: ParseTask, supplierCode: string, edits: Record<string, { value: string; segmentId: string; quote: string }>) =>
    data<ParseTask>(http.post(`${base}/tasks/${task.id}/confirm`, { version: task.version, supplierCode, edits })),
  parse: (task: ParseTask) => data<ParseTask>(http.post(`${base}/tasks/${task.id}/parse`, { version: task.version })),
  revalidate: (task: ParseTask) =>
    data<ParseTask>(http.post(`${base}/tasks/${task.id}/revalidate`, { version: task.version })),
  retrySave: (task: ParseTask) =>
    data<ParseTask>(http.post(`${base}/tasks/${task.id}/retry-save`, { version: task.version })),
  fileUrl: (task: string, file: string) => `/api${base}/tasks/${task}/files/${file}`,
}
