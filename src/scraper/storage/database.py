"""
PostgreSQL + SQLAlchemy async модели.
"""

from __future__ import annotations

import datetime
from typing import Any, Optional

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
    select,
)
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from scraper.utils.logger import logger


class Base(DeclarativeBase):
    pass


class Page(Base):
    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    domain: Mapped[str] = mapped_column(String(255), index=True)
    status_code: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    html: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    text_content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_type: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    depth: Mapped[int] = mapped_column(Integer, default=0)
    response_time: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    crawled_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CrawlJob(Base):
    __tablename__ = "crawl_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    spider_name: Mapped[str] = mapped_column(String(255))
    start_urls: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(50), default="pending", index=True
    )
    total_pages: Mapped[int] = mapped_column(Integer, default=0)
    scraped_pages: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[Optional[datetime.datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    config: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ProxyLog(Base):
    __tablename__ = "proxy_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    proxy_url: Mapped[str] = mapped_column(String(512))
    success: Mapped[bool] = mapped_column(default=True)
    response_time: Mapped[float] = mapped_column(Float, default=0.0)
    status_code: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RequestLog(Base):
    __tablename__ = "request_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2048))
    method: Mapped[str] = mapped_column(String(10), default="GET")
    status_code: Mapped[int] = mapped_column(Integer, default=0)
    response_time: Mapped[float] = mapped_column(Float, default=0.0)
    backend: Mapped[str] = mapped_column(String(50), default="httpx")
    from_cache: Mapped[bool] = mapped_column(default=False)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Database:
    def __init__(
        self,
        url: str = "sqlite+aiosqlite:///data/scraper.db",
        pool_size: int = 10,
        max_overflow: int = 20,
        echo: bool = False,
    ):
        self._engine = create_async_engine(
            url,
            pool_size=pool_size,
            max_overflow=max_overflow,
            echo=echo,
        )
        self._session_factory = async_sessionmaker(
            self._engine, class_=AsyncSession, expire_on_commit=False
        )

    async def init_db(self):
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created")

    async def drop_db(self):
        async with self._engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        logger.warning("Database tables dropped")

    async def save_page(self, page_data: dict[str, Any]) -> Page:
        async with self._session_factory() as session:
            stmt = select(Page).where(Page.url == page_data["url"])
            result = await session.execute(stmt)
            existing = result.scalar_one_or_none()

            if existing:
                for key, value in page_data.items():
                    setattr(existing, key, value)
                page = existing
            else:
                page = Page(**page_data)
                session.add(page)

            await session.commit()
            await session.refresh(page)
            return page

    async def get_page(self, url: str) -> Optional[Page]:
        async with self._session_factory() as session:
            stmt = select(Page).where(Page.url == url)
            result = await session.execute(stmt)
            return result.scalar_one_or_none()

    async def page_exists(self, url: str) -> bool:
        async with self._session_factory() as session:
            stmt = select(Page.id).where(Page.url == url).limit(1)
            result = await session.execute(stmt)
            return result.scalar_one_or_none() is not None

    async def create_job(self, job_data: dict[str, Any]) -> CrawlJob:
        async with self._session_factory() as session:
            job = CrawlJob(**job_data)
            session.add(job)
            await session.commit()
            await session.refresh(job)
            return job

    async def update_job(self, job_id: int, updates: dict[str, Any]):
        async with self._session_factory() as session:
            stmt = select(CrawlJob).where(CrawlJob.id == job_id)
            result = await session.execute(stmt)
            job = result.scalar_one_or_none()
            if job:
                for key, value in updates.items():
                    setattr(job, key, value)
                await session.commit()

    async def get_stats(self) -> dict[str, Any]:
        async with self._session_factory() as session:
            total_pages = await session.scalar(select(func.count(Page.id)))
            total_errors = await session.scalar(
                select(func.count(Page.id)).where(Page.error.isnot(None))
            )
            total_jobs = await session.scalar(select(func.count(CrawlJob.id)))
            active_jobs = await session.scalar(
                select(func.count(CrawlJob.id)).where(CrawlJob.status == "running")
            )
            return {
                "total_pages": total_pages or 0,
                "total_errors": total_errors or 0,
                "total_jobs": total_jobs or 0,
                "active_jobs": active_jobs or 0,
            }

    async def close(self):
        await self._engine.dispose()
        logger.info("Database connection closed")
