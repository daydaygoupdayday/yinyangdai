# -*- coding: utf-8 -*-
"""Read-only proxy for public ranking and scroll data.

The upstream services expose anonymous JSON endpoints but do not send CORS
headers suitable for the desktop renderer.  Keeping the request in the local
engine also lets us cache responses and produce friendly errors when offline.
"""
from __future__ import annotations

from threading import Lock
from time import monotonic
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request as UrlRequest, urlopen

from fastapi import APIRouter, HTTPException, Query

router = APIRouter()

LEADERBOARD_BASE = "https://top.pinganzhi.cn"
SCROLL_BASE = "https://huijuan.pinganzhi.cn"
_HEADERS = {
    "Accept": "application/json",
    "User-Agent": "YinYangDai/1.0 (+local desktop companion)",
}
_CACHE: dict[str, tuple[float, Any]] = {}
_LOCK = Lock()


def _cached_json(base: str, path: str, params: dict[str, Any] | None = None,
                 ttl: int = 120) -> Any:
    query = f"?{urlencode(params)}" if params else ""
    url = f"{base}{path}{query}"
    now = monotonic()
    with _LOCK:
        hit = _CACHE.get(url)
    if hit and hit[0] > now:
        return hit[1]
    request = UrlRequest(url, headers=_HEADERS)
    try:
        with urlopen(request, timeout=12) as response:
            import json
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = f"公开数据接口返回 HTTP {error.code}"
        if error.code == 404:
            detail = "公开数据接口未找到该条目"
        raise HTTPException(502, detail) from error
    except (URLError, TimeoutError, OSError) as error:
        raise HTTPException(502, "无法连接公开数据服务，请检查网络后重试") from error
    except (ValueError, UnicodeDecodeError) as error:
        raise HTTPException(502, "公开数据接口返回了无法解析的数据") from error
    with _LOCK:
        _CACHE[url] = (now + max(30, ttl), payload)
        if len(_CACHE) > 240:
            for key in [key for key, (expires, _) in _CACHE.items() if expires <= now][:80]:
                _CACHE.pop(key, None)
    return payload


@router.get("/leaderboards/rules")
def leaderboard_rules() -> Any:
    return _cached_json(LEADERBOARD_BASE, "/api/v1/leaderboards/rules", ttl=3600)


@router.get("/leaderboards/servers")
def leaderboard_servers() -> Any:
    return _cached_json(LEADERBOARD_BASE, "/api/v1/leaderboards/servers", ttl=3600)


@router.get("/leaderboards/boards/{board_id}")
def leaderboard_board(board_id: str, offset: int = Query(0, ge=0, le=100_000),
                      server_id: str = Query("", alias="serverId")) -> Any:
    if not board_id or len(board_id) > 80:
        raise HTTPException(422, "排行榜条目无效")
    params: dict[str, Any] = {"offset": offset}
    if server_id:
        params["serverId"] = server_id
    return _cached_json(LEADERBOARD_BASE, f"/api/v1/leaderboards/boards/{quote(board_id, safe='-')}",
                        params, ttl=60)


@router.get("/scrolls/catalog")
def scroll_catalog() -> Any:
    return _cached_json(SCROLL_BASE, "/api/v1/scrolls/catalog", ttl=300)


@router.get("/scrolls/history")
def scroll_history() -> Any:
    return _cached_json(SCROLL_BASE, "/api/v1/scrolls/history", ttl=600)


@router.get("/scrolls/history/{period_id}/catalog")
def scroll_history_catalog(period_id: str) -> Any:
    return _cached_json(SCROLL_BASE, f"/api/v1/scrolls/history/{quote(period_id, safe='-')}/catalog",
                        ttl=600)


@router.get("/scrolls/servers/{server_id}")
def scroll_server(server_id: str, period: str = "") -> Any:
    if not server_id or len(server_id) > 40:
        raise HTTPException(422, "区服编号无效")
    params = {"period": period} if period else None
    return _cached_json(SCROLL_BASE, f"/api/v1/scrolls/servers/{quote(server_id, safe='')}",
                        params, ttl=60)
