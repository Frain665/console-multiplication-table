"""
FastAPI сервер для управления веб-скрапером.
"""

from __future__ import annotations

import json
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from pydantic import BaseModel

from scraper.core.engine import Engine, EngineBackend
from scraper.storage.database import Database, Page
from scraper.storage.exporters import CSVExporter, JSONExporter, ParquetExporter
from scraper.ui.cli import get_spider
from scraper.utils.logger import setup_logger

setup_logger(level="INFO")

SCRAPER_PAGES_TOTAL = Gauge("scraper_pages_total", "Total number of scraped pages")
SCRAPER_REQUESTS_TOTAL = Counter("scraper_requests_total", "Total number of requests")
SCRAPER_ERRORS_TOTAL = Counter("scraper_errors_total", "Total number of errors")
SCRAPER_JOBS_ACTIVE = Gauge("scraper_jobs_active", "Number of active crawl jobs")
SCRAPER_REQUEST_DURATION = Histogram(
    "scraper_request_duration_seconds",
    "Request duration in seconds",
    buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0),
)


class CrawlRequest(BaseModel):
    urls: list[str]
    spider: str = "generic"
    depth: int = 2


db: Database = Database()
active_jobs: dict[str, dict[str, Any]] = {}


async def update_job_progress(job_id: str, field: str, value: Any):
    if job_id in active_jobs:
        active_jobs[job_id][field] = value


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    yield
    await db.close()


app = FastAPI(
    title="Web Scraper API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/")
async def root():
    return {
        "name": "Web Scraper API",
        "version": "0.1.0",
        "endpoints": {
            "GET /": "API info",
            "GET /health": "Health check",
            "GET /metrics": "Prometheus metrics",
            "GET /api/stats": "Scraper statistics",
            "POST /api/crawl": "Start a crawl job",
            "GET /api/jobs": "List crawl jobs",
            "GET /api/jobs/{job_id}": "Get job details",
            "DELETE /api/jobs/{job_id}": "Cancel/delete job",
            "GET /api/pages": "List pages with pagination",
            "GET /api/pages/{page_id}": "Get page details",
            "GET /api/export": "Export data",
        },
    }


@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.now(UTC).isoformat()}


@app.get("/metrics")
async def metrics():
    return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/api/stats")
async def get_stats():
    stats = await db.get_stats()
    SCRAPER_PAGES_TOTAL.set(stats["total_pages"])
    SCRAPER_JOBS_ACTIVE.set(stats["active_jobs"])
    return stats


@app.post("/api/crawl")
async def start_crawl(req: CrawlRequest):
    job_id = str(uuid.uuid4())[:8]
    job_name = f"crawl-{job_id}"

    spider_cls = get_spider(req.spider)
    if spider_cls is None:
        raise HTTPException(
            status_code=400,
            detail=f"Spider '{req.spider}' not found. Available: base",
        )

    job_data = {
        "name": job_name,
        "spider_name": req.spider,
        "start_urls": json.dumps(req.urls),
        "status": "running",
        "config": json.dumps({"depth": req.depth}),
    }

    db_job = await db.create_job(job_data)

    active_jobs[job_id] = {
        "id": job_id,
        "db_id": db_job.id,
        "spider": req.spider,
        "urls": req.urls,
        "depth": req.depth,
        "status": "running",
        "pages_scraped": 0,
        "errors": 0,
        "started_at": datetime.now(UTC).isoformat(),
    }
    SCRAPER_JOBS_ACTIVE.inc()

    import asyncio

    async def run_crawl():
        engine = Engine(backend=EngineBackend.HTTPX, concurrency=10)
        try:
            spider = spider_cls(
                allowed_domains=[], max_depth=req.depth
            )
            spider.start_urls = req.urls

            async for item in spider.crawl(engine):
                SCRAPER_REQUESTS_TOTAL.inc()
                page_data = {
                    "url": item.get("url", ""),
                    "title": item.get("title", ""),
                    "text_content": item.get("text", ""),
                    "content_type": item.get("content_type", ""),
                    "depth": item.get("depth", 0),
                    "domain": "",
                }
                try:
                    from urllib.parse import urlparse

                    parsed = urlparse(page_data["url"])
                    page_data["domain"] = parsed.netloc
                except Exception:
                    pass

                await db.save_page(page_data)
                active_jobs[job_id]["pages_scraped"] = (
                    active_jobs[job_id].get("pages_scraped", 0) + 1
                )
                SCRAPER_PAGES_TOTAL.inc()

            active_jobs[job_id]["status"] = "completed"
            active_jobs[job_id]["finished_at"] = datetime.now(
                UTC
            ).isoformat()
            await db.update_job(
                db_job.id,
                {
                    "status": "completed",
                    "scraped_pages": active_jobs[job_id].get("pages_scraped", 0),
                    "finished_at": datetime.now(UTC),
                },
            )
        except Exception as e:
            active_jobs[job_id]["status"] = "failed"
            active_jobs[job_id]["error"] = str(e)
            await db.update_job(
                db_job.id,
                {
                    "status": "failed",
                    "errors": active_jobs[job_id].get("errors", 0) + 1,
                    "finished_at": datetime.now(UTC),
                },
            )
            SCRAPER_ERRORS_TOTAL.inc()
        finally:
            await engine.close()
            SCRAPER_JOBS_ACTIVE.dec()

    asyncio.create_task(run_crawl())

    return {
        "job_id": job_id,
        "status": "running",
        "urls": req.urls,
        "spider": req.spider,
    }


@app.get("/api/jobs")
async def list_jobs():
    jobs = []
    for job_id, info in active_jobs.items():
        jobs.append(info)
    return {"jobs": jobs, "active_count": len(active_jobs)}


@app.get("/api/jobs/{job_id}")
async def get_job(job_id: str):
    job = active_jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.delete("/api/jobs/{job_id}")
async def delete_job(job_id: str):
    job = active_jobs.pop(job_id, None)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    await db.update_job(job["db_id"], {"status": "cancelled"})
    SCRAPER_JOBS_ACTIVE.dec()
    return {"status": "cancelled", "job_id": job_id}


@app.get("/api/pages")
async def list_pages(
    limit: int = Query(50, ge=1, le=1000),
    offset: int = Query(0, ge=0),
):
    from sqlalchemy import func, select

    async with db._session_factory() as session:
        total = await session.scalar(select(func.count(Page.id)))
        stmt = select(Page).order_by(Page.id.desc()).offset(offset).limit(limit)
        result = await session.execute(stmt)
        rows = result.scalars().all()

    pages = []
    for row in rows:
        pages.append(
            {
                "id": row.id,
                "url": row.url,
                "domain": row.domain,
                "status_code": row.status_code,
                "title": row.title,
                "depth": row.depth,
                "error": row.error,
                "crawled_at": (
                    row.crawled_at.isoformat() if row.crawled_at else None
                ),
            }
        )

    return {"pages": pages, "total": total or 0, "limit": limit, "offset": offset}


@app.get("/api/pages/{page_id}")
async def get_page(page_id: int):
    from sqlalchemy import select

    async with db._session_factory() as session:
        stmt = select(Page).where(Page.id == page_id)
        result = await session.execute(stmt)
        row = result.scalar_one_or_none()

    if row is None:
        raise HTTPException(status_code=404, detail="Page not found")

    return {
        "id": row.id,
        "url": row.url,
        "domain": row.domain,
        "status_code": row.status_code,
        "title": row.title,
        "text_content": row.text_content[:500] if row.text_content else None,
        "content_type": row.content_type,
        "depth": row.depth,
        "response_time": row.response_time,
        "error": row.error,
        "crawled_at": row.crawled_at.isoformat() if row.crawled_at else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@app.get("/api/export")
async def export_data(format: str = Query("csv", regex="^(csv|json|parquet)$")):
    from sqlalchemy import select

    async with db._session_factory() as session:
        stmt = select(Page).order_by(Page.id)
        result = await session.execute(stmt)
        rows = result.scalars().all()

    data = []
    for row in rows:
        data.append(
            {
                "id": row.id,
                "url": row.url,
                "domain": row.domain,
                "status_code": row.status_code,
                "title": row.title,
                "content_type": row.content_type,
                "depth": row.depth,
                "response_time": row.response_time,
                "error": row.error,
                "crawled_at": (
                    row.crawled_at.isoformat() if row.crawled_at else None
                ),
            }
        )

    if not data:
        raise HTTPException(status_code=404, detail="No data to export")

    export_dir = "data/exports"
    Path(export_dir).mkdir(parents=True, exist_ok=True)

    if format == "csv":
        exporter = CSVExporter(export_dir)
        filename = f"export_{int(time.time())}.csv"
        filepath = exporter.export(data, filename)
        return FileResponse(filepath, filename=filename, media_type="text/csv")

    elif format == "json":
        exporter = JSONExporter(export_dir, pretty=True)
        filename = f"export_{int(time.time())}.json"
        filepath = exporter.export(data, filename)
        return FileResponse(
            filepath, filename=filename, media_type="application/json"
        )

    elif format == "parquet":
        exporter = ParquetExporter(export_dir)
        filename = f"export_{int(time.time())}.parquet"
        filepath = exporter.export(data, filename)
        return FileResponse(
            filepath,
            filename=filename,
            media_type="application/octet-stream",
        )

    raise HTTPException(status_code=400, detail=f"Unsupported format: {format}")
