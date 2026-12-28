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

ARG REPO_URL=https://github.com/Delgan/loguru.git
ARG ANCHOR_COMMIT=cc5d4bf3583700004683b552faa60cda9252bf47

RUN git clone --depth 500 "${REPO_URL}" /testbed \
    && git checkout "${ANCHOR_COMMIT}" \
    && uv venv /opt/venv \
    && uv pip install --python /opt/venv/bin/python -e . "pytest==8.3.2" "pytest-cov>=5.0.0" "colorama==0.4.6" "freezegun==1.5.0"
