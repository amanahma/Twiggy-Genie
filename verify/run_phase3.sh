#!/usr/bin/env bash
# Proof for Phase 3 (Genie). Local:  bash verify/run_phase3.sh
# Against the live site (creates eval users there; needs GROQ_API_KEY set on the host):  bash verify/run_phase3.sh https://<your-render-url>
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT" || exit 2
PY="${PYTHON:-python3}"
LIVE="${1:-}"
DATA_DIR="$(dirname "$(find . -name restaurants.json -not -path './node_modules/*' -not -path './frontend/*' | head -1)")"
LOG=verify/logs; mkdir -p "$LOG"
$PY -c "import mcp, jsonschema, httpx" 2>/dev/null || { echo 'install first: pip install "mcp<2" jsonschema httpx'; exit 2; }

echo "== 0. locked files untouched? =="
sha256sum -c verify/LOCK.sha256 --quiet 2>/dev/null && sha256sum -c verify/LOCK2.sha256 --quiet 2>/dev/null && sha256sum -c verify/LOCK3.sha256 --quiet 2>/dev/null || { echo "FAIL: a locked verification file was changed (git checkout -- verify/)"; exit 3; }
echo ok

if [ -n "$LIVE" ]; then
  echo "== LIVE: Phase 1 regression + Phase 2 against $LIVE =="
  $PY -I verify/verify_phase1.py --base "$LIVE" --data "$DATA_DIR" --repo . ; r1=$?
  $PY -I verify/verify_phase2.py --base "$LIVE" --data "$DATA_DIR" --repo . ; r2=$?
  $PY -I verify/verify_phase3.py --base "$LIVE" --live --data "$DATA_DIR" ; r3=$?
  [ $r1 -eq 0 ] && [ $r2 -eq 0 ] && [ $r3 -eq 0 ] && echo "LIVE PROVEN (see verify/REPORT_PHASE3_LIVE.md)" || echo "LIVE NOT PROVEN (see verify/last_failures*.txt)"
  [ $r1 -eq 0 ] && [ $r2 -eq 0 ] && [ $r3 -eq 0 ]; exit $?
fi

PIDS=(); cleanup() { for p in "${PIDS[@]:-}"; do kill "$p" 2>/dev/null; done; }; trap cleanup EXIT
DB_URL="${DATABASE_URL:-postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy}"
TEST_DB_URL="${TEST_DATABASE_URL:-postgresql+psycopg://twiggy:twiggy@localhost:5432/twiggy_test}"
fail=0
echo "== 1. unit tests =="
( cd backend && DATABASE_URL="$DB_URL" TEST_DATABASE_URL="$TEST_DB_URL" $PY -m pytest -q 2>&1 | tail -12 ); [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
echo "== 2. seed twice =="
( cd backend && DATABASE_URL="$DB_URL" $PY scripts/seed.py >/dev/null && DATABASE_URL="$DB_URL" $PY scripts/seed.py | tail -1 ) || fail=1
echo "== 3. servers: normal (8010) and fast clock (8011) =="
( cd backend && DATABASE_URL="$DB_URL" SIM_SPEED=1 CONFIRMATION_TTL_SECONDS=300 EVAL_TOKEN_ENABLED=true GENIE_TEST_MODE=1 $PY -m uvicorn app.main:app --port 8010 > "../$LOG/server_normal.log" 2>&1 ) & PIDS+=($!)
( cd backend && DATABASE_URL="$DB_URL" SIM_SPEED=300 CONFIRMATION_TTL_SECONDS=3 EVAL_TOKEN_ENABLED=true GENIE_TEST_MODE=1 $PY -m uvicorn app.main:app --port 8011 > "../$LOG/server_fast.log" 2>&1 ) & PIDS+=($!)
for port in 8010 8011; do ok=0; for i in $(seq 1 40); do curl -fs "http://localhost:$port/api/ping" >/dev/null 2>&1 && { ok=1; break; }; sleep 0.5; done
  [ $ok -eq 1 ] || { echo "server on $port did not start"; fail=1; }; done
echo "== 4. Phase 1 regression (locked) =="
$PY -I verify/verify_phase1.py --base http://localhost:8010 --fast http://localhost:8011 --fast-ttl 3 --fast-speed 300 --data "$DATA_DIR" --repo . --strict | tail -4; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
echo "== 5. Phase 2 regression: MCP checks (locked) =="
$PY -I verify/verify_phase2.py --base http://localhost:8010 --fast http://localhost:8011 --fast-ttl 3 --data "$DATA_DIR" --repo . --strict | tail -4; [ "${PIPESTATUS[0]}" -eq 0 ] || fail=1
echo "== 6. Phase 3: Genie gate, streaming and tracking checks (locked) =="
$PY -I verify/verify_phase3.py --base http://localhost:8010 --fast http://localhost:8011 --data "$DATA_DIR" --repo . --strict; [ $? -eq 0 ] || fail=1
echo; [ $fail -eq 0 ] && echo "PHASE 3 PROVEN (see verify/REPORT_PHASE3.md)" || echo "PHASE 3 NOT PROVEN (see verify/last_failures_phase3.txt)"
exit $fail
