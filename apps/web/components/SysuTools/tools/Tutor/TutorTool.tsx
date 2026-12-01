'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  BookOpen,
  Database,
  LoaderCircle,
  MessageSquareText,
  RefreshCw,
  ThumbsUp,
  UsersRound,
} from 'lucide-react'

import { useLHSession } from '@components/Contexts/LHSessionContext'
import { useTutorTranslation } from '@components/SysuStudent/Tutor/useTutorTranslation'
import { DataTable, type DataTableColumn } from '@components/SysuTools/shared'
import type { SysuToolProps } from '@components/SysuTools/types'
import { getTutorInsights, rebuildTutorIndex } from '@services/ext/tutor'
import type { TutorInsights, TutorRecentQuestion } from '@services/ext/tutor'

export default function TutorTool({ courseUuid }: SysuToolProps) {
  const { text } = useTutorTranslation()
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  if (!courseUuid) {
    return (
      <p className="px-4 py-8 text-sm text-gray-600 sm:px-10">
        {text('course_required')}
      </p>
    )
  }
  const userKey = session?.data?.user?.user_uuid ?? session?.data?.user?.id
  if (!token || userKey == null) return null
  return (
    <TutorDashboard
      key={`${courseUuid}:${userKey}`}
      courseUuid={courseUuid}
      token={token}
      userKey={String(userKey)}
    />
  )
}

function TutorDashboard({
  courseUuid,
  token,
  userKey,
}: {
  courseUuid: string
  token: string
  userKey: string
}) {
  const { text, language } = useTutorTranslation()
  const queryClient = useQueryClient()
  const queryKey = ['ext', 'tutor', 'insights', courseUuid, userKey]
  const insights = useQuery({
    queryKey,
    queryFn: () => getTutorInsights(courseUuid, token),
    staleTime: 30_000,
  })
  const rebuild = useMutation({
    mutationFn: () => rebuildTutorIndex(courseUuid, token),
    onSuccess: async (index) => {
      await queryClient.cancelQueries({ queryKey })
      queryClient.setQueryData<TutorInsights>(queryKey, (previous) =>
        previous ? { ...previous, index } : previous
      )
      await queryClient.invalidateQueries({ queryKey })
    },
  })
  const data = insights.data
  const index = data?.index ?? rebuild.data
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: 'medium',
    timeStyle: 'short',
  })
  const number = new Intl.NumberFormat(language)
  const percent = new Intl.NumberFormat(language, {
    style: 'percent',
    maximumFractionDigits: 1,
  })
  const columns: DataTableColumn<TutorRecentQuestion>[] = [
    {
      key: 'question',
      header: text('question'),
      cell: (row) => (
        <p className="min-w-40 whitespace-pre-wrap break-words font-medium text-gray-800">
          {row.question}
        </p>
      ),
    },
    {
      key: 'mode',
      header: text('mode'),
      cell: (row) => text(`mode_${row.mode}`),
    },
    {
      key: 'feedback',
      header: text('feedback'),
      cell: (row) =>
        row.helpful === null
          ? null
          : text(row.helpful ? 'helpful' : 'unhelpful'),
    },
    {
      key: 'date',
      header: text('date'),
      cell: (row) => (
        <time className="whitespace-nowrap" dateTime={row.created_at}>
          {date.format(new Date(row.created_at))}
        </time>
      ),
    },
  ]
  const metrics = [
    {
      label: text('questions'),
      value: data && number.format(data.total_questions),
      icon: MessageSquareText,
    },
    {
      label: text('students'),
      value: data && number.format(data.active_students),
      icon: UsersRound,
    },
    {
      label: text('satisfaction'),
      value:
        data?.satisfaction_rate != null
          ? percent.format(data.satisfaction_rate)
          : undefined,
      icon: ThumbsUp,
      detail:
        data &&
        text('feedback_count', {
          helpful: data.helpful_count,
          total: data.feedback_count,
        }),
    },
  ]

  return (
    <div
      className="mx-auto w-full min-w-0 max-w-[1600px] space-y-6 px-4 pb-8 sm:px-10"
      data-testid="tutor-tool"
    >
      <section className="nice-shadow rounded-xl border border-teal-900/10 bg-[#eff7f4] p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold text-teal-950">
              <Database size={18} aria-hidden />
              {text('index_title')}
            </h2>
            <p className="mt-1.5 text-sm text-teal-950/80">
              {text('index_description')}
            </p>
          </div>
          <button
            type="button"
            disabled={rebuild.isPending}
            onClick={() => rebuild.mutate()}
            className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-teal-950 px-4 text-sm font-semibold text-white hover:bg-teal-800 focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:ring-offset-2 disabled:opacity-60"
          >
            {rebuild.isPending ? (
              <LoaderCircle
                size={16}
                className="motion-safe:animate-spin"
                aria-hidden
              />
            ) : (
              <RefreshCw size={16} aria-hidden />
            )}
            {text(rebuild.isPending ? 'index_rebuilding' : 'index_rebuild')}
          </button>
        </div>
        {index && (
          <dl className="mt-5 flex flex-wrap gap-x-10 gap-y-3 border-t border-teal-950/10 pt-4">
            <div>
              <dt className="text-xs text-teal-950/75">
                {text('index_chunks')}
              </dt>
              <dd className="mt-1 font-semibold tabular-nums">
                {number.format(index.chunk_count)}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-teal-950/75">
                {text('index_activities')}
              </dt>
              <dd className="mt-1 font-semibold tabular-nums">
                {number.format(index.activity_count)}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-teal-950/75">
                {text('index_updated')}
              </dt>
              <dd className="mt-1 text-sm font-semibold">
                {index.indexed_at ? (
                  <time dateTime={index.indexed_at}>
                    {date.format(new Date(index.indexed_at))}
                  </time>
                ) : (
                  '—'
                )}
              </dd>
            </div>
          </dl>
        )}
        {index?.chunk_count === 0 && (
          <p className="mt-3 text-sm text-teal-950/80">{text('index_empty')}</p>
        )}
        {rebuild.isSuccess && (
          <p role="status" className="mt-3 text-sm text-teal-900">
            {text('index_success')}
          </p>
        )}
        {rebuild.isError && (
          <p role="alert" className="mt-3 text-sm text-rose-800">
            {text('index_error')}
          </p>
        )}
      </section>

      {insights.isError && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">
          <p role="alert">{text('insights_error')}</p>
          <button
            type="button"
            onClick={() => void insights.refetch()}
            className="font-semibold underline"
          >
            {text('retry')}
          </button>
        </div>
      )}

      <dl
        className="nice-shadow grid grid-cols-1 divide-y divide-gray-100 rounded-xl bg-white sm:grid-cols-3 sm:divide-x sm:divide-y-0"
        aria-busy={insights.isLoading}
      >
        {metrics.map(({ label, value, icon: Icon, detail }) => (
          <div key={label} className="min-w-0 px-5 py-4">
            <dt className="flex items-center gap-2 text-sm font-medium text-gray-600">
              <Icon size={16} className="text-teal-800" aria-hidden />
              {label}
            </dt>
            <dd className="mt-1 text-2xl font-semibold tabular-nums tracking-tight text-slate-900">
              {value ?? '—'}
            </dd>
            {detail && <dd className="mt-1 text-xs text-gray-600">{detail}</dd>}
          </div>
        ))}
      </dl>

      {data && (
        <section className="nice-shadow rounded-xl bg-white px-5 py-4">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-800">
            <BookOpen size={17} className="text-teal-800" aria-hidden />
            {text('keywords')}
          </h2>
          {data.keywords.length ? (
            <ul className="mt-3 flex flex-wrap gap-2">
              {data.keywords.map(({ keyword, count }) => (
                <li
                  key={keyword}
                  className="inline-flex gap-2 rounded-md bg-teal-50 px-2.5 py-1 text-sm text-teal-950"
                >
                  <span className="break-all">{keyword}</span>
                  <span className="font-semibold tabular-nums text-teal-800">
                    {number.format(count)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-gray-600">
              {text('keywords_empty')}
            </p>
          )}
        </section>
      )}

      {(data || insights.isLoading) && (
        <section aria-labelledby="tutor-recent-questions">
          <h2
            id="tutor-recent-questions"
            className="mb-3 text-sm font-semibold text-gray-800"
          >
            {text('recent_questions')}
          </h2>
          <DataTable
            columns={columns}
            rows={data?.recent_questions ?? []}
            rowKey={(row) => row.interaction_uuid}
            emptyMessage={text('no_questions')}
            isInitialLoading={insights.isLoading}
            isRefreshing={!!data && insights.isFetching}
          />
        </section>
      )}
    </div>
  )
}
