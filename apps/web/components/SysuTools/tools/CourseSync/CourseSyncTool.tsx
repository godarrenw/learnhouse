'use client'

import { useState, type FormEvent } from 'react'
import { FileArchive, FolderOpen, GitBranch } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import { getUriWithOrg } from '@services/config/config'
import {
  applyCourseSync,
  previewCourseGit,
  previewCourseZip,
  type SyncAction,
  type SyncPlan,
  type SyncResult,
} from '@services/ext/course_sync'
import en from '@/locales/ext/course_sync.en.json'
import zh from '@/locales/ext/course_sync.zh.json'
import type { SysuToolProps } from '../../types'

const card = 'rounded-xl bg-white p-4 sm:p-6 nice-shadow'
const input = 'mt-1 block w-full min-w-0 rounded-md border border-gray-300 px-3 py-2 text-sm'
const button = 'rounded-md bg-gray-900 px-4 py-2 text-sm font-semibold text-white disabled:opacity-50'
const badges: Record<SyncAction, string> = {
  create: 'bg-emerald-50 text-emerald-800',
  update: 'bg-amber-50 text-amber-900',
  skip: 'bg-gray-100 text-gray-700',
}

export default function CourseSyncTool({ courseUuid }: SysuToolProps) {
  const { i18n } = useTranslation()
  const copy = i18n.language?.startsWith('zh') ? zh : en
  if (!courseUuid) return <p className="text-sm text-gray-600">{copy.course_required}</p>
  return <CourseSyncForm key={courseUuid} courseUuid={courseUuid} copy={copy} />
}

function CourseSyncForm({ courseUuid, copy }: { courseUuid: string; copy: typeof en }) {
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  const org = useOrg() as { slug?: string } | undefined

  const [tab, setTab] = useState<'zip' | 'git'>('zip')
  const [file, setFile] = useState<File>()
  const [repo, setRepo] = useState('')
  const [branch, setBranch] = useState('')
  const [subdir, setSubdir] = useState('')
  const [plan, setPlan] = useState<SyncPlan>()
  const [selected, setSelected] = useState(new Set<string>())
  const [names, setNames] = useState<Record<string, string>>({})
  const [publish, setPublish] = useState(false)
  const [result, setResult] = useState<SyncResult>()
  const [busy, setBusy] = useState<'preview' | 'apply'>()
  const [error, setError] = useState('')

  function resetPreview() {
    setPlan(undefined)
    setResult(undefined)
    setError('')
  }

  async function preview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy || (tab === 'zip' && !file)) return
    resetPreview()
    setBusy('preview')
    try {
      const next = tab === 'zip' && file
        ? await previewCourseZip(courseUuid, file, token)
        : await previewCourseGit(courseUuid, {
            repo_url: repo.trim(), branch: branch.trim() || undefined, subdir: subdir.trim() || undefined,
          }, token)
      setPlan(next)
      setNames({})
      setPublish(false)
      setSelected(new Set(next.chapters.flatMap(({ entries }) =>
        entries.filter(({ action }) => action !== 'skip').map(({ source_path }) => source_path)
      )))
    } catch (err) {
      setError(String(err instanceof Error ? err.message : err))
    } finally {
      setBusy(undefined)
    }
  }

  const selectedItems = plan?.chapters.flatMap(({ name, entries }) =>
    entries.filter(entry => selected.has(entry.source_path)).map(entry => ({
      source_path: entry.source_path,
      chapter_name: names[name]?.trim() ?? name,
    }))
  ) ?? []

  async function apply() {
    if (!plan || busy || result) return
    setBusy('apply')
    setError('')
    try {
      setResult(await applyCourseSync(courseUuid, plan.plan_token, selectedItems, publish, token))
    } catch (err) {
      setError(String(err instanceof Error ? err.message : err))
    } finally {
      setBusy(undefined)
    }
  }

  return (
    <div className="space-y-4 text-gray-900">
      <section className={card}>
        <div className="flex flex-wrap gap-2 border-b border-gray-200 pb-3">
          {([
            { key: 'zip', icon: FileArchive },
            { key: 'git', icon: GitBranch },
          ] as const).map(({ key, icon: Icon }) => (
            <button key={key} type="button" aria-pressed={tab === key} disabled={!!busy}
              onClick={() => {
                if (tab === key) return
                setTab(key)
                setFile(undefined)
                resetPreview()
              }}
              className={`flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium ${tab === key ? 'bg-gray-900 text-white' : 'text-gray-700 hover:bg-gray-100'}`}>
              <Icon className="h-4 w-4" aria-hidden />
              {copy[key]}
            </button>
          ))}
        </div>
        <form onSubmit={preview} className="mt-4 space-y-4">
          <fieldset disabled={!!busy} className="space-y-4">
            {tab === 'zip' ? (
              <label className="block text-sm font-medium">
                {copy.zip_file}
                <input className={input} type="file" accept=".zip,application/zip" required
                  onChange={event => { setFile(event.target.files?.[0]); resetPreview() }} />
              </label>
            ) : (
              <>
                <label className="block text-sm font-medium">
                  {copy.repo_url}
                  <input className={input} type="url" placeholder="https://github.com/owner/repository"
                    maxLength={2048} required value={repo}
                    onChange={event => { setRepo(event.target.value); resetPreview() }} />
                </label>
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="text-sm font-medium">
                    {copy.branch}
                    <input className={input} maxLength={255} value={branch}
                      onChange={event => { setBranch(event.target.value); resetPreview() }} />
                  </label>
                  <label className="text-sm font-medium">
                    {copy.subdir}
                    <input className={input} maxLength={1024} value={subdir}
                      onChange={event => { setSubdir(event.target.value); resetPreview() }} />
                  </label>
                </div>
              </>
            )}
          </fieldset>
          <button type="submit" className={button} disabled={!!busy || (tab === 'zip' && !file)}>
            {busy === 'preview' ? copy.previewing : copy.preview}
          </button>
        </form>
      </section>

      {error && <p role="alert" className="break-words rounded-md bg-red-50 p-3 text-sm text-red-800">{error}</p>}

      {plan && !result && (
        <section className={card}>
          <h2 className="font-semibold">{copy.plan}</h2>
          {plan.chapters.length === 0 ? <p className="mt-2 text-sm text-gray-600">{copy.empty}</p> : (
            <>
              <p className="mt-1 text-sm text-gray-600">{copy.target_hint}</p>
              <ul className="mt-4 space-y-3">
                {plan.chapters.map(({ name, entries }) => (
                  <li key={name} className="overflow-hidden rounded-lg border border-gray-200">
                    <div className="flex items-center gap-3 bg-gray-50 p-3">
                      <FolderOpen className="h-5 w-5 shrink-0 text-gray-600" aria-hidden />
                      <label className="min-w-0 flex-1 text-xs font-medium">
                        {copy.target}
                        <input className={input} aria-label={`${copy.target} — ${name}`}
                          disabled={!!busy} maxLength={200} value={names[name] ?? name}
                          onChange={event => setNames({ ...names, [name]: event.target.value })} />
                      </label>
                    </div>
                    <ul className="divide-y divide-gray-100">
                      {entries.map(entry => (
                        <li key={entry.source_path}>
                          <label className="flex items-start gap-3 p-3 text-sm">
                            <input type="checkbox" className="mt-1 shrink-0"
                              checked={selected.has(entry.source_path)} disabled={!!busy}
                              onChange={event => {
                                const next = new Set(selected)
                                if (event.target.checked) next.add(entry.source_path)
                                else next.delete(entry.source_path)
                                setSelected(next)
                              }} />
                            <span className="min-w-0 flex-1">
                              <span className="flex flex-wrap items-center gap-2">
                                <span className="break-all font-medium">{entry.activity_name}</span>
                                <span className="text-xs text-gray-600">{copy.categories[entry.category]}</span>
                                <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${badges[entry.action]}`}>
                                  {copy.actions[entry.action]}
                                </span>
                              </span>
                              <span className="mt-1 block break-all text-xs text-gray-600">{entry.source_path}</span>
                              {entry.reason && (
                                <span className="mt-1 block text-xs text-gray-600">{copy.reasons[entry.reason]}</span>
                              )}
                            </span>
                          </label>
                        </li>
                      ))}
                    </ul>
                  </li>
                ))}
              </ul>
            </>
          )}
          {plan.ignored.length > 0 && (
            <details className="mt-4 text-sm text-gray-600">
              <summary className="cursor-pointer">{copy.ignored.replace('{{count}}', String(plan.ignored.length))}</summary>
              <ul className="mt-2 list-inside list-disc break-all">
                {plan.ignored.map(path => <li key={path}>{path}</li>)}
              </ul>
            </details>
          )}
          {plan.chapters.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-gray-200 pt-4">
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={publish} disabled={!!busy}
                  onChange={event => setPublish(event.target.checked)} />
                {copy.publish}
              </label>
              {!publish && <span className="text-sm text-gray-600">{copy.draft}</span>}
              <span className="text-sm text-gray-600">{copy.selected.replace('{{count}}', String(selectedItems.length))}</span>
              <button type="button" className={button} onClick={apply}
                disabled={!!busy || selectedItems.length === 0 || selectedItems.some(item => !item.chapter_name)}>
                {busy === 'apply' ? copy.applying : copy.apply}
              </button>
            </div>
          )}
        </section>
      )}

      {result && (
        <section className={card} aria-live="polite">
          <h2 className="font-semibold">{copy.result}</h2>
          <p className="mt-1 text-sm text-gray-600">
            {copy.summary.replace('{{chapters}}', String(result.chapters_created))
              .replace('{{created}}', String(result.created)).replace('{{updated}}', String(result.updated))
              .replace('{{skipped}}', String(result.skipped))}
          </p>
          <ul className="mt-3 space-y-2 text-sm">
            {result.links.map(item => (
              <li key={item.source_path} className="break-words">
                <a className="font-medium text-blue-700 underline"
                  href={org?.slug ? getUriWithOrg(org.slug, item.href) : item.href}>
                  {item.chapter_name} / {item.activity_name}
                </a>
                {item.warnings.length > 0 && <p className="text-amber-900">{item.warnings.join(' · ')}</p>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
