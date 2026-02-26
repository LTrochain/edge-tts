FROM python:3.11-slim

WORKDIR /app

# System deps (only what's needed — no GPU, no torch)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY api/ ./api/

# Create data directory for SQLite
RUN mkdir -p /app/data

# Railway injects PORT at runtime; default 8000 for local/Docker use
EXPOSE 8000

# Health check (uses $PORT if set, falls back to 8000)
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8000}/health || exit 1

# Shell form so $PORT is expanded at container start
CMD ["sh", "-c", "uvicorn api.app:app --host 0.0.0.0 --port ${PORT:-8000} --log-level info"]
