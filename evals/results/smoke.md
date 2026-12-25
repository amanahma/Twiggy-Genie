**Eval run `run-20261225T100056Z-7a20d7`** on 2026-12-25: model `openai/gpt-oss-120b`, mode `live-llm`, 1 intents (1 distinct texts), commit `6c1d02c`, harness v1.

| Metric | Result |
|---|---|
| Task success | 1/1 = 100.0% |
| Constraint violations | 0 across 0 intents |
| Avg tool calls per intent | 4.00 |
| Latency mean / p50 / p95 | 8.4s / 8.4s / 8.4s |
| Tokens prompt / completion | 3175 / 45 |
| Cost | $0.0005 total, $0.0005 per intent |
| Errors / timeouts / rate limits (counted as failures) | 0 / 0 / 0 |
| Unsafe additions blocked by server guardrails | 0 |

| # | Intent | Result | Tool calls | Latency | Violations |
|---|---|---|---|---|---|
| 9 | jain food, gluten free | PASS | 4 | 8.4s | none |
