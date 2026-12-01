'use client'

import { useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, List, Network, X } from 'lucide-react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { getUriWithOrg } from '@services/config/config'
import { difficulties, KnowledgeRequestError, knowledgeApi, tagTypes, type Difficulty, type KnowledgeGraph, type KnowledgeNode } from '@services/ext/knowledge'
import KnowledgeGraphCanvas from './KnowledgeGraphCanvas'
import { activeButtonStyle, buttonStyle, inputStyle, tagLabels, useKnowledgeText } from './knowledgeUi'

interface Props {
  courseUuid: string
  orgSlug: string
}

function activityUrl(orgSlug: string, courseUuid: string, activityUuid: string) {
  const course = encodeURIComponent(courseUuid.replace(/^course_/, ''))
  const activity = encodeURIComponent(activityUuid.replace(/^activity_/, ''))
  return getUriWithOrg(orgSlug, `/course/${course}/activity/${activity}`)
}

function NodeTags({ node }: { node: KnowledgeNode }) {
  const text = useKnowledgeText()
  return (
    <div className="flex flex-wrap gap-1.5">
      {tagTypes.flatMap((kind) => [...new Set(node.tags_json[kind] ?? [])].map((tag) => (
        <span key={`${kind}:${tag}`} title={text(tagLabels[kind])}
          className="break-all rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-700">
          <span className="sr-only">{text(tagLabels[kind])} </span>{tag}
        </span>
      )))}
    </div>
  )
}

export function KnowledgeGraphContent({ graph, orgSlug }: { graph: KnowledgeGraph; orgSlug: string }) {
  const text = useKnowledgeText()
  const detailId = useId()
  const detail = useRef<HTMLElement>(null)
  const trigger = useRef<Element | null>(null)
  const [mode, setMode] = useState<'graph' | 'cards'>('graph')
  const [chapter, setChapter] = useState('all')
  const [difficulty, setDifficulty] = useState<Difficulty | 'all'>('all')
  const [selected, setSelected] = useState<string>()
  const nodes = graph.nodes.filter((node) =>
    (chapter === 'all' || String(node.chapter_id) === chapter)
    && (difficulty === 'all' || node.difficulty === difficulty))
  const selectedNode = graph.nodes.find((node) => node.node_uuid === selected)
  const nodeMap = new Map(graph.nodes.map((node) => [node.node_uuid, node]))
  const requirements: KnowledgeNode[] = []
  const successors: KnowledgeNode[] = []
  const related: KnowledgeNode[] = []
  const extensions: KnowledgeNode[] = []
  for (const edge of graph.edges) {
    if (!selected) break
    const before = edge.target_node_uuid === selected
    const after = edge.source_node_uuid === selected
    if (!before && !after) continue
    const other = nodeMap.get(before ? edge.source_node_uuid : edge.target_node_uuid)
    if (!other) continue
    if (edge.relation_type === 'prerequisite') (before ? requirements : successors).push(other)
    if (edge.relation_type === 'related') related.push(other)
    if (edge.relation_type === 'extends') extensions.push(other)
  }

  function openCard(uuid: string) {
    trigger.current = document.activeElement
    setSelected(uuid)
    requestAnimationFrame(() => detail.current?.focus({ preventScroll: true }))
  }

  function closeCard() {
    setSelected(undefined)
    if (trigger.current instanceof HTMLElement || trigger.current instanceof SVGElement) {
      trigger.current.focus({ preventScroll: true })
    }
  }

  return (
    <section aria-label={text('title')} className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex gap-1" role="group" aria-label={text('title')}>
          <button type="button" aria-pressed={mode === 'graph'}
            className={`${buttonStyle} ${mode === 'graph' ? activeButtonStyle : ''}`}
            onClick={() => setMode('graph')}>
            <Network size={16} aria-hidden /> {text('graph')}
          </button>
          <button type="button" aria-pressed={mode === 'cards'}
            className={`${buttonStyle} ${mode === 'cards' ? activeButtonStyle : ''}`}
            onClick={() => setMode('cards')}>
            <List size={16} aria-hidden /> {text('cards')}
          </button>
        </div>
        <label className="grid gap-1 text-xs font-medium text-slate-700">
          {text('chapter')}
          <select className={inputStyle} value={chapter} onChange={(e) => {
            setChapter(e.target.value); setSelected(undefined)
          }}>
            <option value="all">{text('allChapters')}</option>
            {graph.chapters.filter((group) => group.node_count > 0).map((group) => (
              <option key={String(group.chapter_id)} value={String(group.chapter_id)}>
                {group.title ?? text('noChapter')} ({group.node_count})
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-xs font-medium text-slate-700">
          {text('difficulty')}
          <select className={inputStyle} value={difficulty} onChange={(e) => {
            setDifficulty(e.target.value as Difficulty | 'all'); setSelected(undefined)
          }}>
            <option value="all">{text('allDifficulties')}</option>
            {difficulties.map((value) => <option key={value} value={value}>{text(value)}</option>)}
          </select>
        </label>
      </div>

      <div className="flex flex-col items-start gap-3 lg:flex-row">
        <div className="w-full min-w-0 flex-1">
          {!nodes.length ? (
            <p className="rounded-xl border border-dashed border-slate-200 p-6 text-sm text-slate-600">{text('empty')}</p>
          ) : mode === 'graph' ? (
            <KnowledgeGraphCanvas key={`${chapter}:${difficulty}`} chapters={graph.chapters} nodes={nodes}
              edges={graph.edges} selected={selected} onSelect={openCard} text={text} />
          ) : (
            <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {nodes.map((node) => (
                <li key={node.node_uuid}>
                  <button type="button" className="flex h-full w-full flex-col items-start gap-2 rounded-xl border border-slate-200 bg-white p-3 text-start hover:border-teal-600"
                    aria-pressed={selected === node.node_uuid} onClick={() => openCard(node.node_uuid)}>
                    <span className="text-xs font-semibold text-teal-800">{node.code} · {text(node.difficulty)}</span>
                    <span className="font-semibold text-slate-900 [overflow-wrap:anywhere]">{node.title}</span>
                    <span className="text-xs text-slate-600">{node.chapter_name ?? text('noChapter')} · {text(node.mastery_status)}</span>
                    {node.summary && <span className="line-clamp-2 text-sm text-slate-700 [overflow-wrap:anywhere]">{node.summary}</span>}
                    <NodeTags node={node} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        {selectedNode && (
          <aside ref={detail} tabIndex={-1} aria-labelledby={detailId}
            onKeyDown={(event) => { if (event.key === 'Escape') closeCard() }}
            className="fixed inset-x-0 bottom-0 z-40 max-h-[75dvh] w-full space-y-4 overflow-auto rounded-t-xl border border-slate-200 bg-white p-4 shadow-lg transition-[translate,opacity] duration-200 starting:translate-y-3 starting:opacity-0 motion-reduce:transition-none lg:static lg:max-h-none lg:w-72 lg:shrink-0 lg:rounded-xl lg:shadow-sm lg:starting:translate-y-0 lg:starting:translate-x-3">
            <header className="flex items-start justify-between gap-2">
              <div>
                <p className="break-all text-xs font-semibold text-teal-800">
                  {selectedNode.code} · {text(selectedNode.difficulty)}
                </p>
                <h3 id={detailId} className="mt-1 text-lg font-semibold leading-snug text-slate-950 [overflow-wrap:anywhere]">{selectedNode.title}</h3>
                <p className="mt-1 text-xs text-slate-600">{selectedNode.chapter_name ?? text('noChapter')}</p>
              </div>
              <button type="button" aria-label={text('close')} onClick={closeCard} className={buttonStyle}>
                <X size={16} aria-hidden />
              </button>
            </header>
            <dl className="space-y-1 text-sm text-slate-700">
              <div><dt className="inline font-medium">{text('mastery')} · </dt><dd className="inline">{text(selectedNode.mastery_level)}</dd></div>
              <div className={selectedNode.mastery_status === 'completed' ? 'font-medium text-emerald-800' : ''}>
                <dt className="sr-only">{text('activity')}</dt><dd>{text(selectedNode.mastery_status)}</dd>
              </div>
            </dl>
            {selectedNode.summary && <p className="whitespace-pre-wrap text-sm leading-relaxed text-slate-700 [overflow-wrap:anywhere]">{selectedNode.summary}</p>}
            <NodeTags node={selectedNode} />
            {([
              ['prerequisites', requirements], ['successors', successors], ['related', related], ['extends', extensions],
            ] as const).map(([label, links]) => (
              <div key={label}>
                <h4 className="text-sm font-semibold text-slate-900">{text(label)}</h4>
                {links.length ? (
                  <ul className="mt-1 space-y-1">
                    {links.map((node) => (
                      <li key={node.node_uuid}>
                        <button type="button" onClick={() => {
                          setSelected(node.node_uuid)
                          detail.current?.focus({ preventScroll: true })
                          detail.current?.scrollTo({ top: 0 })
                        }}
                          className="text-start text-sm text-teal-800 underline [overflow-wrap:anywhere]">
                          {node.code} · {node.title}
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : <p className="text-sm text-slate-500">—</p>}
              </div>
            ))}
            {selectedNode.activity_uuid && (
              <a className={`${buttonStyle} ${activeButtonStyle}`}
                href={activityUrl(orgSlug, graph.course_uuid, selectedNode.activity_uuid)}>
                {text('goActivity')} <ArrowUpRight size={15} aria-hidden />
              </a>
            )}
          </aside>
        )}
      </div>
    </section>
  )
}

export default function KnowledgeGraphView({ courseUuid, orgSlug }: Props) {
  const text = useKnowledgeText()
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  const uuid = courseUuid.startsWith('course_') ? courseUuid : `course_${courseUuid}`
  const query = useQuery({
    queryKey: ['knowledge', uuid, 'student', orgSlug, session?.data?.user?.id],
    queryFn: () => knowledgeApi.graph(uuid, token),
    enabled: Boolean(courseUuid) && session?.status === 'authenticated',
  })

  if (session?.status === 'loading') return <p role="status">{text('loading')}</p>
  if (session?.status !== 'authenticated') return <p>{text('signIn')}</p>
  if (!courseUuid) return <p>{text('courseRequired')}</p>
  if (query.isError && (!query.data || (query.error instanceof KnowledgeRequestError && [401, 403, 404].includes(query.error.status)))) return (
    <div className="flex flex-wrap items-center gap-2" role="alert">
      <p>{text('errorLoad')}</p>
      <button type="button" className={buttonStyle} onClick={() => void query.refetch()}>{text('retry')}</button>
    </div>
  )
  if (!query.data) return <p role="status">{text('loading')}</p>
  return <KnowledgeGraphContent key={`${orgSlug}:${uuid}`} graph={query.data} orgSlug={orgSlug} />
}
