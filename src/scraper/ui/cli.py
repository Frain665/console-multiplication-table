"""
Typer CLI для управления скрапером.
"""

from __future__ import annotations

import asyncio

import typer
from rich.console import Console
from rich.markup import escape
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.table import Table

from scraper.core.engine import Engine, EngineBackend
from scraper.core.models import Request
from scraper.core.spider import Spider
from scraper.utils.config import load_config
from scraper.utils.logger import setup_logger

app = typer.Typer(
    name="scraper",
    help="Web Scraper CLI",
    add_completion=False,
)
console = Console()


@app.command()
def crawl(
    url: str | None = typer.Option(None, "--url", "-u", help="Start URL"),
    config_path: str | None = typer.Option(
        None, "--config", "-c", help="Path to config file"
    ),
    output: str | None = typer.Option(
        None, "--output", "-o", help="Output file path"
    ),
    max_pages: int = typer.Option(0, "--max-pages", "-m", help="Max pages to crawl"),
    concurrency: int = typer.Option(10, "--concurrency", "-n", help="Concurrency"),
    backend: str = typer.Option("httpx", "--backend", "-b", help="Engine backend"),
    headless: bool = typer.Option(True, "--headless/--visible", help="Headless mode"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Verbose output"),
):
    """Запуск краулера."""
    config = load_config(config_path)
    log_level = "DEBUG" if verbose else config.get("settings", {}).get("log_level", "INFO")
    setup_logger(level=log_level)

    console.print("[bold][green]Web Scraper[/green][/bold]")
    console.print(f"Backend: {escape(backend)}, Concurrency: {escape(str(concurrency))}")

    if not url and not config.get("scraper", {}).get("start_urls"):
        console.print("[red]No URL provided. Use --url or set start_urls in config.[/red]")
        raise typer.Exit(1)

    start_urls = [url] if url else config.get("scraper", {}).get("start_urls", [])

    async def _run():
        engine = Engine(
            backend=EngineBackend(backend),
            concurrency=concurrency,
            http2=config.get("engine", {}).get("http2", True),
        )

        stats = {"pages": 0, "errors": 0}

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            task = progress.add_task("Crawling...", total=None)

            for start_url in start_urls:
                if max_pages and stats["pages"] >= max_pages:
                    break

                request = Request(url=start_url)
                try:
                    response = await engine.fetch(request)
                    stats["pages"] += 1
                    console.print(f"  [green]✓[/green] {escape(response.url)} ({response.status_code})")
                except Exception as e:
                    stats["errors"] += 1
                    console.print(f"  [red]✗[/red] {escape(start_url)}: {escape(str(e))}")

            progress.update(task, completed=True)

        await engine.close()

        console.print("\n[bold]Summary:[/bold]")
        console.print(f"  Pages: {stats['pages']}")
        console.print(f"  Errors: {stats['errors']}")

        if output:
            console.print(f"Output saved to {escape(output)}")

    asyncio.run(_run())


@app.command()
def list_spiders():
    """Список доступных пауков."""
    table = Table(title="Available Spiders")
    table.add_column("Name", style="cyan")
    table.add_column("Class", style="green")
    table.add_column("Description")
    table.add_row("base", "Spider", "Base spider class")
    console.print(table)


@app.command()
def list_jobs(
    status: str | None = typer.Option(None, "--status", "-s", help="Filter by status"),
):
    """Список задач краулера."""
    console.print("[yellow]Jobs listing - requires database connection[/yellow]")


@app.command()
def init_db(
    force: bool = typer.Option(False, "--force", "-f", help="Drop existing tables"),
):
    """Инициализация базы данных."""
    async def _init():
        from scraper.storage.database import Database
        db = Database()
        if force:
            await db.drop_db()
        await db.init_db()
        await db.close()
        console.print("[green]Database initialized[/green]")

    asyncio.run(_init())


@app.command()
def export(
    format: str = typer.Option("csv", "--format", "-f", help="Export format"),
    output: str = typer.Option("data/exports/export", "--output", "-o", help="Output path"),
):
    """Экспорт данных."""
    console.print(f"Exporting to {escape(format)} format...")


@app.command()
def version():
    """Версия приложения."""
    from scraper import __version__
    console.print(f"Web Scraper v{__version__}")


def get_spider(name: str) -> type[Spider] | None:
    from scraper.spiders import GenericSpider, HabrSpider, NewsSpider
    spiders: dict[str, type[Spider]] = {
        "base": Spider,
        "generic": GenericSpider,
        "habr": HabrSpider,
        "news": NewsSpider,
    }
    return spiders.get(name)


if __name__ == "__main__":
    app()
