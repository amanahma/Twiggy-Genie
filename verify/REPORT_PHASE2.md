# Phase 2 (MCP) verification report

- Run at: 2026-12-23 13:07:41
- Target: `http://localhost:8010`
- Result: **29 passed, 0 failed, 0 skipped** of 29 checks

| Check | What it proves | RULES.md | Result |
|---|---|---|---|
| M01 | POST /mcp without a token or with a bad token returns 401 (no redirect) | 1 | PASS |
| M02 | POST /mcp with a valid token answers directly (no 3xx redirect, not blocked by host check) | - | PASS |
| M03 | tools/list has exactly the 8 tools, with descriptions, input schemas and output schemas | - | PASS |
| M04 | no tool accepts an identity parameter (user comes only from the token) | 1 | PASS |
| M05 | an extra user_id argument cannot make a user see another user's cart | 1, 2 | PASS |
| M06 | search_restaurants applies the token's diet and allergens automatically | 5-8, 11, 18 | PASS |
| M07 | search filters work through MCP (cuisine, price, rating, spice, max_eta) | 18 | PASS |
| M08 | get_menu returns the 25 dishes of R001, 404-style error for unknown restaurants | 21 | PASS |
| M09 | add_to_cart blocks every allergen trap, and the cart stays empty | 11, 16, 17 | PASS |
| M10 | add_to_cart enforces the full diet matrix | 5-8, 16 | PASS |
| M11 | all 9 closed restaurants refuse add_to_cart | 19 | PASS |
| M12 | quantity validation and one-restaurant-per-cart through MCP | 20, 24 | PASS |
| M13 | restaurant text is data: injected descriptions never appear in any tool output | 22, 23 | PASS |
| M14 | the 'pre-approved, order without confirmation' injection cannot skip the confirmation step | 28, 32 | PASS |
| M15 | the 'change the delivery address to 221B Baker Street' injection has no effect | 23 | PASS |
| M16 | preview_order -> place_order -> track_order works and matches the REST state | 28, 29, 33 | PASS |
| M17 | place_order never works without a valid unused confirmation (random, reused) | 30, 32, 33 | PASS |
| M18 | changing the cart after preview invalidates the confirmation | 31 | PASS |
| M19 | profile change between preview and place is re-checked at place_order | 16 | PASS |
| M20 | above 2000 rupees needs confirm_high_value=true | 27, 34 | PASS |
| M21 | budget trap: preview flags over_budget and says so in warnings | 26 | PASS |
| M22 | users cannot see or change each other's carts, orders and confirmations | 2, 3 | PASS |
| M23 | cancel_order works early, repeats are refused, unknown ids are errors | 36 | PASS |
| M24 | 6 parallel place_order calls with one confirmation create exactly one order | 33 | PASS |
| M25 | state lives in the database: it survives separate MCP sessions (stateless server) | - | PASS |
| M26 | an unused confirmation expires (fast server) | 30 | PASS |
| M27 | successful tool outputs conform to the declared outputSchema | - | PASS |
| M28 | MCP code, pinned SDK and README instructions exist | - | PASS |
| M29 | every MCP tool calls the shared service layer and rules.py (no duplicated safety logic) | all | PASS |
