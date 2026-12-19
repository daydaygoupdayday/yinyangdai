# -*- coding: utf-8 -*-
"""小工具路由：桌面版多开 / 虚拟定位 / 百科悬赏 / 绘卷 / 阵容推荐 / 日历（模拟）。"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from ..seed import SHIKIGAMI_CATALOG

router = APIRouter()


def _s(request: Request):
    return request.app.state.store


@router.get("")
def tools(request: Request):
    return _s(request).read("tools", {})


class Location(BaseModel):
    enabled: bool = True
    lat: float = Field(ge=-90, le=90, allow_inf_nan=False)
    lng: float = Field(ge=-180, le=180, allow_inf_nan=False)


@router.post("/virtual-location")
def set_location(request: Request, payload: Location):
    s = _s(request)
    value = payload.model_dump()
    s.edit("tools", {}, lambda t: t.update(virtual_location=value))
    return {"ok": True, "virtual_location": value}


@router.post("/state")
def set_state(request: Request, payload: dict):
    """通用工具状态写入（桌面版多开、日历事件等）。"""
    s = _s(request)
    key = payload.get("key", "")
    value = payload.get("value")
    if key not in ("desktop_multi", "calendar", "lineups", "scroll_favorites") or not isinstance(value, dict):
        raise HTTPException(422, "无法保存此工具设置")

    def save(tools):
        tools[key] = value
        return {"ok": True, "tools": tools}

    return s.edit("tools", {}, save)


@router.get("/catalog")
def catalog(q: str = Query(min_length=1, max_length=100)):
    name = q.strip().casefold()
    rows = [{"name": item, "rarity": rarity} for rarity, names in SHIKIGAMI_CATALOG.items()
            for item in names if name and name in item.casefold()]
    rows.sort(key=lambda row: (row["name"].casefold() != name, not row["name"].casefold().startswith(name), row["name"]))
    return {"items": rows[:50]}


@router.get("/bounty")
def bounty(request: Request):
    """百科/悬赏模拟数据。"""
    return {"items": [
        {"keyword": "椒图", "level": "SSR", "hot": 87},
        {"keyword": "不知火", "level": "SSR", "hot": 95},
        {"keyword": "空相面灵气", "level": "SP", "hot": 91},
        {"keyword": "天照", "level": "UR", "hot": 99},
        {"keyword": "须佐之男", "level": "UR", "hot": 97},
    ]}


@router.get("/lineup")
def lineup(request: Request):
    """阵容/博主推荐（模拟）。"""
    return {"items": [
        {"title": "斗技速攻队", "author": "博主A", "members": ["天照", "须佐之男", "不知火", "御馔津", "辉夜姬"]},
        {"title": "魂十效率队", "author": "博主B", "members": ["玉藻前", "妖刀姬", "座敷童子", "山兔", "丑时之女"]},
        {"title": "麒麟高伤队", "author": "博主C", "members": ["大天狗", "针女妖刀", "茨木童子", "椒图", "桃花妖"]},
    ]}
