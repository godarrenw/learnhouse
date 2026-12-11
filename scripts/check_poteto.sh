#!/usr/bin/env bash
# Lightweight repo check for learnhouse (sysu-sam):
# - Python (apps/api): ruff on ext modules + changed .py files, plus ext smoke pytest (or full ext suite with --full)
# - Web (apps/web): strict TypeScript typecheck (tsc --noEmit), eslint on ext/changed files, and Bun unit/guard tests
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_FULL=0
for arg in "$@"; do
  case "$arg" in
    --full) RUN_FULL=1 ;;
    -h|--help)
      echo "Usage: $0 [--full]"
      echo "  default: API ruff + ext smoke pytest, Web tsc + eslint (ext & changed) + bun tests"
      echo "  --full : run entire apps/api/src/tests/ext pytest suite as well"
      exit 0
      ;;
    *)
      echo "Unknown option: $arg" >&2
      exit 2
      ;;
  esac
done

echo "==> [1/4] Python ruff check (apps/api ext + changed .py files)"
CHANGED_API_PY=()
while IFS= read -r f; do
  [[ -n "$f" && -f "$ROOT/$f" ]] && CHANGED_API_PY+=("${f#apps/api/}")
done < <(
  cd "$ROOT" && {
    git diff --name-only HEAD -- 'apps/api/src/*.py' 'apps/api/src/**/*.py' 2>/dev/null || true
    git ls-files --others --exclude-standard -- 'apps/api/src/*.py' 'apps/api/src/**/*.py' 2>/dev/null || true
  } | sort -u
)

(
  cd "$ROOT/apps/api"
  RUFF_TARGETS=(src/routers/ext src/services/ext src/tests/ext)
  if ((${#CHANGED_API_PY[@]} > 0)); then
    RUFF_TARGETS+=("${CHANGED_API_PY[@]}")
  fi
  uv run ruff check "${RUFF_TARGETS[@]}"
)

echo ""
echo "==> [2/4] Python pytest (apps/api ext)"
(
  cd "$ROOT/apps/api"
  if ((RUN_FULL == 1)); then
    uv run pytest src/tests/ext -q
  else
    uv run pytest src/tests/ext/test_health.py src/tests/ext/test_config.py src/tests/ext/test_avatar_host.py -q
  fi
)

echo ""
echo "==> [3/4] Web TypeScript & ESLint check (apps/web)"
CHANGED_WEB_FILES=()
while IFS= read -r f; do
  [[ -n "$f" && -f "$ROOT/$f" ]] && CHANGED_WEB_FILES+=("${f#apps/web/}")
done < <(
  cd "$ROOT" && {
    git diff --name-only HEAD -- 'apps/web/*.ts' 'apps/web/*.tsx' 'apps/web/*.mjs' 'apps/web/**/*.ts' 'apps/web/**/*.tsx' 'apps/web/**/*.mjs' 2>/dev/null || true
    git ls-files --others --exclude-standard -- 'apps/web/*.ts' 'apps/web/*.tsx' 'apps/web/*.mjs' 'apps/web/**/*.ts' 'apps/web/**/*.tsx' 'apps/web/**/*.mjs' 2>/dev/null || true
  } | sort -u
)

(
  cd "$ROOT/apps/web"
  bunx tsc --noEmit
  ESLINT_TARGETS=(tests/ext)
  if ((${#CHANGED_WEB_FILES[@]} > 0)); then
    ESLINT_TARGETS+=("${CHANGED_WEB_FILES[@]}")
  fi
  bunx eslint "${ESLINT_TARGETS[@]}"
)

echo ""
echo "==> [4/4] Web Bun unit & guard tests (apps/web)"
(
  cd "$ROOT/apps/web"
  bun run test
)

echo ""
echo "check_poteto: ALL CHECKS PASSED"
