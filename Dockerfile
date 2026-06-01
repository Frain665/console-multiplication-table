FROM python:3.12-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src/ src/

RUN pip install -e ".[all]"

RUN playwright install --with-deps chromium

RUN useradd -m -u 1000 scraper && chown -R scraper:scraper /app
USER scraper

ENTRYPOINT ["python", "-m", "scraper.ui.cli"]
CMD ["crawl"]

FROM base AS dev

USER root
RUN pip install debugpy watchfiles
USER scraper

FROM base AS worker

ENTRYPOINT ["celery", "-A", "src.scraper.storage.queue", "worker"]
CMD ["-l", "info", "-c", "4"]
