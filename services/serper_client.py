from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


class SerperError(RuntimeError):
    pass


class SerperClient:
    """Small optional Serper adapter with a file cache.

    The cache keeps repeated BOM analyses from repeatedly spending search
    quota. A missing API key simply disables the adapter.
    """

    def __init__(
        self,
        api_key: str,
        api_url: str,
        cache_dir: Path,
        timeout: int = 30,
        num_results: int = 5,
        cache_days: int = 7,
    ) -> None:
        self.api_key = api_key.strip()
        self.api_url = api_url.strip() or "https://google.serper.dev/search"
        self.cache_dir = cache_dir
        self.timeout = timeout
        self.num_results = max(1, min(int(num_results), 10))
        self.cache_days = max(0, int(cache_days))
        if self.api_key:
            self.cache_dir.mkdir(parents=True, exist_ok=True)

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    @staticmethod
    def _cache_key(query: str, num_results: int) -> str:
        value = f"{query.strip()}\n{num_results}".encode("utf-8")
        return hashlib.sha256(value).hexdigest()

    def search(self, query: str, num_results: int | None = None) -> dict[str, Any]:
        if not self.enabled:
            raise SerperError("未配置 SERPER_API_KEY")
        query = str(query or "").strip()
        if not query:
            raise SerperError("搜索关键词为空")
        limit = max(1, min(int(num_results or self.num_results), 10))
        cache_path = self.cache_dir / f"{self._cache_key(query, limit)}.json"
        if cache_path.is_file() and self.cache_days:
            age = time.time() - cache_path.stat().st_mtime
            if age <= self.cache_days * 86400:
                try:
                    cached = json.loads(cache_path.read_text(encoding="utf-8"))
                    cached["cached"] = True
                    return cached
                except (OSError, json.JSONDecodeError):
                    pass

        payload = json.dumps({"q": query, "num": limit}, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self.api_url,
            data=payload,
            headers={
                "X-API-KEY": self.api_key,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise SerperError(f"Serper 请求失败 HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise SerperError(f"Serper 请求失败: {exc}") from exc

        result = {
            "query": query,
            "cached": False,
            "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "organic": [
                {
                    "title": row.get("title"),
                    "link": row.get("link"),
                    "snippet": row.get("snippet"),
                    "date": row.get("date"),
                    "position": row.get("position"),
                }
                for row in data.get("organic", [])
                if isinstance(row, dict) and row.get("link")
            ],
            "shopping": [
                {
                    "title": row.get("title"),
                    "link": row.get("link"),
                    "price": row.get("price"),
                    "source": row.get("source"),
                    "snippet": row.get("snippet"),
                }
                for row in data.get("shopping", [])
                if isinstance(row, dict) and row.get("link")
            ],
        }
        try:
            cache_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        return result
