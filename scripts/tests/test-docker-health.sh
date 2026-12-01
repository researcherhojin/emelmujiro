#!/usr/bin/env bash
set -euo pipefail

source_root=$(cd "$(dirname "$0")/../.." && pwd -P)
export NGINX_TEST_IMAGE=${NGINX_TEST_IMAGE:-emelmujiro/nginx:ci-check}
docker image inspect "$NGINX_TEST_IMAGE" >/dev/null
fixture=$(mktemp -d "${TMPDIR:-/tmp}/em-health.XXXXXXXX")
cd "$fixture"
export COMPOSE_FILE="$PWD/compose.yaml"
COMPOSE_PROJECT_NAME=$(basename "$fixture" | tr '[:upper:].' '[:lower:]-')
export COMPOSE_PROJECT_NAME
cleanup() {
    docker compose down --timeout 3 --volumes && rm -rf "$fixture"
}
fail() { echo "FAIL: $*" >&2; exit 1; }

mkdir file-logs
touch file-logs/security.log file-logs/debug.log
cat > nginx.conf <<'NGINX'
events {}
http {
    server {
        listen 80;
        listen 8000;
        location = / { return 200 'ok'; }
        location = /api/health/ { return 200 '{"status":"healthy"}'; }
        location = /umami/api/send {
            if ($request_method = GET) { return 405; }
            return 500;
        }
    }
}
NGINX
cat > compose.yaml <<'YAML'
x-sample: &sample
  image: ${NGINX_TEST_IMAGE}
  pull_policy: never
  logging: { driver: json-file }
  volumes: ["./nginx.conf:/etc/nginx/nginx.conf:ro"]
  healthcheck:
    test: ["CMD", "wget", "-q", "--spider", "http://127.0.0.1/"]
    interval: 1s
    timeout: 2s
    retries: 20
services:
  frontend:
    <<: *sample
    ports: ["127.0.0.1::80"]
  backend:
    <<: *sample
    ports: ["127.0.0.1::8000"]
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - ./file-logs:/app/logs:ro
    entrypoint: ["sh", "-ec", "for i in 1 2 3 4 5 6 7 8 9 10 11; do echo 'ERROR fixture-opaque-payload' >&2; done; exec nginx -g 'daemon off;'"]
  umami: *sample
  umami-db: *sample
YAML
trap cleanup EXIT
docker compose up -d --wait

health="$source_root/scripts/deploy/health-check.sh"
report=$(bash "$health" 2>&1) || fail "healthy fixture returned an error"
[[ "$report" != *fixture-opaque-payload* ]] || fail "diagnostic exposed a log line"
grep -q '⚠.*backend: 11 matching log lines in last hour' <<< "$report" || fail "stderr warning count"
[[ "$report" == *'Umami /umami/api/send: 405'* ]] || fail "Umami GET on the published frontend port"

logs() { make -s -f "$source_root/Makefile" "$1"; }
for target in logs-security logs-debug; do
    logs "$target" > actual
    [[ ! -s actual ]] || fail "unexpected output for empty file from $target"
done
echo 'isolated security sample' > file-logs/security.log
awk 'BEGIN { for (i=1; i<=101; i++) print i }' > file-logs/debug.log
logs logs-security > actual
cmp file-logs/security.log actual
logs logs-debug > actual
tail -n 100 file-logs/debug.log > expected
cmp expected actual
mv file-logs/security.log file-logs/inactive.log
if logs logs-security >/dev/null 2>&1; then fail "missing security file accepted"; fi

cat > no-logs.yaml <<'YAML'
services:
  backend:
    logging: { driver: none }
YAML
docker compose -f "$COMPOSE_FILE" -f no-logs.yaml up -d --wait --no-deps backend
status=0
report=$(bash "$health" --quiet 2>&1) || status=$?
[[ "$status" == 1 ]] || fail "expected quiet exit 1 for unreadable logs, got $status"
[[ "$report" == *'backend: could not read '*'logs'* ]] || fail "missing backend log failure"
[[ "$report" != *fixture-opaque-payload* ]] || fail "quiet diagnostic exposed a log line"
echo "PASS: stderr count, read-only Umami GET, mounted log files and unreadable driver"
