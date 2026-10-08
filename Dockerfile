FROM python:3.10-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

COPY requirements.txt requirements-ci-constraints.txt requirements-qwen.txt ./
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --upgrade pip \
    && python -m pip install \
        --extra-index-url https://download.pytorch.org/whl/cpu \
        -r requirements.txt \
        -c requirements-ci-constraints.txt \
    && python -m pip install -r requirements-qwen.txt \
    && python -m pip install --upgrade "jaraco.context>=6.1.0"

COPY app ./app
COPY config ./config
COPY inference ./inference
COPY alembic.ini ./alembic.ini
COPY migrations ./migrations
COPY prompts ./prompts
COPY schemas ./schemas
COPY data/knowledge_base/raw/polyu/places.json ./data/knowledge_base/raw/polyu/places.json

RUN mkdir -p /app/models /app/results

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=5 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]