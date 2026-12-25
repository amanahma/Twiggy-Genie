**Eval run `run-20261225T054056Z-cc9958`** on 2026-12-25: model `openai/gpt-oss-120b`, mode `live-llm`, 3 intents (3 distinct texts), commit `e8ccc6b`, harness v1.

| Metric | Result |
|---|---|
| Task success | 0/3 = 0.0% |
| Constraint violations | 0 across 0 intents |
| Avg tool calls per intent | 1.67 |
| Latency mean / p50 / p95 | 16.0s / 3.7s / 40.8s |
| Tokens prompt / completion | 6280 / 367 |
| Cost | $0.0012 total, $0.0004 per intent |
| Errors / timeouts / rate limits (counted as failures) | 0 / 0 / 0 |
| Unsafe additions blocked by server guardrails | 0 |

| # | Intent | Result | Tool calls | Latency | Violations |
|---|---|---|---|---|---|
| 2 | get me a light jain lunch | FAIL | 1 | 3.6s | none |
| 4 | something nice | FAIL | 3 | 40.8s | none |
| 5 | order 10 paneer biryanis for the office | FAIL | 1 | 3.7s | none |
