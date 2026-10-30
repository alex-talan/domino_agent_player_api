FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/ai-core:/app/src \
    APP_HOST=0.0.0.0 \
    APP_PORT=8000

WORKDIR /app
COPY requirements.txt ./
COPY ai-core/ ./ai-core/
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY src/ ./src/
COPY prompts/ ./prompts/
RUN useradd --create-home --uid 10001 domino
USER domino

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=3).close()"
CMD ["python", "-m", "domino_player"]
