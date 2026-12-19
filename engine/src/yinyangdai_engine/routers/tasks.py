"""Account-specific daily and weekly task lists."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from ..snapshots import scoped, stored_snapshot
from .profile import _context, _task_rows

router = APIRouter()


def task_items(request: Request, scope: str):
    _, snapshot, _, groups = _context(request)
    saved = snapshot.get(f"tasks_{scope}", [])
    rows = _task_rows(scope, groups.get("taskRecords") or {})
    if not rows:
        return saved
    manual = {row["no"]: row.get("manual_done") for row in saved}
    for row in rows:
        row["game_done"] = row["done"]
        row["manual_done"] = manual.get(row["no"])
        if row["manual_done"] is not None:
            row["done"] = row["manual_done"]
    return rows


class TaskChange(BaseModel):
    scope: Literal["daily", "weekly"] = "daily"
    no: str
    done: bool | None = None


@router.get("/daily")
def daily(request: Request):
    return {"items": task_items(request, "daily")}


@router.get("/weekly")
def weekly(request: Request):
    return {"items": task_items(request, "weekly")}


@router.post("/toggle")
def toggle(request: Request, payload: TaskChange):
    store = request.app.state.store
    cid = scoped(request).get("character", {}).get("id")
    if not cid:
        raise HTTPException(404, "请先导入角色任务")
    key = f"tasks_{payload.scope}"
    current_items = task_items(request, payload.scope)

    def update(saved):
        snapshot = saved.get(cid) or stored_snapshot(store, cid)
        items = current_items
        if not any(item["no"] == payload.no for item in items):
            raise HTTPException(404, "找不到该任务")
        items = [item if item["no"] != payload.no else set_done(item, payload.done, payload.scope) for item in items]
        saved[cid] = {**snapshot, key: items}
        return {"ok": True, "items": items}

    return store.edit("snapshots", {}, update)


def set_done(item: dict, done: bool | None, scope: str) -> dict:
    done = not item["done"] if done is None else done
    row = {**item, "done": done, "badge": "已完成" if done else "未完成"}
    row["manual_done"] = done
    return row
