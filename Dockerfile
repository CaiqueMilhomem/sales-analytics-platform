FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first (cached layer while the code changes).
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project

# Project in editable mode: the source mounted at /app by docker compose is what runs.
COPY src ./src
RUN uv sync --frozen

EXPOSE 8000
CMD ["uvicorn", "sales_analytics.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
