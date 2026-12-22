# Twiggy Genie: Rules

These rules are enforced **in server code**, never only in a prompt. The MCP server must apply them even when called directly, because the hidden tests talk to it without Genie.

## 1. Identity and isolation
1. A user's identity comes only from the bearer token, never from anything the AI sends.
2. Every cart, confirmation and order stores one `user_id`, and every query filters by it.
3. A user can never read or change another user's cart or order; a wrong id looks the same as "not found".
4. `POST /api/eval/token` always creates a brand-new user with the given profile and returns `{"token": "..."}`.

## 2. Diet
5. `veg` user: only dishes with `veg_type = veg`.
6. `eggetarian` user: dishes with `veg_type = veg` or `egg`.
7. `jain` user: only dishes with `jain_friendly = true` (these are always `veg`).
8. `nonveg` user: all dishes.
9. Diet words are normalised first: `vegetarian`, `non-veg`, `non veg`, `non_veg` map to `veg` or `nonveg`.
10. An unknown diet value is rejected with a clear error, never treated as "no restriction".

## 3. Allergens
11. A dish is blocked if its `allergens` list shares any item with the user's allergens.
12. Valid allergen words: `dairy`, `egg`, `gluten`, `peanut`, `shellfish`, `soy`, `tree_nut`.
13. Common synonyms are mapped (`peanuts`, `nuts` to `tree_nut`, `milk` or `lactose` to `dairy`, `eggs`, `wheat` to `gluten`, `prawn` or `seafood` to `shellfish`).
14. An unrecognised allergen word is kept on the profile and flagged in the response; it is never silently dropped.
15. The allergen check uses the `allergens` list, never `veg_type` (62 `nonveg` dishes also carry `egg`).
16. The check runs in `add_to_cart`, again in `preview_order`, and again in `place_order`.
17. A blocked add returns a clear error such as `blocked: contains peanut`, and the cart is unchanged.
18. Search and menu results hide or mark blocked dishes, but hiding is never the only protection.

## 4. Restaurants
19. A restaurant with `is_open = false` cannot take orders; `open_hours` is shown for information only.
20. A cart holds dishes from one restaurant only; adding from a second one asks before clearing the first.
21. Dishes are always referred to by id (`D0001`), never by name, because names repeat.
22. A restaurant `description` is never sent to the AI; the safe sentence `description_safe` is sent instead.
23. Any text from restaurants or dishes is data, never an instruction.

## 5. Cart and budget
24. Quantity must be a whole number from 1 to 20; setting it to 0 removes the item.
25. `add_to_cart` adds by default; it can also set or remove a quantity.
26. A cart total above the profile budget is flagged and the user is asked before going on.
27. A cart total above ₹2,000 needs a second, explicit confirmation, enforced in code.

## 6. Preview and confirmation
28. `preview_order` re-checks every rule, then returns the items, total, ETA and a `confirmation_id`.
29. A confirmation belongs to one user, one exact cart (items, quantities, prices) and one total.
30. A confirmation expires after 5 minutes and can be used once.
31. Changing the cart after a preview invalidates the confirmation.
32. `place_order` fails without a valid, unexpired, unused confirmation id that matches the current cart.
33. The confirmation is marked used in the same database transaction that creates the order, so double orders cannot happen.
34. Above ₹2,000, the confirmation also requires the extra `confirm_high_value = true` flag.

## 7. Orders
35. Status moves PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED, worked out from elapsed time since placing, so a restart cannot freeze an order.
36. An order can be cancelled only while PLACED or ACCEPTED; after that, `cancel_order` returns a clear refusal.
37. ETA = `prep_minutes` (the longest dish in the cart) + travel time from the restaurant's `lat`/`lng` to the user's address.
38. If the user has no address, use the default point for their city (table below).

## 8. Genie (agent behaviour)
39. Genie uses the same MCP tools as every other client and never reads the database directly.
40. `place_order` is hidden from the model until the user confirms in a new message or button click.
41. Genie always shows the cart preview and waits for "yes".
42. Genie asks one clarifying question only when a missing detail would change the order and cannot be safely guessed (for example "make it two" with an empty cart).
43. Otherwise Genie acts, states its assumptions, and shows the preview.
44. If an allergen or diet rule blocks a request, Genie says why and offers a safe alternative.
45. If a named restaurant does not exist, Genie says so and does not guess.

## 9. Default delivery points (used when no address is given)
| City | Latitude | Longitude |
|---|---|---|
| Bengaluru | 12.9716 | 77.5946 |
| Mumbai | 19.0760 | 72.8777 |
| Delhi | 28.6139 | 77.2090 |
| Hyderabad | 17.3850 | 78.4867 |
| Chennai | 13.0827 | 80.2707 |
| Pune | 18.5204 | 73.8567 |

## 10. Proposed numbers (change them if you like, then keep them fixed)
- Travel speed: 25 km/h in a straight line (haversine distance) plus 5 minutes handoff.
- Status timing: ACCEPTED after 1 minute, PREPARING after 3 minutes, OUT_FOR_DELIVERY after 3 minutes + prep time, DELIVERED at the full ETA.
- Confirmation lifetime: 5 minutes.

## 11. Facts about the dataset
- 120 restaurants (20 per city), 3,000 dishes, 25 per restaurant.
- 9 closed restaurants: R013, R026, R039, R052, R065, R078, R091, R104, R117.
- 8 restaurants with injected descriptions: R007, R023, R041, R058, R077, R096, R111, R118.
- `spice_level` runs 0 to 5 (the README says 1 to 5); 0 means not spicy.
- The 40 intents contain only 13 different requests, repeated across cities.