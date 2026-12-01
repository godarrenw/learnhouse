import { useTranslation } from 'react-i18next'
import english from '@/locales/ext/knowledge.en.json'
import chinese from '@/locales/ext/knowledge.zh.json'
import { type TagType } from '@services/ext/knowledge'

export type KnowledgeText = (_key: keyof typeof english, _values?: Record<string, number>) => string

export function useKnowledgeText(): KnowledgeText {
  const { t, i18n } = useTranslation()
  const messages = i18n.language?.toLowerCase().startsWith('zh') ? chinese : english
  return (key, values) => t(`ext.tools.knowledge.${key}`, { defaultValue: messages[key], ...values })
}

export const buttonStyle = 'inline-flex min-h-9 items-center justify-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-50'
export const activeButtonStyle = 'border-teal-700 bg-teal-50 text-teal-800 hover:bg-teal-100'
export const inputStyle = 'min-h-9 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-900'
export const tagLabels = { chapter: 'chapterTags', knowledge: 'knowledgeTags', case: 'caseTags' } satisfies Record<TagType, keyof typeof english>
