import type { ComponentType } from 'react'

export interface SysuStudentActivityContext {
  orgSlug: string
  courseUuid: string
  courseName: string
  activityUuid: string
}

export function SysuStudentActivitySlot({
  component: Component,
  ...context
}: SysuStudentActivityContext & { component?: ComponentType<SysuStudentActivityContext> }) {
  return Component ? <Component {...context} /> : null
}
