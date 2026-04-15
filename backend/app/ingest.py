"""抓取 arXiv + RSS，翻译为简体中文后写入 SQLite。"""

from __future__ import annotations

import hashlib
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import feedparser
import httpx

from app.db import get_connection, init_db, meta_set, upsert_item
from app.sources import (
    ARXIV_MAX,
    ARXIV_QUERY,
    INDUSTRY_FEEDS,
    INDUSTRY_PER_FEED,
    JAPAN_AI_KEYWORD,
    JAPAN_FALLBACK_FROM_FEED,
    JAPAN_FALLBACK_MIN,
    JAPAN_FEEDS,
    JAPAN_MAX_SCAN_PER_FEED,
    JAPAN_TARGET_COUNT,
)
from app.translate_text import to_zh_cn

logger = logging.getLogger(__name__)

# 防止启动线程与定时任务并发入库导致 SQLite database is locked
_ingest_lock = threading.Lock()

UA = "AINews/0.1 (+local; research feed aggregator)"
TIMEOUT = 25.0


@dataclass
class RawItem:
    title: str
    summary: str
    source_name: str
    source_url: str
    published_at: str | None
    category: str


def _iso_from_struct(t: Any) -> str | None:
    if not t:
        return None
    try:
        dt = datetime(*t[:6], tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    except (TypeError, ValueError):
        return None


def _stable_id(url: str) -> str:
    return hashlib.sha256(url.encode("utf-8")).hexdigest()[:22]


def _fetch_feed(url: str) -> feedparser.FeedParserDict:
    # trust_env=False：忽略 ALL_PROXY 等，避免本机 SOCKS 未装 socksio 时全体失败
    with httpx.Client(
        timeout=TIMEOUT,
        follow_redirects=True,
        headers={"User-Agent": UA},
        trust_env=False,
    ) as client:
        r = client.get(url)
        r.raise_for_status()
    return feedparser.parse(r.text)


def _strip_html_light(s: str) -> str:
    s = s.replace("<", " <")
    out = []
    i = 0
    while i < len(s):
        if s[i] == "<":
            j = s.find(">", i)
            i = j + 1 if j != -1 else len(s)
            continue
        out.append(s[i])
        i += 1
    return " ".join("".join(out).split())


def fetch_arxiv() -> list[RawItem]:
    api = (
        "http://export.arxiv.org/api/query?"
        f"search_query={ARXIV_QUERY}&sortBy=submittedDate&sortOrder=descending"
        f"&start=0&max_results={ARXIV_MAX}"
    )
    out: list[RawItem] = []
    try:
        feed = _fetch_feed(api)
    except Exception as e:
        logger.warning("arXiv 拉取失败: %s", e)
        return out

    for entry in feed.entries[:ARXIV_MAX]:
        link = entry.get("id") or entry.get("link")
        if not link:
            continue
        title = (entry.get("title") or "").replace("\n", " ").strip()
        summary = (entry.get("summary") or "").replace("\n", " ").strip()
        summary = _strip_html_light(summary)
        pub = _iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed"))
        out.append(
            RawItem(
                title=title,
                summary=(summary[:4000] if summary else title[:500]),
                source_name="arXiv",
                source_url=link.strip(),
                published_at=pub,
                category="research",
            )
        )
    return out


def fetch_rss_named(
    feeds: list[tuple[str, str]],
    category: str,
    per_feed: int,
) -> list[RawItem]:
    out: list[RawItem] = []
    for source_name, url in feeds:
        try:
            feed = _fetch_feed(url)
        except Exception as e:
            logger.warning("RSS 失败 %s: %s", url, e)
            continue
        n = 0
        for entry in feed.entries:
            if n >= per_feed:
                break
            link = entry.get("link")
            if not link:
                continue
            title = (entry.get("title") or "").replace("\n", " ").strip()
            summary = entry.get("summary") or entry.get("description") or ""
            summary = _strip_html_light(summary)[:4000]
            if not summary:
                summary = title
            pub = _iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed"))
            out.append(
                RawItem(
                    title=title,
                    summary=summary,
                    source_name=source_name,
                    source_url=link.strip(),
                    published_at=pub,
                    category=category,
                )
            )
            n += 1
    return out


def fetch_japan_ai_only() -> list[RawItem]:
    """日本板块：只保留标题/摘要命中 AI 相关关键词的条目；多扫 RSS 深度避免前几条非 AI。"""
    out: list[RawItem] = []
    for source_name, url in JAPAN_FEEDS:
        if len(out) >= JAPAN_TARGET_COUNT:
            break
        try:
            feed = _fetch_feed(url)
        except Exception as e:
            logger.warning("日本 RSS 失败 %s: %s", url, e)
            continue
        scanned = 0
        for entry in feed.entries:
            if len(out) >= JAPAN_TARGET_COUNT:
                break
            if scanned >= JAPAN_MAX_SCAN_PER_FEED:
                break
            scanned += 1
            link = entry.get("link")
            if not link:
                continue
            title = (entry.get("title") or "").replace("\n", " ").strip()
            summary = entry.get("summary") or entry.get("description") or ""
            summary = _strip_html_light(summary)[:4000]
            if not summary:
                summary = title
            blob = f"{title}\n{summary}"
            if not JAPAN_AI_KEYWORD.search(blob):
                continue
            pub = _iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed"))
            out.append(
                RawItem(
                    title=title,
                    summary=summary,
                    source_name=source_name,
                    source_url=link.strip(),
                    published_at=pub,
                    category="japan",
                )
            )
    if len(out) < JAPAN_FALLBACK_MIN:
        logger.warning(
            "日本前沿关键词仅 %s 条，从 %s 补充科技头条（不过滤 AI 词）",
            len(out),
            JAPAN_FALLBACK_FROM_FEED[0],
        )
        seen = {r.source_url for r in out}
        fb_name, fb_url = JAPAN_FALLBACK_FROM_FEED
        try:
            feed = _fetch_feed(fb_url)
        except Exception as e:
            logger.warning("日本兜底 RSS 失败: %s", e)
            return out
        for entry in feed.entries[:40]:
            if len(out) >= JAPAN_TARGET_COUNT:
                break
            link = (entry.get("link") or "").strip()
            if not link or link in seen:
                continue
            title = (entry.get("title") or "").replace("\n", " ").strip()
            summary = entry.get("summary") or entry.get("description") or ""
            summary = _strip_html_light(summary)[:4000] or title
            pub = _iso_from_struct(entry.get("published_parsed") or entry.get("updated_parsed"))
            seen.add(link)
            out.append(
                RawItem(
                    title=title,
                    summary=summary,
                    source_name=fb_name + " · 兜底",
                    source_url=link,
                    published_at=pub,
                    category="japan",
                )
            )

    if len(out) < 4:
        logger.warning("日本前沿最终仅 %s 条", len(out))
    return out


def run_ingest() -> tuple[int, str]:
    """执行一轮入库；返回 (version, last_updated)。每条成功后立即 commit，避免长事务锁库、列表长时间为空。"""
    with _ingest_lock:
        init_db()
        raw_items: list[RawItem] = []
        # 日本优先：先写入 japan，避免被产业/研究条目覆盖；且同一 URL 在 db 层「japan 分类优先保留」
        jp = fetch_japan_ai_only()
        logger.info("日本板块抓取（过滤后）%s 条", len(jp))
        raw_items.extend(jp)
        raw_items.extend(fetch_arxiv())
        raw_items.extend(fetch_rss_named(INDUSTRY_FEEDS, "industry", INDUSTRY_PER_FEED))

        conn = get_connection()
        try:
            row = conn.execute("SELECT value FROM meta WHERE key = 'version'").fetchone()
            ver = int(row[0]) if row and row[0] is not None else 0

            n_ok = 0
            for raw in raw_items:
                try:
                    title_zh = to_zh_cn(raw.title)
                    summary_zh = to_zh_cn(raw.summary) if raw.summary else title_zh
                    iid = _stable_id(raw.source_url)
                    upsert_item(
                        conn,
                        item_id=iid,
                        category=raw.category,
                        title=title_zh,
                        summary=summary_zh,
                        source_name=raw.source_name,
                        source_url=raw.source_url,
                        published_at=raw.published_at,
                    )
                    conn.commit()
                    n_ok += 1
                except Exception:
                    logger.exception("单条入库失败 %s", raw.source_url)
                    try:
                        conn.rollback()
                    except Exception:
                        pass

            ver += 1
            now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            meta_set(conn, "version", str(ver))
            meta_set(conn, "last_updated", now)
            conn.commit()
            logger.info(
                "入库完成：抓取 %s 条，成功写入 %s，version=%s",
                len(raw_items),
                n_ok,
                ver,
            )
            return ver, now
        finally:
            conn.close()
