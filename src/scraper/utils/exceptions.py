"""
Исключения приложения.
"""


class ScraperError(Exception):
    """Базовое исключение скрапера."""
    pass


class SpiderError(ScraperError):
    """Ошибка в пауке."""
    pass


class EngineError(ScraperError):
    """Ошибка движка."""
    pass


class ParseError(ScraperError):
    """Ошибка парсинга."""
    pass


class StorageError(ScraperError):
    """Ошибка хранилища."""
    pass


class RetryableError(ScraperError):
    """Временная ошибка, которую можно повторить."""
    pass


class ProxyError(RetryableError):
    """Ошибка прокси."""
    pass


class CaptchaError(ScraperError):
    """Ошибка решения CAPTCHA."""
    pass


class RateLimitError(RetryableError):
    """Превышен лимит запросов (HTTP 429)."""
    pass


class BlockedError(ScraperError):
    """Доступ заблокирован (HTTP 403/503)."""
    pass


class RobotsTxtError(ScraperError):
    """Запрос запрещён robots.txt."""
    pass
