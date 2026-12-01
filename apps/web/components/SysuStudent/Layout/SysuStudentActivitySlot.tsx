'use client'

import type { ComponentType } from 'react'
import StudentTutorDrawer from '@components/SysuStudent/Tutor/StudentTutorDrawer'
import ActivityHeartbeat from '@components/SysuStudent/Analytics/ActivityHeartbeat'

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
  if (Component) {
    return <Component {...context} />
  }
  return (
    <>
      <ActivityHeartbeat courseUuid={context.courseUuid} activityUuid={context.activityUuid} />
      <StudentTutorDrawer
        courseUuid={context.courseUuid}
        activityUuid={context.activityUuid}
        courseName={context.courseName}
      />
    </>
  )
}
