"""Assignment rows shared by dashboard metrics and Feishu exports."""

from dataclasses import dataclass

from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.db.courses.assignments import (
    Assignment,
    AssignmentTask,
    AssignmentUserSubmission,
)
from src.db.courses.courses import Course
from src.db.trail_runs import TrailRun
from src.db.usergroup_resources import UserGroupResource
from src.db.usergroup_user import UserGroupUser
from src.db.usergroups import UserGroup
from src.db.users import User
from src.services.courses.activities.assignments import compute_assignment_grade
from src.services.ext.learning.common import NOT_SUBMITTED_STATUSES, due_cutoff, to_iso
from src.services.ext.learning.gradebook import _cell_status


Submissions = dict[tuple[int, int], AssignmentUserSubmission]


@dataclass
class CourseAssignmentData:
    assignments: list[Assignment]
    submissions: Submissions
    max_scores: dict[int, int]
    students: dict[int, User]


async def _course_students(
    db: AsyncSession, course: Course, submissions: Submissions
) -> dict[int, User]:
    group_members = (
        select(UserGroupUser.user_id)
        .join(UserGroup, UserGroupUser.usergroup_id == UserGroup.id)
        .join(UserGroupResource, UserGroupResource.usergroup_id == UserGroup.id)
        .where(
            UserGroup.org_id == course.org_id,
            UserGroupUser.org_id == course.org_id,
            UserGroupResource.org_id == course.org_id,
            UserGroupResource.resource_uuid == course.course_uuid,
        )
    )
    trail_users = select(TrailRun.user_id).where(
        TrailRun.org_id == course.org_id, TrailRun.course_id == course.id
    )
    submitted_ids = {
        sub.user_id
        for sub in submissions.values()
        if sub.submission_status not in NOT_SUBMITTED_STATUSES
    }
    statement = (
        select(User)
        .where(
            User.id.in_(group_members.union(trail_users)) | User.id.in_(submitted_ids)
        )
        .order_by(User.id)
    )
    return {user.id: user for user in (await db.exec(statement)).all()}


async def assignment_data(db: AsyncSession, course: Course) -> CourseAssignmentData:
    assignments = (
        await db.exec(
            select(Assignment)
            .where(
                Assignment.course_id == course.id,
                Assignment.org_id == course.org_id,
                Assignment.published.is_(True),
            )
            .order_by(Assignment.id)
        )
    ).all()
    if not assignments:
        return CourseAssignmentData([], {}, {}, await _course_students(db, course, {}))

    assignment_ids = [assignment.id for assignment in assignments]
    totals = dict(
        (
            await db.exec(
                select(
                    AssignmentTask.assignment_id,
                    func.sum(AssignmentTask.max_grade_value),
                )
                .where(AssignmentTask.assignment_id.in_(assignment_ids))
                .group_by(AssignmentTask.assignment_id)
            )
        ).all()
    )
    submissions = (
        await db.exec(
            select(AssignmentUserSubmission)
            .where(AssignmentUserSubmission.assignment_id.in_(assignment_ids))
            .order_by(
                AssignmentUserSubmission.attempt_number,
                AssignmentUserSubmission.creation_date,
                AssignmentUserSubmission.id,
            )
        )
    ).all()
    latest = {(sub.assignment_id, sub.user_id): sub for sub in submissions}
    return CourseAssignmentData(
        list(assignments), latest, totals, await _course_students(db, course, latest)
    )


def assignment_cell(
    assignment: Assignment, submission: AssignmentUserSubmission | None, max_grade: int
) -> dict:
    status, _, _ = _cell_status(submission, due_cutoff(assignment.due_date))
    grade = None
    if submission and status.startswith("graded") and not assignment.ungraded:
        grade = compute_assignment_grade(
            submission.grade or 0,
            max_grade,
            assignment.grading_type,
            submission.overall_feedback,
            assignment.pass_threshold_percentage,
        )
    return {
        "status": status,
        "score": grade["grade"] if grade else None,
        "max_score": max_grade if not assignment.ungraded else None,
        "score_percent": grade["percentage"] if grade else None,
        "submitted_at": (
            to_iso(submission.creation_date)
            if submission and status != "not_submitted"
            else None
        ),
    }
