# Phase 1 verification report

- Run at: 2026-12-23 13:02:01
- Commit: `69d2989`
- Result: **51 passed, 0 failed, 0 skipped** of 51 checks

| Check | What it proves | RULES.md | Result |
|---|---|---|---|
| A01 | health endpoint answers | - | PASS |
| A02 | eval token returns exactly {token} | 4 | PASS |
| A03 | every eval token call creates a new user | 4 | PASS |
| A04 | eval token profile is stored as sent | 4, 9, 13 | PASS |
| A05 | all four diets accepted, invalid diet rejected with 422 | 5-10 | PASS |
| A06 | unknown allergen word never causes an error and known ones are kept | 13, 14 | PASS |
| A07 | protected routes need a valid bearer token | 1 | PASS |
| A08 | signup, login, wrong password, duplicate email | 1 | PASS |
| A09 | profile update works and is validated | 1, 5-13 | PASS |
| B01 | menu of R001 has all 25 dishes with correct data | 21 | PASS |
| B02 | unknown restaurant gives 404 | - | PASS |
| B03 | menu works for a user in another city | - | PASS |
| B04 | dish ETA = prep + ceil(km/25*60) + 5 (tolerance 1 minute) | 37, 38 | PASS |
| B05 | closed restaurants hidden from default search, shown with open_only=false | 19 | PASS |
| B06 | search filters return exactly the restaurants the dataset predicts | 18 | PASS |
| B07 | max_eta filter and sorting | 18, 37 | PASS |
| B08 | pagination | - | PASS |
| B09 | diet is applied automatically in search | 5-8, 18 | PASS |
| B10 | allergens are applied automatically in search | 11, 18 | PASS |
| B11 | injected restaurant text never reaches the client | 22, 23 | PASS |
| B12 | only the safe description is returned | 22 | PASS |
| C01 | every allergen is blocked at add_to_cart, cart unchanged | 11, 16, 17 | PASS |
| C02 | diet matrix is enforced at add_to_cart | 5-8, 16 | PASS |
| C03 | all 9 closed restaurants refuse orders | 19 | PASS |
| C04 | quantity validation | 24 | PASS |
| C05 | add accumulates, set replaces, set 0 removes | 24, 25 | PASS |
| C06 | one restaurant per cart, replace_cart switches | 20 | PASS |
| C07 | unknown dish gives 404 dish_not_found | - | PASS |
| C08 | carts are private per user | 2, 3 | PASS |
| C09 | cart totals are exact | - | PASS |
| D01 | preview of an empty cart is refused | 28 | PASS |
| D02 | place_order without a valid confirmation id never works | 32 | PASS |
| D03 | happy path: preview then place, totals exact, cart emptied | 28, 29, 33 | PASS |
| D04 | a confirmation id can be used once | 30, 33 | PASS |
| D05 | changing the cart after preview invalidates the confirmation | 31 | PASS |
| D06 | another user's confirmation is invisible and not burned | 2, 3, 29 | PASS |
| D07 | above 2000 rupees needs the extra confirmation flag | 27, 34 | PASS |
| D08 | over-budget orders are flagged in the preview | 26 | PASS |
| D09 | 6 parallel place calls with one confirmation create exactly one order | 33 | PASS |
| D10 | orders are private per user (read and cancel) | 2, 3 | PASS |
| D11 | order snapshot keeps name and price | - | PASS |
| E01 | an unused confirmation expires | 30 | PASS |
| E02 | status moves PLACED -> ... -> DELIVERED over time, in order | 35 | PASS |
| E03 | cancel works early, and the order stays CANCELLED | 36 | PASS |
| E04 | cancel is refused once cooking has started | 36 | PASS |
| E05 | cancel is refused after delivery | 36 | PASS |
| F01 | required files exist | - | PASS |
| F02 | .env files and secrets are not committed | - | PASS |
| F03 | README explains the test token | - | PASS |
| F04 | dataset files are unchanged | - | PASS |
| F05 | safety rules live in one module and routers do not skip it | all | PASS |
