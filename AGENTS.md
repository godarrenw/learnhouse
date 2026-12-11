# AGENTS.md — 先进智造学堂 (`learnhouse`, branch `sysu-sam`)

Fork of LearnHouse (AGPL-3.0, based on upstream `1.3.6`) for SYSU School of Advanced Manufacturing (`learn.sysu-sam.com`). See `FEATURE_MAP.md` for route/module maps and `docs/sysu-sam/DEVELOPING.md` for full fork workflow.

## Monorepo Layout

- `apps/api/` — FastAPI backend (Python `>=3.14.7,<3.14.8`, managed by `uv`). Custom SYSU routes live under `src/routers/ext/` (registered in `src/routers/ext/__init__.py` `SUBMODULES`), services in `src/services/ext/`, tests in `src/tests/ext/`.
- `apps/web/` — Next.js 16 / React 19 frontend (`bun@1.4.0`, TypeScript `strict: true`). Custom SYSU UI lives under `components/SysuTools/`, `components/SysuStudent/`, `components/SysuCheckin/`, and `app/orgs/[orgslug]/dash/tools/`. Note: keep `apps/web/AGENTS.md` untouched (`next dev` regenerates its block).
- `apps/collab/` — Yjs/Hocuspocus realtime collaboration server.
- `apps/avatar-page/` — standalone lipsync AI avatar host templates & static build.
- `apps/e2e/` — Playwright end-to-end test suite.
- `deploy/` — Synology NAS production compose/nginx/CF scripts (manual release only; see `deploy/README.md`).

## Verification & Build Commands

```bash
./scripts/check_poteto.sh                          # fast baseline: API ruff + smoke pytest, Web tsc + eslint + bun tests
./scripts/check_poteto.sh --full                   # full API ext pytest (378+ tests) + all Web checks
cd apps/api && uv run ruff check src/routers/ext src/services/ext src/tests/ext
cd apps/api && uv run pytest src/tests/ext -q      # always use `uv run`, never bypass lockfile sync
cd apps/web && bunx tsc --noEmit && bun run test   # strict TypeScript check + Bun unit/guard tests
cd apps/web && bun run build                       # Next.js production build
```

## Non-Negotiable Boundaries

1. **Never auto-deploy to production NAS**: production runs on NAS `172.25.5.162:/volume1/docker/learnhouse` (port `8088`). Never run `deploy/deploy.sh`, `deploy/deploy-release.sh`, or `deploy/cf/*.sh` with `CONFIRM=yes` unless explicitly approved.
2. **Never connect local code to production DB/Redis**: use the local rehearsal stack `/Volumes/D/code/learnhouse-local` (port `18088`, sanitized backup data) for integration debugging.
3. **Never auto-push `sysu-sam`**: pushing to `origin/sysu-sam` triggers `.github/workflows/build-image.yml` (`linux/amd64` GHCR build). Keep changes as local git commits until explicitly approved.
4. **Keep SYSU code isolated from upstream**: place new backend endpoints under `/api/v1/ext/*` (`src/routers/ext/`) and new dashboard tools under `dash/tools/` so upstream rebases stay clean.
5. **Database migrations**: add Alembic revisions under `apps/api/migrations/` with `[sysu-sam]` message prefix; never edit production DB manually.
