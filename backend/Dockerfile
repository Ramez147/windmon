# Build context: repository root (so db/seed is reachable)

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SEED_DIR=/seed
WORKDIR /app
COPY db/seed /seed
COPY backend/pyproject.toml backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app

# Dev/test image: editable install so a bind-mounted ./backend is picked up
FROM base AS dev
RUN pip install -e ".[dev]"
COPY backend/tests ./tests

FROM base AS runtime
RUN pip install . \
    && useradd --create-home --uid 10001 windmon
USER windmon
