#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Tavily REST API 搜索引擎实现，保留 WAKA 原生 SearchResults/搜索卡片结构。"""

import logging
from typing import Optional

import httpx

from app.domain.external.search import SearchEngine
from app.domain.models.search import SearchResultItem, SearchResults
from app.domain.models.tool_result import ToolResult
from .bing_search import BingSearchEngine

logger = logging.getLogger(__name__)


class TavilySearchEngine(SearchEngine):
    """基于 Tavily REST API 的搜索引擎"""

    def __init__(self, api_key: str, max_results: int = 10) -> None:
        self._api_key = api_key
        self._max_results = max(1, min(max_results, 20))
        self._endpoint = "https://api.tavily.com/search"
        self._fallback = BingSearchEngine()

    async def invoke(self, query: str, date_range: Optional[str] = None) -> ToolResult[SearchResults]:
        """调用 Tavily REST API 执行联网搜索，异常时自动降级到 BingSearchEngine"""
        time_range_mapping = {
            "past_hour": "day",
            "past_day": "day",
            "past_week": "week",
            "past_month": "month",
            "past_year": "year",
        }
        payload = {
            "api_key": self._api_key,
            "query": query,
            "search_depth": "basic",
            "max_results": self._max_results,
            "include_answer": False,
        }
        if date_range and date_range in time_range_mapping:
            payload["time_range"] = time_range_mapping[date_range]

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(self._endpoint, json=payload)
                resp.raise_for_status()
                data = resp.json()

            items = [
                SearchResultItem(
                    title=str(item.get("title") or item.get("url") or ""),
                    url=str(item.get("url") or ""),
                    snippet=str(item.get("content") or ""),
                )
                for item in (data.get("results") or [])
                if item.get("url")
            ]

            results = SearchResults(
                query=query,
                date_range=date_range,
                total_results=len(items),
                results=items,
            )
            return ToolResult(success=True, data=results)
        except Exception as e:
            logger.warning(f"Tavily搜索失败，降级使用BingSearchEngine: {str(e)}")
            return await self._fallback.invoke(query=query, date_range=date_range)
