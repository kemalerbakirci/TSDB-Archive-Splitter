# Multi-stage build for TSDB Archive Splitter
FROM python:3.11-slim as builder

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create and set work directory
WORKDIR /app

# Copy requirements and install Python dependencies
COPY requirements.txt pyproject.toml ./
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# Copy source code
COPY src/ ./src/
COPY tests/ ./tests/
COPY docs/ ./docs/

# Install the package
RUN pip install -e .

# Production stage
FROM python:3.11-slim as production

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r appuser \
    && useradd -r -g appuser appuser

# Create directories
RUN mkdir -p /app/data/archived \
    /app/data/logs \
    /app/config \
    && chown -R appuser:appuser /app

# Copy from builder stage
COPY --from=builder /usr/local/lib/python3.11/site-packages/ /usr/local/lib/python3.11/site-packages/
COPY --from=builder /usr/local/bin/ /usr/local/bin/
COPY --from=builder /app/src/ /app/src/

# Copy configuration files
COPY .env.example /app/.env.example
COPY docker-compose.yml /app/docker-compose.yml

# Switch to non-root user
USER appuser

# Set work directory
WORKDIR /app

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import src.cli; print('OK')" || exit 1

# Default command
CMD ["python", "-m", "src.cli", "--help"]

# Development stage
FROM builder as development

# Install development dependencies
RUN pip install -e .[dev,test,docs]

# Copy additional development files
COPY .pre-commit-config.yaml ./
COPY pytest.ini ./

# Set development environment
ENV FLASK_ENV=development \
    LOG_LEVEL=DEBUG

USER appuser
WORKDIR /app

CMD ["python", "-m", "src.cli", "--help"]
