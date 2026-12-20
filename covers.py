"""Cache okladek albumowych na dysku (pobieranie przez requests)."""

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Optional

import requests


class CoverCache:
    def __init__(self, cache_dir, timeout: float = 8.0):
        self.cache_dir = Path(cache_dir)
        self.timeout = float(timeout)

    def path_for(self, url: str) -> Path:
        digest = hashlib.sha1(url.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.img"

    def get_cached(self, url: str) -> Optional[Path]:
        path = self.path_for(url)
        try:
            if path.is_file() and path.stat().st_size > 0:
                return path
        except OSError:
            pass
        return None

    def fetch_to_cache(self, url: str) -> Optional[Path]:
        """Zwraca sciezke do pliku w cache; pobiera tylko, gdy brak waznego pliku."""
        cached = self.get_cached(url)
        if cached is not None:
            return cached

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        response = requests.get(
            url,
            timeout=self.timeout,
            headers={"User-Agent": "SpotifySortELO/1.0"},
        )
        response.raise_for_status()
        data = response.content
        if not data:
            return None

        target = self.path_for(url)
        fd, tmp_name = tempfile.mkstemp(prefix="cover_", suffix=".tmp", dir=str(self.cache_dir))
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_name, target)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.remove(tmp_name)
                except OSError:
                    pass
        return target
