# API «Ракурс». Аргумент ML=0 збирає полегшений образ без PyTorch (режим TF-IDF).
FROM python:3.12-slim

ARG ML=1
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HOME=/tmp/hf
WORKDIR /app

COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
 && if [ "$ML" = "1" ]; then pip install --no-cache-dir -r requirements-ml.txt; fi

COPY app app
COPY pipeline pipeline
COPY migrations migrations
COPY alembic.ini docker-entrypoint.sh ./
COPY data/artifacts data/artifacts

RUN useradd --create-home --uid 1000 rakurs \
 && mkdir -p data/raw data/models \
 && chown -R rakurs:rakurs /app \
 && chmod +x docker-entrypoint.sh
USER rakurs

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=10m --retries=5 \
  CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=4)"
ENTRYPOINT ["./docker-entrypoint.sh"]
