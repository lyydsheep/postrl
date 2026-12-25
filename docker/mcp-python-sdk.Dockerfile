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

ARG REPO_URL=https://github.com/modelcontextprotocol/python-sdk.git
ARG ANCHOR_COMMIT=cd8cbdc11b0e4cde4e893850a42bc91c776c012b

RUN git clone --depth 150 "${REPO_URL}" /testbed \
    && git checkout "${ANCHOR_COMMIT}" \
    && uv sync --frozen --no-group docs --group dev
