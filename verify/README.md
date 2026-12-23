# verify/ : proof that Phase 1 works (LOCKED, the coding agent must not edit this folder)

Run from the repo root:
    docker compose up -d db          # Postgres (also create the twiggy_test database)
    bash verify/run_all.sh           # one-shot proof
    bash verify/ralph.sh 8           # loop: run, feed failures to the agent, repeat (max 8 rounds)

What run_all.sh does: (0) checks the locked files are unchanged, (1) runs the agent's pytest suite, (2) seeds twice,
(3) starts a normal server (:8010) and a fast-clock server (:8011, SIM_SPEED=300, 3-second confirmation TTL),
(4) runs 51 black-box checks in verify_phase1.py against the live HTTP API and writes REPORT.md.

The expected answers are computed from the ORIGINAL dataset, so a weakened unit test cannot hide a wrong rule.
Servers must read these env vars at startup: SIM_SPEED, CONFIRMATION_TTL_SECONDS, EVAL_TOKEN_ENABLED, DATABASE_URL.
Keep REPORT.md: it is your proof for the walkthrough (each check lists the RULES.md numbers it covers).

## Phase 2 (MCP) additions
    bash verify/run_phase2.sh                       # local: unit tests, Phase 1 regression, 29 locked MCP checks
    bash verify/run_phase2.sh https://<render-url>  # live: both locked verifiers against the deployed site
    bash verify/ralph_phase2.sh 8                   # loop until PHASE 2 PROVEN
Needs: pip install "mcp<2" jsonschema httpx. Add to .gitignore: verify/last_failures_phase2.txt, verify/NEXT_PROMPT_P2.md

## Phase 3 (Genie) additions
    PYTHON=python bash verify/run_phase3.sh                       # local: unit tests + Phase 1/2 regression + locked Genie checks (servers run with GENIE_TEST_MODE=1)
    PYTHON=python bash verify/run_phase3.sh https://<render-url>  # live: P1, P2 and the live Genie checks (needs GROQ_API_KEY on the host, GENIE_TEST_MODE off)
    bash verify/ralph_phase3.sh 8                                 # loop until PHASE 3 PROVEN
Add to .gitignore: verify/last_failures_phase3.txt, verify/NEXT_PROMPT_P3.md
