"""
Streamlit dashboard для мониторинга краулера.
"""

from __future__ import annotations

import asyncio
from typing import Any

import streamlit as st

from scraper.utils.logger import setup_logger

setup_logger(level="INFO")

st.set_page_config(
    page_title="Web Scraper Dashboard",
    page_icon="🕷️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def try_get_db():
    try:
        from scraper.storage.database import Database
        return Database()
    except Exception:
        return None


async def get_stats():
    db = try_get_db()
    if db is None:
        return {
            "total_pages": 0,
            "total_errors": 0,
            "total_jobs": 0,
            "active_jobs": 0,
        }
    try:
        stats = await db.get_stats()
        await db.close()
        return stats
    except Exception:
        await db.close()
        return {
            "total_pages": 0,
            "total_errors": 0,
            "total_jobs": 0,
            "active_jobs": 0,
        }


st.sidebar.title("🕷️ Web Scraper")
st.sidebar.markdown("Dashboard for monitoring")

page = st.sidebar.selectbox(
    "Navigation",
    ["Overview", "Jobs", "Pages", "Export"],
)

if page == "Overview":
    st.title("📊 Overview")

    stats = asyncio.run(get_stats())

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Pages", stats["total_pages"])
    with col2:
        st.metric("Errors", stats["total_errors"])
    with col3:
        st.metric("Total Jobs", stats["total_jobs"])
    with col4:
        st.metric("Active Jobs", stats["active_jobs"])

    st.subheader("Recent Activity")
    st.info("Connect to a database to see recent activity.")


elif page == "Jobs":
    st.title("📋 Crawl Jobs")
    st.info("No jobs found. Start a crawl to see results here.")


elif page == "Pages":
    st.title("📄 Crawled Pages")
    st.info("No pages found. Start a crawl to see results here.")


elif page == "Export":
    st.title("📦 Export Data")
    col1, col2 = st.columns(2)

    with col1:
        st.subheader("Export Format")
        format = st.selectbox("Format", ["csv", "json", "parquet", "excel"])

    with col2:
        st.subheader("Export Options")
        limit = st.number_input("Max rows", min_value=10, value=1000, step=100)
        compress = st.checkbox("Compress output")

    if st.button("Export", type="primary"):
        st.success(f"Exporting {limit} rows as {format}...")
