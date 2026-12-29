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

ARG REPO_URL=https://github.com/encode/starlette.git
ARG ANCHOR_COMMIT=a82d6354056b4a4e6454d95868677077b7fbb60d

RUN git clone --depth 500 "${REPO_URL}" /testbed \
    && git checkout "${ANCHOR_COMMIT}" \
    && uv venv /opt/venv \
    && uv sync --group dev
