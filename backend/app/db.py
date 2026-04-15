"""SQLite：文章去重（source_url）、分页读取。"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PAGE_SIZE_DEFAULT = 10

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "ainews.db"


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


def _configure_connection(conn: sqlite3.Connection) -> None:
    # WAL：读请求不被长事务写阻塞；busy_timeout 避免瞬时锁竞争直接失败
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=60000")


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=60.0)
    conn.row_factory = sqlite3.Row
    _configure_connection(conn)
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS items (
                id TEXT PRIMARY KEY,
                category TEXT NOT NULL,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                source_name TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL UNIQUE,
                published_at TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_items_category_created
                ON items (category, created_at DESC);
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def meta_get(conn: sqlite3.Connection, key: str, default: str = "") -> str:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else default


def meta_set(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def upsert_item(
    conn: sqlite3.Connection,
    *,
    item_id: str,
    category: str,
    title: str,
    summary: str,
    source_name: str,
    source_url: str,
    published_at: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO items (id, category, title, summary, source_name, source_url, published_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_url) DO UPDATE SET
            title = excluded.title,
            summary = excluded.summary,
            source_name = excluded.source_name,
            published_at = excluded.published_at,
            category = CASE
                WHEN excluded.category = 'japan' OR items.category = 'japan' THEN 'japan'
                ELSE excluded.category
            END
        """,
        (item_id, category, title, summary, source_name, source_url, published_at),
    )


def get_meta_snapshot() -> tuple[str, int]:
    conn = get_connection()
    try:
        lu = meta_get(conn, "last_updated", "")
        v = int(meta_get(conn, "version", "0") or 0)
        return lu, v
    finally:
        conn.close()


def count_all_items() -> int:
    conn = get_connection()
    try:
        row = conn.execute("SELECT COUNT(*) FROM items").fetchone()
        return int(row[0]) if row else 0
    finally:
        conn.close()


def count_by_category(conn: sqlite3.Connection, category: str) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM items WHERE category = ?", (category,)
    ).fetchone()
    return int(row[0]) if row else 0


def paginate(
    category: str, page: int, page_size: int
) -> dict[str, Any]:
    conn = get_connection()
    try:
        total = count_by_category(conn, category)
        page = max(1, page)
        offset = (page - 1) * page_size
        rows = conn.execute(
            """
            SELECT id, category, title, summary, source_name, source_url, published_at
            FROM items
            WHERE category = ?
            ORDER BY COALESCE(published_at, created_at) DESC, created_at DESC
            LIMIT ? OFFSET ?
            """,
            (category, page_size, offset),
        ).fetchall()
        items = [dict(r) for r in rows]
        has_more = offset + len(items) < total
        return {
            "items": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "has_more": has_more,
        }
    finally:
        conn.close()
