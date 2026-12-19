# -*- coding: utf-8 -*-
"""御魂分析路由：库存列表 / 一速 / PVE 面板 / 契灵 / 头尾 / 评分标准。"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .. import soul_planner, soul_support
from .. import scoring as score_rules
from ..snapshots import scoped, soul_counts
from ..soul_catalog import set_name as resolve_set

router = APIRouter()


WEIGHTS = {
    "speed": {"速度": 1.0},
    "pve": {"暴击": 1.0, "暴击伤害": 0.8, "攻击加成": 0.9, "攻击": 0.02},
    "boss": {"暴击": 1.1, "暴击伤害": 1.0, "攻击加成": 0.9, "攻击": 0.02, "速度": 0.35},
}
BALANCED_WEIGHTS = {"速度": 1.0, "暴击": 1.0, "暴击伤害": 0.8, "攻击加成": 0.9, "攻击": 0.02,
                    "生命加成": 0.8, "防御加成": 0.7, "生命": 0.007, "防御": 0.1,
                    "效果命中": 0.8, "效果抵抗": 0.7}


def speed(row: dict) -> float:
    return next((a[1] for a in row["sub_attrs"] if a[0] == "速度"), 0)


def score(row: dict, standard: str) -> float:
    if standard in {item["id"] for item in score_rules.standards()}:
        return score_rules.evaluate(row, standard)["score"]
    if standard == "mid":
        return row.get("score", 0)
    weights = WEIGHTS[standard]
    return round(sum(value * weights.get(name, 0) for name, value, _ in row["sub_attrs"]), 2)


def current_standard(request: Request) -> str:
    standard = request.app.state.store.read("active_standard", "builtin.owner.default-manual")
    if standard == "mid":
        return "builtin.owner.default-manual"
    if isinstance(standard, str) and standard in {item["id"] for item in score_rules.standards()}:
        return standard
    return standard if isinstance(standard, str) and standard in WEIGHTS else "mid"


def evaluated_score(row: dict, standard: str) -> float:
    weights = BALANCED_WEIGHTS if standard == "mid" else WEIGHTS[standard]
    return round(sum(value * weights.get(name, 0) for name, value, _ in row["sub_attrs"]), 2)


def discarded_ids(request: Request, snapshot: dict) -> set[str]:
    profile = snapshot.get("character", {})
    marked = request.app.state.store.read("soul_review", {}).get(profile.get("id"), [])
    return set(marked).intersection(row["id"] for row in snapshot.get("souls", []))


def active_inventory(request: Request) -> list[dict]:
    snapshot = scoped(request)
    excluded = discarded_ids(request, snapshot)
    return [row for row in inventory_rows(snapshot) if row["id"] not in excluded]


def inventory_rows(snapshot: dict) -> list[dict]:
    return [{**row, "set": name} if (name := resolve_set(row["set"])) != row["set"] else row
            for row in snapshot.get("souls", [])]


@router.get("/stats")
def stats(request: Request) -> dict[str, Any]:
    data = scoped(request)
    if "soul_stats" in data:
        return data["soul_stats"]
    return soul_counts(data["souls"]) if "souls" in data else {}


@router.get("/inventory")
def inventory(
    request: Request,
    slot: int | None = None,
    main_attr: str | None = None,
    set_name: str | None = None,
    enhanced_only: bool = False,
    baby_only: bool = False,
    sub_attr: list[str] = Query(default=[]),
    star: int | None = Query(None, ge=1, le=6),
    min_level: int | None = Query(None, ge=0, le=15),
    max_level: int | None = Query(None, ge=0, le=15),
    locked: bool | None = None,
    sort_attr: str | None = None,
    evaluate: bool = False,
    review: Literal["all", "inventory", "discarded"] = "all",
    sort: Literal["score", "level", "slot", "star", "speed", "captured_at"] = "score",
    limit: int = Query(60, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    snapshot = scoped(request)
    excluded = discarded_ids(request, snapshot)
    souls = inventory_rows(snapshot)
    rows = [row for row in souls if review == "all" or (row["id"] in excluded) == (review == "discarded")]
    if slot is not None:
        rows = [x for x in rows if x["slot"] == slot]
    if main_attr:
        rows = [x for x in rows if x["main_attr"] == main_attr]
    if set_name:
        rows = [x for x in rows if x["set"] == resolve_set(set_name)]
    if enhanced_only:
        rows = [x for x in rows if x["enhanced"]]
    if baby_only:
        rows = [x for x in rows if x["is_baby"]]
    if sub_attr:
        required = set(sub_attr)
        rows = [x for x in rows if required <= {name for name, _, _ in x["sub_attrs"]}]
    if star is not None:
        rows = [x for x in rows if x["star"] == star]
    if min_level is not None:
        rows = [x for x in rows if x["level"] >= min_level]
    if max_level is not None:
        rows = [x for x in rows if x["level"] <= max_level]
    if locked is not None:
        rows = [x for x in rows if x.get("locked_in_source") is locked]
    standard = current_standard(request)
    if standard in {item["id"] for item in score_rules.standards()}:
        rows = [{**x, **score_rules.evaluate(x, standard), "locally_discarded": x["id"] in excluded}
                for x in rows]
    else:
        score_fn = evaluated_score if evaluate else score
        rows = [{**x, "score": score_fn(x, standard), "locally_discarded": x["id"] in excluded}
                for x in rows]
    reverse = sort != "slot"
    if sort_attr:
        rows.sort(key=lambda row: soul_planner.sub_value(row, sort_attr)
                  + ((row.get("main_value") or 0) if row["main_attr"] == sort_attr else 0), reverse=True)
    else:
        rows.sort(key=speed if sort == "speed" else lambda x: x[sort], reverse=reverse)
    total = len(rows)
    return {"total": total, "inventory_total": len(souls), "discarded_total": len(excluded),
            "items": rows[offset: offset + limit]}


@router.get("/filter-options")
def filter_options(request: Request):
    rows = inventory_rows(scoped(request))
    return {"sets": sorted({row["set"] for row in rows}),
            "main_attrs": sorted({row["main_attr"] for row in rows}),
            "sub_attrs": sorted({attr for row in rows for attr, _, _ in row["sub_attrs"]})}


class ReviewChange(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=500)
    discarded: bool


@router.post("/local-review")
def local_review(request: Request, payload: ReviewChange):
    snapshot = scoped(request)
    cid = snapshot.get("character", {}).get("id")
    valid = {row["id"] for row in snapshot.get("souls", [])}
    if not cid or not set(payload.ids) <= valid:
        raise HTTPException(422, "所选御魂已变更，请刷新库存")

    def change(saved):
        ids = set(saved.get(cid, []))
        ids = ids.union(payload.ids) if payload.discarded else ids.difference(payload.ids)
        saved[cid] = sorted(ids)

    request.app.state.store.edit("soul_review", {}, change)
    return {"ok": True}


@router.get("/evaluation")
def evaluation(request: Request):
    standard = current_standard(request)
    rows = active_inventory(request)
    if standard in {item["id"] for item in score_rules.standards()}:
        result = score_rules.analyze(rows, standard)
        result.pop("items", None)
        result["total"] = len(rows)
        result["approximate"] = False
        result["method"] = ("内置御魂评分算法：启用规则准入与贡献分、"
                            "六星普通副属性成长分、7 项固定用途评估、安全聚合与数据质量判定；"
                            "不自动弃置御魂")
        return result
    weights = BALANCED_WEIGHTS if standard == "mid" else WEIGHTS[standard]
    return {"standard": standard, "weights": weights, "total": len(rows),
            "high_count": sum(evaluated_score(row, standard) >= 20 for row in rows)}


@router.get("/speed-loadouts")
def speed_loadouts(request: Request, base_speed: float = Query(0, ge=0, le=1000), enhanced_only: bool = False):
    rows = active_inventory(request)
    return soul_planner.speed_loadouts(
        [row for row in rows if not enhanced_only or (row["star"] == 6 and row["level"] == 15)], base_speed)


@router.get("/speed-candidates")
def speed_candidates(request: Request, slot: int = Query(ge=1, le=6), enhanced_only: bool = False,
                     limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    rows = [piece for row in active_inventory(request) if row["slot"] == slot
            and (not enhanced_only or (row["star"] == 6 and row["level"] == 15))
            and (piece := soul_planner.speed_piece(row))]
    rows.sort(key=soul_planner.speed_rank, reverse=True)
    return {"total": len(rows), "items": rows[offset:offset + limit]}


@router.post("/pve-plans")
def pve_plans(request: Request, targets: soul_planner.PanelTargets):
    targets = targets.model_copy(update={"four_set": resolve_set(targets.four_set), "two_set": resolve_set(targets.two_set)})
    if targets.four_set and targets.four_set == targets.two_set:
        raise HTTPException(422, "四件套和两件套请选择不同套装")
    return soul_planner.pve_plans(active_inventory(request), targets)


@router.get("/pve-options")
def pve_options(request: Request):
    coverage: dict[str, set[int]] = {}
    for row in active_inventory(request):
        if row["star"] != 6 or row["level"] != 15:
            continue
        slot = row["slot"]
        if slot not in soul_planner.PVE_MAIN_ATTRIBUTES or row["main_attr"] in soul_planner.PVE_MAIN_ATTRIBUTES[slot]:
            coverage.setdefault(row["set"], set()).add(slot)
    sets = sorted(coverage, key=lambda name: (-len(coverage[name]), name))
    return {"four_sets": [name for name in sets if len(coverage[name]) >= 4],
            "two_sets": [name for name in sets if len(coverage[name]) >= 2],
            "boss_sets": soul_planner.PVE_BOSS_SETS}


@router.post("/pve-matrix")
def pve_matrix(request: Request, settings: soul_planner.PveMatrixRequest):
    settings = settings.model_copy(update={"four_sets": [resolve_set(name) for name in settings.four_sets],
                                           "two_sets": [resolve_set(name) for name in settings.two_sets]})
    if (len(settings.four_sets) != len(set(settings.four_sets))
            or len(settings.two_sets) != len(set(settings.two_sets))):
        raise HTTPException(422, "同一组内请勿重复选择套装")
    return soul_planner.pve_matrix(active_inventory(request), settings)


@router.get("/head-tail-rankings")
def head_tail_rankings(request: Request, set_name: str = ""):
    rows = active_inventory(request)
    set_name = resolve_set(set_name)
    return soul_planner.head_tail_rankings([row for row in rows if not set_name or row["set"] == set_name])


@router.get("/pve-upgrades")
def pve_upgrades(request: Request, four_set: str = Query(min_length=1, max_length=200),
                 two_set: str = Query(min_length=1, max_length=200)):
    four_set, two_set = resolve_set(four_set), resolve_set(two_set)
    if four_set == two_set:
        raise HTTPException(422, "四件套和两件套请选择不同套装")
    return {"items": soul_planner.pve_upgrades(active_inventory(request), four_set, two_set)}


@router.get("/pve-support")
def pve_support(request: Request):
    return {"items": soul_support.support_plans(active_inventory(request))}


@router.get("/speed-growth")
def speed_growth(request: Request, slot: int | None = Query(None, ge=1, le=6),
                 set_name: str = "", limit: int = Query(20, ge=1, le=100)):
    set_name = resolve_set(set_name)
    rows = [row for row in active_inventory(request)
            if (slot is None or row["slot"] == slot) and (not set_name or row["set"] == set_name)]
    return soul_planner.speed_growth(rows, limit)


RADAR_ATTRS = {"sub_speed": "速度", "crit": "暴击", "crit_damage": "暴击伤害", "hit": "效果命中",
               "resist": "效果抵抗", "attack_percent": "攻击加成", "hp_percent": "生命加成",
               "defense_percent": "防御加成", "attack": "攻击", "hp": "生命", "defense": "防御"}


def radar_slots(rows: list[dict]) -> list[dict]:
    buckets = {slot: [] for slot in soul_planner.SLOTS}
    for row in rows:
        buckets[row["slot"]].append(row)
    result = []
    for slot, gear in buckets.items():
        peaks = dict.fromkeys(RADAR_ATTRS.values(), 0.)
        fixed = dict.fromkeys(RADAR_ATTRS.values(), 0.)
        for row in gear:
            details = row.get("sub_attr_details") or []
            for index, (name, value, _) in enumerate(row["sub_attrs"]):
                if name in peaks:
                    target = fixed if index < len(details) and details[index].get("fixed") else peaks
                    target[name] = max(target[name], value)
        result.append({"slot": slot, "total": len(gear),
                       "enhanced": sum(row["star"] == 6 and row["level"] == 15 for row in gear),
                       "output_score": max((evaluated_score(row, "pve") for row in gear), default=0),
                       "fixed": {key: fixed[name] for key, name in RADAR_ATTRS.items() if fixed[name]},
                       **{key: peaks[name] for key, name in RADAR_ATTRS.items()}})
    return result


@router.get("/radar")
def radar(request: Request, set_name: str = "", enhanced_only: bool = False, group_sets: bool = False,
          main_2: list[str] = Query(default=[]), main_4: list[str] = Query(default=[]), main_6: list[str] = Query(default=[])):
    set_name = resolve_set(set_name)
    mains = {2: main_2, 4: main_4, 6: main_6}
    rows = [row for row in active_inventory(request) if (not set_name or row["set"] == set_name)
            and (not enhanced_only or (row["star"] == 6 and row["level"] == 15))
            and (not mains.get(row["slot"]) or row["main_attr"] in mains[row["slot"]])]
    groups: dict[str, list] = {}
    if group_sets:
        for row in rows:
            groups.setdefault(row["set"], []).append(row)
    return {"items": radar_slots(rows), "sets": [{"name": name, "slots": radar_slots(gear)}
                                                  for name, gear in sorted(groups.items())]}


@router.get("/hunlings")
def hunlings(request: Request):
    return {"items": scoped(request).get("hunlings")}


@router.get("/fastest")
def fastest(request: Request, limit: int = Query(12, ge=1, le=500)) -> dict[str, Any]:
    """一速御魂：速度副属性最高的御魂（按速度排序）。"""
    souls = scoped(request).get("souls", [])
    ranked = sorted(souls, key=speed, reverse=True)[:limit]
    return {"items": [
        {**x, "speed": speed(x)} for x in ranked if speed(x) > 0
    ]}


@router.get("/speed-panel")
def speed_panel(request: Request, base_speed: float = Query(ge=0, le=1000),
                target: float = Query(ge=0, le=1000)):
    souls = scoped(request).get("souls", [])
    slots = {}
    for row in souls:
        main = row.get("main_value") if row["main_attr"] == "速度" else 0
        if main is None:
            continue
        bonus = speed(row) + main
        slot = row["slot"]
        if slot not in slots or bonus > slots[slot]["bonus"]:
            slots[slot] = {"id": row["id"], "slot": slot, "set": row["set"], "bonus": bonus}
    loadout = [slots[slot] for slot in sorted(slots)]
    available = round(base_speed + sum(item["bonus"] for item in loadout), 2)
    return {"speed": available, "gap": round(max(0, target - available), 2), "loadout": loadout,
            "unknown_main_count": sum(row["main_attr"] == "速度" and row.get("main_value") is None for row in souls)}


@router.get("/pve-panel")
def pve_panel(request: Request) -> dict[str, Any]:
    """PVE 面板：按套装聚合，给出各套装满配数量与平均评分。"""
    souls = scoped(request).get("souls", [])
    agg: dict[str, dict[str, Any]] = {}
    for x in souls:
        g = agg.setdefault(x["set"], {"set": x["set"], "count": 0, "enhanced": 0, "score_sum": 0.0, "slots": set()})
        g["count"] += 1
        if x["enhanced"]:
            g["enhanced"] += 1
            if x["star"] == 6:
                g["slots"].add(x["slot"])
        g["score_sum"] += x["score"]
    rows = []
    for g in agg.values():
        rows.append({
            "set": g["set"], "count": g["count"], "enhanced": g["enhanced"], "slots": sorted(g["slots"]),
            "avg_score": round(g["score_sum"] / max(1, g["count"]), 1),
        })
    rows.sort(key=lambda r: r["avg_score"], reverse=True)
    return {"items": rows}


@router.get("/head-tail")
def head_tail(request: Request) -> dict[str, Any]:
    """头尾分析：主属性 + 副属性最优组合的御魂（评分最高/最低各若干）。"""
    souls = scoped(request).get("souls", [])
    standard = current_standard(request)
    scored = [{**row, "score": score(row, standard)} for row in souls]
    ranked = sorted(scored, key=lambda x: x["score"], reverse=True)
    return {
        "head": ranked[:8],
        "tail": ranked[-8:],
    }


@router.get("/score-standards")
def score_standards(request: Request) -> dict[str, Any]:
    s = request.app.state.store
    return {
        "standards": score_rules.standards(),
        "active": current_standard(request),
        "approximate": False,
        "method": "内置精确评分算法（规则准入、标准评分、成长分、用途评估与安全聚合）",
    }


@router.post("/score-standards/activate")
def activate_standard(request: Request, payload: dict) -> dict[str, Any]:
    s = request.app.state.store
    sid = payload.get("id")
    if not isinstance(sid, str) or sid not in {item["id"] for item in score_rules.standards()}:
        raise HTTPException(422, "未知的御魂评分标准")
    s.write("active_standard", sid)
    return {"ok": True, "active": sid}


@router.get("/score-analysis")
def score_analysis(request: Request, limit: int = Query(10000, ge=1, le=10000)) -> dict[str, Any]:
    rows = active_inventory(request)
    result = score_rules.analyze(rows[:limit], current_standard(request))
    result["total"] = len(rows)
    result["analyzed"] = min(len(rows), limit)
    result["approximate"] = False
    result["method"] = ("内置御魂评分算法：启用规则准入与贡献分、"
                        "六星普通副属性成长分、7 项固定用途评估、安全聚合与数据质量判定；"
                        "不自动弃置御魂")
    return result
