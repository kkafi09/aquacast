import threading
import time
from collections.abc import Callable, Hashable
from typing import Any

from app.config import get_settings
from app.shared.db import read_data_version


class VersionedCache:
    """in-memory cache dropped whenever ops.data_version moves."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[Hashable, Any] = {}
        self._version: int | None = None
        self._checked = float("-inf")

    def _sync_version(self) -> None:
        s = get_settings()
        with self._lock:
            now = time.monotonic()
            if now - self._checked < s.cache_check_seconds:
                return
            version = read_data_version()
            if version != self._version:
                self._data.clear()
                self._version = version
            self._checked = now

    def sync_version(self, latest_id: int | None) -> bool:
        """drop cached entries immediately when status polling sees a new data version."""
        with self._lock:
            changed = latest_id != self._version
            if changed:
                self._data.clear()
                self._version = latest_id
            self._checked = time.monotonic()
            return changed

    @property
    def version(self) -> int | None:
        return self._version

    def get_or_set[T](self, key: Hashable, factory: Callable[[], T]) -> T:
        self._sync_version()
        with self._lock:
            if key in self._data:
                return self._data[key]
            version = self._version
        value = factory()
        with self._lock:
            # skip storing if the version changed while computing
            if version == self._version:
                if len(self._data) >= get_settings().cache_max_entries:
                    self._data.clear()
                self._data[key] = value
        return value


cache = VersionedCache()
