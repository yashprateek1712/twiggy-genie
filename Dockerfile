FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app/backend

# Copy and install Python dependencies first for better layer caching
COPY backend/requirements.txt ./requirements.txt
RUN pip install --upgrade pip && pip install -r requirements.txt

# Copy backend source and competition dataset
COPY backend/ ./
COPY data/raw/extracted/twiggy_genie_v1 /app/data/raw/extracted/twiggy_genie_v1

ENV DATASET_DIR=/app/data/raw/extracted/twiggy_genie_v1 \
    PORT=8000

# Create non-root runtime user
RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["sh", "-c", "python -m scripts.seed_db && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
