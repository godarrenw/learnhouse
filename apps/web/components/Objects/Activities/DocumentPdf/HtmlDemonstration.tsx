/* --- SYSU-SAM --- */
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowLeftRight, ExternalLink, Maximize, Minimize, RotateCcw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { getAPIUrl } from '@services/config/config'
import type { ActivityDocument } from './documents'

const copy = {
  en: {
    toolbar: 'Interactive demonstration controls',
    height: 'Preview height',
    standard: 'Standard (720px)',
    wide: 'Widescreen (85vh)',
    adaptive: 'Adaptive',
    expand: 'Full screen',
    exit: 'Exit full screen',
    reset: 'Reload',
    open: 'Open in new tab',
    scripts: 'Enable interaction',
    swipe: 'Swipe sideways to see any content beyond the edge.',
    tabs: 'Interactive demonstrations',
  },
  zh: {
    toolbar: '交互演示工具栏',
    height: '演示高度',
    standard: '标准（720px）',
    wide: '宽屏（85vh）',
    adaptive: '自适应',
    expand: '全屏',
    exit: '退出全屏',
    reset: '重新加载',
    open: '在新标签页打开',
    scripts: '启用交互',
    swipe: '内容超出屏幕时，可左右滑动查看。',
    tabs: '交互演示列表',
  },
}

function useDemoCopy() {
  const { i18n } = useTranslation()
  return (i18n.resolvedLanguage ?? i18n.language ?? '').startsWith('zh') ? copy.zh : copy.en
}

const control = 'inline-flex min-h-11 shrink-0 items-center justify-center gap-1.5 rounded-lg px-3 text-sm font-medium hover:bg-zinc-200 focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-600'
const frameHeights = {
  standard: 'h-[720px]',
  wide: 'h-[85vh]',
  adaptive: 'h-[clamp(22rem,calc(100dvh-10rem),60rem)]',
}

export function HtmlDemoPills({ documents, filename, select }: {
  documents: ActivityDocument[]
  filename: string
  select: (_filename: string) => void
}) {
  const labels = useDemoCopy()
  if (documents.length < 2) return null
  return (
    <div role="group" aria-label={labels.tabs} className="flex min-w-0 gap-2 overflow-x-auto overscroll-x-contain px-3 py-2">
      {documents.map((item) => (
        <button
          key={item.filename}
          type="button"
          aria-pressed={filename === item.filename}
          onClick={() => select(item.filename)}
          className={`${control} max-w-full border ${filename === item.filename
            ? 'border-teal-700 bg-teal-700 text-white hover:bg-teal-800'
            : 'border-zinc-200 bg-white text-zinc-800'}`}
        >
          <span className="truncate" title={item.name}>{item.name}</span>
        </button>
      ))}
    </div>
  )
}

export default function HtmlDemonstration({
  activityUuid, item, interactive, toggleInteraction, tabs, fitParent = false,
}: {
  activityUuid: string
  item: ActivityDocument
  interactive: boolean
  toggleInteraction: () => void
  tabs: ReactNode
  fitParent?: boolean
}) {
  const labels = useDemoCopy()
  const surface = useRef<HTMLDivElement>(null)
  const [preset, setPreset] = useState<keyof typeof frameHeights>('adaptive')
  const [reload, setReload] = useState(0)
  const [nativeFullscreen, setNativeFullscreen] = useState(false)
  const [overlay, setOverlay] = useState(false)
  const expanded = nativeFullscreen || overlay

  useEffect(() => {
    const sync = () => setNativeFullscreen(document.fullscreenElement === surface.current)
    document.addEventListener('fullscreenchange', sync)
    return () => document.removeEventListener('fullscreenchange', sync)
  }, [])

  useEffect(() => {
    if (!overlay) return
    const panel = surface.current
    const previous = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    // A top-layer popover keeps the same iframe above clipped dashboard blocks.
    if (panel?.showPopover) {
      panel.setAttribute('popover', 'manual')
      try {
        panel.showPopover()
      } catch {
        panel.removeAttribute('popover')
      }
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOverlay(false)
    }
    document.addEventListener('keydown', onKey)
    return () => {
      panel?.removeAttribute('popover')
      document.body.style.overflow = previous
      document.removeEventListener('keydown', onKey)
    }
  }, [overlay])

  async function toggleFullscreen() {
    if (overlay) {
      setOverlay(false)
      return
    }
    if (nativeFullscreen) {
      await document.exitFullscreen()
      return
    }
    if (surface.current?.requestFullscreen) {
      try {
        await surface.current.requestFullscreen()
        return
      } catch {
        // Embedded views and some mobile browsers disallow native fullscreen.
      }
    }
    setOverlay(true)
  }

  const src = `${getAPIUrl()}activities/${encodeURIComponent(activityUuid)}/document-html?document=${encodeURIComponent(item.filename)}&interactive=${interactive}`
  const fit = preset === 'adaptive' && fitParent
  return (
    <div
      ref={surface}
      className={`flex min-w-0 flex-col overflow-hidden border border-zinc-200 bg-zinc-50 ${overlay
        ? 'fixed inset-0 z-[1000] m-0 h-[100dvh] max-h-none w-auto max-w-none'
        : expanded || fit ? 'h-full' : 'rounded-lg'}`}
    >
      <div role="group" aria-label={labels.toolbar} className="flex shrink-0 flex-wrap items-center gap-x-2 gap-y-1 border-b border-zinc-200 px-2 py-1.5 text-zinc-800 sm:px-3">
        <button type="button" aria-pressed={interactive} onClick={toggleInteraction}
          className={`${control} ${interactive ? 'bg-teal-100 text-teal-900 hover:bg-teal-200' : 'bg-white'}`}>
          {labels.scripts}
        </button>
        <label className="flex items-center">
          <span className="sr-only">{labels.height}</span>
          <select
            className="min-h-11 rounded-lg border border-zinc-200 bg-white px-2 text-sm"
            value={preset}
            onChange={(event) => setPreset(event.target.value as keyof typeof frameHeights)}
            disabled={expanded}
          >
            {Object.keys(frameHeights).map((height) => (
              <option key={height} value={height}>{labels[height as keyof typeof frameHeights]}</option>
            ))}
          </select>
        </label>
        <button type="button" className={control} onClick={() => setReload((value) => value + 1)}>
          <RotateCcw size={16} aria-hidden="true" /> {labels.reset}
        </button>
        <a className={control} href={src} target="_blank" rel="noopener noreferrer">
          <ExternalLink size={16} aria-hidden="true" /> {labels.open}
        </a>
        <button type="button" className={`${control} bg-zinc-100 sm:ms-auto`} onClick={toggleFullscreen}>
          {expanded ? <Minimize size={16} aria-hidden="true" /> : <Maximize size={16} aria-hidden="true" />}
          {expanded ? labels.exit : labels.expand}
        </button>
      </div>
      {tabs}
      <p className="flex shrink-0 items-center gap-1.5 px-3 py-2 text-xs text-zinc-600 sm:hidden">
        <ArrowLeftRight size={14} aria-hidden="true" /> {labels.swipe}
      </p>
      <iframe
        key={`${item.filename}:${interactive}:${reload}`}
        className={`block w-full border-0 bg-white ${expanded || fit ? 'min-h-0 flex-1' : frameHeights[preset]}`}
        src={src}
        title={item.name}
        sandbox={interactive ? 'allow-scripts' : ''}
        referrerPolicy="no-referrer"
      />
    </div>
  )
}
/* --- SYSU-SAM END --- */
