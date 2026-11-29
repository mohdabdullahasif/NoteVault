# NoteVault

Production-grade FastAPI notes REST API with Argon2id password hashing, rotating refresh tokens with reuse detection, JWT `jti` blacklisting, many-to-many tags, Redis/in-memory rate limiting, Alembic migrations, local semantic search and tag suggestions, Docker Compose, and a Streamlit client.

## Architecture

```
Client (Streamlit / Swagger / curl)
  -> FastAPI (/api/v1): routers -> services -> repositories -> SQLAlchemy -> PostgreSQL / SQLite
  -> Rate Limiter & Blacklist: Redis (with in-memory fallback)
  -> AI Module: local embeddings (semantic & hybrid search, TF-IDF + nearest-neighbor tagger)
```

## OWASP API Top 10 Security Review

- **Broken Object Level Authorization (API1)**: Every note/tag query is scoped by `user_id = current_user.id`; cross-user access returns `404`.
- **Broken Authentication (API2)**: Argon2id password hashing, 15-min JWTs with unique `jti`, hashed 7-day refresh tokens with rotation, reuse detection revoking the entire token family, `logout` blacklisting, `logout-all`, and constant-message login errors with account lockout backoff.
- **Unrestricted Resource Consumption (API4)**: Sliding-window rate limits on `/auth/login`, `/auth/register`, `/auth/refresh`, and per-user global limits returning `429` with `Retry-After`, plus request body size limits.
- **Security Misconfiguration (API8)**: CORS allowlist from env, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), no secrets in repo, non-root Docker user.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn notevault.main:app --reload
```

Open `http://127.0.0.1:8000/docs`.

## Docker

```bash
docker compose up --build
```

## Streamlit Client

```bash
streamlit run client/app.py
```

## Tests and Evaluation

```bash
ruff check src/ tests/
mypy src/
pytest tests/ -v --cov=notevault
python scripts/evaluate_search.py
```

## License

MIT © 2026 mohdabdullaha
