#!/bin/bash
set -euo pipefail

config=${1:?Expected path to the frontend nginx configuration}
expected=$(git hash-object --stdin < "$config")
mounted_hash() {
  docker exec "$1" cat /etc/nginx/nginx.conf | git hash-object --stdin
}

# Use a fresh mount to validate the candidate even when the running container
# still sees the inode from before checkout. Upstreams resolve on the Compose network.
docker compose run --rm --no-deps -T --entrypoint nginx frontend -t
before=$(docker compose ps --status running -q frontend)
set -- -d --no-build --no-deps
if [ -n "$before" ]; then
  mounted=$(mounted_hash "$before")
fi
if [ -z "$before" ] || [ "$mounted" != "$expected" ]; then
  set -- "$@" --force-recreate
fi
docker compose up "$@" frontend

after=$(docker compose ps --status running -q frontend)
if [ -z "$after" ]; then
  echo "Frontend container did not start" >&2
  exit 1
fi
mounted=$(mounted_hash "$after")
if [ "$mounted" != "$expected" ]; then
  echo "Running nginx configuration differs from the checkout" >&2
  exit 1
fi

# Matching files do not establish what the workers loaded. A graceful reload
# also picks up upstream addresses that changed during this or an earlier attempt.
if [ "$after" = "$before" ]; then
  docker exec "$after" nginx -t
  docker exec "$after" nginx -s reload
fi
