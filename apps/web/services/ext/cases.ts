import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, secureFetch } from '@services/utils/ts/requests'

export const caseIndustries = ['semiconductor', 'additive', 'new-energy', 'decision', 'general'] as const
export const caseDifficulties = ['basic', 'intermediate', 'advanced'] as const
export const caseResourceFields = ['dataset_url', 'code_repo_url', 'notebook_url', 'demo_url'] as const

export type CaseDifficulty = typeof caseDifficulties[number]
export type CaseResourceField = typeof caseResourceFields[number]

export type CaseInput = {
  chapter_id: number | null
  title: string
  industry: string
  difficulty: CaseDifficulty
  summary: string
  problem_statement: string
  tags_json: string[]
  order_index: number
  published: boolean
} & Record<CaseResourceField, string | null>

export type CourseCase = CaseInput & {
  id: number
  case_uuid: string
  org_id: number
  course_id: number
  created_at: string
  updated_at: string
}

type CaseFilters = {
  includeDrafts?: boolean
  industry?: string
  difficulty?: CaseDifficulty
  keyword?: string
}

async function request<T>(
  path: string,
  token: string,
  method = 'GET',
  body?: Partial<CaseInput>,
  signal?: AbortSignal
): Promise<T> {
  const response = await secureFetch(`${getAPIUrl()}ext/cases/${path}`, {
    ...RequestBodyWithAuthHeader(method, null, null, token),
    body: body === undefined ? undefined : JSON.stringify(body),
    signal,
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => null)
    const detail = payload?.detail
    const message = typeof detail === 'string' ? detail : detail?.[0]?.msg
    throw new Error(typeof message === 'string' ? message : '')
  }
  if (response.status === 204) return undefined as T
  return response.json()
}

export function listCases(courseUuid: string, token: string, filters: CaseFilters = {}, signal?: AbortSignal) {
  const query = new URLSearchParams()
  if (filters.includeDrafts) query.set('include_drafts', 'true')
  if (filters.industry) query.set('industry', filters.industry)
  if (filters.difficulty) query.set('difficulty', filters.difficulty)
  if (filters.keyword) query.set('keyword', filters.keyword)
  const search = query.size ? `?${query}` : ''
  return request<CourseCase[]>(`list/${encodeURIComponent(courseUuid)}${search}`, token, 'GET', undefined, signal)
}

export function createCase(courseUuid: string, token: string, body: CaseInput) {
  return request<CourseCase>(`create/${encodeURIComponent(courseUuid)}`, token, 'POST', body)
}

export function updateCase(caseUuid: string, token: string, body: Partial<CaseInput>) {
  return request<CourseCase>(encodeURIComponent(caseUuid), token, 'PATCH', body)
}

export function deleteCase(caseUuid: string, token: string) {
  return request<void>(encodeURIComponent(caseUuid), token, 'DELETE')
}

export function seedSamples(courseUuid: string, token: string) {
  return request<CourseCase[]>(`seed-samples/${encodeURIComponent(courseUuid)}`, token, 'POST')
}
