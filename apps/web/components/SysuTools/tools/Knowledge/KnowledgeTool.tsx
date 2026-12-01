'use client'

import { useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Plus, Route } from 'lucide-react'
import toast from 'react-hot-toast'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import { KnowledgeGraphContent } from '@components/SysuStudent/KnowledgeGraph/KnowledgeGraphView'
import { activeButtonStyle, buttonStyle, useKnowledgeText } from '@components/SysuStudent/KnowledgeGraph/knowledgeUi'
import ConfirmDanger from '@components/SysuTools/shared/ConfirmDanger'
import type { SysuToolProps } from '@components/SysuTools/types'
import {
  KnowledgeRequestError, knowledgeApi,
  type KnowledgeEdge, type KnowledgeGraph, type KnowledgeNode,
} from '@services/ext/knowledge'
import { CardForm, EdgeForm } from './KnowledgeForms'

type Panel = 'manageCards' | 'manageEdges' | 'preview'
type Editor = { kind: 'card'; item?: KnowledgeNode } | { kind: 'edge'; item?: KnowledgeEdge }

function KnowledgeManager({ graph, orgSlug, token }: { graph: KnowledgeGraph; orgSlug: string; token?: string }) {
  const text = useKnowledgeText()
  const cache = useQueryClient()
  const [panel, setPanel] = useState<Panel>('manageCards')
  const [editor, setEditor] = useState<Editor>()
  const [busy, setBusy] = useState(false)
  const running = useRef(false)
  const course = graph.course_uuid
  const nodeMap = new Map(graph.nodes.map((node) => [node.node_uuid, node]))
  const cardName = (uuid: string) => {
    const node = nodeMap.get(uuid)
    return node ? `${node.code} · ${node.title}` : '—'
  }

  async function run(task: () => Promise<unknown>, refresh = true) {
    if (running.current) return
    running.current = true
    setBusy(true)
    try {
      await task()
      if (refresh) await cache.invalidateQueries({ queryKey: ['knowledge', course] })
    } catch (error) {
      toast.error(
        error instanceof KnowledgeRequestError && error.message
          ? `${text('errorAction')} ${error.message}`
          : text('errorAction'),
      )
    } finally {
      running.current = false
      setBusy(false)
    }
  }

  function saved() {
    setEditor(undefined)
    toast.success(text('saved'))
  }

  return (
    <div className="min-w-0 space-y-4">
      <div className="nice-shadow space-y-2 rounded-xl bg-white p-3">
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={`${buttonStyle} ${activeButtonStyle}`} disabled={busy}
            onClick={() => void run(async () => {
              const result = await knowledgeApi.bootstrap(course, token)
              toast.success(text('initialized', {
                nodes: result.created_nodes, edges: result.created_edges, skipped: result.skipped_activities,
              }))
            })}>
            <Route size={16} aria-hidden /> {text('initialize')}
          </button>
          <button type="button" className={buttonStyle} disabled={busy}
            onClick={() => void run(() => knowledgeApi.download(course, 'markdown', token), false)}>
            <Download size={16} aria-hidden /> {text('exportMarkdown')}
          </button>
          <button type="button" className={buttonStyle} disabled={busy}
            onClick={() => void run(() => knowledgeApi.download(course, 'html', token), false)}>
            <Download size={16} aria-hidden /> {text('exportHtml')}
          </button>
        </div>
        <p className="text-xs text-slate-600">{text('printHint')}</p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap gap-1" role="group" aria-label={text('title')}>
          {(['manageCards', 'manageEdges', 'preview'] as const).map((mode) => (
            <button key={mode} type="button" disabled={busy} aria-pressed={panel === mode}
              className={`${buttonStyle} ${panel === mode ? activeButtonStyle : ''}`}
              onClick={() => { setPanel(mode); setEditor(undefined) }}>{text(mode)}</button>
          ))}
        </div>
        <p className="text-sm text-slate-600" role="status">
          {busy ? text('working') : (
            <>{text('cardCount', { count: graph.nodes.length })} · {text('edgeCount', { count: graph.edges.length })}</>
          )}
        </p>
      </div>

      {panel === 'preview' && <KnowledgeGraphContent graph={graph} orgSlug={orgSlug} />}

      {panel === 'manageCards' && (
        <div className="space-y-3">
          <button type="button" className={buttonStyle} disabled={busy}
            onClick={() => setEditor({ kind: 'card' })}>
            <Plus size={16} aria-hidden /> {text('addCard')}
          </button>
          {editor?.kind === 'card' && (
            <CardForm key={editor.item?.node_uuid ?? 'new'} card={editor.item} chapters={graph.chapters} busy={busy}
              onCancel={() => setEditor(undefined)}
              onSave={(payload) => void run(async () => {
                if (editor.item) await knowledgeApi.updateNode(editor.item.node_uuid, payload, token)
                else await knowledgeApi.createNode(course, payload, token)
                saved()
              })} />
          )}
          {graph.nodes.length ? (
            <ul className="nice-shadow divide-y divide-slate-100 rounded-xl bg-white">
              {graph.nodes.map((card) => (
                <li key={card.node_uuid} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                  <div className="min-w-0">
                    <p className="text-sm font-semibold text-slate-900 [overflow-wrap:anywhere]">
                      <span className="text-teal-800">{card.code}</span> · {card.title}
                    </p>
                    <p className="text-xs text-slate-600">{card.chapter_name ?? text('noChapter')} · {text(card.difficulty)}</p>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <button type="button" className={buttonStyle} disabled={busy} onClick={() => setEditor({ kind: 'card', item: card })}>{text('editCard')}</button>
                    <ConfirmDanger title={text('deleteCard')} message={text('deleteCardMessage')} confirmText={text('deleteCard')}
                      trigger={<button type="button" className={buttonStyle} disabled={busy}>{text('deleteCard')}</button>}
                      onConfirm={() => run(async () => {
                        await knowledgeApi.deleteNode(card.node_uuid, token)
                        if (editor?.kind === 'card' && editor.item?.node_uuid === card.node_uuid) setEditor(undefined)
                      })} />
                  </div>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-slate-600">{text('empty')}</p>}
        </div>
      )}

      {panel === 'manageEdges' && (
        <div className="space-y-3">
          <button type="button" className={buttonStyle} disabled={busy || graph.nodes.length < 2}
            onClick={() => setEditor({ kind: 'edge' })}>
            <Plus size={16} aria-hidden /> {text('addEdge')}
          </button>
          {graph.nodes.length < 2 && <p className="text-sm text-slate-600">{text('edgeNeedsCards')}</p>}
          {editor?.kind === 'edge' && (
            <EdgeForm key={editor.item?.edge_uuid ?? 'new'} edge={editor.item} cards={graph.nodes} busy={busy}
              onCancel={() => setEditor(undefined)}
              onSave={(payload) => void run(async () => {
                if (editor.item) await knowledgeApi.updateEdge(editor.item.edge_uuid, payload, token)
                else await knowledgeApi.createEdge(course, payload, token)
                saved()
              })} />
          )}
          {graph.edges.length ? (
            <ul className="nice-shadow divide-y divide-slate-100 rounded-xl bg-white">
              {graph.edges.map((edge) => (
                <li key={edge.edge_uuid} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                  <div className="min-w-0">
                    <p className="text-xs font-semibold text-teal-800">{text(edge.relation_type)}</p>
                    <p className="text-sm text-slate-900 [overflow-wrap:anywhere]">
                      {cardName(edge.source_node_uuid)} {edge.relation_type === 'related' ? '↔' : '→'} {cardName(edge.target_node_uuid)}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    <button type="button" className={buttonStyle} disabled={busy}
                      onClick={() => setEditor({ kind: 'edge', item: edge })}>{text('editEdge')}</button>
                    <ConfirmDanger title={text('deleteEdge')} message={text('deleteEdgeMessage')} confirmText={text('deleteEdge')}
                      trigger={<button type="button" className={buttonStyle} disabled={busy}>{text('deleteEdge')}</button>}
                      onConfirm={() => run(async () => {
                        await knowledgeApi.deleteEdge(edge.edge_uuid, token)
                        if (editor?.kind === 'edge' && editor.item?.edge_uuid === edge.edge_uuid) setEditor(undefined)
                      })} />
                  </div>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-slate-600">{text('edgeEmpty')}</p>}
        </div>
      )}
    </div>
  )
}

export default function KnowledgeTool({ courseUuid }: SysuToolProps) {
  const text = useKnowledgeText()
  const session = useLHSession()
  const org = useOrg()
  const token = session?.data?.tokens?.access_token
  const uuid = courseUuid && (courseUuid.startsWith('course_') ? courseUuid : `course_${courseUuid}`)
  const query = useQuery({
    queryKey: ['knowledge', uuid, 'teacher', org?.id, session?.data?.user?.id],
    queryFn: () => knowledgeApi.graph(uuid ?? '', token, true),
    enabled: Boolean(uuid) && session?.status === 'authenticated',
  })

  if (!courseUuid) return <p className="text-sm text-slate-600">{text('courseRequired')}</p>
  if (session?.status === 'loading') return <p role="status">{text('loading')}</p>
  if (session?.status !== 'authenticated') return <p>{text('signIn')}</p>
  if (query.isError && (!query.data || (query.error instanceof KnowledgeRequestError && [401, 403, 404].includes(query.error.status)))) return (
    <div className="flex flex-wrap items-center gap-2" role="alert">
      <p>{text('errorLoad')}</p>
      <button type="button" className={buttonStyle} onClick={() => void query.refetch()}>{text('retry')}</button>
    </div>
  )
  if (!query.data) return <p role="status">{text('loading')}</p>
  return <KnowledgeManager key={uuid} graph={query.data} orgSlug={org?.slug ?? ''} token={token} />
}
