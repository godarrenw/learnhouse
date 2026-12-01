'use client'

import { useState } from 'react'

interface SysuBrandLogoProps {
  logoUrl?: string | null
  orgName?: string | null
  compact?: boolean
  inverted?: boolean
  className?: string
}

/**
 * 先进智造学堂统一品牌徽标：
 * 优先渲染组织自定义 Logo；未配置或图片加载失败时自动回退到内置矢量徽标，
 * 避免出现破图或上游 LearnHouse 占位 Logo。
 */
export default function SysuBrandLogo({
  logoUrl,
  orgName,
  compact = false,
  inverted = false,
  className = '',
}: SysuBrandLogoProps) {
  const [imgFailed, setImgFailed] = useState(false)
  const label = orgName?.trim() || '先进智造学堂'

  if (logoUrl && !imgFailed) {
    return (
      <img
        src={logoUrl}
        alt={label}
        onError={() => setImgFailed(true)}
        className={`h-8 w-auto max-w-[160px] rounded-md object-contain ${className}`}
      />
    )
  }

  return (
    <span
      className={`inline-flex items-center gap-2 select-none ${className}`}
      aria-label={label}
    >
      <span
        className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border text-xs font-bold tracking-tight shadow-xs ${
          inverted
            ? 'border-white/25 bg-white/15 text-white'
            : 'border-teal-900/15 bg-teal-950 text-teal-50'
        }`}
      >
        <svg
          viewBox="0 0 24 24"
          className="h-4.5 w-4.5"
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          aria-hidden="true"
        >
          <path d="M12 3L4 7.5v9L12 21l8-4.5v-9L12 3z" />
          <path d="M12 12l8-4.5" />
          <path d="M12 12v9" />
          <path d="M12 12L4 7.5" />
        </svg>
      </span>
      {!compact && (
        <span
          className={`truncate text-sm font-semibold tracking-tight ${
            inverted ? 'text-white' : 'text-slate-900'
          }`}
        >
          {label}
        </span>
      )}
    </span>
  )
}
