# -*- coding: utf-8 -*-
"""Full profile views backed by the archived MuMu snapshot groups."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Query, Request

from .. import capture_extra, library, scoring
from ..snapshots import scoped

router = APIRouter()

CURRENCY_LABELS = {
    "coin": "金币", "jade": "勾玉", "s_jade": "魂玉", "skin_token": "皮肤券", "action_point": "体力",
    "mystery_amulet": "神秘的符咒", "auto_point": "樱饼", "ofuda": "御札",
    "reverse_scale": "逆鳞", "medal": "勋章", "contrib": "功勋", "honor": "荣誉",
}
KIND_LABELS = {"skin": "皮肤", "frame": "头像框", "yard": "庭院", "battle": "战斗主题"}

TASK_META = {
    "bossRetreat": ("首领退治", "挑战首领并领取退治奖励"),
    "bountySeals": ("悬赏封印", "完成悬赏封印任务"),
    "coOpBattle": ("协同斗技", "参与协同斗技"),
    "dashen": ("大神福利", "大神任务进度"),
    "encounterDemon": ("逢魔之时", "参与逢魔之时"),
    "experienceMonster": ("经验妖怪", "挑战经验妖怪副本"),
    "freeBlackDharmaGift": ("免费黑蛋礼包", "领取每日免费礼包"),
    "friendJiwen": ("好友吉闻", "给好友发送吉闻"),
    "friendWishExchange": ("好友心愿", "与好友交换心愿"),
    "goldMonster": ("金币妖怪", "挑战金币妖怪副本"),
    "guildFunds": ("寮资金", "完成寮资金任务"),
    "guildThirty": ("寮三十", "完成寮三十次组队"),
    "kirin": ("寮麒麟", "参与寮麒麟"),
    "regionGhostKing": ("地域鬼王", "挑战地域鬼王"),
    "wishExchange": ("心愿交换", "完成心愿交换"),
    "everlastingSeaBonus": ("永生之海加成", "领取永生之海加成"),
    "guildContributionShop": ("寮贡献商店", "在寮商店兑换商品"),
    "importantShopGoods": ("重要商店商品", "购买本周重要商品"),
    "pvp": ("斗技周任务", "完成斗技周任务"),
    "qilingExchange": ("契灵交换", "在契灵商店交换"),
    "secretDungeon": ("秘闻副本", "通关秘闻副本"),
    "shares": ("分享", "完成本周分享"),
    "shrineBlackDharma": ("神龛黑蛋", "兑换神龛黑蛋"),
    "sixRealmsBlessing": ("六道庇佑", "领取六道庇佑"),
    "trueSnakeRewards": ("真蛇奖励", "领取真蛇奖励"),
    "youleyuan": ("游乐园", "参与游乐园"),
}
DONE_KEYS = ("completed", "challengeCompleted", "sentToday", "participatedToday", "finished", "done")


def _context(request: Request):
    store = request.app.state.store
    snapshot = scoped(request)
    profile = snapshot.get("character", {})
    pid = profile.get("id", "")
    groups = capture_extra.active_groups(store, pid) if pid else {}
    return store, snapshot, profile, groups


def _task_rows(scope: str, records: dict) -> list[dict]:
    rows = []
    for key, detail in (records.get(scope) or {}).items():
        if not isinstance(detail, dict):
            continue
        title, desc = TASK_META.get(key, (key, ""))
        progress = None
        if type(detail.get("current")) is int and type(detail.get("target")) is int:
            progress = {"current": detail["current"], "target": detail["target"]}
        elif type(detail.get("current")) is int and type(detail.get("limit")) is int:
            progress = {"current": detail["current"], "target": detail["limit"]}
        done = next((detail[key] for key in DONE_KEYS if type(detail.get(key)) is bool), None)
        entries = detail.get("entries")
        if isinstance(entries, list) and entries:
            states = [entry.get("finished") if isinstance(entry, dict) else None for entry in entries]
            finished = sum(state is True for state in states)
            progress = {"current": finished, "target": len(entries), "unknown": sum(type(state) is not bool for state in states)}
            done = (False if False in states else True if all(state is True for state in states) else None) if done is None else done
        items = detail.get("items")
        if isinstance(items, list) and items:
            states = [item.get("completed") if isinstance(item, dict) else None for item in items]
            completed = sum(state is True for state in states)
            done = (False if False in states else True if all(state is True for state in states) else None) if done is None else done
            progress = {"current": completed, "target": len(items), "unknown": sum(type(state) is not bool for state in states)}
        rows.append({
            "no": key, "title": title, "desc": desc,
            "done": done,
            "known": done is not None,
            "available": detail.get("available") is not False,
            "progress": progress,
            "reward_claimed": detail.get("rewardClaimed") if type(detail.get("rewardClaimed")) is bool else None,
            "reset_at": detail.get("resetAt") or detail.get("refreshAt"),
            "detail": detail,
        })
    order = {key: index for index, key in enumerate(TASK_META)}
    rows.sort(key=lambda row: (not row["available"], order.get(row["no"], 999), row["title"]))
    return rows


@router.get("/overview")
def overview(request: Request):
    store, snapshot, profile, groups = _context(request)
    pid = profile.get("id", "")
    heroes = groups.get("heroes") or {}
    roster = heroes.get("roster") or []
    hunlings = heroes.get("hunlings") or []
    cards = (groups.get("realmCards") or {}).get("status") or {}
    tasks = groups.get("taskRecords") or {}
    guild = groups.get("guild") or {}
    currency = (groups.get("items") or {}).get("currency") or {}
    kinds = (groups.get("items") or {}).get("appearance") or {}
    soul_stats = snapshot.get("soul_stats") or {}
    daily = _task_rows("daily", tasks)
    weekly = _task_rows("weekly", tasks)
    meta = capture_extra.player_meta(store, pid)
    distinct_sets = len({row["set"] for row in snapshot.get("souls") or []})
    return {
        "profile": {**profile, "level": meta.get("level"), "platform": meta.get("platform") or profile.get("platform"),
                    "server_name": meta.get("serverName") or profile.get("server"), "short_id": profile.get("id")},
        "snapshot": capture_extra.latest_snapshot(store, pid),
        "currency": [{"key": key, "label": CURRENCY_LABELS.get(key, key), "value": value}
                     for key, value in currency.items() if type(value) in (int, float)],
        "souls": {"total": soul_stats.get("total", 0), "six_star": soul_stats.get("six_star", 0),
                  "enhanced15": soul_stats.get("enhanced15", 0), "sets": distinct_sets,
                  "baby": soul_stats.get("baby", 0)},
        "shikigami": {
            "total": len(roster),
            "instances": len(roster), "bag_count": heroes.get("bagCount") or 0,
            "distinct": len({str(row.get("shikigamiId")) for row in roster}),
            "level40": sum(1 for row in roster if row.get("level") == 40),
            "awakened": sum(1 for row in roster if row.get("awakened")),
            "hunlings": len(hunlings), "shards": len(heroes.get("shards") or []),
        },
        "collections": {KIND_LABELS.get(key, key): {
            "owned": sum(row.get("ownership") == "owned" if isinstance(row, dict) else row is not None for row in value),
            "total": len(value) if isinstance(value, list) else 0}
            for key, value in kinds.items()},
        "guild": {"name": guild.get("name") or profile.get("guild"), "level": guild.get("level"),
                  "funds": guild.get("funds"), "members": len(guild.get("members") or []),
                  "active": guild.get("activeMemberCount"), "rank": guild.get("activeRank")},
        "realm_cards": {"total": sum(int(row.get("count") or 0) for row in (groups.get("realmCards") or {}).get("inventory") or []),
                        "own": cards.get("own"), "foster": cards.get("foster")},
        "tasks": {
            "daily": {"done": sum(row["done"] is True for row in daily), "unknown": sum(not row["known"] for row in daily), "total": len(daily)},
            "weekly": {"done": sum(row["done"] is True for row in weekly), "unknown": sum(not row["known"] for row in weekly), "total": len(weekly)},
        },
        "equip_presets": len(capture_extra.equip_presets(store, pid)),
        "captured_at": snapshot.get("character", {}).get("source_captured_at"),
    }


@router.get("/shikigami")
def shikigami(request: Request, rarity: str = "", q: str = "", limit: int = Query(500, ge=1, le=5000),
              offset: int = Query(0, ge=0)):
    store, snapshot, profile, groups = _context(request)
    roster = (groups.get("heroes") or {}).get("roster") or []
    catalog = library.shikigami_by_id()
    needle = q.strip().casefold()
    rows = []
    for entry in roster:
        if not isinstance(entry, dict):
            continue
        sid = str(entry.get("shikigamiId"))
        meta = catalog.get(sid) or {}
        if rarity and meta.get("rarity") != rarity:
            continue
        if needle and needle not in str(meta.get("name", "")).casefold():
            continue
        rows.append({
            "instance_id": entry.get("instanceId"), "id": sid,
            "name": meta.get("name", sid), "rarity": meta.get("rarity", ""),
            "avatar": library.avatar_url(meta.get("avatarSha256", "")),
            "level": entry.get("level"), "exp": entry.get("exp"),
            "awakened": entry.get("awakened"), "locked": entry.get("locked"),
            "skin_id": entry.get("skinId"), "skills": entry.get("skills") or [],
            "selected_skills": entry.get("selectedSkillIds") or [],
            "panel": meta.get("panel") or {}, "panel_level": meta.get("panelLevel"),
        })
    rows.sort(key=lambda row: (-(row["level"] or 0), row["name"]))
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["rarity"]] = counts.get(row["rarity"], 0) + 1
    return {"items": rows[offset:offset + limit], "total": len(rows), "counts": counts}


def _preset_speed(row: dict) -> float:
    if row.get("missing"):
        return 0.0
    base = next((value for name, value, _ in row.get("sub_attrs") or [] if name == "速度"), 0.0)
    return base + ((row.get("main_value") or 0) if row.get("main_attr") == "速度" else 0)


@router.get("/equip-presets")
def equip_presets(request: Request):
    store, snapshot, profile, groups = _context(request)
    souls = {row["id"]: row for row in snapshot.get("souls") or []}
    presets = []
    for preset in capture_extra.equip_presets(store, profile.get("id", "")):
        rows = []
        for sid in preset["souls"]:
            row = souls.get(sid)
            if row is None:
                rows.append({"id": sid, "missing": True})
                continue
            grade = scoring.evaluate(row)
            rows.append({"id": sid, "set": row["set"], "slot": row["slot"], "star": row["star"],
                         "level": row["level"], "main_attr": row["main_attr"], "main_value": row.get("main_value"),
                         "sub_attrs": row["sub_attrs"], "score": grade["score"],
                         "recommendation": grade["recommendation"]})
        presets.append({"name": preset["name"], "souls": rows, "speed": round(sum(_preset_speed(row) for row in rows), 1)})
    presets.sort(key=lambda row: -row["speed"])
    return {"items": presets, "total": len(presets)}


@router.get("/realm-cards")
def realm_cards(request: Request):
    store, snapshot, profile, groups = _context(request)
    data = groups.get("realmCards") or {}
    inventory = data.get("inventory") or []
    owned: dict[int, int] = {}
    for row in inventory:
        if isinstance(row, dict) and type(row.get("itemId")) is int:
            owned[row["itemId"]] = owned.get(row["itemId"], 0) + int(row.get("count") or 0)
    catalog = library.realm_cards_by_id()
    rows = []
    for card_id, count in owned.items():
        meta = catalog.get(card_id) or {}
        rows.append({"id": card_id, "name": meta.get("name", f"结界卡 #{card_id}"),
                     "star": meta.get("star"), "count": count})
    rows.sort(key=lambda row: (-(row["star"] or 0), -row["count"], row["name"]))
    return {"items": rows, "total": sum(owned.values()), "distinct": len(rows),
            "status": data.get("status") or {}}


@router.get("/guild")
def guild(request: Request):
    store, snapshot, profile, groups = _context(request)
    data = groups.get("guild") or {}
    if not data:
        return {"guild": snapshot.get("guild"), "members": []}
    positions = {1: "会长", 2: "副会长", 3: "成员"}
    members = []
    now = datetime.now(timezone.utc)
    active_since = int((now - timedelta(days=7)).timestamp())
    for row in data.get("members") or []:
        if not isinstance(row, list) or len(row) < 12:
            continue
        joined = row[4] if type(row[4]) is int and row[4] > 0 else None
        last_seen = row[5] if type(row[5]) is int and row[5] > 0 else None
        members.append({
            "id": row[0], "position": positions.get(row[1], "成员"), "position_level": row[1],
            "joined_at": joined,
            "joined_at_iso": datetime.fromtimestamp(joined, timezone.utc).isoformat() if joined else None,
            "last_seen": last_seen,
            "last_seen_iso": datetime.fromtimestamp(last_seen, timezone.utc).isoformat() if last_seen else None,
            "weekly_honor": row[6] if type(row[6]) is int else 0,
            "total_honor": row[7] if type(row[7]) is int else 0,
            "note": row[8] if isinstance(row[8], str) else "",
            "name": row[10], "level": row[11] if type(row[11]) is int else None,
            "extra": row[13:17],
            "active": last_seen is not None and last_seen >= active_since,
        })
    members.sort(key=lambda row: (-row["weekly_honor"], row["name"]))
    extra = data.get("extra") or {}
    return {
        "guild": {key: data.get(key) for key in
                  ("name", "level", "funds", "activeMemberCount", "activeRank", "pvpRank", "pvpScore",
                   "shortId", "guildBadge", "createTime")},
        "extra": extra, "members": members,
        "summary": {
            "members": len(members),
            "active": sum(1 for row in members if row["active"]),
            "weekly_honor": sum(row["weekly_honor"] for row in members),
            "total_honor": sum(row["total_honor"] for row in members),
            "average_level": round(sum(row["level"] or 0 for row in members) / max(1, len(members)), 1),
            "zero_honor": sum(1 for row in members if row["weekly_honor"] == 0),
            "inactive_7d": sum(1 for row in members if not row["active"]),
            "leaders": [{"name": row["name"], "contribution": row["weekly_honor"]} for row in members[:5]],
            "leader_count": sum(1 for row in members if row["position_level"] in (1, 2)),
        },
    }


@router.get("/tasks")
def tasks(request: Request):
    store, snapshot, profile, groups = _context(request)
    records = groups.get("taskRecords") or {}
    return {
        "daily": _task_rows("daily", records),
        "weekly": _task_rows("weekly", records),
        "pvp": records.get("pvpProfile"),
        "fragment_gift_cooldown": records.get("fragmentGiftCooldown"),
        "schema_version": records.get("schemaVersion"),
        "realm_cards": records.get("realmCardStatus"),
        "captured_at": snapshot.get("character", {}).get("source_captured_at"),
    }


@router.get("/collections")
def collections(request: Request):
    store, snapshot, profile, groups = _context(request)
    kinds = (groups.get("items") or {}).get("appearance") or {}
    summary = {}
    for kind, entries in kinds.items():
        if not isinstance(entries, list):
            continue
        summary[kind] = {
            "label": KIND_LABELS.get(kind, kind),
            "owned": sum(1 for row in entries if isinstance(row, dict) and row.get("ownership") == "owned"),
            "total": len(entries),
        }
    return {"summary": summary}


@router.get("/lineup-presets")
def lineup_presets(request: Request):
    store, snapshot, profile, groups = _context(request)
    data = capture_extra.lineup_presets(store, profile.get("id", ""))
    return {"presets": data, "captured_at": snapshot.get("character", {}).get("source_captured_at")}


@router.get("/player")
def player(request: Request):
    store, snapshot, profile, groups = _context(request)
    meta = capture_extra.player_meta(store, profile.get("id", ""))
    return {"profile": profile, "meta": meta, "snapshot": capture_extra.latest_snapshot(store, profile.get("id", ""))}
