import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader, errorHandling, secureFetch } from '@services/utils/ts/requests'

export interface AnalyticsDashboard {
  course_uuid: string
  days: number
  kpis: {
    enrolled_students: number
    active_students: number
    total_learning_seconds: number
    average_completion_rate: number | null
    assignment_submission_rate: number | null
    unanswered_discussions: number
  }
  daily_active: { date: string; active_students: number }[]
  activities: {
    activity_uuid: string
    name: string
    viewers: number
    average_duration_seconds: number | null
    completed_students: number
  }[]
  assignments: {
    assignment_uuid: string
    title: string
    submitted_count: number
    submission_rate: number | null
    average_score: number | null
    average_score_percent: number | null
    pending_grading_count: number
  }[]
  at_risk_students: {
    user_uuid: string
    name: string
    inactive: boolean
    missing_assignments: number
  }[]
}

export interface FeishuSettings {
  webhook_url: string | null
  bitable_app_token: string | null
  bitable_table_id: string | null
  notify_new_submission: boolean
  notify_unanswered_discussion: boolean
}

export type FeishuDelivery = 'sent' | 'failed' | 'skipped'

export interface FeishuConfig extends FeishuSettings {
  config_uuid: string | null
  last_synced_at: string | null
  last_sync_status: FeishuDelivery | null
}

export interface FeishuSubmissionRow {
  record_key: string
  student_uuid: string
  student_name: string
  assignment_uuid: string
  assignment_title: string
  status: 'not_submitted' | 'submitted' | 'submitted_late' | 'graded' | 'graded_late'
  score: number | null
  max_score: number | null
  score_percent: number | null
  submitted_at: string | null
}

export interface FeishuSummary {
  course_uuid: string
  delivery_status: FeishuDelivery
  bitable_app_token: string | null
  bitable_table_id: string | null
  summary: AnalyticsDashboard['kpis']
  columns: (keyof FeishuSubmissionRow)[]
  rows: FeishuSubmissionRow[]
  csv: string
  tsv: string
}

export interface LearningEventInput {
  event_type: 'view' | 'heartbeat' | 'complete'
  activity_uuid?: string
  duration_seconds?: number
}

interface CourseRequest {
  courseUuid: string
  token: string
}

interface TeacherCourseRequest extends CourseRequest {
  orgId: number
}

async function request<T>(
  path: string,
  token: string,
  method = 'GET',
  body: unknown = null
): Promise<T> {
  const response = await secureFetch(
    `${getAPIUrl()}ext/analytics/${path}`,
    RequestBodyWithAuthHeader(method, body, undefined, token)
  )
  return errorHandling(response)
}

export function getAnalytics({ courseUuid, token, orgId }: TeacherCourseRequest, days: number) {
  return request<AnalyticsDashboard>(
    `dashboard/${encodeURIComponent(courseUuid)}?org_id=${orgId}&days=${days}`, token
  )
}

export function getFeishuConfig({ courseUuid, token, orgId }: TeacherCourseRequest) {
  return request<FeishuConfig>(`feishu/${encodeURIComponent(courseUuid)}?org_id=${orgId}`, token)
}

export function saveFeishuConfig({ courseUuid, token, orgId }: TeacherCourseRequest, settings: FeishuSettings) {
  return request<FeishuConfig>(
    `feishu/${encodeURIComponent(courseUuid)}?org_id=${orgId}`, token, 'PUT', settings
  )
}

export function syncFeishuSummary({ courseUuid, token, orgId }: TeacherCourseRequest, notify: boolean) {
  return request<FeishuSummary>(
    `feishu/${encodeURIComponent(courseUuid)}/sync-summary?org_id=${orgId}&notify=${notify}`, token, 'POST'
  )
}

export function postLearningEvent({ courseUuid, token }: CourseRequest, event: LearningEventInput) {
  return request<{ id: number; created_at: string }>(
    `events/${encodeURIComponent(courseUuid)}`, token, 'POST', event
  )
}
