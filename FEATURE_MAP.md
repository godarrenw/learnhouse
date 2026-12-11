# FEATURE_MAP.md — 先进智造学堂 (`learnhouse`)

Maps core teacher, student, and platform flows on branch `sysu-sam` to frontend routes, backend routers/services, and verification commands.

## Core Flows & Module Map

| Feature / Flow | Web Routes & UI Modules (`apps/web/`) | API Routers & Services (`apps/api/src/`) | Verification Commands |
| --- | --- | --- | --- |
| Courses, Chapters & Content Editor | `app/orgs/[orgslug]/(withmenu)/course/[courseuuid]/`, `app/orgs/[orgslug]/dash/courses/`, `app/editor/course/[courseid]/`, `components/Objects/Editor/Extensions/SysuBilibiliPaste/` | `routers/courses/`, `routers/content_files.py`, `routers/local_content.py`, `routers/ext/content_tools.py`, `services/ext/content_tools/` | `cd apps/api && uv run pytest src/tests/ext/test_content_tools.py -q`<br>`cd apps/web && bun test tests/ext/content-tools-paste.test.mjs` |
| Git Course Sync | `components/SysuTools/tools/CourseSync/`, `app/orgs/[orgslug]/dash/tools/[tool]/` | `routers/ext/course_sync.py`, `services/ext/course_sync/` | `cd apps/api && uv run pytest src/tests/ext/test_course_sync.py -q` |
| Assignments, Grading & Resubmission | `app/orgs/[orgslug]/dash/assignments/`, `components/SysuTools/tools/assign/`, `components/Contexts/Assignments/` | `routers/courses/` (assignments), `routers/ext/assign_tools.py`, `services/ext/assign_tools/` | `cd apps/api && uv run pytest src/tests/ext/test_assign_tools.py -q` |
| Assignment Attachments | `app/orgs/[orgslug]/dash/assignments/`, `components/SysuTools/tools/assign/` | `routers/ext/assign_attachments.py`, `services/ext/assign_attachments/` | `cd apps/api && uv run pytest src/tests/ext/test_assign_attachments.py src/tests/ext/test_assign_attachments_http.py -q` |
| Classroom Check-in | `app/orgs/[orgslug]/(withmenu)/checkin/[session]/`, `app/orgs/[orgslug]/dash/tools/checkin/`, `components/SysuCheckin/`, `components/SysuTools/tools/checkin/` | `routers/ext/checkin.py`, `services/ext/checkin/` | `cd apps/api && uv run pytest src/tests/ext/test_checkin.py -q` |
| Learning Dashboard, Trail & Analytics | `app/orgs/[orgslug]/(withmenu)/trail/`, `app/orgs/[orgslug]/dash/analytics/`, `app/orgs/[orgslug]/dash/users/analytics/`, `components/SysuTools/tools/{learning,Analytics}/`, `components/SysuStudent/Analytics/` | `routers/trail.py`, `routers/analytics.py`, `routers/ext/learning.py`, `routers/ext/analytics.py`, `services/ext/{learning,analytics}/` | `cd apps/api && uv run pytest src/tests/ext/test_learning.py src/tests/ext/test_analytics.py -q` |
| AI Tutor & Course Copilot | `app/orgs/[orgslug]/(withmenu)/copilot/`, `components/SysuStudent/Tutor/`, `components/SysuTools/tools/Tutor/`, `components/Contexts/AI/` | `routers/ai/`, `routers/ext/tutor.py`, `services/ext/tutor/` | `cd apps/api && uv run pytest src/tests/ext/test_tutor.py -q` |
| Knowledge Graph & Teaching Cases | `components/SysuStudent/KnowledgeGraph/`, `components/SysuStudent/Cases/`, `components/SysuTools/tools/{Knowledge,Cases}/` | `routers/ext/knowledge.py`, `routers/ext/cases.py`, `services/ext/{knowledge,cases}/` | `cd apps/api && uv run pytest src/tests/ext/test_knowledge.py src/tests/ext/test_cases.py -q` |
| Lipsync Avatar Host | `apps/avatar-page/` (`avatar.template.html`, `build_avatar.py`, `check_page.py`), `components/SysuTools/shared/extConfig.ts` | `routers/ext/avatar_host.py` | `cd apps/api && uv run pytest src/tests/ext/test_avatar_host.py -q` |
| Media Streaming & Signed URLs | `app/api/v1/[...path]/`, `app/api/scorm/[...path]/`, `tests/video-source.test.mjs` | `routers/stream.py`, `routers/ext/media_sign.py`, `services/ext/media_sign/` | `cd apps/api && uv run pytest src/tests/ext/test_media_sign.py -q`<br>`cd apps/web && bun test tests/video-source.test.mjs` |
| Auth, Orgs, Communities, Boards & Playgrounds | `app/auth/`, `app/orgs/[orgslug]/(withmenu)/{communities,boards,playgrounds,podcasts,library}/`, `apps/collab/` | `routers/{auth,mfa,orgs,roles,usergroups,communities,boards,playgrounds,podcasts}.py` | `cd apps/web && bun run test` |

## Repo-Wide Verification Commands

```bash
# Fast baseline check (API ruff + ext smoke pytest, Web tsc + eslint + bun tests)
./scripts/check_poteto.sh

# Full SYSU ext verification (includes all 378+ API ext tests)
./scripts/check_poteto.sh --full

# End-to-end browser verification against local rehearsal stack (port 18088)
# Never run against production NAS!
cd apps/e2e && bunx playwright test
```
