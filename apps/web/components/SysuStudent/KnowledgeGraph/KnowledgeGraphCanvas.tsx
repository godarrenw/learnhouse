'use client'

import { useEffect, useId, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import { Minus, Plus, RotateCcw } from 'lucide-react'
import type { KnowledgeChapter, KnowledgeEdge, KnowledgeNode } from '@services/ext/knowledge'
import { buttonStyle, type KnowledgeText } from './knowledgeUi'

const columnGap = 260
const rowGap = 102
const cardWidth = 204
const cardHeight = 76
const initialView = { x: 0, y: 0, zoom: 1 }
type Card = { node: KnowledgeNode; x: number; y: number }

function truncate(text: string, limit: number) {
  const characters = Array.from(text)
  return characters.length > limit ? characters.slice(0, limit - 1).join('') + '…' : text
}

function edgePath(source: Card, target: Card) {
  if (Math.abs(target.x - source.x) >= cardWidth) {
    const forward = target.x > source.x
    const from = source.x + (forward ? cardWidth : 0)
    const to = target.x + (forward ? -5 : cardWidth + 5)
    const middle = (from + to) / 2
    const y1 = source.y + cardHeight / 2
    const y2 = target.y + cardHeight / 2
    return `M ${from} ${y1} C ${middle} ${y1}, ${middle} ${y2}, ${to} ${y2}`
  }
  const downward = target.y > source.y
  const from = source.y + (downward ? cardHeight : 0)
  const to = target.y + (downward ? -5 : cardHeight + 5)
  const x1 = source.x + cardWidth / 2
  const x2 = target.x + cardWidth / 2
  const middle = (from + to) / 2
  return `M ${x1} ${from} C ${x1} ${middle}, ${x2} ${middle}, ${x2} ${to}`
}

interface Props {
  chapters: KnowledgeChapter[]
  nodes: KnowledgeNode[]
  edges: KnowledgeEdge[]
  selected?: string
  onSelect: (_uuid: string) => void
  text: KnowledgeText
}

export default function KnowledgeGraphCanvas({ chapters, nodes, edges, selected, onSelect, text }: Props) {
  const [view, setView] = useState(initialView)
  const [{ width, height }, setViewport] = useState({ width: 900, height: 560 })
  const canvas = useRef<SVGSVGElement>(null)
  useEffect(() => {
    if (!canvas.current || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect
      if (width > 0 && height > 0) setViewport({ width, height })
    })
    observer.observe(canvas.current)
    return () => observer.disconnect()
  }, [])
  const drag = useRef<{ id: number; x: number; y: number; factor: number } | null>(null)
  const marker = useId()
  const help = useId()
  const groups = new Map<number | null, KnowledgeNode[]>()
  for (const node of nodes) {
    const group = groups.get(node.chapter_id) ?? []
    group.push(node)
    groups.set(node.chapter_id, group)
  }

  const cards = new Map<string, Card>()
  const headings = chapters.filter((chapter) => groups.has(chapter.chapter_id)).map((chapter, column) => {
    const members = groups.get(chapter.chapter_id) ?? []
    const x = 24 + column * columnGap
    const origin = Math.min(...members.map((node) => node.position_x ?? Infinity))
    const reserved = new Set<number>()
    // Preserve authored coordinates where they fit the chapter column and place
    // new or colliding cards in the next available row.
    for (const node of members) {
      const row = node.position_y === null ? null : Math.round(node.position_y / rowGap)
      if (row === null || reserved.has(row)) continue
      reserved.add(row)
      const offset = Math.max(0, Math.min(32, (node.position_x ?? origin) - origin || 0))
      cards.set(node.node_uuid, { node, x: x + offset, y: 66 + row * rowGap })
    }
    let row = 0
    for (const node of members) {
      if (cards.has(node.node_uuid)) continue
      while (reserved.has(row)) row += 1
      cards.set(node.node_uuid, { node, x, y: 66 + row * rowGap })
      row += 1
    }
    return { x, title: chapter.title ?? text('noChapter') }
  })

  function panStart(event: PointerEvent<SVGSVGElement>) {
    if (event.button !== 0 || drag.current || (event.target as Element).closest('[data-knowledge-card]')) return
    const rect = event.currentTarget.getBoundingClientRect()
    drag.current = {
      id: event.pointerId, x: event.clientX, y: event.clientY,
      factor: Math.min(rect.width / width, rect.height / height) || 1,
    }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function panMove(event: PointerEvent<SVGSVGElement>) {
    const start = drag.current
    if (!start || start.id !== event.pointerId) return
    const dx = (event.clientX - start.x) / start.factor
    const dy = (event.clientY - start.y) / start.factor
    start.x = event.clientX
    start.y = event.clientY
    setView((previous) => ({ ...previous, x: previous.x + dx, y: previous.y + dy }))
  }

  function panEnd(event: PointerEvent<SVGSVGElement>) {
    if (drag.current?.id === event.pointerId) drag.current = null
  }

  function panKey(event: KeyboardEvent<HTMLDivElement>) {
    if (event.target !== event.currentTarget) return
    const direction: Record<string, [number, number]> = {
      ArrowLeft: [80, 0], ArrowRight: [-80, 0], ArrowUp: [0, 80], ArrowDown: [0, -80],
    }
    const delta = direction[event.key]
    if (!delta) return
    event.preventDefault()
    setView((previous) => ({ ...previous, x: previous.x + delta[0], y: previous.y + delta[1] }))
  }

  function zoomBy(multiplier: number) {
    setView((previous) => {
      const zoom = Math.min(2, Math.max(0.35, previous.zoom * multiplier))
      const ratio = zoom / previous.zoom
      return {
        zoom,
        x: width / 2 - (width / 2 - previous.x) * ratio,
        y: height / 2 - (height / 2 - previous.y) * ratio,
      }
    })
  }

  function focusCard(card: Card) {
    setView((previous) => {
      const visibleX = card.x * previous.zoom + previous.x
      const visibleY = card.y * previous.zoom + previous.y
      if (visibleX >= 0 && visibleY >= 0 && visibleX + cardWidth * previous.zoom <= width
        && visibleY + cardHeight * previous.zoom <= height) return previous
      return {
        ...previous,
        x: width / 2 - (card.x + cardWidth / 2) * previous.zoom,
        y: height / 2 - (card.y + cardHeight / 2) * previous.zoom,
      }
    })
  }

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
      <div className="flex flex-wrap items-center gap-2 border-b border-slate-200 bg-white p-2">
        <button type="button" className={buttonStyle} onClick={() => zoomBy(1.25)} aria-label={text('zoomIn')}>
          <Plus size={16} aria-hidden />
        </button>
        <button type="button" className={buttonStyle} onClick={() => zoomBy(0.8)} aria-label={text('zoomOut')}>
          <Minus size={16} aria-hidden />
        </button>
        <button type="button" className={buttonStyle} onClick={() => setView(initialView)}>
          <RotateCcw size={15} aria-hidden /> {text('reset')}
        </button>
        <span id={help} className="px-1 text-xs text-slate-600">{text('panHelp')}</span>
      </div>
      <div
        role="region"
        tabIndex={0}
        aria-label={text('graph')}
        aria-describedby={help}
        onKeyDown={panKey}
        className="focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-teal-700"
      >
        <svg
          ref={canvas}
          viewBox={`0 0 ${width} ${height}`}
          className="block h-[clamp(300px,55vh,620px)] w-full touch-none cursor-grab select-none active:cursor-grabbing"
          onPointerDown={panStart} onPointerMove={panMove} onPointerUp={panEnd}
          onPointerCancel={panEnd} onLostPointerCapture={panEnd}
        >
          <defs>
            <pattern id={`${marker}-grid`} width="18" height="18" patternUnits="userSpaceOnUse">
              <circle cx="1" cy="1" r="1" fill="#cbd5e1" />
            </pattern>
            <marker id={marker} markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto">
              <path d="M 0 0 L 8 4 L 0 8 Z" fill="#0f766e" />
            </marker>
          </defs>
          <rect width="100%" height="100%" fill={`url(#${marker}-grid)`} />
          <g transform={`translate(${view.x} ${view.y}) scale(${view.zoom})`}>
            {headings.map(({ x, title }) => (
              <text key={x} x={x} y={42} fill="#334155" fontSize="16" fontWeight="700" aria-hidden>
                <title>{title}</title>{truncate(title, 23)}
              </text>
            ))}
            {edges.map((edge) => {
              const source = cards.get(edge.source_node_uuid)
              const target = cards.get(edge.target_node_uuid)
              if (!source || !target) return null
              const prerequisite = edge.relation_type === 'prerequisite'
              return (
                <path key={edge.edge_uuid} d={edgePath(source, target)} fill="none"
                  stroke={prerequisite ? '#0f766e' : '#64748b'} strokeWidth="1.6"
                  strokeDasharray={prerequisite ? undefined : '5 5'}
                  markerEnd={prerequisite ? `url(#${marker})` : undefined} aria-hidden />
              )
            })}
            {nodes.map((node) => {
              const card = cards.get(node.node_uuid)
              if (!card) return null
              const active = selected === node.node_uuid
              return (
                <g key={node.node_uuid} data-knowledge-card role="button" tabIndex={0} aria-pressed={active}
                  aria-label={`${node.code} ${node.title} · ${text(node.mastery_status)}`}
                  transform={`translate(${card.x} ${card.y})`}
                  className="group cursor-pointer focus:outline-none"
                  onClick={() => onSelect(node.node_uuid)}
                  onFocus={(event) => { if (event.currentTarget.matches(':focus-visible')) focusCard(card) }}
                  onKeyDown={(event) => {
                    if (event.key !== 'Enter' && event.key !== ' ') return
                    event.preventDefault()
                    onSelect(node.node_uuid)
                  }}
                >
                  <title>{node.title}</title>
                  <rect width={cardWidth} height={cardHeight} rx="12"
                    fill={active ? '#ecfdf5' : 'white'} stroke={active ? '#0f766e' : '#94a3b8'}
                    className="group-focus-visible:stroke-teal-700 group-focus-visible:stroke-[3px]" />
                  <text x="13" y="23" fontSize="12" fontWeight="650" fill="#0f766e">
                    {truncate(node.code, 14)}
                  </text>
                  <text x="13" y="50" fontSize="14" fontWeight="600" fill="#0f172a">
                    {truncate(node.title, 12)}
                  </text>
                  {node.mastery_status === 'completed' && (
                    <path d="M 175 22 l 4 4 l 8 -9" fill="none" stroke="#047857" strokeWidth="2" aria-hidden />
                  )}
                </g>
              )
            })}
          </g>
        </svg>
      </div>
    </div>
  )
}
