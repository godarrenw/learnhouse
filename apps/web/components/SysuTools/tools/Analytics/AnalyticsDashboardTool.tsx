'use client'

import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { RefreshCw, Settings2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useOrg } from '@components/Contexts/OrgContext'
import DataTable from '@components/SysuTools/shared/DataTable'
import type { SysuToolProps } from '@components/SysuTools/types'
import { getAnalytics, type AnalyticsDashboard } from '@services/ext/analytics'
import english from '@/locales/ext/analytics.en.json'
import chinese from '@/locales/ext/analytics.zh.json'
import FeishuPanel from './FeishuPanel'

const periods = [7, 14, 30, 90] as const
const panel = 'min-w-0 rounded-xl border border-slate-200 bg-white p-5 sm:p-6'

function ActivityTrend({ daily, copy }: { daily: AnalyticsDashboard['daily_active']; copy: typeof english }) {
  const titleId = useId()
  const max = Math.max(1, ...daily.map((day) => day.active_students))
  const x = (index: number) => 40 + (index * 656) / Math.max(1, daily.length - 1)
  const y = (count: number) => 156 - (count * 132) / max
  const points = daily.map((day, index) => `${x(index)},${y(day.active_students)}`).join(' ')
  const ticks = [...new Set([0, Math.floor(max / 2), max])]
  return (
    <figure className={panel}>
      <figcaption id={titleId}>
        <h2 className="font-semibold text-slate-900">{copy.trend}</h2>
        <p className="mt-1 text-xs text-slate-600">{copy.trendHint}</p>
      </figcaption>
      <svg viewBox="0 0 720 172" role="img" aria-labelledby={titleId} className="mt-4 w-full text-teal-700">
        {ticks.map((count) => (
          <g key={count}>
            <line x1="38" y1={y(count)} x2="702" y2={y(count)} stroke="#e2e8f0" />
            <text x="32" y={y(count) + 4} textAnchor="end" fontSize="13" fill="#475569">{count}</text>
          </g>
        ))}
        <polygon points={`${x(0)},156 ${points} ${x(daily.length - 1)},156`} fill="currentColor" opacity=".08" />
        <polyline points={points} fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round" />
        {daily.map((day, index) => (
          <g key={day.date}>
            <title>{day.date} · {day.active_students}</title>
            <circle cx={x(index)} cy={y(day.active_students)} r={daily.length > 30 ? 2 : 3.5} fill="currentColor" />
          </g>
        ))}
      </svg>
      <div className="flex justify-between text-xs tabular-nums text-slate-600" aria-hidden>
        {[daily[0], daily[Math.floor(daily.length / 2)], daily.at(-1)].map((day, index) => (
          <span key={index}>{day?.date}</span>
        ))}
      </div>
    </figure>
  )
}

function DashboardResults({
  data, copy, locale,
}: {
  data: AnalyticsDashboard
  copy: typeof english
  locale: string
}) {
  const integer = new Intl.NumberFormat(locale)
  const percent = new Intl.NumberFormat(locale, { style: 'percent', maximumFractionDigits: 1 })
  const minutes = new Intl.NumberFormat(locale, {
    style: 'unit', unit: 'minute', unitDisplay: 'short', maximumFractionDigits: 1,
  })
  const seconds = new Intl.NumberFormat(locale, {
    style: 'unit', unit: 'second', unitDisplay: 'short', maximumFractionDigits: 0,
  })
  const rate = (value: number | null) => value === null ? '—' : percent.format(value / 100)
  const kpis = data.kpis
  const metrics = [
    [copy.enrolled, integer.format(kpis.enrolled_students)],
    [copy.active, integer.format(kpis.active_students)],
    [copy.duration, minutes.format(kpis.total_learning_seconds / 60)],
    [copy.completion, rate(kpis.average_completion_rate)],
    [copy.submission, rate(kpis.assignment_submission_rate)],
    [copy.unanswered, integer.format(kpis.unanswered_discussions)],
  ]
  const topViewers = Math.max(1, ...data.activities.map((row) => row.viewers))
  const topDuration = Math.max(1, ...data.activities.map((row) => row.average_duration_seconds ?? 0))
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-slate-200 bg-slate-200 md:grid-cols-3 xl:grid-cols-6">
        {metrics.map(([label, value], index) => (
          <div key={label} className={`min-w-0 px-4 py-4 ${index === 1 ? 'bg-teal-800 text-white' : 'bg-white text-slate-900'}`}>
            <dt className={`text-xs font-medium ${index === 1 ? 'text-teal-50' : 'text-slate-600'}`}>{label}</dt>
            <dd className="mt-1.5 break-words text-2xl font-semibold tracking-tight tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>

      <div className="grid items-start gap-4 xl:grid-cols-[3fr_2fr]">
        <ActivityTrend daily={data.daily_active} copy={copy} />
        <section className={panel}>
          <h2 className="font-semibold text-slate-900">{copy.engagement}</h2>
          {!data.activities.length && <p className="mt-3 text-sm text-slate-600">{copy.noActivities}</p>}
          <ul className="mt-2 max-h-80 divide-y divide-slate-100 overflow-y-auto">
            {data.activities.map((activity) => (
              <li key={activity.activity_uuid} className="py-3">
                <p className="break-words text-sm font-medium text-slate-900">{activity.name}</p>
                <div className="mt-2 grid grid-cols-2 gap-3 text-xs text-slate-600">
                  <div>
                    <div>{copy.viewers} · {integer.format(activity.viewers)}</div>
                    <div aria-hidden className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-teal-600" style={{ width: `${100 * activity.viewers / topViewers}%` }} />
                    </div>
                  </div>
                  <div>
                    <div>{copy.averageDuration} · {activity.average_duration_seconds === null ? '—' : seconds.format(activity.average_duration_seconds)}</div>
                    <div aria-hidden className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full bg-slate-500" style={{ width: `${100 * (activity.average_duration_seconds ?? 0) / topDuration}%` }} />
                    </div>
                  </div>
                </div>
                <p className="mt-2 text-xs text-slate-600">{copy.completed} · {integer.format(activity.completed_students)}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className={panel}>
        <h2 className="font-semibold text-slate-900">{copy.assignments}</h2>
        {!data.assignments.length && <p className="mt-3 text-sm text-slate-600">{copy.noAssignments}</p>}
        <ul className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data.assignments.map((assignment) => (
            <li key={assignment.assignment_uuid} className="min-w-0 rounded-lg bg-slate-50 px-4 py-3">
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="min-w-0 break-words text-sm font-medium text-slate-900">{assignment.title}</h3>
                <span className="shrink-0 text-lg font-semibold tabular-nums text-teal-800">{rate(assignment.submission_rate)}</span>
              </div>
              <dl className="mt-2 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-600">
                <div><dt className="inline">{copy.submitted} </dt><dd className="inline font-semibold">{integer.format(assignment.submitted_count)}</dd></div>
                <div><dt className="inline">{copy.pending} </dt><dd className="inline font-semibold">{integer.format(assignment.pending_grading_count)}</dd></div>
                <div><dt className="inline">{copy.averageScore} </dt><dd className="inline font-semibold">{assignment.average_score === null ? '—' : integer.format(assignment.average_score)}</dd></div>
              </dl>
            </li>
          ))}
        </ul>
      </section>

      <section className={panel}>
        <h2 className="font-semibold text-slate-900">{copy.risks}</h2>
        <p className="mt-1 text-xs text-slate-600">{copy.riskHint}</p>
        <div className="mt-3">
          <DataTable
            columns={[
              { key: 'name', header: copy.student, cell: (row) => row.name },
              { key: 'inactive', header: copy.noActivity, cell: (row) => row.inactive ? copy.yes : copy.no },
              { key: 'missing', header: copy.missing, cell: (row) => integer.format(row.missing_assignments) },
            ]}
            rows={data.at_risk_students}
            rowKey={(row) => row.user_uuid}
            emptyMessage={copy.noRisks}
          />
        </div>
      </section>
    </div>
  )
}

export default function AnalyticsDashboardTool({ courseUuid }: SysuToolProps) {
  const { i18n } = useTranslation()
  const locale = (i18n.resolvedLanguage ?? i18n.language ?? 'en').replaceAll('_', '-')
  const copy = locale.toLowerCase().startsWith('zh') ? chinese : english
  const org = useOrg()
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token ?? ''
  const orgId = Number(org?.id ?? 0)
  const userId = Number(session?.data?.user?.id ?? 0)
  const course = { orgId, courseUuid: courseUuid ?? '', token }
  const [days, setDays] = useState<(typeof periods)[number]>(14)
  const [showFeishu, setShowFeishu] = useState(false)
  const feishuId = useId()
  const enabled = Boolean(courseUuid && orgId && token)
  const dashboard = useQuery({
    queryKey: ['ext', 'analytics', 'dashboard', userId, orgId, courseUuid, days],
    queryFn: () => getAnalytics(course, days),
    enabled,
  })
  if (!courseUuid) return <p className="px-4 py-6 text-sm text-slate-600 sm:px-10">{copy.selectCourse}</p>

  return (
    <div className="mx-auto w-full max-w-[1600px] space-y-4 px-4 pb-8 sm:px-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label={copy.period}
            value={days}
            onChange={(event) => setDays(Number(event.target.value) as (typeof periods)[number])}
            className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-800"
          >
            {periods.map((period) => <option key={period} value={period}>{copy[`day${period}`]}</option>)}
          </select>
          <button
            type="button"
            disabled={!enabled || dashboard.isFetching}
            className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm disabled:opacity-50"
            onClick={() => void dashboard.refetch()}
          >
            <RefreshCw size={15} aria-hidden />{copy.refresh}
          </button>
        </div>
        <button
          type="button"
          disabled={!enabled}
          aria-expanded={showFeishu && enabled}
          aria-controls={feishuId}
          className="inline-flex items-center gap-2 rounded-lg border border-teal-200 bg-teal-50 px-3 py-2 text-sm font-medium text-teal-900 disabled:opacity-50"
          onClick={() => setShowFeishu(!showFeishu)}
        >
          <Settings2 size={16} aria-hidden />{copy.feishu}
        </button>
      </div>
      <div id={feishuId} hidden={!enabled || !showFeishu}>
        {enabled && showFeishu && (
          <FeishuPanel key={JSON.stringify([orgId, courseUuid, userId])} course={course} userId={userId} copy={copy} locale={locale} />
        )}
      </div>
      {enabled && dashboard.isError && <p role="alert" className="text-sm text-red-700">{copy.loadFailed}</p>}
      {dashboard.isPending && <p role="status" className="text-sm text-slate-600">{copy.loading}</p>}
      {enabled && dashboard.data && <DashboardResults data={dashboard.data} copy={copy} locale={locale} />}
    </div>
  )
}
