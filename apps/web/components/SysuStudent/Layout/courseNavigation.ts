interface CourseActivity {
  id: number
  activity_uuid: string
  name: string
  published?: boolean
  is_locked?: boolean
}

interface CourseChapter {
  chapter_uuid: string
  name: string
  is_locked?: boolean
  activities?: CourseActivity[]
}

interface Trail {
  runs?: {
    course?: { course_uuid?: string }
    steps?: { activity_id: number; complete: boolean }[]
  }[]
}

export function findCourseRun(trail: Trail | undefined, courseUuid: string) {
  const cleanUuid = courseUuid.replace(/^course_/, '')
  return trail?.runs?.find(({ course }) => course?.course_uuid?.replace(/^course_/, '') === cleanUuid)
}

export function buildCourseNavigation(
  chapters: CourseChapter[] | undefined,
  courseUuid: string,
  courseHref: string,
  trail: Trail | undefined,
) {
  const run = findCourseRun(trail, courseUuid)
  const completedIds = new Set(run?.steps?.filter(step => step.complete).map(step => step.activity_id))
  return (chapters ?? []).map(chapter => ({
    id: chapter.chapter_uuid,
    name: chapter.name,
    activities: (chapter.activities ?? []).filter(activity => activity.published !== false).map(activity => {
      const id = activity.activity_uuid.replace(/^activity_/, '')
      return {
        id,
        name: activity.name,
        href: chapter.is_locked || activity.is_locked ? undefined : `${courseHref}/activity/${id}`,
        complete: completedIds.has(activity.id),
      }
    }),
  }))
}

export type CourseNavigationChapter = ReturnType<typeof buildCourseNavigation>[number]
export type CourseNavigationActivity = CourseNavigationChapter['activities'][number]
