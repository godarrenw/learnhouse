'use client'

import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { FilePlus2, FlaskConical, Pencil, Trash2 } from 'lucide-react'
import toast from 'react-hot-toast'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { industryLabel, useCaseLabels, type CaseLabels } from '@components/SysuStudent/Cases/useCaseLabels'
import { ConfirmDanger } from '@components/SysuTools/shared'
import type { SysuToolProps } from '@components/SysuTools/types'
import {
  caseDifficulties, caseIndustries, caseResourceFields,
  createCase, deleteCase, listCases, seedSamples, updateCase,
  type CaseDifficulty, type CaseInput, type CourseCase,
} from '@services/ext/cases'

const button = 'inline-flex min-h-10 items-center justify-center gap-1.5 rounded-md border border-slate-200 px-3 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-50'
const primary = 'inline-flex min-h-10 items-center justify-center gap-1.5 rounded-md bg-teal-800 px-3 text-sm font-medium text-white hover:bg-teal-900 disabled:opacity-50'
const field = 'mt-1 block min-h-10 w-full rounded-md border border-slate-200 bg-white px-3 py-2 text-sm font-normal focus-visible:outline-2 focus-visible:outline-teal-700'

function CaseEditor({ item, labels, busy, save, cancel }: {
  item: CourseCase | null
  labels: CaseLabels
  busy: boolean
  save: (_input: CaseInput) => void
  cancel: () => void
}) {
  const titleRef = useRef<HTMLInputElement>(null)
  const industries: string[] = [...caseIndustries]
  if (item && !industries.includes(item.industry)) industries.push(item.industry)
  useEffect(() => titleRef.current?.focus(), [])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const values = new FormData(event.currentTarget)
    const get = (name: string) => String(values.get(name) ?? '').trim()
    save({
      title: get('title'),
      industry: get('industry'),
      difficulty: get('difficulty') as CaseDifficulty,
      summary: get('summary'),
      problem_statement: get('problem_statement'),
      chapter_id: get('chapter_id') ? Number(get('chapter_id')) : null,
      order_index: Number(get('order_index')),
      tags_json: [...new Set(get('tags_json').split(/[,，]/).map((tag) => tag.trim()).filter(Boolean))],
      dataset_url: get('dataset_url') || null,
      code_repo_url: get('code_repo_url') || null,
      notebook_url: get('notebook_url') || null,
      demo_url: get('demo_url') || null,
      published: values.has('published'),
    })
  }

  return (
    <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-slate-50 p-4 sm:p-6">
      <h3 className="text-lg font-semibold text-slate-950">{item ? labels.editCase : labels.newCase}</h3>
      <fieldset disabled={busy} className="mt-4 grid gap-4 text-sm font-medium text-slate-800 sm:grid-cols-2">
        <label className="sm:col-span-2">{labels.caseTitle}
          <input ref={titleRef} className={field} name="title" required maxLength={200} defaultValue={item?.title} />
        </label>
        <label>{labels.industry}
          <select className={field} name="industry" defaultValue={item?.industry ?? 'general'}>
            {industries.map((value) => <option key={value} value={value}>{industryLabel(value, labels)}</option>)}
          </select>
        </label>
        <label>{labels.difficulty}
          <select className={field} name="difficulty" defaultValue={item?.difficulty ?? 'basic'}>
            {caseDifficulties.map((value) => <option key={value} value={value}>{labels.difficulties[value]}</option>)}
          </select>
        </label>
        <label className="sm:col-span-2">{labels.summary}
          <textarea className={field} name="summary" rows={2} maxLength={2000} defaultValue={item?.summary} />
        </label>
        <label className="sm:col-span-2">{labels.details}
          <textarea className={field} name="problem_statement" rows={5} maxLength={20000} defaultValue={item?.problem_statement} />
        </label>
        {caseResourceFields.map((name) => (
          <label key={name}>{labels.resources[name]}
            <input className={field} type="url" name={name} maxLength={2048} defaultValue={item?.[name] ?? ''} />
          </label>
        ))}
        <label className="sm:col-span-2">{labels.tags}
          <input className={field} name="tags_json" defaultValue={item?.tags_json.join(', ')} />
        </label>
        <label>{labels.orderIndex}
          <input className={field} type="number" min={0} max={2147483647} name="order_index" defaultValue={item?.order_index ?? 0} />
        </label>
        <label>{labels.chapterId}
          <input className={field} type="number" min={1} max={2147483647} name="chapter_id" defaultValue={item?.chapter_id ?? ''} />
        </label>
        <label className="inline-flex min-h-10 items-center gap-2">
          <input type="checkbox" name="published" defaultChecked={item?.published} />
          {labels.publish}
        </label>
        <div className="flex flex-wrap justify-end gap-2">
          <button type="button" className={button} onClick={cancel}>{labels.cancel}</button>
          <button type="submit" className={primary}>{busy ? labels.saving : labels.save}</button>
        </div>
      </fieldset>
    </form>
  )
}

type CaseAction =
  | { kind: 'save'; caseUuid?: string; input: CaseInput }
  | { kind: 'publish'; caseUuid: string; published: boolean }
  | { kind: 'delete'; caseUuid: string }
  | { kind: 'seed' }

function CourseCasesTool({ courseUuid, token, userId, labels }: {
  courseUuid: string
  token: string
  userId?: string | number
  labels: CaseLabels
}) {
  const queryClient = useQueryClient()
  const [editor, setEditor] = useState<CourseCase | null | undefined>()
  const courseKey = ['ext', 'cases', courseUuid]
  const cases = useQuery({
    queryKey: [...courseKey, 'manage', userId],
    queryFn: ({ signal }) => listCases(courseUuid, token, { includeDrafts: true }, signal),
  })
  const mutation = useMutation({
    mutationFn: async (action: CaseAction) => {
      switch (action.kind) {
        case 'save':
          return action.caseUuid
            ? updateCase(action.caseUuid, token, action.input)
            : createCase(courseUuid, token, action.input)
        case 'publish':
          return updateCase(action.caseUuid, token, { published: action.published })
        case 'delete':
          return deleteCase(action.caseUuid, token)
        case 'seed':
          return seedSamples(courseUuid, token)
      }
    },
    onSuccess: async (result, action) => {
      if (action.kind === 'save' || (action.kind === 'delete' && editor?.case_uuid === action.caseUuid)) {
        setEditor(undefined)
      }
      if (action.kind === 'seed' && Array.isArray(result)) {
        toast.success(result.length ? labels.seeded : labels.alreadySeeded)
      }
      await queryClient.invalidateQueries({ queryKey: courseKey })
    },
    onError: (error) => toast.error([labels.actionError, error.message].filter(Boolean).join(' ')),
  })
  const busy = mutation.isPending

  return (
    <section className="space-y-4" aria-label={labels.title}>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={primary} onClick={() => setEditor(null)} disabled={busy || editor === null}>
          <FilePlus2 size={16} aria-hidden="true" /> {labels.newCase}
        </button>
        <button type="button" className={button} onClick={() => mutation.mutate({ kind: 'seed' })} disabled={busy}>
          <FlaskConical size={16} aria-hidden="true" /> {labels.seed}
        </button>
      </div>
      {editor !== undefined && (
        <CaseEditor key={editor?.case_uuid ?? 'new'} item={editor} labels={labels} busy={busy}
          cancel={() => setEditor(undefined)}
          save={(input) => mutation.mutate({ kind: 'save', caseUuid: editor?.case_uuid, input })} />
      )}
      {cases.isPending ? (
        <p role="status" className="text-sm text-slate-600">{labels.loading}</p>
      ) : cases.isError ? (
        <p role="alert" className="text-sm text-slate-700">
          {labels.loadError} <button type="button" className="min-h-10 px-2 underline" onClick={() => cases.refetch()}>{labels.retry}</button>
        </p>
      ) : cases.data.length === 0 ? (
        <p className="rounded-lg border border-dashed border-slate-300 px-4 py-6 text-sm text-slate-700">{labels.adminEmpty}</p>
      ) : (
        <ul className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white">
          {cases.data.map((item) => (
            <li key={item.case_uuid} className="flex flex-wrap items-center justify-between gap-3 px-4 py-4">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="break-words font-semibold text-slate-950">{item.title}</h3>
                  <span className={`rounded-full px-2 py-1 text-xs font-medium ${item.published
                    ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-900'}`}>
                    {item.published ? labels.published : labels.draft}
                  </span>
                </div>
                <p className="mt-1 break-words text-sm text-slate-600">
                  {industryLabel(item.industry, labels)} · {labels.difficulties[item.difficulty]}
                </p>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button type="button" className={button} disabled={busy || editor?.case_uuid === item.case_uuid}
                  onClick={() => setEditor(item)}>
                  <Pencil size={15} aria-hidden="true" /> {labels.edit}
                </button>
                <button type="button" className={button} disabled={busy || editor?.case_uuid === item.case_uuid}
                  onClick={() => mutation.mutate({ kind: 'publish', caseUuid: item.case_uuid, published: !item.published })}>
                  {item.published ? labels.unpublish : labels.publish}
                </button>
                <ConfirmDanger title={labels.deleteTitle} message={labels.deleteMessage} confirmText={labels.delete}
                  trigger={<button type="button" className={`${button} text-red-700`} disabled={busy}>
                    <Trash2 size={15} aria-hidden="true" /> {labels.delete}
                  </button>}
                  onConfirm={async () => { await mutation.mutateAsync({ kind: 'delete', caseUuid: item.case_uuid }) }} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function CasesTool({ courseUuid }: SysuToolProps) {
  const labels = useCaseLabels()
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  const userId = session?.data?.user?.id ?? session?.data?.user?.user_uuid
  if (!courseUuid) return <p className="text-sm text-slate-600">{labels.courseRequired}</p>
  if (session?.status === 'loading') return <p role="status" className="text-sm text-slate-600">{labels.loading}</p>
  if (!token) return <p className="text-sm text-slate-600">{labels.signIn}</p>
  return <CourseCasesTool key={`${courseUuid}:${userId ?? ''}`} courseUuid={courseUuid} token={token} userId={userId} labels={labels} />
}
