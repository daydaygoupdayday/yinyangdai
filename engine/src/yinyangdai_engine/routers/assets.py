# -*- coding: utf-8 -*-
"""游戏资产路由：核心资产 / 结界卡 / 式神碎片 / 外观。"""
from __future__ import annotations

from fastapi import APIRouter, Request

from ..snapshots import profiles, scoped, stored_snapshot

router = APIRouter()

@router.get("/core")
def core(request: Request):
    assets = scoped(request).get("assets", {})
    if "gold" in assets and not assets.get("gold_label"):
        return {**assets, "gold_label": f"{assets['gold']:,}"}
    return assets


@router.get("/barrier-cards")
def barrier_cards(request: Request):
    return {"items": scoped(request).get("barrier_cards", [])}


@router.get("/fragments")
def fragments(request: Request, rarity: str | None = None, name: str | None = None):
    rows = scoped(request).get("fragments", [])
    if rarity:
        rows = [x for x in rows if x["rarity"] == rarity]
    if name:
        rows = [x for x in rows if name in x["shikigami"]]
    return {"items": rows}


@router.get("/fragments/overview")
def fragment_overview(request: Request):
    store = request.app.state.store
    grouped = {}
    for profile in profiles(store).values():
        if not profile["enabled"] or profile.get("demo"):
            continue
        for item in stored_snapshot(store, profile["id"]).get("fragments", []):
            key = (item["rarity"], item["shikigami"])
            row = grouped.setdefault(key, {**item, "have": 0, "accounts": {}})
            row["have"] += item["have"]
            row["need"] = max(row["need"], item["need"])
            account = row["accounts"].setdefault(profile["id"], {
                "id": profile["id"], "name": profile["name"], "have": 0,
            })
            account["have"] += item["have"]
    items = []
    for row in grouped.values():
        remaining = max(0, row["need"] - row["have"])
        items.append({**row, "accounts": list(row["accounts"].values()),
                      "remaining": remaining, "foster_gap": remaining})
    items.sort(key=lambda item: (-item["remaining"], item["shikigami"]))
    return {"items": items}


@router.get("/appearance")
def appearance(request: Request):
    data = scoped(request)
    a = data.get("assets", {})
    return {"skins": a.get("skin"), "charms": a.get("charm"), **data.get("appearance", {})}
