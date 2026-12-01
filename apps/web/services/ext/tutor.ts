import { getAPIUrl } from '@services/config/config'
import {
  apiFetch,
  errorHandling,
  RequestBodyWithAuthHeader,
} from '@services/utils/ts/requests'

export type TutorMode = 'qa' | 'concept' | 'formula' | 'hint'

export interface TutorMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface TutorAskRequest {
  question: string
  mode: TutorMode
  activity_uuid?: string
  history?: TutorMessage[]
  language?: 'zh' | 'en'
}

export interface TutorCitation {
  number: number
  chunk_uuid: string
  activity_uuid: string
  chapter_name: string
  activity_name: string
  excerpt: string
}

export interface TutorRecentQuestion {
  interaction_uuid: string
  question: string
  mode: TutorMode
  helpful: boolean | null
  created_at: string
}

export interface TutorInteraction extends TutorRecentQuestion {
  answer: string
  citations: TutorCitation[]
}

export interface TutorAskResponse extends TutorInteraction {
  used_llm: boolean
}

export interface TutorIndexStatus {
  chunk_count: number
  activity_count: number
  indexed_at: string | null
}

export interface TutorInsights {
  index: TutorIndexStatus
  total_questions: number
  active_students: number
  keywords: { keyword: string; count: number }[]
  recent_questions: TutorRecentQuestion[]
  feedback_count: number
  helpful_count: number
  satisfaction_rate: number | null
}

const endpoint = (action: string, uuid: string) =>
  `${getAPIUrl()}ext/tutor/${action}/${encodeURIComponent(uuid)}`

async function post<T>(
  action: string,
  uuid: string,
  body: object,
  token: string
): Promise<T> {
  const response = await fetch(
    endpoint(action, uuid),
    RequestBodyWithAuthHeader('POST', body, null, token)
  )
  return errorHandling(response)
}

export function rebuildTutorIndex(
  courseUuid: string,
  token: string
): Promise<TutorIndexStatus> {
  return post('index', courseUuid, {}, token)
}

export function askTutor(
  courseUuid: string,
  body: TutorAskRequest,
  token: string
): Promise<TutorAskResponse> {
  return post('ask', courseUuid, body, token)
}

export function sendTutorFeedback(
  uuid: string,
  helpful: boolean,
  token: string
): Promise<TutorInteraction> {
  return post('feedback', uuid, { helpful }, token)
}

export function getTutorHistory(
  courseUuid: string,
  token: string
): Promise<TutorInteraction[]> {
  return apiFetch(endpoint('history', courseUuid), token)
}

export function getTutorInsights(
  courseUuid: string,
  token: string
): Promise<TutorInsights> {
  return apiFetch(endpoint('insights', courseUuid), token)
}
