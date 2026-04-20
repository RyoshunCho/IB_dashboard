## Goal

Enable this project to run against Neon-hosted PostgreSQL using a standard `DATABASE_URL` from `config/.env`, while preserving compatibility with existing local PostgreSQL setups that use `DB_HOST`-style variables.

## Scope

- Load `config/.env` during application startup and scripts that rely on environment configuration.
- Update the PostgreSQL client to prefer `DATABASE_URL` when present.
- Preserve fallback behavior for `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`.
- Support Neon connection parameters such as `sslmode=require` without custom Neon-only code paths.
- Add focused tests for DSN selection behavior.

## Design

### Environment loading

Introduce a small shared environment bootstrap module that loads `config/.env` from the repository root if it exists. Import it early from the backend entrypoints and database client so local execution matches the documented setup.

### Database connection behavior

`db/postgres_client.py` will:

- prefer `DATABASE_URL` when defined
- otherwise build a DSN from discrete `DB_*` variables
- keep using `psycopg2` and `ThreadedConnectionPool`

This keeps the current runtime model intact while allowing Neon URLs to pass through directly, including SSL parameters.

### Compatibility

No Neon-specific branching will be added. Neon support is achieved through standard PostgreSQL connection strings, which also avoids divergence between cloud and local database setups.

### Testing

Add unit tests covering:

- `DATABASE_URL` takes precedence over `DB_*`
- fallback DSN generation still works
- `.env` bootstrap can load the project config file path without crashing when the file is absent

## Risks

- Environment variables are currently read at import time in several places, so bootstrap ordering matters.
- Existing local workflows may rely on undocumented variable names such as `JWT_SECRET`; avoid changing unrelated behavior during this task.

## Success Criteria

- A Neon connection string placed in `config/.env` can be used by the backend without manual env export.
- Existing local PostgreSQL workflows continue to work.
- Tests for connection configuration pass.
