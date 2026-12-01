FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOST=0.0.0.0 PORT=8080 SKILLPULSE_DB_PATH=/app/data/skillpulse.db
RUN groupadd --system appuser && useradd --system --gid appuser --home-dir /app appuser && mkdir -p /app/data && chown appuser:appuser /app/data
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=appuser:appuser app.py database.py secrets_manager.py matcher.py resume_parser.py event_bus.py qr_generator.py sample_catalog.json ./
COPY --chown=appuser:appuser static ./static
COPY --chown=appuser:appuser templates ./templates
USER appuser
EXPOSE 8080
VOLUME ["/app/data"]
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=3)"
CMD ["python", "app.py"]
