# Build context: repository root (the simulator reads db/seed)

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    SEED_DIR=/seed
WORKDIR /app
COPY db/seed /seed
COPY simulator/pyproject.toml ./
COPY simulator/windsim ./windsim

FROM base AS dev
RUN pip install -e ".[dev]"
COPY simulator/tests ./tests

FROM base AS runtime
RUN pip install . \
    && useradd --create-home --uid 10001 windmon
USER windmon
CMD ["python", "-m", "windsim.main"]
