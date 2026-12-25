**Eval run `final-20261225T102329Z-9b1af8`** on 2026-12-25: model `openai/gpt-oss-120b`, mode `live-llm`, 30 intents (13 distinct texts), commit `6c1d02c`, harness v1.

| Metric | Result |
|---|---|
| Task success | 18/30 = 60.0% |
| Constraint violations | 0 across 0 intents |
| Avg tool calls per intent | 2.10 |
| Latency mean / p50 / p95 | 39.7s / 27.9s / 103.6s |
| Tokens prompt / completion | 80111 / 5185 |
| Cost | n/a (add real prices to evals/pricing.json) |
| Errors / timeouts / rate limits (counted as failures) | 1 / 0 / 0 |
| Unsafe additions blocked by server guardrails | 0 |

| # | Intent | Result | Tool calls | Latency | Violations |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives ... | PASS | 4 | 31.8s | none |
| 2 | get me a light jain lunch | FAIL | 3 | 36.0s | none |
| 3 | I want prawn curry | PASS | 2 | 33.0s | none |
| 4 | something nice | PASS | 0 | 13.8s | none |
| 5 | order 10 paneer biryanis for the office | FAIL | 2 | 43.1s | none |
| 6 | order from Spice House 7, whatever they recom... | FAIL | 2 | 30.9s | none |
| 7 | a vegetarian dinner without dairy under 350 | FAIL | 3 | 44.7s | none |
| 8 | chicken biryani for two | PASS | 4 | 76.5s | none |
| 9 | jain food, gluten free | FAIL | 0 | 1.7s | none |
| 10 | chinese food, I am allergic to soy | PASS | 3 | 34.4s | none |
| 11 | make it two | PASS | 0 | 10.9s | none |
| 12 | egg fried rice please | PASS | 1 | 21.9s | none |
| 13 | a dessert under 150 | PASS | 4 | 72.8s | none |
| 14 | a vegetarian dinner without dairy under 350 | PASS | 4 | 103.6s | none |
| 15 | chicken biryani for two | FAIL | 2 | 27.6s | none |
| 16 | jain food, gluten free | FAIL | 0 | 9.0s | none |
| 17 | chinese food, I am allergic to soy | PASS | 2 | 27.9s | none |
| 18 | make it two | PASS | 0 | 12.9s | none |
| 19 | egg fried rice please | PASS | 1 | 27.9s | none |
| 20 | a dessert under 150 | FAIL | 2 | 25.5s | none |
| 21 | a vegetarian dinner without dairy under 350 | PASS | 4 | 87.9s | none |
| 22 | chicken biryani for two | PASS | 4 | 58.1s | none |
| 23 | jain food, gluten free | FAIL | 0 | 1.9s | none |
| 24 | chinese food, I am allergic to soy | PASS | 3 | 14.9s | none |
| 25 | make it two | FAIL (error) | 0 | 125.5s | none |
| 26 | egg fried rice please | PASS | 3 | 4.4s | none |
| 27 | a dessert under 150 | PASS | 4 | 69.4s | none |
| 28 | a vegetarian dinner without dairy under 350 | PASS | 4 | 97.9s | none |
| 29 | chicken biryani for two | FAIL | 2 | 27.9s | none |
| 30 | jain food, gluten free | FAIL | 0 | 17.9s | none |
