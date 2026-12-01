'use client'

import { useEffect, useEffectEvent, useRef } from 'react'

import { useLHSession } from '@components/Contexts/LHSessionContext'
import { postLearningEvent, type LearningEventInput } from '@services/ext/analytics'

const HEARTBEAT_SECONDS = 30

export default function ActivityHeartbeat({
  courseUuid,
  activityUuid,
}: {
  courseUuid: string
  activityUuid?: string
}) {
  const session = useLHSession()
  const token = session?.data?.tokens?.access_token
  const userId = session?.data?.user?.id
  const enabled = session?.status === 'authenticated' && Boolean(token)
  const viewed = useRef<string | null>(null)
  const report = useEffectEvent((course: string, event: LearningEventInput) => {
    if (token) void postLearningEvent({ courseUuid: course, token }, event).catch(() => {})
  })

  useEffect(() => {
    if (!enabled) {
      viewed.current = null
      return
    }
    if (!courseUuid) return

    const key = JSON.stringify([userId, courseUuid, activityUuid])
    let timer: ReturnType<typeof setInterval> | undefined
    const updateVisibility = () => {
      if (document.visibilityState !== 'visible') {
        clearInterval(timer)
        timer = undefined
        return
      }
      if (viewed.current !== key) {
        viewed.current = key
        report(courseUuid, { activity_uuid: activityUuid, event_type: 'view' })
      }
      timer ??= setInterval(() => {
        if (document.visibilityState === 'visible') {
          report(courseUuid, {
            activity_uuid: activityUuid,
            event_type: 'heartbeat',
            duration_seconds: HEARTBEAT_SECONDS,
          })
        }
      }, HEARTBEAT_SECONDS * 1000)
    }

    document.addEventListener('visibilitychange', updateVisibility)
    updateVisibility()
    return () => {
      document.removeEventListener('visibilitychange', updateVisibility)
      clearInterval(timer)
    }
  }, [activityUuid, courseUuid, enabled, userId])

  return null
}

export { ActivityHeartbeat }
