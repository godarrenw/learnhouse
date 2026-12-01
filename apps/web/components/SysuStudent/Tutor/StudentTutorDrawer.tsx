'use client'

import * as Dialog from '@radix-ui/react-dialog'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowUp,
  BookOpen,
  ChevronDown,
  FunctionSquare,
  Lightbulb,
  LoaderCircle,
  MessageCircle,
  MessagesSquare,
  RotateCcw,
  ThumbsDown,
  ThumbsUp,
  X,
} from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'

import { useLHSession } from '@components/Contexts/LHSessionContext'
import {
  askTutor,
  getTutorHistory,
  sendTutorFeedback,
} from '@services/ext/tutor'
import type {
  TutorInteraction,
  TutorMessage,
  TutorMode,
} from '@services/ext/tutor'
import { useTutorTranslation } from './useTutorTranslation'

interface TutorProps {
  courseUuid: string
  activityUuid?: string
  courseName?: string
  /** 自定义内联触发按钮；传入后不再渲染右下角悬浮球 */
  trigger?: ReactNode
}

const MODES = [
  { id: 'qa', icon: MessageCircle },
  { id: 'concept', icon: BookOpen },
  { id: 'formula', icon: FunctionSquare },
  { id: 'hint', icon: Lightbulb },
] as const

const iconButton =
  'inline-flex size-10 items-center justify-center rounded-lg focus-visible:ring-2 focus-visible:ring-teal-600 disabled:opacity-40'
const questionBubble =
  'ms-auto max-w-[88%] whitespace-pre-wrap break-words rounded-2xl rounded-ee-sm bg-teal-950 px-4 py-3 text-sm leading-relaxed text-teal-50'

export default function StudentTutorDrawer(props: TutorProps) {
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  const userKey = session?.data?.user?.user_uuid ?? session?.data?.user?.id
  if (!token || userKey == null || !props.courseUuid) return null

  return (
    <TutorChat
      key={`${userKey}:${props.courseUuid}`}
      {...props}
      token={token}
      userKey={String(userKey)}
    />
  )
}

function TutorChat({
  courseUuid,
  activityUuid,
  courseName,
  trigger,
  token,
  userKey,
}: TutorProps & {
  token: string
  userKey: string
}) {
  const { text, language } = useTutorTranslation()
  const [open, setOpen] = useState(false)
  const [mode, setMode] = useState<TutorMode>('qa')
  const [question, setQuestion] = useState('')
  const [localTurns, setLocalTurns] = useState<TutorInteraction[] | null>(null)
  const input = useRef<HTMLTextAreaElement>(null)
  const logEnd = useRef<HTMLDivElement>(null)

  const queryClient = useQueryClient()
  const historyKey = ['ext', 'tutor', 'history', courseUuid, userKey]
  const history = useQuery({
    queryKey: historyKey,
    queryFn: async () => (await getTutorHistory(courseUuid, token)).reverse(),
    enabled: open && localTurns === null,
    staleTime: 30_000,
  })
  const turns = localTurns ?? history.data ?? []

  const ask = useMutation({
    mutationFn: (value: string) => {
      const context = turns.slice(-6).flatMap<TutorMessage>((turn) => [
        { role: 'user', content: turn.question.slice(0, 2000) },
        { role: 'assistant', content: turn.answer.slice(0, 2000) },
      ])
      return askTutor(
        courseUuid,
        {
          question: value,
          mode,
          activity_uuid: activityUuid,
          history: context,
          language,
        },
        token
      )
    },
    onSuccess: (result) => {
      setLocalTurns((current) => [...(current ?? turns), result])
      setQuestion('')
      void queryClient.invalidateQueries({
        queryKey: historyKey,
        refetchType: 'none',
      })
    },
  })
  const feedback = useMutation({
    mutationFn: ({ uuid, helpful }: { uuid: string; helpful: boolean }) =>
      sendTutorFeedback(uuid, helpful, token),
    onSuccess: (result) => {
      setLocalTurns((current) =>
        (current ?? turns).map((turn) =>
          turn.interaction_uuid === result.interaction_uuid ? result : turn
        )
      )
      void queryClient.invalidateQueries({
        queryKey: historyKey,
        refetchType: 'none',
      })
    },
  })

  useEffect(() => {
    if (open) logEnd.current?.scrollIntoView({ block: 'nearest' })
  }, [open, turns.length, ask.isPending])

  function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const value = question.trim()
    if (!value || ask.isPending || (localTurns === null && history.isFetching))
      return
    ask.mutate(value)
  }

  function clear() {
    setLocalTurns([])
    setQuestion('')
    ask.reset()
    feedback.reset()
    input.current?.focus()
  }

  const loadingHistory = localTurns === null && history.isFetching

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Trigger asChild>
        {trigger ?? (
          <button
            type="button"
            aria-label={text('open')}
            className="fixed bottom-[calc(4.75rem+env(safe-area-inset-bottom))] end-4 z-40 inline-flex min-h-11 items-center gap-2 rounded-full bg-teal-950 px-3.5 text-sm font-semibold text-teal-50 shadow-lg shadow-teal-950/25 hover:bg-teal-800 focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 lg:bottom-6 lg:end-6"
          >
            <MessagesSquare size={18} aria-hidden />
            <span className="hidden sm:inline">{text('title')}</span>
          </button>
        )}
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-[var(--z-modal-backdrop,50)] bg-slate-950/30" />
        <Dialog.Content
          aria-describedby={undefined}
          className="fixed inset-y-0 end-0 z-[var(--z-modal,51)] flex h-dvh w-full flex-col bg-[#f2f7f6] text-slate-900 outline-none sm:max-w-[31rem] sm:border-s sm:border-white/60 sm:shadow-2xl"
        >
          <header className="flex shrink-0 items-center gap-3 border-b border-teal-950/10 bg-[#e4f0ed] px-4 pb-4 pt-[max(1rem,env(safe-area-inset-top))] sm:px-5">
            <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-teal-950 text-teal-50">
              <MessagesSquare size={20} aria-hidden />
            </div>
            <div className="min-w-0 flex-1">
              <Dialog.Title className="text-base font-semibold tracking-tight">
                {text('title')}
              </Dialog.Title>
              {courseName && (
                <p className="truncate text-xs text-teal-900/80">
                  {courseName}
                </p>
              )}
            </div>
            <button
              type="button"
              aria-label={text('clear')}
              title={text('clear')}
              onClick={clear}
              disabled={
                loadingHistory ||
                ask.isPending ||
                feedback.isPending ||
                (!turns.length && !question)
              }
              className={`${iconButton} text-teal-950 hover:bg-teal-950/10`}
            >
              <RotateCcw size={17} aria-hidden />
            </button>
            <Dialog.Close
              aria-label={text('close')}
              className={`${iconButton} text-teal-950 hover:bg-teal-950/10`}
            >
              <X size={20} aria-hidden />
            </Dialog.Close>
          </header>

          <div
            role="log"
            aria-live="polite"
            aria-busy={ask.isPending || loadingHistory}
            className="min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-4 py-5 sm:px-5"
          >
            {loadingHistory && (
              <LoaderCircle
                className="mx-auto size-5 motion-safe:animate-spin text-teal-800"
                aria-hidden
              />
            )}
            {localTurns === null && history.isError && (
              <p role="status" className="text-sm text-rose-800">
                {text('history_error')}
              </p>
            )}
            {!turns.length && !ask.isPending && !loadingHistory && (
              <div className="max-w-[18rem] pb-5 pt-9">
                <BookOpen
                  className="mb-5 text-teal-800"
                  size={24}
                  aria-hidden
                />
                <p className="text-2xl font-semibold leading-tight tracking-tight text-teal-950">
                  {text('empty_chat')}
                </p>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">
                  {text('empty_help')}
                </p>
              </div>
            )}
            {turns.map((turn) => (
              <div key={turn.interaction_uuid} className="space-y-2">
                <div className={questionBubble}>{turn.question}</div>
                <div className="max-w-[95%] space-y-3 rounded-2xl rounded-es-sm border border-teal-950/10 bg-white/90 px-4 py-3">
                  <div className="prose prose-sm prose-slate max-w-none break-words leading-relaxed [&_.katex-display]:overflow-x-auto">
                    <ReactMarkdown
                      skipHtml
                      disallowedElements={['img', 'a']}
                      unwrapDisallowed
                      remarkPlugins={[remarkMath]}
                      rehypePlugins={[rehypeKatex]}
                    >
                      {turn.answer}
                    </ReactMarkdown>
                  </div>
                  {!!turn.citations.length && (
                    <div className="space-y-1.5 border-t border-teal-950/10 pt-2">
                      <p className="text-xs font-semibold text-teal-900">
                        {text('source')}
                      </p>
                      {turn.citations.map((source) => (
                        <details
                          key={source.chunk_uuid}
                          className="group rounded-lg bg-teal-50/80 text-xs text-teal-950"
                        >
                          <summary className="flex cursor-pointer list-none items-center gap-2 px-2.5 py-2 [&::-webkit-details-marker]:hidden">
                            <span className="shrink-0 rounded bg-white px-1.5 py-0.5 font-semibold">
                              [{source.number}]
                            </span>
                            <span className="min-w-0 flex-1 break-words">
                              {source.activity_name}
                            </span>
                            <ChevronDown
                              size={14}
                              className="shrink-0 group-open:rotate-180"
                              aria-hidden
                            />
                          </summary>
                          <div className="space-y-1 border-t border-teal-950/10 px-3 py-2.5">
                            <p className="font-semibold">
                              {source.chapter_name}
                            </p>
                            {source.excerpt && (
                              <p className="whitespace-pre-wrap break-words leading-relaxed">
                                {source.excerpt}
                              </p>
                            )}
                          </div>
                        </details>
                      ))}
                    </div>
                  )}
                </div>
                <div className="flex gap-1 text-slate-600">
                  {([true, false] as const).map((value) => {
                    const label = text(value ? 'helpful' : 'unhelpful')
                    const Icon = value ? ThumbsUp : ThumbsDown
                    return (
                      <button
                        key={String(value)}
                        type="button"
                        aria-pressed={turn.helpful === value}
                        aria-label={label}
                        title={label}
                        disabled={feedback.isPending}
                        onClick={() =>
                          feedback.mutate({
                            uuid: turn.interaction_uuid,
                            helpful: value,
                          })
                        }
                        className={`${iconButton} hover:bg-teal-100 aria-pressed:bg-teal-200 aria-pressed:text-teal-950`}
                      >
                        <Icon size={15} aria-hidden />
                      </button>
                    )
                  })}
                </div>
              </div>
            ))}
            {ask.isPending && (
              <>
                <div className={questionBubble}>{ask.variables}</div>
                <p
                  role="status"
                  className="flex items-center gap-2 text-sm text-teal-900"
                >
                  <LoaderCircle
                    className="size-4 motion-safe:animate-spin"
                    aria-hidden
                  />
                  {text('sending')}
                </p>
              </>
            )}
            <div ref={logEnd} />
          </div>

          <form
            onSubmit={send}
            className="shrink-0 border-t border-teal-950/10 bg-white/90 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:px-5"
          >
            {ask.isError && (
              <p role="alert" className="mb-2 text-sm text-rose-800">
                {text('ask_error')}
              </p>
            )}
            {feedback.isError && (
              <p role="alert" className="mb-2 text-sm text-rose-800">
                {text('feedback_error')}
              </p>
            )}
            <div className="mb-2 flex flex-wrap gap-1.5">
              {MODES.map(({ id, icon: Icon }) => (
                <button
                  key={id}
                  type="button"
                  aria-pressed={mode === id}
                  onClick={() => setMode(id)}
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-teal-950/15 px-2.5 text-xs font-semibold text-teal-950 hover:bg-teal-50 aria-pressed:border-teal-800 aria-pressed:bg-teal-100"
                >
                  <Icon size={14} aria-hidden />
                  {text(`mode_${id}`)}
                </button>
              ))}
            </div>
            <div className="flex items-end gap-2 rounded-xl border border-teal-950/20 bg-[#f8fbfa] p-2 focus-within:border-teal-700">
              <textarea
                ref={input}
                rows={2}
                maxLength={2000}
                aria-label={text('composer')}
                value={question}
                readOnly={ask.isPending}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder={text(`prompt_${mode}`)}
                className="min-w-0 flex-1 resize-none bg-transparent px-1 py-1 text-base leading-snug outline-none placeholder:text-slate-500 sm:text-sm"
              />
              <button
                type="submit"
                aria-label={text('send')}
                title={text('send')}
                disabled={!question.trim() || ask.isPending || loadingHistory}
                className={`${iconButton} shrink-0 bg-teal-900 text-white hover:bg-teal-700`}
              >
                <ArrowUp size={19} aria-hidden />
              </button>
            </div>
          </form>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
