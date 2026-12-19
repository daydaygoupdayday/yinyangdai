"""Read completed JSON captures saved by the local source application."""
from __future__ import annotations

from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
from hmac import compare_digest
import json
import os
from pathlib import Path
import sqlite3

from .snapshots import GROUPS, SOUL_SOURCE_FIELDS, Snapshot
from .soul_catalog import set_name

MAX_CAPTURE_BYTES = 128 * 1024 * 1024
MUMU_OUTPUT_PREFIX = "current-data-yinyangdai-mumu-"

ATTRIBUTES = {
    "hp_flat": "生命", "attack_flat": "攻击", "defense_flat": "防御", "speed": "速度",
    "hp_rate": "生命加成", "attack_rate": "攻击加成", "defense_rate": "防御加成",
    "crit_rate": "暴击", "crit_damage": "暴击伤害", "effect_hit": "效果命中", "effect_resist": "效果抵抗",
}
RESOURCES = {"coin": "gold", "jade": "magatama", "action_point": "stamina",
             "s_jade": "soul_jade", "mystery_amulet": "blue_ticket", "auto_point": "sakura_cake",
             "ofuda": "ofuda", "reverse_scale": "reverse_scale", "medal": "medal", "contrib": "merit"}
APPEARANCES = {"skin": "skins", "frame": "avatar_frames", "yard": "courtyard_themes", "battle": "battle_themes"}
TASKS = {
    "bossRetreat": ("首领退治", "challengeCompleted"), "coOpBattle": ("协同斗技", "completed"),
    "encounterDemon": ("逢魔之时", "completed"), "guildThirty": ("寮三十", "completed"),
    "kirin": ("麒麟", "participatedToday"), "everlastingSeaBonus": ("永生之海加成", "completed"),
    "pvp": ("斗技周任务", "completed"), "secretDungeon": ("秘闻副本", "completed"),
    "trueSnakeRewards": ("真蛇奖励", "completed"),
    "dashen": ("大神福利", "completed"), "friendJiwen": ("好友吉闻", "sentToday"),
    "youleyuan": ("游乐园", "completed"),
}


def source_directory(data_dir: Path) -> Path:
    override = os.getenv("YINYANGDAI_LOCAL_SOURCE_DIR")
    if override:
        return Path(override)
    return data_dir / "captures"


def capture_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("快照时间缺少时区")
    return parsed.astimezone(timezone.utc)


def source_candidates(folder: Path):
    for path in sorted(folder.glob("current-data-*.json")):
        if path.is_symlink() or "-snapshot-" in path.name or path.name.endswith(".projection.json"):
            continue
        try:
            stamp = path.stat()
            if path.is_file() and 0 < stamp.st_size <= MAX_CAPTURE_BYTES:
                yield path, stamp.st_mtime_ns, stamp.st_size
        except OSError:
            continue


def read_document(path: Path, modified: int, size: int, expected_sha256: str | None = None) -> dict:
    with path.open("rb") as reader:
        before = os.fstat(reader.fileno())
        if (before.st_mtime_ns, before.st_size) != (modified, size):
            raise ValueError("快照正在更新")
        data = reader.read(size + 1)
        after = os.fstat(reader.fileno())
        if len(data) != size or (after.st_mtime_ns, after.st_size) != (modified, size):
            raise ValueError("快照未完整写入")
    if expected_sha256 and not compare_digest(sha256(data).hexdigest(), expected_sha256):
        raise ValueError("快照完整性校验失败")
    document = json.loads(data.decode("utf-8-sig"))
    if not isinstance(document, dict):
        raise ValueError("快照未完整写入")
    return document


@lru_cache(maxsize=32)
def capture_header(path: Path, modified: int, size: int) -> dict | None:
    document = read_document(path, modified, size)
    raw_mumu = document.get("format") == "mumu-snapshot-v1" and "sourcePayload" not in document
    payload = document if raw_mumu else document.get("sourcePayload", {})
    player = payload.get("player", {})
    cid, name = player.get("shortId"), player.get("name")
    if type(cid) not in (str, int) or not str(cid).strip() or not isinstance(name, str) or not name.strip():
        return None
    captured_at = document.get("capturedAt")
    if not isinstance(captured_at, str):
        return None
    captured = capture_time(captured_at)
    revision = sha256(f"{path.name}\n{modified}\n{size}".encode()).hexdigest()
    souls = document.get("hero_equips" if raw_mumu else "normalizedSouls")
    return {"revision": revision, "id": str(cid).strip(), "name": name.strip(),
            "server": player.get("serverName", ""), "captured_at": captured.isoformat(),
            "origin": "mumu" if raw_mumu else document.get("sourceKind", ""),
            "completeness": document.get("completeness", ""), "raw_mumu": raw_mumu, "file": path.name,
            "soul_count": len(souls) if isinstance(souls, list) else None}


def latest_captures(folder: Path) -> list[tuple[dict, tuple]]:
    def priority(header: dict, candidate: tuple) -> tuple:
        path, modified, _ = candidate
        return capture_time(header["captured_at"]), not path.name.startswith(MUMU_OUTPUT_PREFIX), modified

    latest = {}
    for candidate in source_candidates(folder):
        try:
            header = capture_header(*candidate)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        if header:
            old = latest.get(header["id"])
            if old is None or priority(header, candidate) > priority(*old):
                latest[header["id"]] = header, candidate
    return sorted(latest.values(), key=lambda item: priority(*item), reverse=True)


def catalogs(folder: Path) -> tuple[dict, dict]:
    path = folder / "current-analysis.sqlite3"
    sets, heroes = {}, {}
    if path.is_file() and not path.is_symlink():
        try:
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
                sets.update((str(code), name) for code, name in db.execute(
                    "SELECT set_id,name FROM soul_set ORDER BY catalog_version"))
                heroes.update((str(code), (name, rarity)) for code, name, rarity in db.execute(
                    "SELECT shikigami_id,name,rarity FROM shikigami ORDER BY catalog_version"))
        except sqlite3.Error:
            pass
    return sets, heroes


def attribute(kind: str, value: float) -> tuple[str, float, str]:
    percent = kind in ATTRIBUTES and kind != "speed" and not kind.endswith("_flat")
    return ATTRIBUTES.get(kind, kind), round(value * (100 if percent else 1), 2), "%" if percent else ""


def equip_lookup(payload: dict) -> dict[str, str]:
    """Map soul id -> equipment preset name (in-game preset the soul sits in)."""
    mapping: dict[str, str] = {}
    presets = payload.get("equipPresets")
    if not isinstance(presets, list):
        return mapping
    for preset in presets:
        if not isinstance(preset, list) or len(preset) < 2 or not isinstance(preset[1], list):
            continue
        name = str(preset[0]).strip()
        for soul_id in preset[1]:
            if type(soul_id) in (str, int):
                mapping.setdefault(str(soul_id), name)
    return mapping


LEGACY_RATE_SWAP = {"attack_rate": "defense_rate", "defense_rate": "attack_rate"}


def convert_soul(row: dict, sets: dict, captured_at: str, equipped: dict[str, str] | None = None,
                 *, legacy_attr_swap: bool = False) -> dict:
    def attr_type(value: str) -> str:
        return LEGACY_RATE_SWAP.get(value, value) if legacy_attr_swap else value

    name, value, _ = attribute(attr_type(row["main_attr_type"]), row["main_attr_value"])
    details = []
    for item in row["attributes"]:
        count = item.get("enhancement_count")
        recorded = (item.get("enhancement_count_provenance") == "source"
                    and type(count) is int and 0 <= count <= 5)
        raw = item.get("value")
        details.append({"enhancement_count": count if recorded else None,
                        "fixed": item.get("fixed_attribute") is True,
                        "raw_value": raw if type(raw) in (int, float) and raw >= 0 else None})
    code = str(row["set_id"])
    result = {"id": str(row["source_stable_id"]), "set": sets.get(code, set_name(code)),
              "slot": row["slot"], "level": row["level"], "star": row["quality"],
              "main_attr": name, "main_value": value, "captured_at": captured_at,
              **{field: row[field] for field in SOUL_SOURCE_FIELDS if row.get(field) is not None},
              "sub_attrs": [attribute(attr_type(item["attribute_type"]), item["value"])
                            for item in row["attributes"]],
              "sub_attr_details": details}
    if result.get("initial_substat_count") is None and row["level"] <= 2:
        result["initial_substat_count"] = len(result["sub_attrs"])
    if equipped and (owner := equipped.get(result["id"])):
        result["equipped_to"] = owner
    return result


def convert_roster_data(document: dict, payload: dict, heroes: dict) -> dict:
    result = {}
    if isinstance(rows := document.get("normalizedShikigami"), list):
        owned = {str(item["shikigamiId"]) for item in rows}
        bag = payload.get("heroesBagCount")
        result["shikigami_stats"] = {"total": len(rows),
                                    "bag_count": bag if type(bag) is int and bag >= 0 else 0,
                                    "max_level": max((row["level"] for row in rows), default=0)}
        if isinstance(hunlings := payload.get("hunlings"), list):
            result["shikigami_stats"]["hunling_count"] = len(hunlings)
    if isinstance(hunlings := payload.get("hunlings"), list):
        result["hunlings"] = [{"id": str(row["uid"]), "species": str(row["id"]),
                               "level": row["lv"], "star": row["star"], "marks": row["marks"],
                               "mark_group": row.get("mark_gid") if type(row.get("mark_gid")) is int
                               and row["mark_gid"] > 0 else None}
                              for row in hunlings if isinstance(row, dict) and row.get("uid") is not None
                              and row.get("id") is not None and type(row.get("lv")) is int
                              and type(row.get("star")) is int and isinstance(row.get("marks"), list)
                              and all(type(mark) is int for mark in row["marks"])]
        if heroes:
            catalog, collected = defaultdict(set), defaultdict(set)
            for code, (name, rarity) in heroes.items():
                catalog[rarity].add(name)
                if code in owned:
                    collected[rarity].add(name)
            result["shikigami_catalog"] = {rarity: sorted(names) for rarity, names in catalog.items()}
            result["shikigami_collected"] = {rarity: sorted(names) for rarity, names in collected.items()}
    if heroes and isinstance(rows := payload.get("heroBookShards"), list):
        result["fragments"] = [
            {"shikigami": hero[0], "rarity": hero[1], "have": row[1], "need": row[3]}
            for row in rows if isinstance(row, list) and len(row) >= 4 and (hero := heroes.get(str(row[0])))
        ]
    return result


def convert_tasks(records: dict, scope: str) -> list[dict]:
    result = []
    for key, detail in records[scope].items():
        if key in TASKS and detail.get("available") is True:
            title, state_key = TASKS[key]
            if isinstance(done := detail.get(state_key), bool):
                row = {"no": key, "title": title, "done": done}
                if scope == "daily":
                    row["game_done"] = done
                result.append(row)
    return result


def convert_cards(status: dict) -> list[dict]:
    rows = []
    for slot, label in (("own", "自有"), ("foster", "寄养")):
        card = status.get(slot, {})
        if card.get("active") is not True:
            continue
        expiry = card.get("endsAt", card.get("expires"))
        if isinstance(expiry, (int, float)) and 1_000_000_000 < expiry < 3_000_000_000:
            expiry = datetime.fromtimestamp(expiry, timezone.utc).isoformat()
        rows.append({"id": slot, "name": f"结界卡 #{card.get('itemId', '—')}", "hosted": label,
                     "expire": expiry if isinstance(expiry, str) else ""})
    return rows


def guild_roster(members: list) -> list[dict]:
    roster = []
    for member in members:
        if isinstance(member, dict):
            name = member.get("name")
            contribution = member.get("weeklyHonor", member.get("contribution"))
            active = member.get("active")
        elif isinstance(member, list) and len(member) >= 11:
            # 阴阳代已保存快照的成员数组，第 7 列为本周寮勋，第 11 列为成员名称。
            contribution, name = member[6], member[10]
            active = None
        else:
            continue
        if isinstance(name, str) and name.strip():
            roster.append({"name": name, "contribution": contribution if type(contribution) is int and contribution >= 0 else None,
                           "active": active if type(active) is bool else None})
    return roster


def convert_capture(document: dict, folder: Path, groups: list[str]) -> Snapshot:
    payload = document["sourcePayload"]
    player = payload["player"]
    captured_at = capture_time(document["capturedAt"]).isoformat()
    complete = document.get("completeness") == "complete"
    scope = payload.get("scope", {})

    def includes(key: str) -> bool:
        return scope.get(key, complete) is True

    character = {"id": player["shortId"], "name": player["name"], "server": player.get("serverName", ""),
                 "platform": player.get("platform", "")}
    data = {"character": character}
    sets, heroes = catalogs(folder) if {"御魂", "式神与契灵"}.intersection(groups) else ({}, {})
    if "御魂" in groups and includes("souls") and isinstance(rows := document.get("normalizedSouls"), list):
        equipped = equip_lookup(payload)
        legacy_attr_swap = document.get("sourceKind") == "mumu" and document.get("version", 1) < 2
        data["souls"] = [convert_soul(row, sets, captured_at, equipped,
                                      legacy_attr_swap=legacy_attr_swap) for row in rows]
    if "式神与契灵" in groups and includes("heroes"):
        data.update(convert_roster_data(document, payload, heroes))
    tasks = payload.get("taskRecords") or {}
    if "道具与外观" in groups and includes("items"):
        items = document.get("normalizedItems", {})
        resources = {destination: items[key] for key, destination in RESOURCES.items() if key in items}
        kinds = payload.get("collections", {}).get("kinds", {})
        appearance = {destination: sum(row.get("ownership") == "owned" if isinstance(row, dict) else row is not None
                                     for row in kinds[key])
                      for key, destination in APPEARANCES.items() if isinstance(kinds.get(key), list)}
        if "skins" in appearance:
            resources["skin"] = appearance["skins"]
        pvp = tasks.get("pvpProfile") if isinstance(tasks, dict) else None
        if isinstance(pvp, dict) and pvp.get("available") is True and type(score := pvp.get("score")) is int and score >= 0:
            resources["arena_score"] = score
        if resources:
            data["assets"] = resources
        if appearance:
            data["appearance"] = appearance
    guild = payload.get("guild")
    if "寮信息" in groups and includes("guild") and isinstance(guild, dict) and (name := guild.get("extra", {}).get("name")):
        data["guild"] = {"name": name, "level": guild.get("level"), "members_active": guild.get("activeMemberCount"),
                         "members_total": guild["extra"].get("member_count"), "funds": guild.get("funds"),
                         "active_rank": guild.get("activeRank"), "war_rank": guild.get("pvpRank"),
                         "captured_at": captured_at}
        members = guild.get("members")
        if isinstance(members, list):
            data["guild"]["roster"] = guild_roster(members)
        character["guild"] = name
    if "结界卡" in groups and isinstance(cards := tasks.get("realmCardStatus"), dict) and cards:
        if any(isinstance(card, dict) and card.get("available") is True for card in cards.values()):
            data["barrier_cards"] = convert_cards(cards)
    if "任务记录" in groups and includes("taskRecords"):
        for scope in ("daily", "weekly"):
            if isinstance(tasks.get(scope), dict) and (rows := convert_tasks(tasks, scope)):
                data[f"tasks_{scope}"] = rows
    available = [group for group, keys in GROUPS.items() if any(key in data for key in keys)]
    if not available:
        raise ValueError("这个快照缺少所选数据组")
    return Snapshot.model_validate(data)
