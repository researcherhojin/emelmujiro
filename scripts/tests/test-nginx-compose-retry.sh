#!/bin/bash
set -euo pipefail

repo=$(cd "$(dirname "$0")/../.." && pwd -P)
NGINX_TEST_IMAGE=${NGINX_TEST_IMAGE:-$(awk '$1 == "FROM" {print $2; exit}' "$repo/docker/nginx/Dockerfile")}
export NGINX_TEST_IMAGE
docker image inspect "$NGINX_TEST_IMAGE" >/dev/null
fixture=$(mktemp -d "${TMPDIR:-/tmp}/em-nginx-retry.XXXXXXXX")
cd "$fixture"
export COMPOSE_FILE="$PWD/compose.yaml"
COMPOSE_PROJECT_NAME="em-nginx-retry-$(basename "$fixture" | tr '[:upper:].' '[:lower:]-')"
export COMPOSE_PROJECT_NAME
cleanup() {
    docker compose down --timeout 5 --volumes && rm -rf "$fixture"
}
trap cleanup EXIT

mkdir html
cp "$repo/frontend/index.html" html/app.html
cp html/app.html html/index.html
chmod 755 html
chmod 644 html/app.html html/index.html
config="$PWD/nginx.conf"
sed 's/ssi on;/ssi off;/' "$repo/frontend/nginx.conf" > "$config"
cat > backend.conf <<'NGINX'
events {}
http {
    server {
        listen 8000;
        location = /api/article-head/ {
            if ($http_x_article_path != "/en/insights/preview") { return 204; }
            return 200 '<title>Fixture article</title><link rel="canonical" href="https://example.test/en/insights/preview">';
        }
    }
}
NGINX
cat > compose.yaml <<'YAML'
services:
  backend:
    image: ${NGINX_TEST_IMAGE}
    pull_policy: never
    volumes:
      - ./backend.conf:/etc/nginx/nginx.conf:ro
    networks:
      default:
        aliases: [umami]
  frontend:
    image: ${NGINX_TEST_IMAGE}
    pull_policy: never
    healthcheck:
      test: ["CMD", "wget", "-q", "--spider", "http://127.0.0.1/"]
      interval: 1s
      timeout: 2s
      retries: 20
    volumes:
      - ./nginx.conf:/etc/nginx/nginx.conf:ro
      - ./html:/usr/share/nginx/html:ro
networks:
  default:
    internal: true
YAML

fail() { echo "FAIL: $*" >&2; exit 1; }
article() { docker compose exec -T frontend wget -qO- 'http://127.0.0.1/en/insights/preview?share=yes'; }
apply_config() { bash "$repo/scripts/deploy/apply-nginx-config.sh" "$config"; }
expect_article() {
    for ((attempt=0; attempt<30; attempt++)); do
        if html=$(article) && [[ "$html" == *'<title>Fixture article</title>'* &&
                "$html" == *'rel="canonical" href="https://example.test/en/insights/preview"'* ]]; then
            return 0
        fi
        sleep 1
    done
    fail "the published fixture lacks its title or canonical"
}
commit_config() {
    git add nginx.conf
    git -c user.name=Fixture -c user.email=fixture@example.test -c core.hooksPath=/dev/null \
        commit --no-gpg-sign -qm "$1"
}

git init -q
commit_config baseline
docker compose up -d --wait backend frontend
initial_id=$(docker compose ps -q frontend)
initial_html=$(article)
[[ "$initial_html" == *'<!--# include virtual="/_article_head" -->'* ]] || fail "baseline SSI is already active"

# Simulate the checkout completing just before the deploy is interrupted.
cp "$repo/frontend/nginx.conf" nginx.conf.next
mv nginx.conf.next nginx.conf
commit_config candidate
candidate=$(git rev-parse HEAD)
docker compose exec -T frontend cat /etc/nginx/nginx.conf > mounted.conf
if cmp -s "$config" mounted.conf; then
    mount_stale=false
    if [[ $(uname -s) == Linux ]] && [[ $(df -PT "$PWD" | awk 'NR == 2 {print $2}') == ext4 ]]; then
        fail "expected a stale single-file bind on the native ext4 fixture"
    fi
else
    mount_stale=true
fi
[[ $(article) == "$initial_html" ]] || fail "the running worker changed before retry"

apply_config
expect_article
applied_id=$(docker compose ps -q frontend)
if [[ "$mount_stale" == true && "$applied_id" == "$initial_id" ]]; then
    fail "retry kept the stale file mount"
fi
if [[ "$mount_stale" == false && "$applied_id" != "$initial_id" ]]; then
    fail "retry replaced a frontend with current mounted bytes"
fi
docker compose exec -T frontend cat /etc/nginx/nginx.conf > mounted.conf
cmp "$config" mounted.conf
apply_config
[[ $(docker compose ps -q frontend) == "$applied_id" ]] || fail "unchanged retry replaced frontend"
expect_article
[[ $(git rev-parse HEAD) == "$candidate" ]] || fail "retry changed the candidate commit"

cp nginx.conf nginx.conf.invalid
echo 'invalid_fixture_directive;' >> nginx.conf.invalid
mv nginx.conf.invalid nginx.conf
if apply_config; then fail "invalid config was accepted"; fi
[[ $(docker compose ps -q frontend) == "$applied_id" ]] || fail "rejected config replaced frontend"
expect_article

git restore nginx.conf
docker compose stop frontend
apply_config
expect_article
echo "PASS: same-SHA retry (stale mount: $mount_stale), stable repeat, invalid config, stopped recovery"
