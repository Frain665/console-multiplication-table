# API Reference

## Core

### `scraper.core.engine`
- `Engine` — основной движок (httpx + Playwright)
- `Request` — датакласс запроса
- `Response` — датакласс ответа

### `scraper.core.spider`
- `Spider` — базовый класс паука
- `SpiderResponse` — ответ для паука

### `scraper.core.throttler`
- `Throttler` — адаптивный rate limiter
- `RobotsTxtParser` — парсер robots.txt

### `scraper.core.session`
- `SessionManager` — управление сессиями и cookies

### `scraper.core.retry`
- `RetryHandler` — exponential backoff retry
- `RetryPolicy` — политика повторных попыток

## Middleware

### `scraper.middleware.proxy`
- `ProxyRotator` — пул прокси с ротацией
- `Proxy` — датакласс прокси

### `scraper.middleware.useragent`
- `UserAgentRotator` — ротация User-Agent

### `scraper.middleware.cache`
- `CacheMiddleware` — HTTP-кэш
- `CacheBackend` — абстрактный бэкенд
- `MemoryBackend` — in-memory кэш
- `SQLiteBackend` — SQLite кэш

### `scraper.middleware.captcha`
- `CaptchaSolver` — решение CAPTCHA
- `CaptchaType` — типы капчи

## Parsers

### `scraper.parsers.html_parser`
- `HTMLParser` — парсер HTML (BeautifulSoup + lxml)

### `scraper.parsers.json_parser`
- `JSONParser` — парсер JSON

### `scraper.parsers.selectors`
- `Selector` — XPath и CSS селекторы

## Storage

### `scraper.storage.database`
- `Database` — PostgreSQL + SQLAlchemy async
- `Page` — модель страницы
- `CrawlJob` — модель задачи краулера

### `scraper.storage.exporters`
- `CSVExporter`, `JSONExporter`, `ParquetExporter`, `ExcelExporter`

### `scraper.storage.queue`
- `TaskQueue` — Redis очередь + Bloom фильтр

## Utilities

### `scraper.utils.config`
- `Settings` — Pydantic settings
- `load_config` — загрузка YAML конфига

### `scraper.utils.exceptions`
- Иерархия исключений приложения

### `scraper.utils.logger`
- `setup_logger` — настройка loguru

### `scraper.utils.helpers`
- Вспомогательные функции
