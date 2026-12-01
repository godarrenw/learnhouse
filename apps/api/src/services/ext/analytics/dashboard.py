"""Live course metrics from learning events and existing teaching records."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from itertools import chain

from sqlalchemy import case, func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.communities.communities import Community
from src.db.communities.discussion_comments import DiscussionComment
from src.db.communities.discussions import Discussion
from src.db.courses.activities import Activity
from src.db.courses.courses import Course
from src.db.ext.analytics import LearningEvent
from src.db.trail_steps import TrailStep
from src.services.ext.analytics.assignments import (
    CourseAssignmentData,
    assignment_cell,
    assignment_data,
)
from src.services.ext.learning.common import (
    display_name,
    due_cutoff,
)


def unanswered_discussions(course: Course):
    has_reply = (
        select(DiscussionComment.id)
        .where(
            DiscussionComment.discussion_id == Discussion.id,
            DiscussionComment.author_id != Discussion.author_id,
        )
        .exists()
    )
    return (
        select(Discussion)
        .join(Community, Discussion.community_id == Community.id)
        .where(
            Community.course_id == course.id,
            Community.org_id == course.org_id,
            Discussion.org_id == course.org_id,
            ~has_reply,
        )
    )


def summarize_assignments(assignments, submissions, totals, student_count, now):
    by_assignment = defaultdict(list)
    for (assignment_id, _), submission in submissions.items():
        by_assignment[assignment_id].append(submission)

    overdue_completed = Counter()
    overdue_total = 0
    health = []
    for assignment in assignments:
        deadline = due_cutoff(assignment.due_date)
        overdue = deadline is not None and deadline <= now.replace(tzinfo=None)
        overdue_total += int(overdue)
        submitted = pending = 0
        scores = []
        percentages = []
        for submission in by_assignment[assignment.id]:
            cell = assignment_cell(assignment, submission, totals.get(assignment.id, 0))
            if cell["status"] == "not_submitted":
                continue
            submitted += 1
            if overdue:
                overdue_completed[submission.user_id] += 1
            if cell["score"] is not None:
                scores.append(cell["score"])
                percentages.append(cell["score_percent"])
            elif not assignment.ungraded and cell["status"].startswith("submitted"):
                pending += 1
        health.append(
            {
                "assignment_uuid": assignment.assignment_uuid,
                "title": assignment.title,
                "submitted_count": submitted,
                "submission_rate": rate(submitted, student_count),
                "average_score": round(sum(scores) / len(scores), 2)
                if scores
                else None,
                "average_score_percent": round(sum(percentages) / len(percentages), 2)
                if percentages
                else None,
                "pending_grading_count": pending,
            }
        )
    return health, overdue_total, overdue_completed


def rate(numerator: int, denominator: int) -> float | None:
    return round(100 * numerator / denominator, 1) if denominator else None


async def build_dashboard(
    db: AsyncSession,
    course: Course,
    days: int,
    *,
    assignment_snapshot: CourseAssignmentData | None = None,
) -> dict:
    now = datetime.now(timezone.utc)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(
        days=days - 1
    )
    course_filter = (
        LearningEvent.course_id == course.id,
        LearningEvent.org_id == course.org_id,
    )
    recent_filter = (
        *course_filter,
        LearningEvent.created_at >= start.isoformat(timespec="microseconds"),
    )
    day = func.substr(LearningEvent.created_at, 1, 10)

    trend_rows = (
        await db.exec(
            select(day, func.count(func.distinct(LearningEvent.user_id)))
            .where(*recent_filter)
            .group_by(day)
        )
    ).all()
    daily_counts = dict(trend_rows)
    daily = []
    for offset in range(days):
        date = (start + timedelta(days=offset)).date().isoformat()
        daily.append({"date": date, "active_students": daily_counts.get(date, 0)})

    active = set(
        (
            await db.exec(
                select(LearningEvent.user_id).where(*recent_filter).distinct()
            )
        ).all()
    )
    activity_rows = (
        await db.exec(
            select(
                LearningEvent.activity_id,
                func.count(
                    func.distinct(
                        case(
                            (LearningEvent.event_type == "view", LearningEvent.user_id)
                        )
                    )
                ),
                func.count(
                    func.distinct(
                        case(
                            (
                                LearningEvent.event_type.in_(("view", "heartbeat")),
                                LearningEvent.user_id,
                            )
                        )
                    )
                ),
                func.sum(LearningEvent.duration_seconds),
            )
            .where(*recent_filter)
            .group_by(LearningEvent.activity_id)
        )
    ).all()
    engagement = {
        activity_id: (views, readers, seconds)
        for activity_id, views, readers, seconds in activity_rows
    }

    activities = (
        await db.exec(
            select(Activity)
            .where(
                Activity.course_id == course.id,
                Activity.org_id == course.org_id,
                Activity.published.is_(True),
            )
            .order_by(Activity.id)
        )
    ).all()
    activity_ids = {activity.id for activity in activities}
    historical = (
        await db.exec(
            select(TrailStep.activity_id, TrailStep.user_id)
            .where(
                TrailStep.course_id == course.id,
                TrailStep.org_id == course.org_id,
                TrailStep.complete.is_(True),
            )
            .distinct()
        )
    ).all()
    recorded = (
        await db.exec(
            select(LearningEvent.activity_id, LearningEvent.user_id)
            .where(*course_filter, LearningEvent.event_type == "complete")
            .distinct()
        )
    ).all()
    completions = defaultdict(set)
    for activity_id, user_id in chain(historical, recorded):
        if activity_id in activity_ids:
            completions[activity_id].add(user_id)

    snapshot = assignment_snapshot or await assignment_data(db, course)
    students = snapshot.students
    health, overdue_total, overdue_completed = summarize_assignments(
        snapshot.assignments,
        snapshot.submissions,
        snapshot.max_scores,
        len(students),
        now,
    )
    risks = []
    for user_id, student in students.items():
        missing = overdue_total - overdue_completed[user_id]
        inactive = user_id not in active
        if inactive or missing >= 2:
            risks.append(
                {
                    "user_uuid": student.user_uuid,
                    "name": display_name(student),
                    "inactive": inactive,
                    "missing_assignments": missing,
                }
            )
    risks.sort(
        key=lambda row: (-row["missing_assignments"], not row["inactive"], row["name"])
    )

    activity_metrics = []
    for activity in activities:
        views, readers, seconds = engagement.get(activity.id, (0, 0, 0))
        activity_metrics.append(
            {
                "activity_uuid": activity.activity_uuid,
                "name": activity.name,
                "viewers": views,
                "average_duration_seconds": round(seconds / readers)
                if readers
                else None,
                "completed_students": len(completions[activity.id]),
            }
        )
    unresolved = (
        await db.exec(
            select(func.count()).select_from(unanswered_discussions(course).subquery())
        )
    ).one()
    return {
        "course_uuid": course.course_uuid,
        "days": days,
        "kpis": {
            "enrolled_students": len(students),
            "active_students": len(active),
            "total_learning_seconds": sum(row[3] for row in activity_rows),
            "average_completion_rate": rate(
                sum(
                    len(users.intersection(students)) for users in completions.values()
                ),
                len(students) * len(activities),
            ),
            "assignment_submission_rate": rate(
                sum(row["submitted_count"] for row in health),
                len(students) * len(snapshot.assignments),
            ),
            "unanswered_discussions": unresolved,
        },
        "daily_active": daily,
        "activities": activity_metrics,
        "assignments": health,
        "at_risk_students": risks,
    }
