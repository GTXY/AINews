"""AINews API：抓取 + 简体中文 + SQLite 分页。"""

from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from typing import Literal

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from app.db import PAGE_SIZE_DEFAULT, count_all_items, get_meta_snapshot, init_db, paginate

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def _run_ingest_safe(label: str) -> None:
    try:
        from app.ingest import run_ingest

        ver, lu = run_ingest()
        logger.info("[%s] 入库成功 version=%s last_updated=%s", label, ver, lu)
    except Exception:
        logger.exception("[%s] 入库失败", label)


def _hourly_job():
    _run_ingest_safe("定时任务")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("数据库已就绪（data/ainews.db）")

    # 后台首轮抓取（避免阻塞 OpenAPI，列表可能短暂为空）
    t = threading.Thread(target=lambda: _run_ingest_safe("启动时"), daemon=True)
    t.start()

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        _hourly_job,
        CronTrigger(minute=0),
        id="hourly_ingest",
        replace_existing=True,
        misfire_grace_time=120,
    )
    scheduler.start()
    logger.info("APScheduler：每小时整点重新抓取并翻译入库")

    yield

    scheduler.shutdown(wait=False)


app = FastAPI(title="AINews API", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5174",
        "http://127.0.0.1:5174",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/meta")
def meta():
    lu, v = get_meta_snapshot()
    return {"last_updated": lu or None, "version": v, "item_count": count_all_items()}


@app.get("/api/stats")
def stats():
    """调试用：当前库内总条数。"""
    return {"items": count_all_items()}


@app.get("/api/items")
def items(
    category: Literal["research", "industry", "japan"] = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(PAGE_SIZE_DEFAULT, ge=1, le=50),
):
    return paginate(category, page, page_size)


@app.post("/api/ingest-now")
def ingest_now():
    """手动触发一轮抓取（后台线程，可能耗时数分钟；依赖 Google 翻译线路）。"""
    threading.Thread(target=lambda: _run_ingest_safe("手动"), daemon=True).start()
    lu, v = get_meta_snapshot()
    return {"ok": True, "queued": True, "last_known": {"last_updated": lu, "version": v}}
