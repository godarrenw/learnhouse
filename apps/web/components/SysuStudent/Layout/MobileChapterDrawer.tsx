'use client'

import * as Dialog from '@radix-ui/react-dialog'
import { Check, ChevronLeft, ChevronRight, ListTree, Lock, X } from 'lucide-react'
import Link from 'next/link'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { CourseNavigationActivity, CourseNavigationChapter } from './courseNavigation'

interface MobileChapterDrawerProps {
  chapters: CourseNavigationChapter[]
  currentId: string
  finishHref: string
}

export default function MobileChapterDrawer({ chapters, currentId, finishHref }: MobileChapterDrawerProps) {
  const { t, i18n } = useTranslation()
  const zh = (i18n.language || i18n.resolvedLanguage || '').toLowerCase().startsWith('zh')
  const label = zh ? '课程目录' : 'Course outline'
  const [open, setOpen] = useState(false)
  const trigger = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (!open) return
    const desktop = window.matchMedia('(min-width: 1024px)')
    const closeOnDesktop = () => { if (desktop.matches) setOpen(false) }
    closeOnDesktop()
    desktop.addEventListener('change', closeOnDesktop)
    return () => desktop.removeEventListener('change', closeOnDesktop)
  }, [open])
  const activities = chapters.flatMap(chapter => chapter.activities)
  const index = activities.findIndex(activity => activity.id === currentId)
  const previous = index > 0 ? activities[index - 1] : undefined
  const finish = t('course.finish_course', { defaultValue: zh ? '完成课程' : 'Finish course' })
  const next = index < 0 ? undefined : activities[index + 1] ?? { href: finishHref, name: finish }
  const navClass = 'flex min-h-11 min-w-0 items-center justify-center gap-1 rounded-lg px-2 text-sm font-semibold'

  function navigationLink(target: Pick<CourseNavigationActivity, 'href' | 'name'> | undefined, text: string, direction: 'previous' | 'next') {
    const Icon = direction === 'previous' ? ChevronLeft : ChevronRight
    const icon = <Icon size={16} className="shrink-0 rtl:rotate-180" aria-hidden="true" />
    const content = <>{direction === 'previous' && icon}<span className="truncate">{text}</span>{direction === 'next' && icon}</>
    return target?.href ? (
      <Link href={target.href} aria-label={text === target.name ? text : `${text} · ${target.name}`} prefetch={false} className={`${navClass} text-slate-800 hover:bg-slate-100`}>
        {content}
      </Link>
    ) : (
      <span aria-disabled="true" className={`${navClass} text-slate-400`}>{content}</span>
    )
  }

  return (
    <div className="lg:hidden">
      <Dialog.Root open={open} onOpenChange={setOpen}>
        <Dialog.Trigger asChild>
          <button type="button" onClick={event => { trigger.current = event.currentTarget }} className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-sm font-semibold text-slate-800">
            <ListTree size={17} aria-hidden="true" />{label}
          </button>
        </Dialog.Trigger>
        <nav
          aria-label={zh ? '课节导航' : 'Lesson navigation'}
          className="fixed inset-x-0 bottom-0 grid grid-cols-3 gap-1 border-t border-slate-200 bg-white/95 px-3 pt-2 pb-[max(0.5rem,env(safe-area-inset-bottom))] shadow-[0_-4px_18px_#0f172a12] backdrop-blur"
          style={{ zIndex: 'var(--z-interactive)' }}
        >
          {navigationLink(previous, zh ? '上一节' : 'Previous', 'previous')}
          <button type="button" aria-haspopup="dialog" aria-expanded={open} onClick={event => { trigger.current = event.currentTarget; setOpen(true) }} className={`${navClass} bg-[#142e48] text-white hover:bg-[#245056]`}>
            <ListTree size={16} className="shrink-0" aria-hidden="true" /><span className="truncate">{label}</span>
          </button>
          {navigationLink(next, next?.href === finishHref ? finish : zh ? '下一节' : 'Next', 'next')}
        </nav>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 bg-slate-950/45" style={{ zIndex: 'var(--z-modal-backdrop)' }} />
          <Dialog.Content
            aria-describedby={undefined}
            onCloseAutoFocus={event => { event.preventDefault(); trigger.current?.focus() }}
            className="fixed inset-x-0 bottom-0 mx-auto flex max-h-[min(80dvh,42rem)] max-w-2xl flex-col rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl"
            style={{ zIndex: 'var(--z-modal)' }}
          >
            <div className="flex shrink-0 items-center justify-between gap-3 border-b border-slate-200 px-5 py-3">
              <Dialog.Title className="text-base font-bold text-slate-900">{label}</Dialog.Title>
              <Dialog.Close className="grid size-11 place-items-center rounded-lg bg-slate-100 text-slate-700 hover:bg-slate-200" aria-label={zh ? '关闭目录' : 'Close outline'}>
                <X size={19} aria-hidden="true" />
              </Dialog.Close>
            </div>
            <div className="overflow-y-auto overscroll-contain px-5 py-3">
              {chapters.filter(chapter => chapter.activities.length > 0).map(chapter => (
                <section key={chapter.id} className="mb-4">
                  <h3 className="mb-1 px-3 text-sm font-bold text-slate-700">{chapter.name}</h3>
                  <ul className="space-y-1">
                    {chapter.activities.map(activity => {
                      const current = activity.id === currentId
                      const row = `flex min-h-11 items-center gap-2 rounded-lg px-3 py-2 text-sm ${current ? 'bg-teal-50 font-semibold text-teal-900' : 'text-slate-700'}`
                      const content = <>
                        {!activity.href ? <Lock size={15} className="shrink-0" aria-label={t('course.locked', 'Locked')} /> :
                          activity.complete ? <Check size={15} className="shrink-0 text-teal-700" aria-label={zh ? '已完成' : 'Complete'} /> :
                            <span className="w-[15px] shrink-0" />}
                        <span>{activity.name}</span>
                      </>
                      return (
                        <li key={activity.id}>
                          {activity.href ? (
                            <Dialog.Close asChild>
                              <Link href={activity.href} aria-current={current ? 'page' : undefined} prefetch={false} className={`${row} hover:bg-slate-100`}>{content}</Link>
                            </Dialog.Close>
                          ) : <span aria-disabled="true" className={`${row} text-slate-500`}>{content}</span>}
                        </li>
                      )
                    })}
                  </ul>
                </section>
              ))}
            </div>
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>
    </div>
  )
}
