# Build from the repo root: docker build -f agents/Dockerfile .
FROM python:3.12-slim
WORKDIR /app
COPY agents/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY agents/host.py .
COPY specs/agent-definitions ./specs/agent-definitions
ENV PYTHONUNBUFFERED=1
EXPOSE 8088
CMD ["python", "host.py"]
