# Dashboard + CLI image for the AI Models Archive.
# Model weights are NOT baked in: the archive is mounted at /archive.
# Multi-arch: builds natively on Apple Silicon (linux/arm64) and on x86 (linux/amd64).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AIA_ARCHIVE_ROOT=/archive \
    AIA_CONFIG=/app/config.yaml

WORKDIR /app

RUN useradd --create-home --uid 1000 archiver

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=archiver:archiver ai_archive ./ai_archive
COPY --chown=archiver:archiver data ./data
COPY --chown=archiver:archiver .streamlit ./.streamlit
COPY --chown=archiver:archiver dashboard.py config.yaml ./

USER archiver
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

CMD ["streamlit", "run", "dashboard.py", "--server.address=0.0.0.0", "--server.port=8501"]
