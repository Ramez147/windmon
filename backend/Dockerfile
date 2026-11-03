# Build context: repository root (so db/seed is reachable from later stages)

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/app ./app

# Dev/test image: editable install so a bind-mounted ./backend is picked up
FROM base AS dev
RUN pip install -e ".[dev]"
COPY backend/tests ./tests

FROM base AS runtime
RUN pip install . \
    && useradd --create-home --uid 10001 windmon
USER windmon
