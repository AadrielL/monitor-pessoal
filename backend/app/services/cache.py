"""Cache em memória com TTL e invalidação automática por epoch de escrita do SQLite."""

from __future__ import annotations

import copy
import threading
import time
from typing import Any


class TTLCache:
    """Cache simples e thread-safe por chave composta + timestamp monotônico."""

    def __init__(self, default_ttl: float = 25.0, max_entries: int = 128) -> None:
        self.default_ttl = max(1.0, float(default_ttl))
        self.max_entries = max(16, int(max_entries))
        self._lock = threading.Lock()
        self._store: dict[tuple[Any, ...], tuple[float, Any]] = {}
        self.hits = 0
        self.misses = 0

    def _evict_expired_or_oldest(self, now: float) -> None:
        expired = [k for k, (exp, _) in self._store.items() if exp <= now]
        for k in expired:
            self._store.pop(k, None)
        while len(self._store) >= self.max_entries:
            oldest_key = min(self._store.items(), key=lambda item: item[1][0])[0]
            self._store.pop(oldest_key, None)

    def get(self, key: tuple[Any, ...]) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.misses += 1
                return None
            exp, value = entry
            if exp <= now:
                self._store.pop(key, None)
                self.misses += 1
                return None
            self.hits += 1
            return copy.deepcopy(value)

    def set(self, key: tuple[Any, ...], value: Any, ttl: float | None = None) -> None:
        eff_ttl = self.default_ttl if ttl is None else max(0.5, float(ttl))
        now = time.monotonic()
        with self._lock:
            self._evict_expired_or_oldest(now)
            self._store[key] = (now + eff_ttl, copy.deepcopy(value))

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self.hits = 0
            self.misses = 0

    def stats(self) -> dict[str, Any]:
        now = time.monotonic()
        with self._lock:
            active = sum(1 for exp, _ in self._store.values() if exp > now)
            total = self.hits + self.misses
            hit_rate = round((self.hits / total) * 100.0, 1) if total > 0 else 0.0
            return {
                "entries": active,
                "max_entries": self.max_entries,
                "ttl_seconds": self.default_ttl,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate_pct": hit_rate,
            }


analytics_cache = TTLCache(default_ttl=25.0, max_entries=128)
