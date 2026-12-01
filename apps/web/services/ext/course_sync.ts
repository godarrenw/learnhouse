import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader } from '@services/utils/ts/requests'

export type SyncAction = 'create' | 'update' | 'skip'

export interface SyncEntry {
  source_path: string
  content_hash: string
  chapter_name: string
  activity_name: string
  category: 'pdf' | 'knowledge' | 'html' | 'avatar' | 'assignment'
  action: SyncAction
  reason: 'unchanged' | 'ambiguous' | 'incompatible' | 'duplicate' | null
}

export interface SyncPlan {
  plan_token: string
  chapters: { name: string; entries: SyncEntry[] }[]
  ignored: string[]
}

export interface SyncSelection {
  source_path: string
  chapter_name?: string
}

export interface SyncResult {
  chapters_created: number
  created: number
  updated: number
  skipped: number
  links: {
    source_path: string
    chapter_name: string
    activity_name: string
    activity_uuid: string
    action: SyncAction
    href: string
    warnings: string[]
  }[]
}

async function post<T>(endpoint: string, courseUuid: string, options: RequestInit): Promise<T> {
  const response = await fetch(
    `${getAPIUrl()}ext/course-sync/${endpoint}/${encodeURIComponent(courseUuid)}`,
    options
  )
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : `HTTP ${response.status}`)
  }
  return response.json()
}

export function previewCourseZip(courseUuid: string, file: File, token?: string) {
  const body = new FormData()
  body.append('file', file)
  return post<SyncPlan>('preview-zip', courseUuid, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
    credentials: 'include',
    cache: 'no-store',
    body,
  })
}

export function previewCourseGit(
  courseUuid: string,
  source: { repo_url: string; branch?: string; subdir?: string },
  token?: string
) {
  return post<SyncPlan>('preview-git', courseUuid, RequestBodyWithAuthHeader('POST', source, null, token))
}

export function applyCourseSync(
  courseUuid: string, plan_token: string, items: SyncSelection[], publish: boolean, token?: string
) {
  return post<SyncResult>('apply', courseUuid,
    RequestBodyWithAuthHeader('POST', { plan_token, items, publish }, null, token))
}
