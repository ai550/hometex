#!/usr/bin/env sh
# Wait until the HomeTeX web service answers. An API request without a session returns 401 once it is up.
set -eu
url="http://127.0.0.1:${HOMETEX_PORT:-8787}/api/workspaces"
for _ in $(seq 60); do
  status=$(curl -s -o /dev/null -w '%{http_code}' "$url" || true)
  if [ "$status" = "401" ]; then
    echo "HomeTeX is up at $url"
    exit 0
  fi
  sleep 1
done
echo "HomeTeX did not start at $url" >&2
exit 1
