#!/usr/bin/env bash
# Ralph loop: keep asking the coding agent to fix failures until the locked proof suite passes.
# Usage (repo root):  bash verify/ralph.sh [max_rounds]
#
# Set AGENT_CMD to the command that runs YOUR agent non-interactively and reads the prompt from stdin.
# Examples (use whichever you have):
#   export AGENT_CMD='claude -p --dangerously-skip-permissions'     # Claude Code CLI
#   export AGENT_CMD='copilot -p'                                   # GitHub Copilot CLI (check its flags)
# If AGENT_CMD is empty the script runs in MANUAL mode: it writes verify/NEXT_PROMPT_P3.md and waits for you
# to paste it into the VS Code agent, then press Enter.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT" || exit 2
MAX="${1:-8}"
STUCK_LIMIT=3
prev=""; same=0

for round in $(seq 1 "$MAX"); do
  echo; echo "################ ROUND $round / $MAX ################"
  bash verify/run_phase3.sh > verify/logs/p3_round_$round.txt 2>&1
  code=$?
  tail -25 verify/logs/p3_round_$round.txt
  if [ $code -eq 0 ]; then
    git add -A >/dev/null 2>&1; git commit -qm "chore: Phase 3 proven by verify/run_phase3.sh (round $round)" 2>/dev/null
    echo "DONE: all checks passed in round $round."; exit 0
  fi
  if [ $code -eq 3 ]; then echo "A locked file was edited. Restore it (git checkout -- verify/) and rerun."; exit 3; fi

  cur="$(cat verify/last_failures_phase3.txt 2>/dev/null; tail -15 verify/logs/pytest.txt 2>/dev/null)"
  if [ "$cur" = "$prev" ]; then same=$((same+1)); else same=0; fi
  prev="$cur"
  if [ $same -ge $STUCK_LIMIT ]; then
    echo "STUCK: the same failures repeated $STUCK_LIMIT rounds in a row. Stop and read verify/last_failures_phase3.txt yourself."; exit 4
  fi

  cat > verify/NEXT_PROMPT_P3.md <<EOF
You are fixing the Twiggy Genie chat agent (Phase 3). Read RULES.md, docs/DECISIONS.md and PHASE3_AGENT_PROMPT.md.

The locked proof suite (verify/verify_phase3.py) and verify/run_phase3.sh are the judge. You may NOT edit anything in verify/.
You may NOT weaken, delete or skip tests in backend/tests to make things pass, and you may not special-case
dish ids, restaurant ids or test inputs. Fix the real cause in the application code.

Failures from the last run (round $round):
------------------------------------------------
$(cat verify/last_failures_phase3.txt 2>/dev/null)
------------------------------------------------
Unit test tail:
$(tail -25 verify/logs/pytest.txt 2>/dev/null)
------------------------------------------------
Server log tail (errors):
$(tail -25 verify/logs/server_normal.log 2>/dev/null)
------------------------------------------------
Settings the proof suite relies on (must exist as environment variables, read at startup):
  SIM_SPEED (float, default 1), CONFIRMATION_TTL_SECONDS (int, default 300), EVAL_TOKEN_ENABLED (default true), DATABASE_URL, GENIE_TEST_MODE (default off), GROQ_API_KEY, GROQ_MODEL.

Work on the failures in order. For each one: say the root cause in one line, fix it, and run only that check with
  python verify/verify_phase3.py --base http://localhost:8010 --fast http://localhost:8011 --only <ID> --data <data dir> --repo .
when the servers are up. When done, commit with a clear message and stop. Do not start Phase 4.
EOF

  if [ -n "${AGENT_CMD:-}" ]; then
    echo ">> running agent..."
    eval "$AGENT_CMD" < verify/NEXT_PROMPT_P3.md > "verify/logs/agent_p3_round_$round.txt" 2>&1
    git add -A >/dev/null 2>&1; git commit -qm "fix: round $round (agent)" 2>/dev/null
  else
    echo ">> MANUAL MODE: paste verify/NEXT_PROMPT_P3.md into your VS Code agent, let it finish, then press Enter."
    read -r _
  fi
done
echo "NOT DONE after $MAX rounds. Read verify/last_failures_phase3.txt."; exit 1
