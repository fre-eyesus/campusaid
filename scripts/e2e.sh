#!/usr/bin/env bash
# Run the end-to-end browser tests against a fresh, isolated stack, then remove it.
#   scripts/e2e.sh [playwright arguments]     KEEP=1 leaves the stack running, SKIP_BUILD=1 reuses the images.
set -euo pipefail
cd "$(dirname "$0")/.."

compose() {
  docker compose -p campusaid-e2e -f docker-compose.yml -f docker-compose.e2e.yml "$@"
}
cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then compose logs --tail 40 backend worker || true; fi
  if [ -z "${KEEP:-}" ]; then compose down --volumes --timeout 5 >/dev/null 2>&1 || true; fi
  exit "$status"
}
trap cleanup EXIT

# A new password for every run; the accounts disappear with the stack. To run again on a kept
# stack, set E2E_PASSWORD yourself both times.
export E2E_PASSWORD="${E2E_PASSWORD:-E2e-$(head -c 12 /dev/urandom | od -An -tx1 | tr -d ' \n')}"

if [ -z "${SKIP_BUILD:-}" ]; then compose build --quiet; fi
compose up -d --no-build --wait
compose exec -T -e CAMPUSAID_DEMO_PASSWORD="$E2E_PASSWORD" backend python -m seed.demo >/dev/null
(cd frontend && pnpm exec playwright test "$@")
