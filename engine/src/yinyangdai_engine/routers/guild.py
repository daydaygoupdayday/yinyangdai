# -*- coding: utf-8 -*-
"""阴阳寮路由。"""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query, Request

from ..snapshots import scoped

router = APIRouter()

@router.get("")
def guild(request: Request):
    return scoped(request).get("guild")


@router.get("/roster")
def roster(request: Request, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=500),
           q: str | None = None, sort: Literal["source", "contribution"] = "source"):
    g = scoped(request).get("guild", {})
    rows = g.get("roster", [])
    if q:
        query = q.strip().casefold()
        rows = [x for x in rows if query in x["name"].casefold()]
    if sort == "contribution":
        rows = sorted(rows, key=lambda member: member.get("contribution")
                      if member.get("contribution") is not None else -1, reverse=True)
    return {"total": len(rows), "items": rows[offset: offset + limit]}


@router.get("/summary")
def summary(request: Request):
    data = scoped(request)
    info = data.get("guild")
    if info is None:
        return None
    ranked = sorted((member for member in info.get("roster", []) if member.get("contribution") is not None),
                    key=lambda member: member["contribution"], reverse=True)
    return {"name": info["name"], "level": info.get("level"), "captured_at": info.get("captured_at"),
            "members_active": info.get("members_active"), "members_total": info.get("members_total"),
            "leaders": ranked[:5]}
