"""Validated local data and account-scoped access to the existing JSON store."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from fastapi import HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Count = Annotated[int, Field(ge=0)]
Number = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
DEMO_ID = "104557217"


class Profile(BaseModel):
    id: str
    name: Name
    avatar_char: str = ""
    server: str = ""
    platform: str = ""
    guild: str = ""
    source: str = "本地 JSON"
    enabled: bool = True
    pinned: bool = False
    soul_count: Count | None = None
    six_star_soul: Count | None = None
    enhanced15: Count | None = None
    shikigami_count: Count | None = None
    cumulative_sign: Count | None = None
    grace: Count | None = None
    last_update: str = ""
    source_captured_at: str | None = None
    source_domains: list[str] | None = None

    @field_validator("id", mode="before")
    @classmethod
    def normalize_id(cls, value):
        if type(value) not in (str, int) or not 1 <= len(str(value).strip()) <= 128:
            raise ValueError("角色 ID 必须是非空字符串或整数")
        return str(value).strip()

    @field_validator("source_captured_at")
    @classmethod
    def normalize_capture_time(cls, value):
        if value is None:
            return None
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            raise ValueError("采集时间必须包含时区")
        return parsed.astimezone(timezone.utc).isoformat()


class SoulSubAttributeDetail(BaseModel):
    enhancement_count: int | None = Field(None, ge=0, le=5)
    fixed: bool = False
    raw_value: float | None = Field(None, ge=0, allow_inf_nan=False)


class SoulRow(BaseModel):
    id: Name
    set: Name
    slot: int = Field(ge=1, le=6)
    level: int = Field(ge=0, le=15)
    star: int = Field(ge=1, le=6)
    main_attr: Name
    main_value: Number | None = None
    sub_attrs: list[tuple[Name, Number, str]] = Field(default_factory=list, max_length=5)
    sub_attr_details: list[SoulSubAttributeDetail] | None = Field(None, max_length=5)
    score: Number = 0
    captured_at: str = ""
    locked_in_source: bool | None = None
    discarded_in_source: bool | None = None
    equipped_state: str | None = None
    initial_substat_count: int | None = Field(default=None, ge=0, le=4)
    equipped_to: str | None = None


SOUL_SOURCE_FIELDS = ("locked_in_source", "discarded_in_source", "equipped_state", "initial_substat_count", "equipped_to")


class HunlingRow(BaseModel):
    id: Name
    species: Name
    level: Count
    star: Count
    marks: list[int]
    mark_group: Count | None = None


class SoulCounts(BaseModel):
    total: Count = 0
    six_star: Count = 0
    enhanced15: Count = 0
    baby: Count = 0
    shown: Count = 0


class ShikigamiCounts(BaseModel):
    total: Count | None = None
    six_star: Count | None = None
    max_level: Count | None = None
    hunling_count: Count | None = None
    not_owned: Count | None = None
    not_six_star: Count | None = None
    biography_shards: Count | None = None
    cultivate: Count | None = None
    material: Count | None = None
    rarity_counts: dict[str, tuple[Count, Count]] = Field(default_factory=dict)


class AssetsData(BaseModel):
    gold: Count | None = None
    gold_label: str | None = None
    magatama: Count | None = None
    soul_jade: Count | None = None
    stamina: Count | None = None
    blue_ticket: Count | None = None
    arena_score: Count | None = None
    skin: Count | None = None
    charm: Count | None = None
    sakura_cake: Count | None = None
    ofuda: Count | None = None
    reverse_scale: Count | None = None
    medal: Count | None = None
    merit: Count | None = None


class AppearanceData(BaseModel):
    skins: Count | None = None
    charms: Count | None = None
    avatar_frames: Count | None = None
    courtyard_themes: Count | None = None
    battle_themes: Count | None = None


class BarrierRow(BaseModel):
    id: Name
    name: Name
    grade: str = ""
    hosted: str = ""
    expire: str = ""
    income: str = ""


class FragmentRow(BaseModel):
    shikigami: Name
    rarity: Name
    have: Count
    need: Count
    origin: str = Field("本角色", alias="from")


class TaskRow(BaseModel):
    no: Name
    title: Name
    desc: str = ""
    done: bool = False
    game_done: bool | None = None
    manual_done: bool | None = None
    badge: str = ""


class MemberRow(BaseModel):
    name: Name
    contribution: Count | None = None
    active: bool | None = None


class GuildData(BaseModel):
    name: Name
    captured_at: str | None = None
    level: Count | None = None
    found_at: str = ""
    leader: str = ""
    members_active: Count | None = None
    members_total: Count | None = None
    funds: Count | None = None
    build: Count | None = None
    active_rank: Count | None = None
    war_rank: Count | None = None
    medals: Count | None = None
    breakthrough: Count | None = None
    gap_difficulty: Count | None = None
    gap_cleared: Count | None = None
    war_season: Count | None = None
    roster: list[MemberRow] = Field(default_factory=list)


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    character: Profile
    souls: list[SoulRow] | None = None
    soul_stats: SoulCounts | None = None
    shikigami_stats: ShikigamiCounts | None = None
    shikigami_collected: dict[str, list[Name]] | None = None
    shikigami_catalog: dict[str, list[Name]] | None = None
    hunlings: list[HunlingRow] | None = None
    fragments: list[FragmentRow] | None = None
    assets: AssetsData | None = None
    appearance: AppearanceData | None = None
    barrier_cards: list[BarrierRow] | None = None
    guild: GuildData | None = None
    tasks_daily: list[TaskRow] | None = None
    tasks_weekly: list[TaskRow] | None = None


GROUPS = {
    "御魂": ("souls", "soul_stats"),
    "式神与契灵": ("shikigami_stats", "shikigami_collected", "shikigami_catalog", "fragments", "hunlings"),
    "道具与外观": ("assets", "appearance"),
    "结界卡": ("barrier_cards",),
    "寮信息": ("guild",),
    "任务记录": ("tasks_daily", "tasks_weekly"),
}
DOMAIN_KEYS = {key for group in GROUPS.values() for key in group}


def timestamp() -> str:
    return datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")


def profiles(store) -> dict[str, dict]:
    rows = {}
    for raw in store.read("characters", []):
        row = Profile.model_validate(raw).model_dump()
        demo = row["id"] == DEMO_ID and raw.get("source") == "MuMu"
        rows[row["id"]] = {**row, "avatar_char": row["avatar_char"] or row["name"][0],
                            "source": "演示数据" if demo else row["source"], "demo": demo}
    for cid, snapshot in store.read("snapshots", {}).items():
        rows[cid] = snapshot["character"]
    return rows


def stored_snapshot(store, cid: str) -> dict:
    saved = store.read("snapshots", {}).get(cid)
    if saved is not None:
        return saved
    row = profiles(store).get(cid)
    if row is None:
        raise HTTPException(404, "找不到该角色")
    if row["demo"]:
        return {"character": row, **{k: value for k in DOMAIN_KEYS
                if (value := store.read(k)) is not None}}
    return {"character": row}


def scoped(request: Request) -> dict:
    store = request.app.state.store
    cid = request.query_params.get("char_id")
    if cid is None:
        cid = next(iter(profiles(store)), None)
    return stored_snapshot(store, cid) if cid else {}


def soul_counts(rows: list[dict]) -> dict:
    return {"total": len(rows), "shown": len(rows),
            "six_star": sum(row["star"] == 6 for row in rows),
            "enhanced15": sum(row["level"] == 15 for row in rows),
            "baby": sum(row["level"] == 0 for row in rows)}


def fill_same_capture_details(domain: dict, prior_domains: set[str], previous: dict):
    if "souls" in prior_domains and "souls" in domain:
        incoming_souls = {row["id"]: row for row in domain["souls"]}
        existing_souls = previous.get("souls", [])
        filled = []
        for row in existing_souls:
            incoming = incoming_souls.get(row["id"], {})
            # A repeated import of the exact same capture can still contain
            # parser fixes (precision, equipment presets, or enhancement data).
            # Refresh source-derived values while retaining fields absent from
            # older capture formats.
            filled.append({**row, **incoming})
        if filled != existing_souls:
            domain["souls"] = filled
            prior_domains.discard("souls")
    if "hunlings" in prior_domains and "hunlings" in domain:
        groups_by_id = {row["id"]: row["mark_group"] for row in domain["hunlings"] if "mark_group" in row}
        existing = previous.get("hunlings", [])
        filled = [{**row, "mark_group": groups_by_id[row["id"]]}
                  if row.get("mark_group") is None and row["id"] in groups_by_id else row for row in existing]
        if filled != existing:
            domain["hunlings"] = filled
            prior_domains.discard("hunlings")
    previous_guild = previous.get("guild") or {}
    if ("guild" in prior_domains and not previous_guild.get("roster")
            and (roster := domain.get("guild", {}).get("roster"))):
        domain["guild"] = {**domain["guild"], **previous_guild, "roster": roster}
        prior_domains.discard("guild")
    if "tasks_daily" in prior_domains and "tasks_daily" in domain:
        game_results = {row["no"]: row["game_done"] for row in domain["tasks_daily"]
                        if row.get("game_done") is not None}
        existing = previous.get("tasks_daily", [])
        filled = [{**row, "game_done": game_results[row["no"]]}
                  if row.get("game_done") is None and row["no"] in game_results else row for row in existing]
        if filled != existing:
            domain["tasks_daily"] = filled
            prior_domains.discard("tasks_daily")


def save_snapshots(store, incoming: list[Snapshot], groups: list[str] | None, source: str | None = None,
                   captured_at: str | None = None):
    ids = [item.character.id for item in incoming]
    if not ids or len(set(ids)) != len(ids):
        raise HTTPException(422, "文件必须包含角色，且角色 ID 不得重复")
    if groups is not None and (not groups or any(g not in GROUPS for g in groups)):
        raise HTTPException(422, "请选择有效的数据范围")
    allowed = DOMAIN_KEYS if groups is None else {k for group in groups for k in GROUPS[group]}
    now = timestamp()

    def change(saved):
        existing = profiles(store)
        imported = []
        for item in incoming:
            domain = item.model_dump(mode="json", by_alias=True, exclude_none=True, exclude_unset=True)
            profile = domain.pop("character")
            cid = profile["id"]
            domain = {k: v for k, v in domain.items() if k in allowed}
            old = existing.get(cid, {})
            if captured_at:
                previous_capture = old.get("source_captured_at")
                previous_time = datetime.fromisoformat(previous_capture) if previous_capture else None
                incoming_time = datetime.fromisoformat(captured_at)
                if previous_time and previous_time > incoming_time:
                    raise HTTPException(409, "工作台已保存更新的快照，请刷新来源")
                prior_domains = set()
                if previous_time == incoming_time:
                    recorded = old.get("source_domains")
                    prior_domains = set(recorded) if recorded is not None else DOMAIN_KEYS.intersection(saved.get(cid, {}))
                    fill_same_capture_details(domain, prior_domains, saved.get(cid, {}))
                    domain = {key: value for key, value in domain.items() if key not in prior_domains}
                    if not domain:
                        imported.append({"id": cid, "name": old["name"], "domains": []})
                        continue
                profile["source_captured_at"] = captured_at
                profile["source_domains"] = sorted(prior_domains.union(domain))
            demo = profile.get("source") == "演示数据"
            replace_demo = old.get("demo") and not demo
            if replace_demo:
                old = {}
            for key, unique in (("souls", "id"), ("barrier_cards", "id"),
                                ("tasks_daily", "no"), ("tasks_weekly", "no")):
                rows = domain.get(key, [])
                if len({r[unique] for r in rows}) != len(rows):
                    raise HTTPException(422, f"角色 {cid} 的 {key} 中存在重复编号")
            if "souls" in domain:
                for row in domain["souls"]:
                    row.update(is_baby=row["level"] == 0, enhanced=row["level"] == 15,
                               score=row.get("score", 0), captured_at=row.get("captured_at", ""),
                               sub_attrs=row.get("sub_attrs", []))
                domain["soul_stats"] = {**soul_counts(domain["souls"]),
                                        **domain.get("soul_stats", {}), "shown": len(domain["souls"])}
            for key in ("tasks_daily", "tasks_weekly"):
                for row in domain.get(key, []):
                    row.update(desc=row.get("desc", ""), done=row.get("done", False))
                    row["badge"] = "已完成" if row["done"] else "未完成"
            row = {**Profile(id=cid, name=profile["name"]).model_dump(), **old, **profile,
                   "last_update": now, "demo": demo}
            if source and not demo:
                row["source"] = source
            row["avatar_char"] = profile.get("avatar_char") or profile["name"][0]
            for field, stat in (("soul_count", "total"), ("enhanced15", "enhanced15"),
                                ("six_star_soul", "six_star")):
                if stat in domain.get("soul_stats", {}):
                    row[field] = domain["soul_stats"][stat]
            if "total" in domain.get("shikigami_stats", {}):
                row["shikigami_count"] = domain["shikigami_stats"]["total"]
            previous = {} if replace_demo else saved.get(cid, {})
            saved[cid] = {**previous, **domain, "character": row}
            imported.append({"id": cid, "name": row["name"], "domains": sorted(domain)})
        return {"ok": True, "added": sum(cid not in existing for cid in ids),
                "total": len(set(existing).union(ids)), "imported": imported, "finished_at": now}

    return store.edit("snapshots", {}, change, write_if_changed=captured_at is not None)
