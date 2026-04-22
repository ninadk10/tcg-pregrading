"""Persistent JSON cache for PSA cert lookups — avoids re-hitting the 100/day limit."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from tcg_pregrading.models.card import PSACardDetail
from tcg_pregrading.utils.logging import get_logger

logger = get_logger(__name__)

_DEFAULT_CACHE_PATH = Path("cache/psa_certs.json")


class CertCache:
    """File-backed cache for PSA cert lookups.

    Safe for concurrent async use — a single asyncio.Lock serialises writes.
    The cache file is loaded once on construction; every new entry is flushed
    to disk immediately so no data is lost between runs.

    Usage:
        cache = CertCache()                   # default path: cache/psa_certs.json
        cache = CertCache(Path("my/path"))    # custom path (useful in tests)
    """

    def __init__(self, cache_path: Path = _DEFAULT_CACHE_PATH) -> None:
        """Load the cache from disk; start empty if the file is missing or corrupt."""
        self._path = cache_path
        self._lock = asyncio.Lock()
        self._data: dict[str, dict[str, Any]] = self._load()

    def _load(self) -> dict[str, dict[str, Any]]:
        if self._path.exists():
            try:
                data: dict[str, dict[str, Any]] = json.loads(self._path.read_text())
                return data
            except (json.JSONDecodeError, OSError) as exc:
                logger.warning("Could not read cert cache %s: %s", self._path, exc)
        return {}

    def get(self, cert_number: str) -> PSACardDetail | None:
        """Return cached detail or None (synchronous — no I/O)."""
        raw = self._data.get(cert_number)
        if raw is None:
            return None
        try:
            return PSACardDetail(**raw)
        except Exception as exc:
            logger.warning("Corrupt cache entry for cert %s: %s", cert_number, exc)
            return None

    async def set(self, cert_number: str, detail: PSACardDetail) -> None:
        """Store detail and flush to disk."""
        async with self._lock:
            self._data[cert_number] = detail.model_dump(mode="json")
            self._flush()

    def _flush(self) -> None:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._path.write_text(json.dumps(self._data, indent=2))
        except OSError as exc:
            logger.warning("Could not write cert cache %s: %s", self._path, exc)
