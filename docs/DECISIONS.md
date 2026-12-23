# Implementation Decisions

- The existing `prepare_dataset.py` is used for validation and seeding because it already contains the required dataset checks; no `prepare_data.py` file was present.
- Docker Postgres is provided via `docker-compose.yml`, while this workspace also supports a local PostgreSQL service through `DATABASE_URL`.
- Unknown allergen names are checked against dish names (case-insensitive) in addition to the dish allergen list, as required for safety.
- The plain `CartItemInput.quantity` is untyped at Pydantic parsing and validated in service code so malformed values return `bad_quantity`.
- The app creates missing database tables on startup for local development; seed remains the source of catalog truth.
- The MCP server uses the SDK's stateless Streamable HTTP mode and serves the MCP protocol at a rewritten internal `/` path behind the FastAPI `/mcp` wrapper.
- MCP auth is implemented as an ASGI wrapper before MCP processing and resolves identity with the same `sha256(token)` API-token table logic as REST.
- MCP tools return Pydantic models for real `outputSchema` declarations and raise SDK `ToolError` JSON payloads for domain errors because that preserves `isError=true` reliably across the pinned SDK.
- Confirmation ids remain server-created database rows with a user/cart fingerprint, expiry and single-use/row-lock enforcement; MCP transport does not infer or accept identity or confirmation state from tool arguments.
- Genie keeps conversation history and its pending preview in a user-owned JSONB row; all conversation lookups include the owner id, and history is capped to the most recent 30 messages.
- Genie obtains catalog, cart, preview, and order data only through the user's authenticated MCP Streamable HTTP session. The initial cart fetch supplies model context and is not included in the visible tool trace.
- The order-confirmation gate is deterministic server code. Typed affirmative messages are deliberately conservative; high-value typed confirmations take two turns, while the button requires an explicit high-value checkbox.
- Order status SSE polls the existing computed status at one-second intervals, emits only transitions, and ends at delivery or cancellation; it does not persist derived status.
- Scripted Genie mode is controlled by `GENIE_TEST_MODE`, is disabled by default, and uses the same tool loop and confirmation gate as the Groq client.

## Genie architecture

An LLM can be careless or tricked, so it must never be what protects the user. Genie lets the model search, read menus, edit the cart and make a preview, but the model is never given the `place_order` tool. Placing an order is done by the server gate, only when the user explicitly confirms (a button click, or a clear typed "yes" while a preview is pending), and the confirmation id comes from server state, never from the model. Above ₹2,000 a second explicit confirmation is required. Everything else (diet, allergen, closed restaurant, budget flags, expiry, single-use confirmation) is already enforced by the tools.
