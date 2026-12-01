# Stage 1: Patched Python base
FROM public.ecr.aws/docker/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS base

RUN apt-get update \
    && apt-get install -y --no-install-recommends --only-upgrade \
        libzstd1 \
        passwd \
    && rm -rf /var/lib/apt/lists/*


# Stage 2: Install application dependencies
FROM base AS builder

WORKDIR /build

COPY requirements.txt ./

RUN python -m pip install --no-cache-dir --upgrade pip==26.3 \
    && python -m venv --without-pip /opt/venv \
    && python -m pip --python /opt/venv install --no-cache-dir -r requirements.txt \
    && python -m pip --python /opt/venv check


# Stage 3: Production runtime
FROM base AS runtime

WORKDIR /app

# Remove unnecessary Python package installation tools
RUN python -m pip uninstall -y pip \
    && rm -rf /usr/local/lib/python3.12/ensurepip

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8080 \
    SKILLPULSE_DB_PATH=/app/data/skillpulse.db

COPY --from=builder /opt/venv /opt/venv

RUN groupadd --system appuser \
    && useradd --system --gid appuser --home-dir /app appuser \
    && mkdir -p /app/data \
    && chown appuser:appuser /app/data

COPY --chown=appuser:appuser app.py database.py secrets_manager.py matcher.py resume_parser.py event_bus.py qr_generator.py sample_catalog.json ./
COPY --chown=appuser:appuser static ./static
COPY --chown=appuser:appuser templates ./templates

USER appuser

EXPOSE 8080

VOLUME ["/app/data"]

HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3)"

CMD ["python", "app.py"]
