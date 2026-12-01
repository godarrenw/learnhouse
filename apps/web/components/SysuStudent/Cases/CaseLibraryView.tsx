'use client'

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowUpRight, ChevronDown, Database, Factory, GitBranch, Notebook, Play, Search } from 'lucide-react'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { caseDifficulties, caseResourceFields, listCases, type CourseCase } from '@services/ext/cases'
import { safeExternalUrl } from '@services/security/url'
import { industryLabel, useCaseLabels, type CaseLabels } from './useCaseLabels'

const resourceIcons = { dataset_url: Database, code_repo_url: GitBranch, notebook_url: Notebook, demo_url: Play }
const difficultyStyles = {
  basic: 'bg-emerald-50 text-emerald-800',
  intermediate: 'bg-amber-50 text-amber-900',
  advanced: 'bg-rose-50 text-rose-800',
}
const fieldStyle = 'min-h-11 min-w-0 rounded-lg border border-slate-200 bg-white px-3 text-sm text-slate-800 focus-visible:outline-2 focus-visible:outline-teal-700'

function CaseCard({ item, labels }: { item: CourseCase; labels: CaseLabels }) {
  return (
    <article className="flex min-w-0 flex-col rounded-xl border border-slate-200 bg-white">
      <div className="flex flex-1 flex-col gap-3 p-5 sm:p-6">
        <div className="flex flex-wrap items-center gap-2 text-xs font-semibold">
          <span className="text-teal-800">{industryLabel(item.industry, labels)}</span>
          <span className={`rounded-full px-2 py-1 ${difficultyStyles[item.difficulty]}`}>
            {labels.difficulties[item.difficulty]}
          </span>
        </div>
        <h3 className="break-words text-xl font-semibold leading-tight tracking-tight text-slate-950">{item.title}</h3>
        {item.summary && <p className="whitespace-pre-wrap break-words text-sm leading-6 text-slate-700">{item.summary}</p>}
        {!!item.tags_json.length && (
          <ul className="flex flex-wrap gap-1.5">
            {item.tags_json.map((tag, index) => (
              <li key={`${tag}:${index}`} className="break-all rounded bg-slate-100 px-2 py-1 text-xs text-slate-700">{tag}</li>
            ))}
          </ul>
        )}
        {item.problem_statement && (
          <details className="group rounded-md border border-slate-200">
            <summary className="flex min-h-11 cursor-pointer list-none items-center justify-between gap-2 px-3 py-2 text-sm font-medium text-slate-800 marker:hidden [&::-webkit-details-marker]:hidden">
              {labels.details} <ChevronDown size={16} aria-hidden="true" className="shrink-0 group-open:rotate-180" />
            </summary>
            <p className="whitespace-pre-wrap break-words px-3 pb-3 text-sm leading-6 text-slate-700">{item.problem_statement}</p>
          </details>
        )}
      </div>
      {caseResourceFields.some((field) => safeExternalUrl(item[field])) && (
        <div className="flex flex-wrap gap-2 border-t border-slate-100 px-5 py-3 sm:px-6">
          {caseResourceFields.map((field) => {
            const href = safeExternalUrl(item[field])
            if (!href) return null
            const Icon = resourceIcons[field]
            return (
              <a key={field} href={href} target="_blank" rel="noopener noreferrer"
                className="inline-flex min-h-11 items-center gap-1.5 rounded-md bg-teal-50 px-2.5 text-xs font-semibold text-teal-950 hover:bg-teal-100">
                <Icon size={14} aria-hidden="true" /> {labels.resources[field]} <ArrowUpRight size={13} aria-hidden="true" />
              </a>
            )
          })}
        </div>
      )}
    </article>
  )
}

export function CaseLibraryView({ courseUuid }: { courseUuid: string }) {
  const labels = useCaseLabels()
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  const userId = session?.data?.user?.id ?? session?.data?.user?.user_uuid
  const [industry, setIndustry] = useState('')
  const [difficulty, setDifficulty] = useState('')
  const [keyword, setKeyword] = useState('')
  const cases = useQuery({
    queryKey: ['ext', 'cases', courseUuid, 'published', userId],
    queryFn: ({ signal }) => listCases(courseUuid, token!, {}, signal),
    enabled: Boolean(courseUuid && token),
  })
  const rows = token ? cases.data ?? [] : []
  const industries = [...new Set(rows.map((item) => item.industry))].sort((a, b) =>
    industryLabel(a, labels).localeCompare(industryLabel(b, labels))
  )
  const term = keyword.trim().toLowerCase()
  const visible = rows.filter((item) =>
    (!industry || item.industry === industry) &&
    (!difficulty || item.difficulty === difficulty) &&
    (!term || [item.title, item.summary, item.problem_statement, ...item.tags_json].some((text) =>
      text.toLowerCase().includes(term)
    ))
  )

  return (
    <section className="min-w-0 overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
      <header className="flex items-start gap-3 bg-teal-950 px-5 py-7 text-teal-50 sm:px-8 sm:py-9">
        <Factory size={24} className="mt-1 shrink-0 text-teal-200" aria-hidden="true" />
        <div>
          <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">{labels.title}</h2>
          <p className="mt-2 max-w-prose text-sm leading-6 text-teal-100">{labels.description}</p>
        </div>
      </header>
      <div className="space-y-4 p-4 sm:p-6">
        <div className="grid gap-2 sm:grid-cols-[minmax(12rem,1fr)_minmax(0,15rem)_minmax(0,11rem)]">
          <div className="relative">
            <Search size={16} className="pointer-events-none absolute start-3 top-3.5 text-slate-500" aria-hidden="true" />
            <input type="search" maxLength={200} aria-label={labels.keyword} placeholder={labels.searchHint}
              className={`${fieldStyle} w-full ps-9`} value={keyword} onChange={(event) => setKeyword(event.target.value)} />
          </div>
          <select aria-label={labels.industry} className={fieldStyle} value={industry} onChange={(event) => setIndustry(event.target.value)}>
            <option value="">{labels.allIndustries}</option>
            {industries.map((value) => <option key={value} value={value}>{industryLabel(value, labels)}</option>)}
          </select>
          <select aria-label={labels.difficulty} className={fieldStyle} value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
            <option value="">{labels.allDifficulties}</option>
            {caseDifficulties.map((value) => <option key={value} value={value}>{labels.difficulties[value]}</option>)}
          </select>
        </div>
        {session?.status === 'loading' || (token && cases.isPending) ? (
          <p role="status" className="text-sm text-slate-600">{labels.loading}</p>
        ) : !token ? (
          <p className="text-sm text-slate-600">{labels.signIn}</p>
        ) : cases.isError ? (
          <p role="alert" className="text-sm text-slate-700">
            {labels.loadError} <button type="button" className="min-h-11 px-2 underline" onClick={() => cases.refetch()}>{labels.retry}</button>
          </p>
        ) : visible.length ? (
          <div className="grid gap-4 md:grid-cols-2">
            {visible.map((item) => <CaseCard key={item.case_uuid} item={item} labels={labels} />)}
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-2 text-sm text-slate-700" role="status">
            {rows.length ? labels.noMatches : labels.empty}
            {!!rows.length && (
              <button type="button" className="min-h-11 px-2 underline" onClick={() => {
                setIndustry('')
                setDifficulty('')
                setKeyword('')
              }}>{labels.clearFilters}</button>
            )}
          </div>
        )}
      </div>
    </section>
  )
}

export default CaseLibraryView
