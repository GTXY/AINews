"""将标题/摘要统一为简体中文（Google 自动语种 → zh-CN，再繁转简）。"""

from __future__ import annotations

import logging
import time
from typing import Final

from deep_translator import GoogleTranslator
from zhconv import convert

logger = logging.getLogger(__name__)

_MAX_CHUNK: Final = 4200
_SLEEP_SEC: Final = 0.25


def _chunk_text(text: str, size: int) -> list[str]:
    t = text.strip()
    if not t:
        return []
    if len(t) <= size:
        return [t]
    return [t[i : i + size] for i in range(0, len(t), size)]


def to_zh_cn(text: str) -> str:
    if not text or not text.strip():
        return text
    raw = text.strip()
    translator = GoogleTranslator(source="auto", target="zh-CN")
    parts_out: list[str] = []
    for chunk in _chunk_text(raw, _MAX_CHUNK):
        try:
            parts_out.append(translator.translate(chunk))
            time.sleep(_SLEEP_SEC)
        except Exception as e:
            logger.warning("翻译失败，保留原文片段: %s", e)
            parts_out.append(chunk)
            time.sleep(_SLEEP_SEC)

    merged = "".join(parts_out).strip()
    try:
        merged = convert(merged, "zh-cn")
    except Exception:
        pass
    return merged or raw
