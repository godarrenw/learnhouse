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
          viewBox="15.35 -40 498.23 498.23"
          className="h-5 w-5"
          fill="currentColor"
          fillRule="evenodd"
          aria-hidden="true"
        >
          <path d="M 202.77 328.04 L 155.13 355.51 M 155.12 355.51 L 81.87 314.31 L 81.87 105.01 L 264.46 0 L 264.46 0 L 447.04 105.01 L 447.04 315.16 L 373.79 357.21 L 323.6 328.04 L 323.6 384.09 L 264.46 418.23 L 202.77 384.09 L 202.77 328.04 M 263.33 138.42 L 202.87 173.95 L 202.87 230.28 L 263.33 264.96 L 323.79 230.28 L 323.79 173.95 L 263.33 138.42 L 263.33 138.42 Z M 203.12 311.45 L 203.12 266.81 L 264.45 301.78 L 323.75 266.95 L 323.75 311.84 L 373.59 340.8 L 373.59 146.36 L 264.45 82.09 L 155.32 145.13 L 155.32 339.38 M 155.33 339.37 L 203.12 311.45" />
          <rect
            x="143.55"
            y="314.38"
            width="73.59"
            height="19.84"
            transform="matrix(0.864099,-0.503322,0.503322,0.864099,-138.72,134.84)"
          />
          <rect
            x="312.12"
            y="315.38"
            width="73.59"
            height="19.84"
            transform="matrix(-0.864099,-0.503322,0.503322,-0.864099,486.67,782.01)"
          />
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
