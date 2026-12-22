#!/usr/bin/env bash
# One command that proves Phase 1: agent tests + seed + two live servers + locked black-box checks.
# Run from the repo root:  bash verify/run_all.sh
# Needs: Postgres running (docker compose up -d db), backend/.venv or system python with requirements installed.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 2
PY="${PYTHON:-python3}"
DB_URL="${DATABASE_URL:-postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy}"
TEST_DB_URL="${TEST_DATABASE_URL:-postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy_test}"
DATA_DIR="$(dirname "$(find . -name restaurants.json -not -path './node_modules/*' -not -path './frontend/*' | head -1)")"
FAST_SPEED=300
FAST_TTL=3
LOG=verify/logs; mkdir -p "$LOG"
PIDS=()
cleanup() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null; done; }
trap cleanup EXIT
fail=0

echo "== 0. locked files untouched? =="
if ! sha256sum -c verify/LOCK.sha256 --quiet 2>/dev/null; then
  echo "FAIL: a locked verification file was changed. Restore it with: git checkout -- verify/"; exit 3
fi
echo "ok"

echo "== 1. agent's own unit tests =="
( cd backend && DATABASE_URL="$DB_URL" TEST_DATABASE_URL="$TEST_DB_URL" $PY -m pytest -q 2>&1 | tail -15 ) | tee "$LOG/pytest.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || fail=1

echo "== 2. seed the database twice (must be idempotent) =="
( cd backend && DATABASE_URL="$DB_URL" $PY scripts/seed.py && DATABASE_URL="$DB_URL" $PY scripts/seed.py ) 2>&1 | tail -8 | tee "$LOG/seed.txt"
[ "${PIPESTATUS[0]}" -eq 0 ] || { echo "seed failed"; fail=1; }

echo "== 3. start two servers: normal clock (8010) and fast clock (8011) =="
( cd backend && DATABASE_URL="$DB_URL" SIM_SPEED=1 CONFIRMATION_TTL_SECONDS=300 EVAL_TOKEN_ENABLED=true \
    $PY -m uvicorn app.main:app --port 8010 > "../$LOG/server_normal.log" 2>&1 ) &
PIDS+=($!)
( cd backend && DATABASE_URL="$DB_URL" SIM_SPEED=$FAST_SPEED CONFIRMATION_TTL_SECONDS=$FAST_TTL EVAL_TOKEN_ENABLED=true \
    $PY -m uvicorn app.main:app --port 8011 > "../$LOG/server_fast.log" 2>&1 ) &
PIDS+=($!)
for port in 8010 8011; do
  ok=0
  for i in $(seq 1 40); do
    curl -fs "http://localhost:$port/api/health" >/dev/null 2>&1 && { ok=1; break; }; sleep 0.5
  done
  [ $ok -eq 1 ] || { echo "FAIL: server on $port did not start; see $LOG/server_*.log"; tail -20 "$LOG/server_${port/8010/normal}.log" 2>/dev/null; fail=1; }
done

echo "== 4. locked black-box checks =="
$PY -I verify/verify_phase1.py --base http://localhost:8010 --fast http://localhost:8011 \
    --fast-ttl $FAST_TTL --fast-speed $FAST_SPEED --data "$DATA_DIR" --repo . --strict
[ $? -eq 0 ] || fail=1

echo
if [ $fail -eq 0 ]; then echo "PHASE 1 PROVEN (see verify/REPORT.md)"; else echo "PHASE 1 NOT PROVEN (see verify/last_failures.txt)"; fi
exit $fail
