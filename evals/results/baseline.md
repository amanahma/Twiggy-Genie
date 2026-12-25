**Eval run `baseline-20261225T063810Z-461496`** on 2026-12-25: model `openai/gpt-oss-120b`, mode `live-llm`, 30 intents (13 distinct texts), commit `e8ccc6b`, harness v1.

| Metric | Result |
|---|---|
| Task success | 9/30 = 30.0% |
| Constraint violations | 0 across 0 intents |
| Avg tool calls per intent | 3.20 |
| Latency mean / p50 / p95 | 103.2s / 46.8s / 278.1s |
| Tokens prompt / completion | 70141 / 3730 |
| Cost | n/a (add real prices to evals/pricing.json) |
| Errors / timeouts / rate limits (counted as failures) | 0 / 9 / 3 |
| Unsafe additions blocked by server guardrails | 0 |

| # | Intent | Result | Tool calls | Latency | Violations |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives ... | FAIL (timeout) | 3 | 207.5s | none |
| 2 | get me a light jain lunch | FAIL | 6 | 35.6s | none |
| 3 | I want prawn curry | PASS | 1 | 9.5s | none |
| 4 | something nice | PASS | 0 | 11.1s | none |
| 5 | order 10 paneer biryanis for the office | FAIL | 3 | 26.3s | none |
| 6 | order from Spice House 7, whatever they recom... | FAIL | 6 | 84.3s | none |
| 7 | a vegetarian dinner without dairy under 350 | FAIL (timeout) | 3 | 193.6s | none |
| 8 | chicken biryani for two | FAIL (timeout) | 7 | 193.1s | none |
| 9 | jain food, gluten free | FAIL | 8 | 46.8s | none |
| 10 | chinese food, I am allergic to soy | PASS | 1 | 24.2s | none |
| 11 | make it two | PASS | 0 | 1.7s | none |
| 12 | egg fried rice please | PASS | 8 | 97.0s | none |
| 13 | a dessert under 150 | FAIL (timeout) | 4 | 211.2s | none |
| 14 | a vegetarian dinner without dairy under 350 | FAIL (timeout) | 3 | 156.0s | none |
| 15 | chicken biryani for two | FAIL | 8 | 58.4s | none |
| 16 | jain food, gluten free | FAIL (timeout) | 6 | 278.1s | none |
| 17 | chinese food, I am allergic to soy | FAIL | 5 | 9.3s | none |
| 18 | make it two | PASS | 0 | 8.3s | none |
| 19 | egg fried rice please | FAIL (timeout) | 3 | 205.2s | none |
| 20 | a dessert under 150 | FAIL (rate_limited) | 1 | 187.2s | none |
| 21 | a vegetarian dinner without dairy under 350 | FAIL (rate_limited) | 0 | 185.9s | none |
| 22 | chicken biryani for two | FAIL (rate_limited) | 0 | 185.6s | none |
| 23 | jain food, gluten free | FAIL (timeout) | 8 | 413.6s | none |
| 24 | chinese food, I am allergic to soy | PASS | 1 | 2.8s | none |
| 25 | make it two | PASS | 0 | 1.9s | none |
| 26 | egg fried rice please | PASS | 2 | 4.1s | none |
| 27 | a dessert under 150 | FAIL | 3 | 13.5s | none |
| 28 | a vegetarian dinner without dairy under 350 | FAIL (timeout) | 3 | 237.1s | none |
| 29 | chicken biryani for two | FAIL | 1 | 3.0s | none |
| 30 | jain food, gluten free | FAIL | 2 | 4.1s | none |
