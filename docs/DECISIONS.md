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
