import { useTranslation } from 'react-i18next'
import en from '@/locales/ext/cases.en.json'
import zh from '@/locales/ext/cases.zh.json'
import { caseIndustries } from '@services/ext/cases'

export type CaseLabels = typeof en

export function useCaseLabels(): CaseLabels {
  const { i18n } = useTranslation()
  return (i18n.language || i18n.resolvedLanguage || '').toLowerCase().startsWith('zh') ? zh : en
}

export function industryLabel(industry: string, labels: CaseLabels) {
  return caseIndustries.find((value) => value === industry)
    ? labels.industries[industry as keyof CaseLabels['industries']]
    : industry
}
