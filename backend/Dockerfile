# NoctisGuard backend: FastAPI + simulation + trained sleep model.
# Build from the repository root (the backend reads ../contracts):
#   docker build -f backend/Dockerfile -t noctisguard-backend .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    NOCTIS_HISTORY_DB=/data/history.sqlite

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Shared contract (layouts, protocol) and the app. The pipeline and raw data are not needed at runtime.
COPY contracts/ contracts/
COPY backend/app/ backend/app/
COPY backend/data/model.joblib backend/data/metrics.json backend/data/demo_moments.json backend/data/
COPY backend/data/nights/ backend/data/nights/

RUN useradd --create-home --uid 10001 noctis \
    && mkdir -p /data && chown noctis:noctis /data
USER noctis
WORKDIR /app/backend
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
