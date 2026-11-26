"""In-memory TTL cache for live Australian utility tariff feeds (AWS Lambda safe)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from app.core.config import get_settings

_MEMORY_CACHE: dict[str, tuple[float, Any]] = {}
_KEY_LOCKS: dict[str, asyncio.Lock] = {}


def _get_lock(key: str) -> asyncio.Lock:
    lock = _KEY_LOCKS.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _KEY_LOCKS[key] = lock
    return lock


async def get_or_fetch_cached(
    key: str,
    fetcher: Callable[[], Awaitable[Any]],
) -> tuple[Any, str]:
    """Return (payload, cache_status) using in-memory TTL cache with stale fallback.

    Setting TARIFF_CACHE_TTL_SECONDS=0 bypasses caching and fetches live on every request.
    """
    settings = get_settings()
    ttl = max(0, settings.tariff_cache_ttl_seconds)

    if ttl == 0:
        payload = await fetcher()
        return payload, "refreshed"

    now = time.time()
    mem = _MEMORY_CACHE.get(key)
    if mem is not None and (now - mem[0]) < ttl:
        return mem[1], "hit"

    async with _get_lock(key):
        now = time.time()
        mem = _MEMORY_CACHE.get(key)
        if mem is not None and (now - mem[0]) < ttl:
            return mem[1], "hit"

        try:
            payload = await fetcher()
        except Exception:
            if mem is not None:
                return mem[1], "stale_fallback"
            raise

        _MEMORY_CACHE[key] = (now, payload)
        return payload, "refreshed"


def clear_tariff_cache() -> None:
    """Clear in-memory cache entries (used by test suites)."""
    _MEMORY_CACHE.clear()
