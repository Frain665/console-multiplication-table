# Getting Started

## Installation

```bash
# Clone репозиторий
git clone https://github.com/your-username/web-scraper.git
cd web-scraper

# Создание виртуального окружения
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# .venv\Scripts\activate   # Windows

# Установка с dev зависимостями
pip install -e ".[dev]"

# Установка Playwright
playwright install chromium
```

## Configuration

Скопируйте `.env.example` в `.env`:

```bash
cp .env.example .env
```

Отредактируйте настройки в `config/settings.yaml`.

## Basic Usage

### CLI

```bash
# Запуск краулера
python -m scraper.ui.cli crawl --url https://example.com

# С указанием конфига
python -m scraper.ui.cli crawl --config config/settings.yaml

# Инициализация БД
python -m scraper.ui.cli init-db

# Справка
python -m scraper.ui.cli --help
```

### Python API

```python
import asyncio
from scraper.core.engine import Engine, Request
from scraper.core.spider import Spider, SpiderResponse

class MySpider(Spider):
    name = "my_spider"
    start_urls = ["https://example.com"]
    allowed_domains = ["example.com"]

    async def parse(self, response: SpiderResponse):
        from scraper.parsers.html_parser import HTMLParser
        parser = HTMLParser(response.data)
        title = parser.get_text("title")
        yield {"title": title, "url": response.url}

async def main():
    engine = Engine(concurrency=10)
    spider = MySpider(engine=engine)
    async for item in spider.crawl(engine):
        print(item)
    await engine.close()

asyncio.run(main())
```

## Docker

```bash
docker compose up -d
docker compose logs -f scraper
```
