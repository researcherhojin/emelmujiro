#!/usr/bin/env bash
# scripts/deploy/health-check.sh
#
# Docker service health diagnostic. Checks container status, resource usage,
# disk space, and application endpoints. Exits non-zero if any critical check
# fails — suitable for cron alerting.
#
# Usage:
#   ./scripts/deploy/health-check.sh           # Full report (interactive)
#   ./scripts/deploy/health-check.sh --quiet   # Only print failures (cron mode)

set -euo pipefail

# cron runs with PATH=/usr/bin:/bin, where docker does not exist, so every
# cron run from 2026-04-13 to 2026-10-12 logged all four services as
# "not found" and then exited 127. Same prefix as auto-deploy.sh.
export PATH="/Applications/Docker.app/Contents/Resources/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
if ! command -v docker >/dev/null 2>&1; then
  printf '✗ docker: not on PATH (%s)\n' "$PATH"
  exit 1
fi

REPO_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO_ROOT"

QUIET=false
[[ "${1:-}" == "--quiet" ]] && QUIET=true

RED=$'\033[0;31m'
GREEN=$'\033[0;32m'
YELLOW=$'\033[1;33m'
RESET=$'\033[0m'

FAILURES=0
WARNINGS=0

ok()   { $QUIET || printf "${GREEN}✓${RESET} %s\n" "$*"; }
warn() { printf "${YELLOW}⚠${RESET}  %s\n" "$*"; WARNINGS=$((WARNINGS + 1)); }
fail() { printf "${RED}✗${RESET} %s\n" "$*"; FAILURES=$((FAILURES + 1)); }

# ── 1. Container status ──
$QUIET || echo "── Containers ──"
running_ids=()
backend_id=''
umami_id=''
for svc in backend frontend umami umami-db; do
  if ! status=$(docker compose ps --format '{{.ID}} {{.State}} {{.Health}}' "$svc" 2>/dev/null); then
    fail "$svc: could not read Compose status"
    continue
  fi
  read -r id state health <<< "$status"
  if [[ "$state" != running || -z "$id" ]]; then
    fail "$svc: ${state:-no running container}"
    continue
  fi
  running_ids+=("$id")
  case "$svc" in
    backend) backend_id=$id ;;
    umami) umami_id=$id ;;
  esac
  if [[ "$health" == healthy ]]; then
    ok "$svc: running (healthy)"
  else
    fail "$svc: running (${health:-no health status})"
  fi
done

# ── 2. Resource usage ──
$QUIET || echo ""
$QUIET || echo "── Resources ──"
if [[ -n "${running_ids[0]:-}" ]]; then
  if report=$(docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' "${running_ids[@]}" 2>/dev/null |
    LC_ALL=C awk -v expected="${#running_ids[@]}" '
      BEGIN { n = split("B KiB MiB GiB TiB PiB EiB", units); for (i=1; i<=n; i++) size[units[i]] = 1024^(i-1) }
      $2 !~ /^[0-9]+([.][0-9]+)?%$/ || $3 !~ /^[0-9]+([.][0-9]+)?[A-Za-z]+$/ { exit 1 }
      {
        unit = $3; sub(/^[0-9.]+/, "", unit)
        if (!(unit in size)) exit 1
        if ($3 * size[unit] > 1024^3) print "warn", $1 ": memory", $3, "(>1GiB)"
        else if ($2+0 > 50) print "warn", $1 ": CPU", $2
        else print "ok", $1 ": CPU", $2, "/", $3
      }
      END { if (NR != expected) exit 1 }
    '); then
    while read -r level message; do
      "$level" "$message"
    done <<< "$report"
  else
    fail "Docker: could not read resource usage for running project containers"
  fi
fi

# ── 3. Disk usage ──
$QUIET || echo ""
$QUIET || echo "── Disk ──"
if ! DISK_USED=$(df -P "$REPO_ROOT" 2>/dev/null | awk 'NR == 2 && $5 ~ /^[0-9]+%$/ { print $5+0; found=1 } END { if (!found) exit 1 }'); then
  fail "Disk: could not read filesystem usage"
elif [ "$DISK_USED" -gt 90 ]; then
  fail "Disk ${DISK_USED}% used (>90%)"
elif [ "$DISK_USED" -gt 80 ]; then
  warn "Disk ${DISK_USED}% used (>80%)"
else
  ok "Disk ${DISK_USED}% used"
fi

# Docker volumes and build cache. Select rows by type: the last row is the
# build cache, which this line used to report as "volumes".
if sizes=$(docker system df --format '{{.Type}}\t{{.Size}}' 2>/dev/null | awk -F'\t' '
  $1 == "Local Volumes" { volumes=$2 }
  $1 == "Build Cache" { cache=$2 }
  END { if (!length(volumes) || !length(cache)) exit 1; print "Docker volumes: " volumes ", build cache: " cache }
'); then
  ok "$sizes"
else
  fail "Docker: could not read volume and build cache usage"
fi

# ── 4. Endpoint checks ──
$QUIET || echo ""
$QUIET || echo "── Endpoints ──"

published_address() {
  local address
  address=$(docker compose port "$1" "$2" 2>/dev/null) || return 1
  [[ "$address" =~ ^127\.0\.0\.1:[0-9]+$ ]] || return 1
  printf '%s' "$address"
}

check_endpoint() {
  local label=$1 url=$2 expected=$3 code
  if ! code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 5 "$url"); then
    fail "$label: request failed"
  elif [[ "$code" =~ $expected ]]; then
    ok "$label: $code"
  else
    fail "$label: $code"
  fi
}

if backend=$(published_address backend 8000); then
  check_endpoint 'Backend /api/health/' "http://$backend/api/health/" '^200$'
else
  fail "Backend: cannot resolve loopback binding for port 8000"
fi
if frontend=$(published_address frontend 80); then
  check_endpoint 'Frontend /' "http://$frontend/" '^200$'
  check_endpoint 'Umami /umami/api/send' "http://$frontend/umami/api/send" '^405$'
else
  fail "Frontend: cannot resolve loopback binding for port 80"
fi

# ── 5. Recent errors in logs ──
$QUIET || echo ""
$QUIET || echo "── Recent errors ──"
check_logs() {
  local service=$1 container_id=$2 threshold=$3 pattern=$4 fold=$5 count
  [[ -n "$container_id" ]] || return 0
  # Compose can exit successfully when the engine refuses to read a service's logs.
  # cspell:ignore tolower
  if ! count=$(docker logs --since 1h "$container_id" 2>&1 |
    awk -v pattern="$pattern" -v fold="$fold" '
      { line = fold ? tolower($0) : $0; if (line ~ pattern) n++ }
      END { print n+0 }
    '); then
    fail "$service: could not read container logs for the last hour"
  elif (( count > threshold )); then
    warn "$service: $count matching log lines in last hour"
  else
    ok "$service: $count matching log lines in last hour"
  fi
}
check_logs backend "$backend_id" 10 'ERROR|Traceback|CRITICAL' 0
check_logs umami "$umami_id" 5 'error|exception|fatal' 1

# ── Summary ──
# In --quiet (cron) mode a healthy run prints nothing at all — an unguarded
# blank line here appended one empty line to the log every 5 minutes — and a
# run with findings gets a timestamp, since the check lines carry none.
$QUIET || echo ""
if $QUIET && [ $((FAILURES + WARNINGS)) -gt 0 ]; then
  date '+── %Y-%m-%d %H:%M:%S %Z ──'
fi
if [ "$FAILURES" -gt 0 ]; then
  fail "Health check: $FAILURES failure(s), $WARNINGS warning(s)"
  exit 1
elif [ "$WARNINGS" -gt 0 ]; then
  warn "Health check: $WARNINGS warning(s), 0 failures"
  exit 0
else
  ok "All checks passed"
  exit 0
fi
