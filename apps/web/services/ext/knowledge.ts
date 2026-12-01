import { getAPIUrl } from '@services/config/config'
import { RequestBodyWithAuthHeader } from '@services/utils/ts/requests'

export const difficulties = ['basic', 'intermediate', 'advanced'] as const
export const masteryLevels = ['understand', 'apply', 'analyze'] as const
export const relationTypes = ['prerequisite', 'related', 'extends'] as const
export const tagTypes = ['chapter', 'knowledge', 'case'] as const

export type Difficulty = (typeof difficulties)[number]
export type MasteryLevel = (typeof masteryLevels)[number]
export type RelationType = (typeof relationTypes)[number]
export type TagType = (typeof tagTypes)[number]
export type MasteryStatus = 'unlinked' | 'incomplete' | 'completed'
export type ExportFormat = 'markdown' | 'html'

export interface KnowledgeNodeInput {
  chapter_id?: number | null
  activity_id?: number | null
  code: string
  title: string
  summary?: string
  difficulty?: Difficulty
  mastery_level?: MasteryLevel
  tags_json?: Partial<Record<TagType, string[]>>
  position_x?: number | null
  position_y?: number | null
  order_index?: number
}

export interface KnowledgeNode extends Required<KnowledgeNodeInput> {
  id: number
  node_uuid: string
  org_id: number
  course_id: number
  chapter_name: string | null
  activity_uuid: string | null
  mastery_status: MasteryStatus
  created_at: string
  updated_at: string
}

export interface KnowledgeEdgeInput {
  source_node_uuid: string
  target_node_uuid: string
  relation_type: RelationType
}

export interface KnowledgeEdge extends KnowledgeEdgeInput {
  edge_uuid: string
  source_node_id: number
  target_node_id: number
  org_id: number
  course_id: number
  created_at: string
}

export interface KnowledgeChapter {
  chapter_id: number | null
  title: string | null
  node_count: number
  completed_count: number
  activities: { id: number; title: string }[]
}

export interface KnowledgeGraph {
  course_uuid: string
  course_name: string
  nodes: KnowledgeNode[]
  edges: KnowledgeEdge[]
  chapters: KnowledgeChapter[]
}

interface BootstrapResult {
  created_nodes: number
  created_edges: number
  skipped_activities: number
}

export class KnowledgeRequestError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

const encode = encodeURIComponent

async function request(path: string, token: string | undefined, method = 'GET', body: unknown = null) {
  const init = RequestBodyWithAuthHeader(method, body, null, token)
  // The shared helper serializes POST and PUT bodies, so supply the PATCH body here.
  if (method === 'PATCH') init.body = JSON.stringify(body)
  const response = await fetch(`${getAPIUrl()}ext/knowledge/${path}`, init)
  if (!response.ok) {
    const error = await response.json().catch(() => ({}))
    throw new KnowledgeRequestError(
      response.status,
      typeof error?.detail === 'string' ? error.detail : '',
    )
  }
  return response
}

async function json<T>(path: string, token: string | undefined, method?: string, body?: unknown): Promise<T> {
  const response = await request(path, token, method, body)
  return response.json()
}

export const knowledgeApi = {
  graph: (course: string, token: string | undefined, teacher = false) =>
    json<KnowledgeGraph>(`graph/${encode(course)}?teacher_view=${teacher}`, token),
  createNode: (course: string, payload: KnowledgeNodeInput, token?: string) =>
    json<KnowledgeNode>(`nodes/${encode(course)}`, token, 'POST', payload),
  updateNode: (uuid: string, payload: Partial<KnowledgeNodeInput>, token?: string) =>
    json<KnowledgeNode>(`nodes/${encode(uuid)}`, token, 'PATCH', payload),
  deleteNode: (uuid: string, token?: string) => request(`nodes/${encode(uuid)}`, token, 'DELETE'),
  createEdge: (course: string, payload: KnowledgeEdgeInput, token?: string) =>
    json<KnowledgeEdge>(`edges/${encode(course)}`, token, 'POST', payload),
  updateEdge: (uuid: string, payload: KnowledgeEdgeInput, token?: string) =>
    json<KnowledgeEdge>(`edges/${encode(uuid)}`, token, 'PATCH', payload),
  deleteEdge: (uuid: string, token?: string) => request(`edges/${encode(uuid)}`, token, 'DELETE'),
  bootstrap: (course: string, token?: string) =>
    json<BootstrapResult>(`bootstrap/${encode(course)}`, token, 'POST'),
  async download(course: string, format: ExportFormat, token?: string) {
    const response = await request(`export/${encode(course)}?format=${format}`, token)
    const url = URL.createObjectURL(await response.blob())
    const link = document.createElement('a')
    link.href = url
    link.download = `course-knowledge.${format === 'markdown' ? 'md' : 'html'}`
    document.body.append(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 60_000)
  },
}
