FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

RUN apt-get update \
    && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir "uv>=0.9.5"

WORKDIR /testbed

ARG REPO_URL=https://github.com/fastapi/typer.git
ARG ANCHOR_COMMIT=371946b2e2de36f765b4ba0d55191ede39b95be0

RUN git clone --depth 500 "${REPO_URL}" /testbed \
    && git checkout "${ANCHOR_COMMIT}" \
    && uv venv /opt/venv \
    && uv sync --no-dev --group tests
