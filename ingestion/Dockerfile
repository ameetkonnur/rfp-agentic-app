FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000 \
    PORTAL_DIR=/app/mockup \
    WEB_DIR=/app/web/dist \
    AGENT_SPEC_PATH=/app/specs/agent-definitions/ingestion.agent.yaml \
    AGENT_SPEC_SCHEMA_PATH=/app/specs/agent-spec/agent-spec.schema.json

WORKDIR /app

COPY ingestion/requirements.txt /app/ingestion/requirements.txt
RUN pip install --no-cache-dir -r /app/ingestion/requirements.txt

COPY ingestion/src /app/ingestion/src
COPY specs /app/specs
COPY mockup /app/mockup
COPY --from=web /web/dist /app/web/dist

ENV PYTHONPATH=/app/ingestion/src

RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app/data

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "uvicorn ingestion_service.main:app --host 0.0.0.0 --port ${PORT}"]
