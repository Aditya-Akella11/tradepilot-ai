from collections import OrderedDict
from copy import deepcopy
from threading import RLock
from time import monotonic
from typing import Any, Hashable


class BoundedTTLCache:
    def __init__(self, *, max_entries: int = 32, ttl_seconds: int = 300) -> None:
        self.max_entries = max(1, max_entries)
        self.ttl_seconds = max(1, ttl_seconds)
        self._entries: OrderedDict[Hashable, tuple[float, Any]] = OrderedDict()
        self._lock = RLock()

    def get(self, key: Hashable) -> Any | None:
        now = monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if expires_at <= now:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return deepcopy(value)

    def set(self, key: Hashable, value: Any) -> None:
        with self._lock:
            self._entries[key] = (monotonic() + self.ttl_seconds, deepcopy(value))
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


market_read_cache = BoundedTTLCache(ttl_seconds=6 * 60 * 60)


def persistent_cache_key(name: str, version: object) -> str:
    import hashlib

    digest = hashlib.sha256(repr(version).encode()).hexdigest()
    return f"{name}:{digest}"


def persistent_cache_get(db, key: str) -> str | None:
    from sqlalchemy import select

    from app.models import MarketReadCacheEntry

    try:
        return db.scalar(
            select(MarketReadCacheEntry.payload).where(
                MarketReadCacheEntry.cache_key == key
            )
        )
    except Exception:
        db.rollback()
        return None


def persistent_cache_set(db, key: str, payload: str) -> None:
    from sqlalchemy import select

    from app.models import MarketReadCacheEntry

    try:
        entry = db.scalar(
            select(MarketReadCacheEntry).where(
                MarketReadCacheEntry.cache_key == key
            )
        )
        if entry is None:
            db.add(MarketReadCacheEntry(cache_key=key, payload=payload))
        else:
            entry.payload = payload
        # Keep only latest entry per cache name to bound storage.
        prefix = key.split(":", 1)[0] + ":"
        stale = db.scalars(
            select(MarketReadCacheEntry).where(
                MarketReadCacheEntry.cache_key.like(prefix + "%"),
                MarketReadCacheEntry.cache_key != key,
            )
        ).all()
        for old in stale:
            db.delete(old)
        db.commit()
    except Exception:
        db.rollback()
