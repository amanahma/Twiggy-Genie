# Twiggy Genie

Twiggy Genie is a Phase 1 food commerce backend and web UI. It exposes the catalog, profile, cart, preview, order and status APIs. It does not include the later MCP server or Genie agent.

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
- `POST /api/orders/{id}/cancel`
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
