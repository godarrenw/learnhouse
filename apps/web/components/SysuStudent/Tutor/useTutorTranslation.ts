import { useTranslation } from 'react-i18next'
import en from '@/locales/ext/tutor.en.json'
import zh from '@/locales/ext/tutor.zh.json'

export function useTutorTranslation() {
  const { t, i18n } = useTranslation()
  const language = (i18n.language || i18n.resolvedLanguage || '').toLowerCase().startsWith('zh') ? 'zh' : 'en'
  const bundle = language === 'zh' ? zh : en
  return {
    language,
    text: (key: keyof typeof en, values?: Record<string, number>) =>
      t(`ext.tools.tutor.${key}`, { defaultValue: bundle[key], ...values }),
  } as const
}
