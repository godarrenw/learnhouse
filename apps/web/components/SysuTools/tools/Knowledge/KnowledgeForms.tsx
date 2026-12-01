'use client'

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import {
  difficulties, masteryLevels, relationTypes, tagTypes,
  type Difficulty, type KnowledgeChapter, type KnowledgeEdgeInput,
  type KnowledgeNode, type KnowledgeNodeInput, type MasteryLevel, type RelationType,
} from '@services/ext/knowledge'
import {
  activeButtonStyle, buttonStyle, inputStyle, tagLabels, useKnowledgeText,
} from '@components/SysuStudent/KnowledgeGraph/knowledgeUi'

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="grid min-w-0 gap-1 text-sm font-medium text-slate-800">{label}{children}</label>
}

function useEditorFocus() {
  const form = useRef<HTMLFormElement>(null)
  useEffect(() => {
    form.current?.querySelector<HTMLElement>('input, select')?.focus()
  }, [])
  return form
}

function FormActions({ onCancel, busy }: { onCancel: () => void; busy: boolean }) {
  const text = useKnowledgeText()
  return (
    <div className="flex flex-wrap gap-2">
      <button type="submit" disabled={busy} className={`${buttonStyle} ${activeButtonStyle}`}>{text('save')}</button>
      <button type="button" className={buttonStyle} disabled={busy} onClick={onCancel}>{text('cancel')}</button>
    </div>
  )
}

export function CardForm({ card, chapters, busy, onSave, onCancel }: {
  card?: KnowledgeNode
  chapters: KnowledgeChapter[]
  busy: boolean
  onSave: (_payload: KnowledgeNodeInput) => void
  onCancel: () => void
}) {
  const text = useKnowledgeText()
  const formRef = useEditorFocus()
  const [chapter, setChapter] = useState<number | null>(card?.chapter_id ?? null)
  const [activity, setActivity] = useState<number | null>(card?.activity_id ?? null)
  const options = chapters.find((candidate) => candidate.chapter_id === chapter)?.activities ?? []

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const tags: KnowledgeNodeInput['tags_json'] = {}
    for (const kind of tagTypes) {
      const entries = String(form.get(kind)).split(/[，,\n]/u).map((value) => value.trim()).filter(Boolean)
      if (entries.length) tags[kind] = [...new Set(entries)]
    }
    onSave({
      code: String(form.get('code')).trim(),
      title: String(form.get('title')).trim(),
      summary: String(form.get('summary')).trim(),
      difficulty: form.get('difficulty') as Difficulty,
      mastery_level: form.get('mastery') as MasteryLevel,
      order_index: Number(form.get('order')),
      chapter_id: chapter,
      activity_id: options.some(({ id }) => id === activity) ? activity : null,
      tags_json: tags,
      ...(card && card.chapter_id !== chapter ? { position_x: null, position_y: null } : {}),
    })
  }

  return (
    <form ref={formRef} onSubmit={submit} className="space-y-3 rounded-xl border border-teal-200 bg-teal-50/40 p-4">
      <h3 className="font-semibold text-slate-950">{text(card ? 'editCard' : 'addCard')}</h3>
      <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
        <Field label={text('code')}><input name="code" className={inputStyle} defaultValue={card?.code} placeholder="KP-01" maxLength={40} required /></Field>
        <Field label={text('cardTitle')}><input name="title" className={inputStyle} defaultValue={card?.title} maxLength={160} required /></Field>
        <Field label={text('chapter')}>
          <select value={chapter ?? ''} className={inputStyle} onChange={(event) => {
            setChapter(event.target.value ? Number(event.target.value) : null)
            setActivity(null)
          }}>
            <option value="">{text('noChapter')}</option>
            {chapters.filter((candidate) => candidate.chapter_id !== null).map((candidate) => (
              <option key={candidate.chapter_id} value={candidate.chapter_id ?? ''}>{candidate.title}</option>
            ))}
          </select>
        </Field>
        <Field label={text('activity')}>
          <select disabled={!options.length} value={options.some(({ id }) => id === activity) ? activity ?? '' : ''}
            className={inputStyle} onChange={(event) => setActivity(event.target.value ? Number(event.target.value) : null)}>
            <option value="">{text('noActivity')}</option>
            {options.map(({ id, title }) => <option key={id} value={id}>{title}</option>)}
          </select>
        </Field>
        <Field label={text('difficulty')}>
          <select name="difficulty" className={inputStyle} defaultValue={card?.difficulty ?? 'basic'}>
            {difficulties.map((value) => <option key={value} value={value}>{text(value)}</option>)}
          </select>
        </Field>
        <Field label={text('mastery')}>
          <select name="mastery" className={inputStyle} defaultValue={card?.mastery_level ?? 'understand'}>
            {masteryLevels.map((value) => <option key={value} value={value}>{text(value)}</option>)}
          </select>
        </Field>
        <Field label={text('order')}>
          <input type="number" name="order" min={0} max={2147483647} step={1} className={inputStyle} defaultValue={card?.order_index ?? 0} required />
        </Field>
        {tagTypes.map((kind) => (
          <Field key={kind} label={text(tagLabels[kind])}>
            <input name={kind} className={inputStyle} defaultValue={card?.tags_json[kind]?.join(', ')} placeholder={text('tagHint')} />
          </Field>
        ))}
        <div className="sm:col-span-2">
          <Field label={text('summary')}>
            <textarea name="summary" className={inputStyle} defaultValue={card?.summary} maxLength={12000} rows={4} />
          </Field>
        </div>
      </fieldset>
      <FormActions onCancel={onCancel} busy={busy} />
    </form>
  )
}

export function EdgeForm({ edge, cards, busy, onSave, onCancel }: {
  edge?: KnowledgeEdgeInput
  cards: KnowledgeNode[]
  busy: boolean
  onSave: (_payload: KnowledgeEdgeInput) => void
  onCancel: () => void
}) {
  const text = useKnowledgeText()
  const formRef = useEditorFocus()
  const [source, setSource] = useState(edge?.source_node_uuid ?? '')
  const [target, setTarget] = useState(edge?.target_node_uuid ?? '')

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    if (!source || !target || source === target) return
    onSave({ source_node_uuid: source, target_node_uuid: target, relation_type: form.get('relation') as RelationType })
  }

  return (
    <form ref={formRef} onSubmit={submit} className="space-y-3 rounded-xl border border-teal-200 bg-teal-50/40 p-4">
      <h3 className="font-semibold text-slate-950">{text(edge ? 'editEdge' : 'addEdge')}</h3>
      <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-3">
        <Field label={text('source')}>
          <select value={source} className={inputStyle} required onChange={(event) => setSource(event.target.value)}>
            <option value="">{text('chooseCard')}</option>
            {cards.filter((card) => card.node_uuid !== target).map((card) => (
              <option key={card.node_uuid} value={card.node_uuid}>{card.code} · {card.title}</option>
            ))}
          </select>
        </Field>
        <Field label={text('target')}>
          <select value={target} className={inputStyle} required onChange={(event) => setTarget(event.target.value)}>
            <option value="">{text('chooseCard')}</option>
            {cards.filter((card) => card.node_uuid !== source).map((card) => (
              <option key={card.node_uuid} value={card.node_uuid}>{card.code} · {card.title}</option>
            ))}
          </select>
        </Field>
        <Field label={text('relation')}>
          <select name="relation" className={inputStyle} defaultValue={edge?.relation_type ?? 'prerequisite'}>
            {relationTypes.map((value) => <option key={value} value={value}>{text(value)}</option>)}
          </select>
        </Field>
      </fieldset>
      <FormActions onCancel={onCancel} busy={busy} />
    </form>
  )
}
