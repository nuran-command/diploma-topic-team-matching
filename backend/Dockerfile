FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock

COPY . .

RUN python -c "from sqlalchemy import Column; from alembic.config import Config; from app.main import app"

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && python -m app.seed --if-enabled && exec uvicorn app.main:app --no-proxy-headers --host 0.0.0.0 --port 8000"]
