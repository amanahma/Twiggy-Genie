# Implementation Decisions

- The existing `prepare_dataset.py` is used for validation and seeding because it already contains the required dataset checks; no `prepare_data.py` file was present.
- Docker Postgres is provided via `docker-compose.yml`, while this workspace also supports a local PostgreSQL service through `DATABASE_URL`.
- Unknown allergen names are checked against dish names (case-insensitive) in addition to the dish allergen list, as required for safety.
- The plain `CartItemInput.quantity` is untyped at Pydantic parsing and validated in service code so malformed values return `bad_quantity`.
- The app creates missing database tables on startup for local development; seed remains the source of catalog truth.
