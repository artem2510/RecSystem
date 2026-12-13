#!/bin/sh
# Перший запуск завантажує дані, створює та заповнює БД; наступні пропускають ці кроки.
set -e

if [ "$SBERT_ENABLED" = "false" ] || ! python -c "import huggingface_hub, torch" 2>/dev/null; then
  python -m pipeline.download --no-model
else
  python -m pipeline.download
fi
python -m pipeline.seed_db

exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips '*'
