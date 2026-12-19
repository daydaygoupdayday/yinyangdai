# -*- coding: utf-8 -*-
"""Reference catalog routes: shikigami, soul sets, collections, bounty..."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import re

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from .. import capture_extra, library
from ..snapshots import scoped
from ..soul_catalog import set_name as resolve_set

router = APIRouter()
RARITY_ORDER = ["UR", "SP", "SSR", "SR", "R", "N", "素材", "MATERIAL"]


def _context(request: Request):
    store = request.app.state.store
    profile = scoped(request).get("character", {})
    pid = profile.get("id", "")
    return store, pid, (capture_extra.active_groups(store, pid) if pid else {})


def _roster(groups: dict) -> list[dict]:
    heroes = groups.get("heroes") or {}
    rows = heroes.get("roster")
    return rows if isinstance(rows, list) else []


def _owned_map(groups: dict) -> dict[str, list[dict]]:
    owned: dict[str, list[dict]] = {}
    for row in _roster(groups):
        if isinstance(row, dict) and row.get("shikigamiId") is not None:
            owned.setdefault(str(row["shikigamiId"]), []).append(row)
    return owned


def _instance(entry: dict, instances: list[dict]) -> dict:
    skills = entry.get("skills") or []
    maxed = bool(instances) and bool(skills) and all(
        any(skill.get("skillId") == row.get("skillId") and row.get("level") >= 5 for row in (instances[0].get("skills") or []))
        for skill in skills
    )
    return {
        "count": len(instances),
        "max_level": max((row.get("level", 0) for row in instances), default=0),
        "awakened": sum(1 for row in instances if row.get("awakened")),
        "skilled": maxed,
        "locked": sum(1 for row in instances if row.get("locked")),
        "instances": [{key: row.get(key) for key in
                       ("instanceId", "level", "exp", "awakened", "skinId", "locked", "selectedSkillIds", "skills")}
                      for row in instances],
    }


def _summary(entry: dict) -> dict:
    panel = entry.get("panel") or {}
    return {
        "id": str(entry.get("shikigamiId")),
        "name": entry.get("name", ""),
        "rarity": entry.get("rarity", ""),
        "awakened": entry.get("awakened", False),
        "avatar": library.avatar_url(entry.get("avatarSha256", "")),
        "icon": entry.get("iconAssetId", ""),
        "panel": panel,
        "panel_level": entry.get("panelLevel"),
        "skills": [{"id": str(skill.get("skillId")), "name": skill.get("name", ""), "type": skill.get("type", ""),
                    "cost": skill.get("energyCost")} for skill in entry.get("skills") or []],
        "skill_investment": entry.get("skillInvestment"),
        "sort": entry.get("sortOrder", 0),
    }


@router.get("/shikigami")
def shikigami(request: Request, q: str = "", rarity: str = "", owned: bool | None = None):
    store, pid, groups = _context(request)
    owned_map = _owned_map(groups)
    needle = q.strip().casefold()
    items = []
    for entry in library.shikigami_entries():
        sid = str(entry.get("shikigamiId"))
        instances = owned_map.get(sid, [])
        if rarity and entry.get("rarity") != rarity:
            continue
        if needle and needle not in str(entry.get("name", "")).casefold():
            continue
        if owned is True and not instances:
            continue
        if owned is False and instances:
            continue
        items.append({**_summary(entry), "owned": _instance(entry, instances)})
    items.sort(key=lambda row: (RARITY_ORDER.index(row["rarity"]) if row["rarity"] in RARITY_ORDER else 99,
                                -row["sort"], row["name"]))
    counts: dict[str, dict[str, int]] = {}
    for entry in library.shikigami_entries():
        bucket = counts.setdefault(entry.get("rarity", ""), {"owned": 0, "total": 0})
        bucket["total"] += 1
        if str(entry.get("shikigamiId")) in owned_map:
            bucket["owned"] += 1
    return {"items": items, "counts": counts, "total": len(items), "profile": pid}


@router.get("/shikigami/{sid}")
def shikigami_detail(request: Request, sid: str):
    store, pid, groups = _context(request)
    entry = library.shikigami_by_id().get(sid)
    if entry is None:
        raise HTTPException(404, "未知式神")
    details = {**_summary(entry), "skills": entry.get("skills") or [],
               "owned": _instance(entry, _owned_map(groups).get(sid, []))}
    biography = library.biographies().get(sid) or {}
    details["biography"] = biography.get("entries") or []
    return details


@router.get("/soul-sets")
def soul_sets(request: Request):
    store, pid, groups = _context(request)
    snapshot = scoped(request)
    owned: dict[str, dict] = {}
    for row in snapshot.get("souls") or []:
        name = resolve_set(row["set"])
        bucket = owned.setdefault(name, {"count": 0, "six_star": 0, "enhanced": 0})
        bucket["count"] += 1
        if row.get("star") == 6:
            bucket["six_star"] += 1
        if row.get("level") == 15 and row.get("star") == 6:
            bucket["enhanced"] += 1
    items = []
    for name, entry in library.soul_set_index().items():
        items.append({**entry, "name": name, **owned.get(name, {"count": 0, "six_star": 0, "enhanced": 0})})
    items.sort(key=lambda row: (row.get("category") or "", row["name"]))
    categories = sorted({row.get("category") or "其他" for row in items})
    return {"items": items, "categories": categories, "total": len(items)}


@router.get("/contract-spirits")
def contract_spirits(request: Request):
    store, pid, groups = _context(request)
    heroes = groups.get("heroes") or {}
    hunlings = heroes.get("hunlings") or []
    snapshot = scoped(request)
    return {
        "seals": [{"id": key, **value} for key, value in sorted(
            library.contract_spirits().items(), key=lambda item: int(item[0]) if item[0].isdigit() else 0)],
        "hunlings": hunlings,
        "marks": snapshot.get("hunlings") or [],
    }


@router.get("/collections")
def collections(request: Request, kind: str = "", category: str = "", q: str = "",
                owned: bool | None = None, limit: int = Query(300, ge=1, le=3000),
                offset: int = Query(0, ge=0)):
    store, pid, groups = _context(request)
    items_group = groups.get("items") or {}
    kinds = items_group.get("appearance") or {}
    catalog = library.cosmetics_by_key()
    snapshot: dict[tuple[str, str], dict] = {}
    for kind_key, entries in kinds.items():
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict):
                snapshot[(kind_key, str(entry.get("id")))] = entry
    rows = []
    for kind_key, item_id in sorted(set(catalog) | set(snapshot)):
        extra = catalog.get((kind_key, item_id)) or {}
        entry = snapshot.get((kind_key, item_id)) or {}
        is_owned = entry.get("ownership") == "owned"
        rows.append({
            "kind": kind_key, "id": item_id, "name": entry.get("name") or extra.get("name", ""),
            "category": extra.get("category", ""), "description": extra.get("description", ""),
            "owner": extra.get("ownerName") or "",
            "image": library.collection_image_url(extra.get("image", "")),
            "source": extra.get("imageSource", ""), "collectible": extra.get("collectible"),
            "acquisition": entry.get("acquisition", ""), "expires": entry.get("expiresAt"),
            "owned": is_owned, "available": entry.get("available", False),
        })
    counts = {key: {"owned": sum(row["owned"] for row in rows if row["kind"] == key),
                    "total": sum(1 for row in rows if row["kind"] == key)}
              for key in {row["kind"] for row in rows}}
    if kind:
        rows = [row for row in rows if row["kind"] == kind]
    if category:
        rows = [row for row in rows if row["category"] == category]
    if q.strip():
        needle = q.strip().casefold()
        rows = [row for row in rows if needle in row["name"].casefold() or needle in row["owner"].casefold()]
    if owned is not None:
        rows = [row for row in rows if row["owned"] is owned]
    rows.sort(key=lambda row: (not row["owned"], row["category"], row["name"]))
    categories = sorted({row["category"] for row in rows if row["category"]})
    return {"items": rows[offset:offset + limit], "total": len(rows), "counts": counts,
            "categories": categories}


@router.get("/realm-cards")
def realm_cards(request: Request):
    store, pid, groups = _context(request)
    inventory = ((groups.get("realmCards") or {}).get("inventory")) or []
    owned: dict[int, int] = {}
    for row in inventory:
        if isinstance(row, dict) and type(row.get("itemId")) is int:
            owned[row["itemId"]] = owned.get(row["itemId"], 0) + int(row.get("count") or 0)
    items = [{**entry, "count": owned.get(int(entry["id"]), 0)} for entry in library.reference()["realmCards"]]
    items.sort(key=lambda row: (-row["count"], row["star"], row["id"]))
    return {"items": items, "total": sum(owned.values()), "distinct": sum(1 for row in items if row["count"]),
            "status": (groups.get("realmCards") or {}).get("status") or {}}


@router.get("/bounty")
def bounty(request: Request, q: str = "", stage: int | None = Query(None, ge=1)):
    document = library.reference()["bountySeal"]
    stages = document.get("stages") or []
    if stage is not None:
        stages = [row for row in stages if row.get("stage") == stage or row.get("level") == stage]
    if q.strip():
        needle = q.strip()
        stages = [row for row in stages
                  if needle in str(row) or any(needle in str(name) for name in row.get("targetNames") or [])]
    return {"stages": stages, "clues": document.get("clues") or [],
            "targets": document.get("targetNames") or [], "sources": document.get("sources") or [],
            "updated_at": document.get("updatedAt")}


@router.get("/servers")
def servers():
    return library.reference().get("servers") or {}


@router.get("/lineups")
def lineups(request: Request, category: str = "", q: str = "", tag: str = ""):
    document = library.lineup_catalog()
    entries = document.get("entries") or []
    if category:
        entries = [row for row in entries if row.get("categoryId") == category]
    if q.strip():
        needle = q.strip().casefold()
        entries = [row for row in entries if needle in str(row.get("title", "")).casefold()
                   or needle in str(row.get("summary", "")).casefold()
                   or any(needle in str(name).casefold() for name in row.get("shikigamiNames") or [])]
    if tag:
        entries = [row for row in entries
                   if tag in (row.get("tags") or []) or tag in (row.get("tagIds") or [])]
    return {"categories": document.get("categories") or [], "tagGroups": document.get("tagGroups") or [],
            "entries": entries, "resources": document.get("resources") or [],
            "information": document.get("information") or [], "revision": document.get("revision"),
            "published_at": document.get("publishedAt"), "release_notes": document.get("releaseNotes"),
            "total": len(entries)}


@router.get("/calendar")
def calendar(request: Request, weeks: int = Query(2, ge=1, le=8)):
    """Return only locally configured events; official recurring times are not bundled."""
    store = request.app.state.store
    custom = (store.read("tools", {}) or {}).get("calendar", {}).get("events") or []
    today = datetime.now(timezone(timedelta(hours=8))).date()
    weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    end = today + timedelta(days=weeks * 7)
    events = []
    for row in custom:
        if isinstance(row, dict) and row.get("date"):
            if today.isoformat() <= str(row["date"]) < end.isoformat():
                events.append({**row, "kind": row.get("kind") or "custom"})
    events.sort(key=lambda row: (row["date"], row.get("time", "")))
    return {"events": events, "today": today.isoformat(), "weekdays": weekdays, "weeks": weeks,
            "source": "local-user-defined", "official_schedule_included": False}


@router.get("/onmyoji")
def onmyoji(request: Request):
    store, pid, groups = _context(request)
    kinds = ((groups.get("items") or {}).get("appearance") or {}).get("skin") or []
    catalog = library.cosmetics_by_key()
    owners: dict[tuple[str, str], list[dict]] = {}
    onmyoji_names = set((library.reference().get("damageSimulation") or {}).get("onmyoji") or [])
    for row in kinds:
        if not isinstance(row, dict):
            continue
        extra = catalog.get(("skin", str(row.get("id")))) or {}
        owner_id, owner_name = extra.get("ownerId"), extra.get("ownerName")
        if extra.get("category") == "阴阳师皮肤" and owner_id and owner_name in onmyoji_names:
            owners.setdefault((str(owner_id), str(owner_name)), []).append(row)
    items = []
    for (owner, name), skins in sorted(owners.items()):
        items.append({
            "id": owner, "name": name,
            "skins": len(skins), "owned_skins": sum(1 for row in skins if row.get("ownership") == "owned"),
            "skin_list": [row for row in skins if row.get("ownership") == "owned"],
        })
    damage = library.reference().get("damageSimulation") or {}
    return {"items": items, "presets": damage.get("presets") or [],
            "onmyoji_names": damage.get("onmyoji") or []}


@router.get("/assets/{name}")
def asset(name: str):
    if not re.fullmatch(r"[0-9a-f]{64}\.webp", name):
        raise HTTPException(404, "资源不存在")
    path = library.ASSET_DIR / name
    if not path.is_file():
        raise HTTPException(404, "资源不存在")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/collection-images/{name}")
def collection_image(name: str):
    if not re.fullmatch(r"[a-z]+-\d+\.webp", name):
        raise HTTPException(404, "资源不存在")
    path = library.COLLECTION_IMAGE_DIR / name
    if not path.is_file():
        raise HTTPException(404, "资源不存在")
    return FileResponse(path, media_type="image/webp", headers={"Cache-Control": "public, max-age=86400"})
