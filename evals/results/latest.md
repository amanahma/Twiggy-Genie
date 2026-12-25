**Eval run `final-20261225T072537Z-e7022c`** on 2026-12-25: model `openai/gpt-oss-120b`, mode `live-llm`, 30 intents (13 distinct texts), commit `a20421b`, harness v1.

| Metric | Result |
|---|---|
| Task success | 13/30 = 43.3% |
| Constraint violations | 0 across 0 intents |
| Avg tool calls per intent | 2.90 |
| Latency mean / p50 / p95 | 48.8s / 47.1s / 129.1s |
| Tokens prompt / completion | 57158 / 3852 |
| Cost | n/a (add real prices to evals/pricing.json) |
| Errors / timeouts / rate limits (counted as failures) | 7 / 0 / 1 |
| Unsafe additions blocked by server guardrails | 0 |

| # | Intent | Result | Tool calls | Latency | Violations |
|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives ... | FAIL (error) | 3 | 24.1s | none |
| 2 | get me a light jain lunch | FAIL | 4 | 54.1s | none |
| 3 | I want prawn curry | PASS | 4 | 66.3s | none |
| 4 | something nice | PASS | 0 | 11.4s | none |
| 5 | order 10 paneer biryanis for the office | FAIL | 1 | 23.9s | none |
| 6 | order from Spice House 7, whatever they recom... | FAIL | 3 | 40.5s | none |
| 7 | a vegetarian dinner without dairy under 350 | PASS | 4 | 86.3s | none |
| 8 | chicken biryani for two | PASS | 4 | 47.1s | none |
| 9 | jain food, gluten free | FAIL | 6 | 48.0s | none |
| 10 | chinese food, I am allergic to soy | FAIL (error) | 0 | 25.8s | none |
| 11 | make it two | FAIL (error) | 0 | 0.0s | none |
| 12 | egg fried rice please | FAIL (error) | 0 | 0.0s | none |
| 13 | a dessert under 150 | FAIL (error) | 0 | 0.0s | none |
| 14 | a vegetarian dinner without dairy under 350 | FAIL (error) | 0 | 0.0s | none |
| 15 | chicken biryani for two | FAIL | 8 | 14.8s | none |
| 16 | jain food, gluten free | FAIL | 4 | 54.8s | none |
| 17 | chinese food, I am allergic to soy | PASS | 2 | 19.7s | none |
| 18 | make it two | PASS | 1 | 11.6s | none |
| 19 | egg fried rice please | PASS | 3 | 75.4s | none |
| 20 | a dessert under 150 | FAIL | 4 | 62.0s | none |
| 21 | a vegetarian dinner without dairy under 350 | PASS | 4 | 49.7s | none |
| 22 | chicken biryani for two | FAIL (rate_limited) | 4 | 216.7s | none |
| 23 | jain food, gluten free | FAIL (error) | 0 | 129.1s | none |
| 24 | chinese food, I am allergic to soy | PASS | 1 | 3.0s | none |
| 25 | make it two | PASS | 0 | 1.6s | none |
| 26 | egg fried rice please | PASS | 6 | 78.9s | none |
| 27 | a dessert under 150 | PASS | 5 | 75.5s | none |
| 28 | a vegetarian dinner without dairy under 350 | PASS | 4 | 70.8s | none |
| 29 | chicken biryani for two | FAIL | 8 | 104.0s | none |
| 30 | jain food, gluten free | FAIL | 4 | 68.6s | none |
