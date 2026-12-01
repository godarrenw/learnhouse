#!/bin/sh
# Runs on the deployment host, independently of the SSH client.
set -eu
umask 022

TARGET=$1 ROOT=$2 STAGE=$3 COMMIT=$4 HEALTH_TIMEOUT=$5 PREFLIGHT_TIMEOUT=$6
SERVICES=${7:-} DRY_IMAGE=${8:-} DRY_FAIL_HEALTH=${9:-0}
if [ "$TARGET" = prod ]; then
  DOCKER=/usr/local/bin/docker
  DC=/usr/local/bin/docker-compose
  PROJECT=learnhouse-nas
  SUFFIX=nas
  PORT=8088
else
  DOCKER=docker
  DC=docker-compose
  PROJECT=learnhouse-reh
  SUFFIX=reh
  PORT=28088
fi
BASE=http://127.0.0.1:$PORT
APP=learnhouse-app-$SUFFIX
NGINX=learnhouse-nginx-$SUFFIX
FORWARD=learnhouse-ssr-fwd-$SUFFIX
DB=learnhouse-db-$SUFFIX
REDIS=learnhouse-redis-$SUFFIX
ROLLBACK=$STAGE/rollback
changed=0

log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
fail() { log "$*" >&2; exit 1; }

dc() {
  local config=$1 override=$2
  shift 2
  [ -z "$override" ] || set -- -f "$override" "$@"
  [ "$TARGET" != local ] || set -- -f "$config/docker-compose.rehearsal.yml" "$@"
  set -- -f "$config/docker-compose.yml" "$@"
  "$DC" --project-directory "$ROOT" --env-file "$ROOT/.env" -p "$PROJECT" "$@"
}

probe_http() {
  local body code
  body=$(curl -fsS --noproxy '*' --max-time 3 "$BASE/api/v1/orgs/slug/default" 2>/dev/null) || return 1
  printf '%s\n' "$body" | grep -Eq '"slug"[[:space:]]*:[[:space:]]*"default"' || return 1
  code=$(curl -sS --noproxy '*' --max-time 3 -o /dev/null -w '%{http_code}' "$BASE/" 2>/dev/null) || return 1
  [ "$code" = 200 ]
}

container_health() {
  "$DOCKER" inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$1"
}

wait_ready() {
  local deadline=$(( $(date +%s) + $1 ))
  while :; do
    if [ "$(container_health "$APP")" = healthy ] &&
       [ "$(container_health "$NGINX")" = healthy ] &&
       [ "$(container_health "$DB")" = healthy ] &&
       [ "$(container_health "$REDIS")" = healthy ] &&
       [ "$(container_health "$FORWARD")" = running ] && probe_http; then
      return 0
    fi
    [ "$(date +%s)" -lt "$deadline" ] || return 1
    sleep 2
  done
}

install_config() {
  local source=$1 file
  # Rename each file atomically. Keep extra/ itself stable for the nginx bind mount.
  for file in docker-compose.yml docker-compose.rehearsal.yml extra/nginx.prod.conf extra/maintenance.html; do
    if [ -f "$source/$file" ]; then
      cp "$source/$file" "$ROOT/$file.deploy-tmp" &&
        mv -f "$ROOT/$file.deploy-tmp" "$ROOT/$file" || return 1
    elif [ "$source" = "$ROLLBACK" ]; then
      rm -f "$ROOT/$file" || return 1
    fi
  done
}

reload_nginx() {
  "$DOCKER" exec "$NGINX" nginx -t || return 1
  local waited=0
  while ! "$DOCKER" exec "$NGINX" test -s /run/nginx.pid 2>/dev/null; do
    [ "$waited" -ge 15 ] && break
    sleep 1
    waited=$((waited + 1))
  done
  "$DOCKER" exec "$NGINX" nginx -s reload
}

replace_app() {
  local override=$1
  shift
  # The forwarder shares the app network namespace and must attach after the
  # replacement container exists. --no-deps also keeps Compose from starting nginx.
  dc "$ROOT" "$override" rm -sf ssr-fwd &&
    dc "$ROOT" "$override" up -d --no-deps --pull never "$@" &&
    dc "$ROOT" "$override" up -d --no-deps --pull never ssr-fwd
}

restore() {
  log "恢复发布前已通过健康检查的镜像和配置"
  install_config "$ROLLBACK" || return 1
  if [ "$app_attempted" = 1 ]; then
    replace_app "$ROLLBACK/images.yml" "$@" || return 1
    [ "$("$DOCKER" inspect -f '{{.Image}}' "$APP")" = "$OLD_APP" ] || return 1
  fi
  if [ "$("$DOCKER" inspect -f '{{.Id}}' "$NGINX" 2>/dev/null)" != "$OLD_NGINX" ]; then
    # A first-time proxy migration or an explicit proxy change may also need rollback.
    dc "$ROOT" "$ROLLBACK/images.yml" up -d --no-deps --pull never nginx || return 1
  fi
  reload_nginx && wait_ready "$HEALTH_TIMEOUT"
}

finish() {
  local status=$?
  trap - EXIT
  trap '' HUP INT TERM
  if [ "$changed" = 1 ]; then
    # shellcheck disable=SC2086
    if restore $APP_SERVICES; then
      log "ROLLED_BACK commit=${COMMIT}，旧版本已恢复"
      printf '%s ROLLED_BACK %s %s\n' "$(date '+%F %T')" "$COMMIT" "$STAGE" >> "$ROOT/deploy.log" || true
    else
      log "ROLLBACK_FAILED commit=${COMMIT}，恢复检查失败，记录位于 $STAGE"
      printf '%s ROLLBACK_FAILED %s %s\n' "$(date '+%F %T')" "$COMMIT" "$STAGE" >> "$ROOT/deploy.log" || true
    fi
    status=1
  fi
  printf '%s\n' "$status" > "$STAGE/status.tmp"
  mv -f "$STAGE/status.tmp" "$STAGE/status"
  exit "$status"
}
trap finish EXIT
trap 'exit 1' HUP INT TERM

# Use a kernel lock so a dead process cannot leave a stale lock. The file must
# stay in place so all invocations lock the same inode.
if [ "${LH_LOCAL_DEPLOY_LOCKED:-0}" != 1 ] || [ "$TARGET" = prod ]; then
  if command -v flock >/dev/null 2>&1; then
    exec 9>>"$ROOT/.deploy.lock"
    flock -n 9 || fail "已有发布在执行"
  elif [ "$TARGET" = local ] && command -v python3 >/dev/null 2>&1; then
    # macOS has no flock CLI. Hold the same OS lock across exec on rehearsal hosts.
    exec python3 -c '
import fcntl, os, sys
lock = open(sys.argv[1], "a")
try:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print("已有发布在执行", file=sys.stderr)
    target = os.path.join(sys.argv[5], "status")
    with open(target + ".tmp", "w") as status:
        status.write("1\n")
    os.replace(target + ".tmp", target)
    sys.exit(1)
os.set_inheritable(lock.fileno(), True)
os.environ["LH_LOCAL_DEPLOY_LOCKED"] = "1"
os.execvp("sh", ["sh", *sys.argv[2:]])
' "$ROOT/.deploy.lock" "$0" "$@"
  else
    fail "目标需要 flock"
  fi
fi
cd "$ROOT"
for timeout in "$HEALTH_TIMEOUT" "$PREFLIGHT_TIMEOUT"; do
  case "$timeout" in ''|*[!0-9]*) fail "健康检查超时必须是正整数" ;; esac
  [ "$timeout" -gt 0 ] || fail "健康检查超时必须大于零"
done
[ "$TARGET" != prod ] || [ "$(df -Pk "$ROOT" | awk 'END {print $4}')" -gt 5000000 ] || fail "部署磁盘空间不足"

# Always reattach the SSR forwarder with the app. nginx is reconciled first,
# while the old app is healthy, and never joins the app replacement command.
for service in $SERVICES; do
  case "$service" in learnhouse-app|ssr-fwd|nginx|db|redis) ;; *) fail "未知服务 $service" ;; esac
done
requested=" $SERVICES "
APP_SERVICES=learnhouse-app
case "$requested" in *' db '*) APP_SERVICES="$APP_SERVICES db" ;; esac
case "$requested" in *' redis '*) APP_SERVICES="$APP_SERVICES redis" ;; esac
SERVICES="$APP_SERVICES ssr-fwd"
app_attempted=0

log "检查现有服务 $COMMIT"
wait_ready "$PREFLIGHT_TIMEOUT" || fail "现有服务未通过健康检查"
OLD_APP=$("$DOCKER" inspect -f '{{.Image}}' "$APP")
OLD_NGINX=$("$DOCKER" inspect -f '{{.Id}}' "$NGINX")
mkdir -m 755 "$ROLLBACK"
cp "$ROOT/docker-compose.yml" "$ROLLBACK/"
[ "$TARGET" != local ] || cp "$ROOT/docker-compose.rehearsal.yml" "$ROLLBACK/"
cp -R "$ROOT/extra" "$ROLLBACK/extra"

# Pin running image IDs before pulling even if a registry tag was reused.
printf 'services:\n' > "$ROLLBACK/images.yml"
for service in $SERVICES nginx; do
  container=learnhouse-$service-$SUFFIX
  [ "$service" != learnhouse-app ] || container=$APP
  id=$("$DOCKER" inspect -f '{{.Image}}' "$container")
  image="learnhouse-rollback/$PROJECT-$service:previous"
  "$DOCKER" tag "$id" "$image"
  printf '  %s:\n    image: %s\n' "$service" "$image" >> "$ROLLBACK/images.yml"
done

candidate=
if [ -n "$DRY_IMAGE" ]; then
  [ "$TARGET" = local ] || fail "DRY_IMAGE 只用于演练"
  case "$DRY_IMAGE" in *[!a-zA-Z0-9._/@:-]*) fail "DRY_IMAGE 无效" ;; esac
  candidate=$STAGE/rehearsal-image.yml
  printf 'services:\n  learnhouse-app:\n    image: %s\n' "$DRY_IMAGE" > "$candidate"
fi

dc "$STAGE" "$candidate" config -q
if [ "$TARGET" = prod ]; then
  log "拉取应用和所选依赖镜像，旧应用仍在服务"
  # Reuse the running proxy image when it still matches the declared reference.
  # Ordinary app releases should never pull a floating nginx tag or replace the proxy.
  dc "$STAGE" "$candidate" pull $SERVICES
fi

# Compose also emits the images of dependent services for config --images.
# Select by service name from the normalized config without printing env values.
service_image() {
  local config
  config=$(dc "$STAGE" "$candidate" config "$1") || return 1
  printf '%s\n' "$config" | awk -v service="$1:" '
    /^  [^ ]/ { selected = ($1 == service) }
    selected && /^    image: / { print $2; exit }
  '
}

APP_IMAGE=$(service_image learnhouse-app)
NGINX_IMAGE=$(service_image nginx)
[ -n "$APP_IMAGE" ] && [ -n "$NGINX_IMAGE" ] || fail "待发布配置缺少镜像"
NEW_APP=$("$DOCKER" image inspect -f '{{.Id}}' "$APP_IMAGE")
if ! "$DOCKER" image inspect "$NGINX_IMAGE" >/dev/null 2>&1; then
  [ "$TARGET" = prod ] || fail "演练机缺少 $NGINX_IMAGE"
  dc "$STAGE" "$candidate" pull nginx
fi

log "离线验证 $APP_IMAGE 的入口、健康探针和五项镜像补丁"
"$DOCKER" run --rm --network none --entrypoint sh "$NEW_APP" -ec '
  command -v curl >/dev/null
  test -x /app/start.sh
  test -s /app/web/server.js
  test -s /app/web/.next/BUILD_ID
  grep -q "PATCH(nas)" /app/api/src/services/ai/courseplanning.py
  grep -q "images/generations" /app/api/src/services/ai/image/generator.py
  grep -q "登录先进智造学堂" /app/api/src/services/auth/magic_login.py
  grep -rq "先进智造学堂" /app/web/.next/static/chunks
  grep -rl assignment-course-structure /app/web/.next/static/chunks | (
    while IFS= read -r file; do
      if grep -q getCourseMetadata "$file"; then exit 0; fi
    done
    exit 1
  )
' || fail "镜像文件或补丁检查失败，现网应用仍在服务"
# Validate maintenance assets and nginx syntax with the staged files.
test -s "$STAGE/extra/maintenance.html"
"$DOCKER" run --rm --network none --entrypoint nginx   -v "$STAGE/extra:/etc/nginx/conf.d:ro" "$NGINX_IMAGE" -t

log "备份数据库、Redis 和发布前配置"
LH_DOCKER=$DOCKER LH_DIR=$ROOT LH_DB_CONTAINER=$DB LH_REDIS_CONTAINER=$REDIS sh "$STAGE/backup.sh"

changed=1
install_config "$STAGE"
log "加载边缘代理配置，旧应用继续服务"
dc "$ROOT" "$candidate" up -d --no-deps --pull never nginx
reload_nginx
edge_deadline=$(( $(date +%s) + HEALTH_TIMEOUT ))
until curl -fsS --noproxy '*' --max-time 3 "$BASE/_learnhouse_edge_ready" >/dev/null && probe_http; do
  [ "$(date +%s)" -lt "$edge_deadline" ] || fail "边缘代理切换后无法访问旧应用"
  sleep 2
done

log "切换应用到 $APP_IMAGE"
app_attempted=1
if [ "$TARGET" = local ] && [ "$DRY_FAIL_HEALTH" = 1 ]; then
  # Exercise an actual replacement even if the rehearsal tag was already running.
  # shellcheck disable=SC2086
  replace_app "$candidate" --force-recreate $APP_SERVICES
else
  # shellcheck disable=SC2086
  replace_app "$candidate" $APP_SERVICES
fi
[ "$("$DOCKER" inspect -f '{{.Image}}' "$APP")" = "$NEW_APP" ] || fail "运行中的镜像与已预检镜像不一致"
if [ "$TARGET" = local ] && [ "$DRY_FAIL_HEALTH" = 1 ]; then
  fail "演练：模拟切换后健康检查失败"
fi
wait_ready "$HEALTH_TIMEOUT" || fail "新版本未通过网页、API 或容器健康检查"
changed=0
printf '%s OK %s %s %s\n' "$(date '+%F %T')" "$COMMIT" "$NEW_APP" "$STAGE" >> "$ROOT/deploy.log"
log "发布成功，网页、API 和容器检查通过"
