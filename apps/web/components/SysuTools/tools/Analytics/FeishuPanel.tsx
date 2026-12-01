'use client'

import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Send } from 'lucide-react'
import {
  getFeishuConfig,
  saveFeishuConfig,
  syncFeishuSummary,
  type FeishuSettings,
} from '@services/ext/analytics'
import type English from '@/locales/ext/analytics.en.json'

type Course = Parameters<typeof getFeishuConfig>[0]

function downloadCsv(csv: string, courseUuid: string) {
  const url = URL.createObjectURL(new Blob(['\uFEFF', csv], { type: 'text/csv;charset=utf-8;' }))
  const link = document.createElement('a')
  link.href = url
  link.download = `assignment-submissions-${courseUuid}.csv`
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function FeishuPanel({
  course, userId, copy, locale,
}: {
  course: Course
  userId: number
  copy: typeof English
  locale: string
}) {
  const queryClient = useQueryClient()
  const key = ['ext', 'analytics', 'feishu', userId, course.orgId, course.courseUuid]
  const config = useQuery({ queryKey: key, queryFn: () => getFeishuConfig(course) })
  const [draft, setDraft] = useState<Partial<FeishuSettings>>({})
  const [message, setMessage] = useState<{ text: string; error?: boolean }>()
  const settings = { ...config.data, ...draft }
  const save = useMutation({
    mutationFn: (values: FeishuSettings) => saveFeishuConfig(course, values),
    onSuccess: (saved) => {
      queryClient.setQueryData(key, saved)
      setDraft({})
      setMessage({ text: copy.saved })
    },
    onError: () => setMessage({ text: copy.actionFailed, error: true }),
  })
  const sync = useMutation({
    mutationFn: (notify: boolean) => syncFeishuSummary(course, notify),
    onSuccess: (result, notify) => {
      if (notify) {
        const status = result.delivery_status
        setMessage({ text: copy[status], error: status !== 'sent' })
        void queryClient.invalidateQueries({ queryKey: key })
      } else {
        downloadCsv(result.csv, course.courseUuid)
        setMessage({ text: copy.exported })
      }
    },
    onError: () => setMessage({ text: copy.actionFailed, error: true }),
  })
  const busy = save.isPending || sync.isPending
  const hasChanges = Object.keys(draft).length > 0

  function saveDraft(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (config.data) save.mutate({ ...config.data, ...draft })
  }

  return (
    <section className="rounded-xl border border-teal-200 bg-teal-50/60 p-5 sm:p-6">
      <h2 className="font-semibold text-slate-900">{copy.feishu}</h2>
      <p className="mt-1 text-sm text-slate-600">{copy.feishuHint}</p>
      {config.isPending && <p role="status" className="mt-4 text-sm">{copy.loading}</p>}
      {config.isError && (
        <p className="mt-4 text-sm text-red-700">
          {copy.loadFailed}{' '}
          <button type="button" className="underline" onClick={() => void config.refetch()}>{copy.refresh}</button>
        </p>
      )}
      {config.data && (
        <form className="mt-4 space-y-4" onSubmit={saveDraft}>
          <fieldset disabled={busy} className="grid gap-3 sm:grid-cols-2">
            {([
              ['webhook_url', copy.webhook],
              ['bitable_app_token', copy.appToken],
              ['bitable_table_id', copy.tableId],
            ] as const).map(([field, label]) => (
              <label key={field} className={field === 'webhook_url' ? 'sm:col-span-2' : ''}>
                <span className="block text-sm font-medium text-slate-800">{label}</span>
                <input
                  type={field === 'webhook_url' ? 'password' : 'text'}
                  autoComplete="off"
                  spellCheck={false}
                  maxLength={field === 'webhook_url' ? 2048 : 256}
                  value={settings[field] ?? ''}
                  onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-teal-700"
                />
              </label>
            ))}
            {([
              ['notify_new_submission', copy.notifyNew],
              ['notify_unanswered_discussion', copy.notifyUnanswered],
            ] as const).map(([field, label]) => (
              <label key={field} className="flex items-center gap-2 text-sm text-slate-800">
                <input
                  type="checkbox"
                  className="accent-teal-700"
                  checked={settings[field] ?? false}
                  onChange={(event) => setDraft({ ...draft, [field]: event.target.checked })}
                />
                {label}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="submit"
              disabled={busy || !hasChanges}
              className="rounded-lg bg-teal-800 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"
            >
              {copy.save}
            </button>
            <button
              type="button"
              disabled={busy || hasChanges}
              onClick={() => sync.mutate(true)}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:opacity-50"
            >
              <Send size={15} aria-hidden />{copy.test}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => sync.mutate(false)}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm disabled:opacity-50"
            >
              <Download size={15} aria-hidden />{copy.export}
            </button>
          </div>
          {(busy || message) && (
            <p role="status" className={message?.error && !busy ? 'text-sm text-red-700' : 'text-sm text-slate-700'}>
              {busy ? copy.working : message?.text}
            </p>
          )}
          {(config.data.last_sync_status === 'failed' || config.data.last_synced_at) && (
            <div className="space-y-1 text-xs text-slate-600">
              {config.data.last_sync_status === 'failed' && <p>{copy.lastFailed}</p>}
              {config.data.last_synced_at && (
                <p>{copy.lastSent} · {new Date(config.data.last_synced_at).toLocaleString(locale)}</p>
              )}
            </div>
          )}
        </form>
      )}
    </section>
  )
}
