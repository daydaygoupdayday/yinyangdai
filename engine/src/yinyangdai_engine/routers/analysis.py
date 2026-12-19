"""Account previews, collection statistics and equipment comparison."""
from statistics import mean
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from .. import capture_extra
from ..snapshots import profiles, scoped, stored_snapshot
from .souls import score, speed

router = APIRouter()


def _live_heroes(request: Request, data: dict) -> dict:
    store = request.app.state.store
    cid = request.query_params.get("char_id") or data.get("character", {}).get("id") or next(iter(profiles(store)), None)
    groups = capture_extra.active_groups(store, cid) if cid else {}
    return groups.get("heroes") or {}


def _live_roster(request: Request, data: dict) -> list[dict]:
    roster = _live_heroes(request, data).get("roster") or []
    return [row for row in roster if isinstance(row, dict)]


@router.get("/preview")
def preview(request: Request):
    data = scoped(request)
    souls = data.get("souls")
    assets = data.get("assets", {})
    collection = dict(data.get("shikigami_stats") or {})
    profile = data.get("character", {})
    roster = _live_roster(request, data)
    if roster:
        collection["total"] = len(roster)
        collection["max_level"] = max((row.get("level", 0) for row in roster), default=0)
    enhanced = data.get("soul_stats", {}).get("enhanced15", profile.get("enhanced15"))
    return {"cards": [
        {"key": "speed", "title": "最高御魂副速度", "value": None if souls is None else max(map(speed, souls), default=0),
         "unit": "速度", "hint": "按已导入的御魂明细计算"},
        {"key": "pve", "title": "满强化御魂", "value": enhanced, "unit": "枚", "hint": "强化等级 +15"},
        {"key": "resource", "title": "资源积累", "value": assets.get("magatama"), "unit": "勾玉",
         "hint": f"金币 {assets.get('gold_label') or assets.get('gold', '—')}"},
        {"key": "collection", "title": "式神收藏", "value": collection.get("total", profile.get("shikigami_count")),
         "unit": "已收录", "hint": f"最高等级 {collection.get('max_level', '—')}"},
    ]}


@router.get("/shikigami")
def shikigami(request: Request):
    data = scoped(request)
    collected = data.get("shikigami_collected", {})
    catalog = data.get("shikigami_catalog", {})
    stats = {key: value for key, value in data.get("shikigami_stats", {}).items() if key != "six_star"}
    heroes = _live_heroes(request, data)
    roster = [row for row in (heroes.get("roster") or []) if isinstance(row, dict)]
    if roster:
        stats["total"] = len(roster)
        stats["max_level"] = max((row.get("level", 0) for row in roster), default=0)
        if not catalog and not collected:
            from .. import library
            catalog = library.rarity_catalog()
            collected = library.rarity_collected(roster)
    bag = heroes.get("bagCount")
    if type(bag) is int and bag >= 0:
        stats["bag_count"] = bag
    elif "bag_count" not in stats:
        stats["bag_count"] = 0
    if isinstance(hunlings := heroes.get("hunlings"), list):
        stats["hunling_count"] = len(hunlings)
    counts = {rarity: [len(collected.get(rarity, [])), len(catalog.get(rarity, collected.get(rarity, [])))]
              for rarity in catalog.keys() | collected.keys()}
    return {"stats": {**stats, "rarity_counts": {**counts, **stats.get("rarity_counts", {})}},
            "collected": collected, "catalog": catalog}


class CompareRequest(BaseModel):
    char_ids: list[str] = Field(min_length=1)
    standard: Literal["mid", "speed", "pve", "boss"] | None = None


@router.post("/compare")
def compare(request: Request, payload: CompareRequest):
    store = request.app.state.store
    standard = payload.standard or store.read("active_standard", "mid")
    if standard not in ("mid", "speed", "pve", "boss"):
        standard = "mid"
    result = []
    all_scores = []
    for cid in dict.fromkeys(payload.char_ids):
        data = stored_snapshot(store, cid)
        profile = data["character"]
        souls = data.get("souls", [])
        scores = [score(row, standard) for row in souls]
        all_scores.extend(scores)
        result.append({"id": cid, "name": profile["name"], "server": profile["server"],
                       "soul_count": profile.get("soul_count"), "samples": len(souls),
                       "avg_score": round(mean(scores), 2) if scores else None,
                       "top_speed": max(map(speed, souls), default=None)})
    return {"ok": True, "standard": standard, "compared": len(result), "items": result,
            "summary": {"avg_score": round(mean(all_scores), 2) if all_scores else None,
                        "soul_total": len(all_scores)}}
