"""可插拔的联网搜索 —— 供 5C 目标库实时探查使用。

设计要点
--------
平台不能假设一定配好了搜索 API，因此：

1. **多提供者按顺序尝试**：tavily / serper / bocha（国内可用的博查）。
2. **优雅降级**：全部不可用时抛 `SearchUnavailable`，调用方应改用
   「外部智能体调研 + 导入」模式（`ImportProvider`）——即由具备联网能力的
   智能体产出 JSON，再通过后台导入。这保证了功能在无搜索密钥时依然可用。
3. **结果统一结构**：`SearchResult(title, url, snippet)`，便于 LLM 消费与溯源。
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)


def _key(env_name: str) -> str:
    """先看进程环境变量，再看 .env。

    .env 是 pydantic-settings 读进 Settings 的，**不会写进 os.environ**；
    早先这里只读 os.getenv，导致在 .env 里配了密钥也永远"未配置"。
    """
    return (os.getenv(env_name) or str(getattr(settings, env_name, "") or "")).strip()


class SearchUnavailable(RuntimeError):
    """没有任何可用的搜索提供者。"""


@dataclass
class SearchResult:
    title: str = ""
    url: str = ""
    snippet: str = ""
    source: str = ""

    def to_dict(self) -> Dict[str, str]:
        return {"title": self.title, "url": self.url, "snippet": self.snippet, "source": self.source}


@dataclass
class FetchResult:
    url: str = ""
    text: str = ""
    ok: bool = False
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"url": self.url, "text": self.text, "ok": self.ok, "error": self.error}


class SearchProvider:
    id = "base"
    label = ""

    def available(self) -> bool:
        return False

    async def search(self, query: str, *, limit: int = 8) -> List[SearchResult]:
        raise SearchUnavailable(f"{self.id} 不可用")

    async def fetch(self, url: str, *, max_chars: int = 6000) -> FetchResult:
        """默认实现：直接抓取网页正文（HTML 去标签）。"""
        try:
            async with httpx.AsyncClient(
                timeout=30.0,
                follow_redirects=True,
                headers={"User-Agent": "Mozilla/5.0 (compatible; DSHAgent/1.0)"},
            ) as client:
                resp = await client.get(url)
            if resp.status_code != 200:
                return FetchResult(url=url, ok=False, error=f"HTTP {resp.status_code}")
            ctype = resp.headers.get("content-type", "")
            if "pdf" in ctype or url.lower().endswith(".pdf"):
                return FetchResult(url=url, ok=False, error="unsupported content type: pdf")
            if not any(t in ctype for t in ("text", "html", "json", "xml")):
                return FetchResult(url=url, ok=False, error=f"unsupported content type: {ctype}")
            return FetchResult(url=url, ok=True, text=_html_to_text(resp.text)[:max_chars])
        except Exception as exc:  # noqa: BLE001
            return FetchResult(url=url, ok=False, error=str(exc))


def _html_to_text(html: str) -> str:
    import re

    s = re.sub(r"(?is)<(script|style|noscript|svg)[^>]*>.*?</\1>", " ", html)
    s = re.sub(r"(?is)<!--.*?-->", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    import html as _h

    s = _h.unescape(s)
    s = re.sub(r"[ \t\u00a0]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n", s)
    return s.strip()


class TavilyProvider(SearchProvider):
    id = "tavily"
    label = "Tavily"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or _key("TAVILY_API_KEY")

    def available(self) -> bool:
        return bool(self.api_key)

    async def search(self, query: str, *, limit: int = 8) -> List[SearchResult]:
        if not self.available():
            raise SearchUnavailable("未配置 TAVILY_API_KEY")
        async with httpx.AsyncClient(timeout=40.0) as client:
            resp = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": self.api_key,
                    "query": query,
                    "max_results": limit,
                    "search_depth": "advanced",
                    "include_answer": False,
                },
            )
        resp.raise_for_status()
        return [
            SearchResult(title=r.get("title", ""), url=r.get("url", ""),
                         snippet=r.get("content", ""), source=self.id)
            for r in resp.json().get("results", [])
        ]


class SerperProvider(SearchProvider):
    id = "serper"
    label = "Serper (Google)"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or _key("SERPER_API_KEY")

    def available(self) -> bool:
        return bool(self.api_key)

    async def search(self, query: str, *, limit: int = 8) -> List[SearchResult]:
        if not self.available():
            raise SearchUnavailable("未配置 SERPER_API_KEY")
        async with httpx.AsyncClient(timeout=40.0) as client:
            resp = await client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": self.api_key, "Content-Type": "application/json"},
                json={"q": query, "num": limit, "gl": "cn", "hl": "zh-cn"},
            )
        resp.raise_for_status()
        return [
            SearchResult(title=r.get("title", ""), url=r.get("link", ""),
                         snippet=r.get("snippet", ""), source=self.id)
            for r in resp.json().get("organic", [])
        ]


class BochaProvider(SearchProvider):
    """博查搜索（国内，中文语料友好）。"""

    id = "bocha"
    label = "博查"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or _key("BOCHA_API_KEY")

    def available(self) -> bool:
        return bool(self.api_key)

    async def search(self, query: str, *, limit: int = 8) -> List[SearchResult]:
        if not self.available():
            raise SearchUnavailable("未配置 BOCHA_API_KEY")
        async with httpx.AsyncClient(timeout=40.0) as client:
            resp = await client.post(
                "https://api.bochaai.com/v1/web-search",
                headers={"Authorization": f"Bearer {self.api_key}",
                         "Content-Type": "application/json"},
                json={"query": query, "count": limit, "summary": True},
            )
        resp.raise_for_status()
        pages = (resp.json().get("data") or {}).get("webPages", {}).get("value", [])
        return [
            SearchResult(title=p.get("name", ""), url=p.get("url", ""),
                         snippet=p.get("summary") or p.get("snippet", ""), source=self.id)
            for p in pages
        ]


class ImportProvider(SearchProvider):
    """导入模式：不具备联网能力时，由外部智能体产出结果再导入。

    `available()` 恒为 True 但 `search()` 会明确报错，
    提示调用方走 `/admin/agent/outcome/import` 接口。
    """

    id = "import"
    label = "外部智能体导入"

    def available(self) -> bool:
        return True

    async def search(self, query: str, *, limit: int = 8) -> List[SearchResult]:
        raise SearchUnavailable(
            "当前部署未配置搜索 API。请使用「导入模式」："
            "由具备联网能力的智能体调研后，通过 /admin/agent/outcome/import 导入 JSON。"
        )


_PROVIDERS: Dict[str, SearchProvider] = {
    "tavily": TavilyProvider(),
    "serper": SerperProvider(),
    "bocha": BochaProvider(),
    "import": ImportProvider(),
}


class SearchService:
    """按配置顺序尝试各提供者。"""

    def __init__(self, order: Optional[List[str]] = None):
        self.order = order or ["tavily", "serper", "bocha"]

    def available_providers(self) -> List[str]:
        return [pid for pid in self.order if _PROVIDERS.get(pid) and _PROVIDERS[pid].available()]

    def has_search(self) -> bool:
        return any(pid != "import" for pid in self.available_providers())

    async def search(self, query: str, *, limit: int = 8) -> List[SearchResult]:
        errors = []
        for pid in self.order:
            p = _PROVIDERS.get(pid)
            if p is None:
                continue
            if not p.available():
                errors.append(f"{pid}: 未配置")
                continue
            if isinstance(p, ImportProvider):
                errors.append(f"{pid}: 需人工导入")
                continue
            try:
                results = await p.search(query, limit=limit)
                if results:
                    return results
                errors.append(f"{pid}: 无结果")
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{pid}: {exc}")
                logger.warning("搜索提供者 %s 失败：%s", pid, exc)
        raise SearchUnavailable("所有搜索提供者均不可用 -> " + "; ".join(errors))

    async def fetch(self, url: str, *, max_chars: int = 6000) -> FetchResult:
        return await _PROVIDERS["tavily"].fetch(url, max_chars=max_chars)


def search_status() -> Dict[str, Any]:
    """供 /health 展示：哪些搜索提供者已配置。"""
    svc = get_search()
    return {
        "ready": svc.has_search(),
        "providers": svc.available_providers(),
        "order": svc.order,
    }


_service: Optional[SearchService] = None


def get_search() -> SearchService:
    global _service
    if _service is None:
        _service = SearchService()
    return _service
