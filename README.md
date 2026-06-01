# Web Scraper

Мощный асинхронный веб-скрапер с поддержкой Playwright, обходом защит и распределёнными очередями.

## Возможности

- **Асинхронный движок** — httpx + Playwright с автоматическим переключением
- **Обход защит** — ротация прокси, User-Agent, CAPTCHA solver, Cloudflare bypass, stealth mode
- **Rate Limiting** — адаптивный троттлинг с уважением robots.txt
- **Хранение данных** — PostgreSQL (SQLAlchemy async), Redis, экспорт в CSV/JSON/Parquet/Excel
- **Распределённые очереди** — Celery + Redis для горизонтального масштабирования
- **UI** — Typer CLI, Streamlit dashboard, FastAPI, Prometheus метрики
- **Деплой** — Docker Compose, Kubernetes Helm

## Быстрый старт

```bash
# Установка
pip install -e ".[dev]"

# Установка Playwright
playwright install chromium

# Запуск
python -m scraper.ui.cli crawl --url https://example.com
```

## Docker

```bash
docker compose up -d
```

## Структура

```
src/scraper/
├── core/       # Движок, Spider, троттлер, сессии, retry
├── middleware/  # Proxy, User-Agent, кэш, CAPTCHA
├── parsers/    # HTML, JSON, XPath/CSS селекторы
├── storage/    # PostgreSQL, экспорт, очереди
├── utils/      # Конфиг, исключения, логгер, helpers
└── ui/         # CLI, Dashboard
```

## Тестирование

```bash
pytest tests/ --cov=src/scraper
```

## Лицензия

MIT
