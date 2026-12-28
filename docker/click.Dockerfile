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

ARG REPO_URL=https://github.com/pallets/click.git
ARG ANCHOR_COMMIT=fb0a8e1a6283e5267478120a6cc0a01909fff3b0

RUN git clone --depth 500 "${REPO_URL}" /testbed \
    && git checkout "${ANCHOR_COMMIT}" \
    && uv venv /opt/venv \
    && uv pip install --python /opt/venv/bin/python -e . "pytest>=8.0.0"
