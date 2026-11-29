FROM python:3.11-slim AS builder

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.11-slim
RUN useradd -m -u 10001 appuser
WORKDIR /app
COPY --from=builder /install /usr/local
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY src/ ./src/

USER appuser
EXPOSE 8000
# Railway injects $PORT; fall back to 8000 for local Docker Compose
CMD ["sh", "-c", "alembic upgrade head && uvicorn notevault.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
