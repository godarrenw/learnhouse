#!/usr/bin/env bash
# Submit a deployment to the NAS or local rehearsal. See UPGRADE-ZERO-DOWNTIME.md.
set -euo pipefail
cd "$(dirname "$0")"

die() { echo "[部署中止] $*" >&2; exit 1; }
TARGET="${TARGET:-prod}"
case "$TARGET" in
  prod)
    DEPLOY_DIR=/volume1/docker/learnhouse
    FILES=(docker-compose.yml)
    [ -z "${DRY_IMAGE:-}" ] && [ "${DRY_FAIL_HEALTH:-0}" = 0 ] || die "故障注入只用于演练"
    ;;
  local)
    DEPLOY_DIR="${REHEARSAL_DIR:-/Volumes/D/code/learnhouse-rehearsal}"
    FILES=(docker-compose.yml docker-compose.rehearsal.yml)
    ;;
  *) die "TARGET 只能是 prod 或 local" ;;
esac

if [ -n "$(git status --porcelain)" ]; then
  [ "$TARGET" = local ] && [ "${ALLOW_DIRTY:-0}" = 1 ] || die "请从干净的工作区部署"
fi
[ ! -d patches ] || die "补丁应编进镜像"
COMMIT=$(git rev-parse --short HEAD)

if [ "$TARGET" = prod ]; then
  : "${LH_NAS_PASSWORD:?需要 LH_NAS_PASSWORD}"
  export SSHPASS="$LH_NAS_PASSWORD"
  NAS=SAM-IPA518@172.25.5.162
  SSH_DIR=$(mktemp -d /tmp/lh-ssh.XXXXXX)
  SSH=(sshpass -e ssh -o NumberOfPasswordPrompts=1 -o StrictHostKeyChecking=yes
       -o ControlMaster=auto -o "ControlPath=$SSH_DIR/socket" -o ControlPersist=300 "$NAS")
  cleanup_ssh() {
    ssh -o "ControlPath=$SSH_DIR/socket" -O exit "$NAS" 2>/dev/null || true
    rmdir "$SSH_DIR" 2>/dev/null || true
  }
  trap cleanup_ssh EXIT
  remote() { "${SSH[@]}" "$1"; }
  privileged() { "${SSH[@]}" "sudo -S -p '' sh -c $(quote "$1")" <<< "$LH_NAS_PASSWORD"; }
else
  remote() { sh -c "$1"; }
  privileged() { sh -c "$1"; }
fi

# Quote arguments for the target's POSIX shell (including paths with spaces).
quote() { printf "'%s'" "$(printf '%s' "$1" | sed "s/'/'\\\\''/g")"; }

root=$(quote "$DEPLOY_DIR")
stage=$(remote "mktemp -d $root/.deploy-XXXXXX") || die "无法在目标部署目录创建发布暂存目录"
remote "chmod 755 $(quote "$stage")" || die "无法访问发布暂存目录"
tar -cf - deploy-release.sh backup.sh extra "${FILES[@]}" | remote "tar -C $(quote "$stage") -xf -"   || die "上传发布文件失败"

args=
for arg in "$TARGET" "$DEPLOY_DIR" "$stage" "$COMMIT" "${HEALTH_TIMEOUT:-240}" "${PREFLIGHT_TIMEOUT:-120}" "${SERVICES:-}" "${DRY_IMAGE:-}" "${DRY_FAIL_HEALTH:-0}"; do
  args="$args $(quote "$arg")"
done

# The transaction and lock live on the target. Losing this SSH session only
# interrupts the log reader. The worker continues through health checks and rollback.
qstage=$(quote "$stage")
echo "发布记录目录 $stage"
supervisor="
  sh $qstage/deploy-release.sh$args
  result=\$?
  if test ! -f $qstage/status; then
    echo '发布任务未写入状态，请检查日志'
    printf '1\n' >$qstage/status.tmp
    mv -f $qstage/status.tmp $qstage/status
    exit 1
  fi
  exit \$result
"
privileged "command -v nohup >/dev/null || exit 1
  nohup sh -c $(quote "$supervisor") </dev/null >$qstage/run.log 2>&1 &" \
  || die "启动请求失败，请检查 $stage/run.log 后再重试"
remote "
  shown=0
  while :; do
    if test -f $qstage/run.log; then
      total=\$(awk 'END {print NR}' $qstage/run.log)
      if test \$total -gt \$shown; then
        sed -n \$((shown + 1)),\${total}p $qstage/run.log
        shown=\$total
      fi
    fi
    if test -f $qstage/status; then
      # Print any remaining lines written before the final status was published.
      tail -n +\$((shown + 1)) $qstage/run.log
      exit \$(cat $qstage/status)
    fi
    sleep 2
  done
"
