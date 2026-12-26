# 🧞 Twiggy Genie
 
Order food safely from any AI assistant over MCP, or from Genie, the built-in streaming chat.
Diet, allergen and confirmation rules are enforced by the server, not by the prompt.
 
## Live demo
 
| What | Link |
|---|---|
| Web app | https://twiggy-genie-five-ruby.vercel.app |
| API | https://twiggy-genie-7rgx.onrender.com |
| MCP endpoint | `https://twiggy-genie-7rgx.onrender.com/mcp` |
 
The free server may take up to a minute to wake on the first request.
 
## Get a test token
 
```bash
curl -X POST https://twiggy-genie-7rgx.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
 
Use the returned `token` as `Authorization: Bearer <token>`, for both the REST API and MCP.
 
## Highlights
 
- **Safety in code:** a dish that breaks the diet or contains a listed allergen is refused.
- **No order without confirmation:** `place_order` needs an unexpired, single-use id tied to the exact cart. Above ₹2,000 it asks twice.
- **Untrusted text:** restaurant descriptions are never sent to the AI.
- **Genie:** streaming replies, visible tool calls, live cart and order tracking.
 
```mermaid
flowchart LR
  A[Claude / Cursor / Inspector] -->|MCP| M[MCP server]
  W[Web app] --> G[Genie agent]
  W --> R[REST API]
  G -->|MCP| M
  M --> S[Services and safety rules]
  R --> S
  S --> D[(Postgres)]
```
 
## Eval results
 
<!-- EVAL_RESULTS_START -->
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
 
<details>
<summary>Show all 30 intents</summary>
 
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
 
</details>
<!-- EVAL_RESULTS_END -->
 
Notes: measured at commit `6c1d02c`, before later Genie search fixes. From the token counts, the estimated cost is about $0.015 for the run, using a third-party list price of $0.15 / $0.60 per million tokens. Failures and disputed cases are in [docs/EVAL_LOG.md](docs/EVAL_LOG.md).
 
## MCP server
 
The Twiggy MCP server is mounted in the same FastAPI process at `https://<host>/mcp` using Streamable HTTP.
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
 
## Run locally
 
Needs Python 3.11+, Node.js 18+ and PostgreSQL 16+ (Docker optional). Commands are for Windows Command Prompt.
 
```bat
docker compose up -d db
copy backend\.env.example .env
python -m pip install -r backend/requirements.txt
set PYTHONPATH=backend
python backend/scripts/seed.py
uvicorn app.main:app --reload --app-dir backend
```
 
In a second terminal:
 
```bat
cd frontend
npm install
npm run dev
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
 
### Web app (Vercel)
 
Set the root directory to `frontend` and `NEXT_PUBLIC_API_URL` to the API address. Add the Vercel address to `CORS_ORIGINS` on Render.
 
### Check a deployment
 
```bash
bash scripts/deploy_check.sh https://<my-url>
python verify/verify_phase1.py --base https://<my-url> --data twiggy_genie_v1 --repo . --only A
```
 
## More documents
 
- [ARCHITECTURE.md](ARCHITECTURE.md): design and trade-offs
- [RULES.md](RULES.md): safety rules
- [docs/DECISIONS.md](docs/DECISIONS.md): decisions made while building
- [docs/EVAL_LOG.md](docs/EVAL_LOG.md): eval failures and fixes

## Test login
 
Web app: https://twiggy-genie-five-ruby.vercel.app

You can sign up with your own account.
 
## Feature status
 
| Feature | Status |
|---|---|
| Sign up, login, profile (address, diet, allergens, budget) | Done |
| Commerce API, ETA, closed restaurants, order lifecycle | Done |
| MCP server with 8 tools and per-user tokens | Done |
| Genie chat: streaming, tool trace, live cart, confirm before ordering | Done |
| Multi-turn edits ("make it two", "swap for less spicy") | Partly tested |
| Guardrails for profile diet and allergens, over ₹2,000, injected text | Done |
| Allergies mentioned only in chat | Rely on the model, not enforced in code |
| Evals | Done, 18/30, 0 violations |
| Live order tracking | Done |
| Voice (speech in and out, best in Chrome) | Done (bonus) |
| Order preference memory, Hinglish, group orders, weather suggestions | Not built |
 
## AI usage log
 
| Tool | Used for |
|---|---|
| Claude | Planning, phase prompts, verification scripts, eval judge, debugging help, UI styling, voice buttons |
| GitHub Copilot (agent mode) | Most backend, MCP, Genie and frontend code, tests and docs |
| Groq `openai/gpt-oss-120b` | The model Genie runs on |
 
I ran the checks, deployed the app and tested it by hand. Problems found this way are recorded in [docs/EVAL_LOG.md](docs/EVAL_LOG.md).
 
 
