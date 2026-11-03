# Build context: repository root

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY dashboard/pyproject.toml ./
COPY dashboard/windmon_dashboard ./windmon_dashboard

FROM base AS dev
RUN pip install -e ".[dev]"
COPY dashboard/tests ./tests

FROM base AS runtime
RUN pip install . \
    && useradd --create-home --uid 10001 windmon
USER windmon
EXPOSE 8501
CMD ["streamlit", "run", "windmon_dashboard/app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
