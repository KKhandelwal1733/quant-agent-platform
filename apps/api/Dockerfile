FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Kolkata \
    PORT=8000 \
    PYTHONPATH=/app:/app/packages/contracts/src:/app/packages/ledger_db/src

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    tzdata \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY apps/api/requirements.txt /app/apps/api/requirements.txt
RUN pip install --no-cache-dir -r /app/apps/api/requirements.txt

COPY apps/api /app/apps/api
COPY agents /app/agents
COPY packages /app/packages
COPY mcp_servers /app/mcp_servers
COPY scripts /app/scripts
COPY .agents /app/.agents

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/artifacts/runs /app/artifacts/audit_logs /app/artifacts/onboarding \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/portfolio/status || exit 1

CMD ["sh", "-c", "uvicorn apps.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
