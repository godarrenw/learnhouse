'use client'

import { ArrowRight } from 'lucide-react'
import Link from 'next/link'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

export interface CourseSectionSlots {
  knowledgeGraph?: ReactNode
  engineeringCases?: ReactNode
}

export type CourseSection = 'directory' | keyof CourseSectionSlots

interface CourseHeroBannerProps {
  courseName: string
  percentage: number
  completedChapters: number
  totalChapters: number
  lesson?: { href: string; name: string }
  started: boolean
  share: ReactNode
  tutorAction?: ReactNode
  section: CourseSection
  sectionId: string
  onSectionChange: (_section: CourseSection) => void
}

export default function CourseHeroBanner({
  courseName, percentage, completedChapters, totalChapters, lesson, started, share, tutorAction,
  section, sectionId, onSectionChange,
}: CourseHeroBannerProps) {
  const { t, i18n } = useTranslation()
  const zh = (i18n.language || i18n.resolvedLanguage || '').toLowerCase().startsWith('zh')
  const sections = [
    { id: 'directory', label: zh ? '课程目录' : 'Course outline' },
    { id: 'knowledgeGraph', label: zh ? '知识图谱' : 'Knowledge graph' },
    { id: 'engineeringCases', label: zh ? '工程案例库' : 'Engineering cases' },
  ] as const

  return (
    <section className="rounded-2xl bg-gradient-to-br from-[#0c2039] via-[#142e48] to-[#245056] text-white shadow-lg shadow-slate-900/15">
      <div className="rounded-t-2xl bg-[radial-gradient(ellipse_at_top_right,_#55848755,_transparent_60%)] p-5 sm:p-8">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <p className="text-sm font-medium tracking-wide text-teal-100">
              {zh ? '中山大学先进智造学堂' : 'Sun Yat-sen University · Advanced Manufacturing Academy'}
            </p>
            <h1 dir="auto" className="mt-2 break-words text-2xl font-bold leading-tight sm:text-4xl">{courseName}</h1>
          </div>
          <div className="shrink-0 text-slate-900">{share}</div>
        </div>
        <div className="mt-6 flex flex-wrap items-center justify-between gap-x-10 gap-y-4">
          <div className="w-full max-w-sm flex-1 basis-44">
            <div className="mb-2 flex justify-between gap-2 text-sm text-slate-100">
              <span>{zh ? `已完成 ${completedChapters} / ${totalChapters} 章` : `${completedChapters} / ${totalChapters} chapters complete`}</span>
              <span className="font-semibold tabular-nums text-teal-100">{percentage}%</span>
            </div>
            <div
              role="progressbar"
              aria-label={zh ? '课程进度' : 'Course progress'}
              aria-valuenow={percentage}
              className="h-1.5 overflow-hidden rounded-full bg-white/20"
            >
              <div className="h-full rounded-full bg-teal-200" style={{ width: `${percentage}%` }} />
            </div>
          </div>
          {lesson && (
            <Link
              href={lesson.href}
              title={lesson.name}
              prefetch={false}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-teal-100 px-4 text-sm font-semibold text-slate-900 hover:bg-white focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-100"
            >
              {started ? t('courses.continue_learning', { defaultValue: zh ? '继续学习' : 'Continue learning' }) : zh ? '开始第一讲' : 'Start first lesson'}
              <ArrowRight size={16} className="rtl:rotate-180" aria-hidden="true" />
            </Link>
          )}
        </div>
      </div>
      <nav aria-label={zh ? '课程栏目' : 'Course sections'} className="flex items-center gap-1 overflow-x-auto rounded-b-2xl border-t border-white/15 bg-slate-950/20 px-3 py-2 sm:px-7">
        {sections.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            aria-pressed={section === id}
            aria-controls={sectionId}
            onClick={() => onSectionChange(id)}
            className={`min-h-11 shrink-0 rounded-lg px-3 text-sm font-medium focus-visible:outline focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-teal-100 ${section === id ? 'bg-white/15 text-teal-100' : 'text-slate-200 hover:bg-white/10'}`}
          >
            {label}
          </button>
        ))}
        {tutorAction && <div className="ms-auto shrink-0 ps-2">{tutorAction}</div>}
      </nav>
    </section>
  )
}
