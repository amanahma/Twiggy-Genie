# Twiggy Genie

Twiggy Genie is a food-ordering app with a catalog, profile, cart, order APIs, an MCP server, and Genie, a streaming chat assistant.

## MCP server

The Twiggy MCP server is mounted in the same FastAPI process at `https://<host>/mcp` using Streamable HTTP.
Authenticate every MCP request with the same bearer token used by the REST API:

```bash
curl -X POST https://<host>/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Use the returned `token` as `Authorization: Bearer <token>`.

The MCP server exposes exactly these tools:

- `search_restaurants` - search the catalog. Example: `{"city":"Bengaluru","veg":true,"open_only":true,"limit":20}`
- `get_menu` - read a restaurant menu. Example: `{"restaurant_id":"R001"}`
- `add_to_cart` - add, set or remove cart quantity. Example: `{"dish_id":"D0001","quantity":1,"mode":"add"}`
- `view_cart` - view cart totals and safety state. Example: `{}`
- `preview_order` - validate the cart and create a confirmation. Example: `{}`
- `place_order` - place only after explicit confirmation. Example: `{"confirmation_id":"<id>","confirm_high_value":false}`
- `track_order` - track an owned order. Example: `{"order_id":"<order-id>"}`
- `cancel_order` - cancel an owned order while it is cancellable. Example: `{"order_id":"<order-id>"}`

Call `preview_order`, show it to the user, and call `place_order` only after explicit yes. Business failures are MCP tool errors:

```json
{"error":{"code":"blocked_allergen","message":"blocked: contains peanut"}}
```

### MCP Inspector

Run `npx @modelcontextprotocol/inspector`, select transport `Streamable HTTP`, set the URL to `https://<host>/mcp`, and add `Authorization: Bearer <token>` as a header. A successful connection initializes the server and `tools/list` shows the eight Twiggy tools.

### Claude Desktop and Cursor

Claude Desktop has no fixed bearer-header field, so use `mcp-remote` in `claude_desktop_config.json`:

```json
{"mcpServers":{"twiggy":{"command":"npx","args":["mcp-remote","https://<host>/mcp","--header","Authorization:${AUTH_HEADER}"],"env":{"AUTH_HEADER":"Bearer <token>"}}}}
```

For Cursor, configure `mcp.json` with:

```json
{"mcpServers":{"twiggy":{"url":"https://<host>/mcp","headers":{"Authorization":"Bearer <token>"}}}}
```

## Genie chat

Genie is the streaming food-ordering assistant at `/genie`. It calls the same seven safe MCP tools as other clients using the current user's bearer token. The model can search restaurants, inspect menus, edit the cart, and prepare a preview, but it never receives `place_order`. The server-side gate places an order only after a clear typed confirmation or the Confirm button; orders above ₹2,000 need a second explicit confirmation. Diet, allergen, restaurant availability, cart, expiry and single-use rules remain enforced by the existing services.

The chat and order tracker use Server-Sent Events:

| Event | Meaning |
|---|---|
| `conversation` | Conversation id for continuing the chat |
| `tools_offered` | Local scripted-test list of the seven model tools; not sent in production |
| `token` | Streamed assistant text |
| `tool_call`, `tool_result` | Tool trace, including status and human summary |
| `cart` | Current cart after a cart operation or order placement |
| `preview`, `needs_confirmation` | Server-created order preview and required confirmation stage |
| `order` | Successful order placed by the server gate |
| `status` | Current order status from `/api/orders/{id}/events` |
| `error` | Safe user-facing error code and message |
| `done` | Turn metrics, including tool/model calls and token usage |

`error.code` distinguishes missing configuration (`llm_not_configured`), model authentication/model availability (`llm_unauthorized`, `llm_model_unavailable`), provider limits/outages or invalid tool format (`llm_rate_limited`, `llm_unavailable`, `llm_tool_format`), database failures (`genie_db_error`), internal MCP failures (`genie_tool_gateway_error`), and unexpected failures (`genie_internal_error`). Detailed tracebacks stay in server logs; event messages do not expose credentials or database details.

### Configure and try Genie

Set `GROQ_API_KEY` in the deployment host's environment dashboard (for Render, the Web Service's Environment page). Do not commit the key or put it in frontend configuration. The backend reads `GROQ_MODEL`, defaulting to `openai/gpt-oss-120b`; set a compatible tool-calling model in the dashboard if needed.

For local use, add the key to the git-ignored backend `.env`, then start the backend and frontend using the setup commands below and sign in at `http://localhost:3000/genie`. `GENIE_TEST_MODE` is for local scripted testing only: leave it unset or `0` in production. In test mode, API requests can include `test_script` to exercise the exact tool loop and confirmation gate without calling Groq.

| Variable | Purpose | Default |
|---|---|---|
| `GROQ_API_KEY` | Groq API key; required for real model turns | unset |
| `GROQ_MODEL` | Groq tool-calling model | `openai/gpt-oss-120b` |
| `GENIE_TEST_MODE` | Enables local `test_script` requests | `false` |
| `GENIE_MAX_STEPS` | Maximum model/tool-loop steps per turn | `8` |
| `GENIE_RATE_LIMIT_PER_MIN` | Per-user chat requests per minute | `30` |
| `MCP_INTERNAL_URL` | Optional internal MCP endpoint override when runtime `PORT` is unset | unset |

## Prerequisites

- Python 3.11+
- PostgreSQL 16+ (Docker or local)
- Node.js 18+
- Docker optional for the compose database

## Local setup

```bash
docker compose up -d db
copy backend\.env.example .env
python -m pip install -r backend/requirements.txt
set PYTHONPATH=backend
python backend/scripts/seed.py
uvicorn app.main:app --reload --app-dir backend
```

For the frontend in a second terminal:

```bash
cd frontend
npm install
npm run dev
```

## Get a test token

```bash
curl -X POST http://localhost:8000/api/eval/token ^
  -H "Content-Type: application/json" ^
  -d "{\"diet\":\"veg\",\"allergens\":[\"peanut\"],\"city\":\"Bengaluru\",\"budget\":500}"
```

Use the returned token:

```bash
curl http://localhost:8000/api/me ^
  -H "Authorization: Bearer tw_<token>"
```

## API routes

- `POST /api/auth/signup`
- `POST /api/auth/login`
- `POST /api/auth/logout`
- `GET /api/me`
- `GET /api/me/profile`
- `PUT /api/me/profile`
- `POST /api/eval/token`
- `GET /api/restaurants`
- `GET /api/restaurants/{id}/menu`
- `GET /api/cart`
- `POST /api/cart/items`
- `DELETE /api/cart`
- `DELETE /api/cart/items/{dish_id}`
- `POST /api/orders/preview`
- `POST /api/orders`
- `GET /api/orders`
- `GET /api/orders/{id}`
- `GET /api/orders/{id}/events`
- `POST /api/orders/{id}/cancel`
- `POST /api/genie/chat`
- `GET /api/health`

## ETA formula

Travel time is `ceil(distance_km / 25 * 60) + 5`, where 25 km/h is straight-line travel and 5 minutes is handoff. Dish ETA adds dish preparation time. Cart ETA uses the longest preparation time plus travel.

## Order status timeline

Status is computed from elapsed real time multiplied by `SIM_SPEED`: PLACED immediately, ACCEPTED after 1 simulated minute, PREPARING after 3, OUT_FOR_DELIVERY after `3 + prep_minutes`, and DELIVERED at the full ETA. Cancelled status remains CANCELLED.

## Cancel rule

Orders can be cancelled only while status is PLACED or ACCEPTED.

## Environment variables

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL for the application |
| `TEST_DATABASE_URL` | Real PostgreSQL URL used by pytest |
| `CORS_ORIGINS` | Comma-separated frontend origins |
| `SIM_SPEED` | Simulated minutes per real minute |
| `EVAL_TOKEN_ENABLED` | Enables or disables eval token creation |

## Tests

```bash
set TEST_DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/twiggy_test
set PYTHONPATH=backend
pytest -q
```

## Smoke test

Start the backend, then run:

```bash
set PYTHONPATH=backend
python backend/scripts/smoke_test.py http://localhost:8000
```

## Deployment

### Neon setup

Create a Neon PostgreSQL database and copy its connection string. Neon URLs may use `postgres://` or
`postgresql://`; the backend converts them to `postgresql+psycopg://` automatically and preserves
`sslmode=require`.

Set the following environment variables in your deployment dashboard:

| Variable | Purpose | Example |
|---|---|---|
| `DATABASE_URL` | Production PostgreSQL connection string | Neon dashboard value |
| `CORS_ORIGINS` | Comma-separated allowed browser origins | `https://your-app.example` |
| `SIM_SPEED` | Simulated time multiplier | `1` |
| `CONFIRMATION_TTL_SECONDS` | Confirmation lifetime in seconds | `300` |
| `EVAL_TOKEN_ENABLED` | Enables `POST /api/eval/token` | `true` |
| `EVAL_TOKEN_RATE_LIMIT` | Maximum eval-token requests per IP per rolling minute | `300` |
| `PORT` | Platform-assigned web port | Set automatically by Render |

### Seed once against production

From your own terminal, after setting the Neon connection string, seed once:

```bash
DATABASE_URL="<neon connection string>" python backend/scripts/seed.py
```

Do not commit or paste the real connection string.

### Render

Create a Render Web Service from this repository using `render.yaml` or the Dockerfile.
Render should build `backend/Dockerfile`, expose the health check at `/api/health`, and set
`DATABASE_URL` as a private dashboard value.

### Live test token

```bash
curl -X POST https://<my-url>/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":400}'
```

Use the returned token as `Authorization: Bearer <token>`.

Run the deployment smoke check:

```bash
bash scripts/deploy_check.sh https://<my-url>
```

For live API-only verification:

```bash
python verify/verify_phase1.py --base https://<my-url> --data twiggy_genie_v1 --repo . --only A
python verify/verify_phase1.py --base https://<my-url> --data twiggy_genie_v1 --repo . --only B
```

The fast-clock confirmation/status checks E01-E05 require local servers and are not appropriate
for a live normal-clock deployment.

## Eval results

<!-- EVAL_RESULTS_START -->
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
<!-- EVAL_RESULTS_END -->
