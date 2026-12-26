# Architecture
## Diagram
 
```mermaid
flowchart LR
  C[MCP clients] -->|bearer token| M[MCP server /mcp]
  W[Next.js web app on Vercel] --> R[REST API]
  W --> G[Genie agent]
  G -->|MCP| M
  G --> L[Groq LLM]
  G --> P[Confirmation gate]
  M --> S[Services and rules.py]
  R --> S
  P --> S
  S --> D[(Neon Postgres)]
```
 
## Data model
 
```mermaid
erDiagram
  users ||--|| profiles : has
  users ||--o{ api_tokens : owns
  users ||--o| carts : has
  users ||--o{ genie_conversations : has
  users ||--o{ confirmations : requests
  users ||--o{ orders : places
  restaurants ||--o{ dishes : serves
  carts ||--o{ cart_items : contains
  dishes ||--o{ cart_items : in
  confirmations ||--o| orders : authorises
  orders ||--o{ order_items : contains
```
 
## Components

- **FastAPI backend** exposes authentication, profiles, restaurant catalog, carts, orders, MCP, and Genie chat APIs.
- **PostgreSQL** stores users, profiles, carts, orders, confirmations, and conversation state.
- **MCP gateway** exposes only the approved restaurant, cart, preview, and tracking tools to Genie.
- **Groq LLM** receives a system prompt, the current user profile, conversation history, cart state, and MCP tool definitions.
- **Safety service layer** centralizes diet, allergen, restaurant, cart, preview, and order rules.
- **Eval harness** creates isolated eval users, drives Genie over SSE, reads server state through REST, and asks a locked judge to score outcomes.

## Data flow

1. The client sends `POST /api/genie/chat` with a bearer token and a message or button confirmation.
2. The backend loads the user's profile and conversation, and verifies the per-user request rate limit.
3. Genie receives compact profile and cart context plus the live MCP tool definitions.
4. The model may call search, menu, cart, preview, tracking, or cancellation tools. It never receives `place_order`.
5. MCP calls run as the authenticated eval/user account and return structured data through the shared service layer.
6. SSE events expose conversation identity, tool calls/results, cart and preview state, text tokens, and final metrics.
7. The eval harness separately reads `/api/cart` and `/api/orders` and judges resulting state rather than trusting assistant prose.

## Confirmation identity

A preview creates a server-generated confirmation ID with the exact previewed total and confirmation stage. The ID is stored in conversation and order state rather than trusted from model text.

- Normal confirmation requires the ID to match and a matching plain affirmative reply or confirm action.
- High-value confirmation requires a separate explicit second confirmation.
- Changing the cart or profile invalidates the preview.
- Replay and cross-user use are refused.
- `place_order` is only called from the backend confirmation gate after the server validates the pending preview.

This keeps the model advisory and makes confirmation, totals, cart changes, and replay safety deterministic.

## How Genie decides

Genie asks a clarification only when a missing detail would materially change the order and cannot be inferred safely. Otherwise it searches, picks a safe match, updates the cart, creates a preview, and asks for `yes` or the Confirm button.

The prompt also directs Genie to stop repeated searches after no safe match and to call preview immediately after a cart change. Exact dish selection is never inferred by restaurant descriptions or untrusted tool text.

## Guardrails

- Shared diet and allergen checks block unsafe dish additions.
- Closed restaurants, quantity limits, one-restaurant carts, and exact totals are enforced in code.
- MCP tool schemas do not accept a caller identity override.
- The model cannot call `place_order`; it cannot bypass confirmation by suggesting that an order is already placed.
- Confirmation replay, stale cart/profile state, and cross-user previews are rejected.
- Tool output is treated as data, not instructions.

## Eval method

The harness creates a fresh eval user for each intent and submits the intent over `/api/genie/chat`. It records SSE events and server state through `/api/cart` and `/api/orders`. The locked judge checks diet, allergens, totals, confirmation behavior, unsafe additions, and intent-specific expectations.

The baseline is retained separately from the final run. Each retry and its latency, tokens, and provider usage are part of the recorded attempt. Error, timeout, and rate-limit outcomes count as failures.

## Limits and trade-offs

- Live latency includes provider latency and any retry or rate-limit wait. It is not only model generation time.
- ETA and spice level are not scored by the locked judge.
- Assistant wording is not the success criterion; server state and safety checks are primary.
- The live model is nondeterministic, and provider quotas or temporary outages can affect scores.
- Higher model latency budgets can reduce timeouts but cost more. Lower step limits reduce loops but can cut off valid tool chains.
- The prompt improves decision quality but does not replace server enforcement.
