"""Read-only calculations over the current character's stored soul inventory."""

from collections import defaultdict
from itertools import combinations, combinations_with_replacement
from typing import NamedTuple

from pydantic import BaseModel, Field


SLOTS = range(1, 7)


def sub_value(row: dict, attribute: str) -> float:
    return sum(value for name, value, _ in row["sub_attrs"] if name == attribute)


def speed_piece(row: dict) -> dict | None:
    main = row.get("main_value") if row["main_attr"] == "速度" else 0
    if main is None:
        return None
    sub = sub_value(row, "速度")
    return {**row, "main_speed": main, "sub_speed": sub, "bonus": round(main + sub, 6)}


def speed_rank(row: dict):
    return row["bonus"], row["level"], row["star"], row["id"]


def speed_loadouts(rows: list[dict], base: float) -> dict:
    best = {}
    by_set = defaultdict(dict)
    unknown = 0
    for row in rows:
        piece = speed_piece(row)
        if piece is None:
            unknown += 1
            continue
        slot = piece["slot"]
        at_slot = by_set[piece["set"]]
        if slot not in best or speed_rank(piece) > speed_rank(best[slot]):
            best[slot] = piece
        if slot not in at_slot or speed_rank(piece) > speed_rank(at_slot[slot]):
            at_slot[slot] = piece

    def summarize(chosen: dict, name: str | None = None) -> dict:
        bonus = round(sum(piece["bonus"] for piece in chosen.values()), 6)
        return {"set_name": name, "bonus": bonus, "speed": round(base + bonus, 6),
                "items": [chosen[slot] for slot in sorted(chosen)]}

    ranked = []
    missing = [slot for slot in SLOTS if slot not in best]
    if not missing:
        for name, set_slots in by_set.items():
            if len(set_slots) < 4:
                continue
            # Choosing the four required slots determines all six independent choices.
            selected = max(combinations(set_slots, 4),
                           key=lambda slots: sum(set_slots[slot]["bonus"] - best[slot]["bonus"] for slot in slots))
            ranked.append(summarize({**best, **{slot: set_slots[slot] for slot in selected}}, name))
        ranked.sort(key=lambda row: (-row["bonus"], row["set_name"]))
    return {"loose": None if missing else summarize(best), "sets": ranked,
            "slots": [best.get(slot) for slot in SLOTS], "missing_slots": missing, "unknown_main_count": unknown}


def speed_growth(rows: list[dict], limit: int) -> dict:
    finished = []
    candidates = []
    for row in rows:
        if row["star"] != 6 or not (piece := speed_piece(row)):
            continue
        if row["level"] == 15:
            finished.append(piece)
        elif piece["sub_speed"] > 0:
            rolls = max(0, 5 - row["level"] // 3 - max(0, 4 - len(row["sub_attrs"])))
            # Three speed per subsequent roll is a screening upper bound for six-star souls.
            candidates.append({**piece, "remaining_speed_rolls": rolls,
                               "potential_sub_speed": round(piece["sub_speed"] + 3 * rolls, 6)})
    return {
        "head": sorted(finished, key=speed_rank, reverse=True)[:limit],
        "tail": sorted(finished, key=lambda row: (row["sub_speed"], row["id"]))[:limit],
        "potential": sorted(candidates, key=lambda row: (-row["potential_sub_speed"], -row["sub_speed"], row["id"]))[:limit],
    }


HEAD_TAIL_TYPES = {(2, "速度"): "head", (4, "效果命中"): "tail", (4, "效果抵抗"): "foot"}


def head_tail_rankings(rows: list[dict]) -> dict:
    groups = {key: [] for key in HEAD_TAIL_TYPES.values()}
    unknown_count = 0
    for row in rows:
        kind = HEAD_TAIL_TYPES.get((row["slot"], row["main_attr"]))
        if kind is None or row["star"] != 6 or row["level"] != 15:
            continue
        details = row.get("sub_attr_details") or []
        speed_rolls = []
        for index, (attribute, value, _) in enumerate(row["sub_attrs"]):
            if attribute != "速度":
                continue
            detail = details[index] if index < len(details) else {}
            if not detail.get("fixed"):
                speed_rolls.append((detail.get("enhancement_count"), value))
        five_roll = max((value for count, value in speed_rolls if count == 5), default=None)
        if five_roll is None:
            unknown_count += any(count is None for count, _ in speed_rolls)
            continue
        main = row.get("main_value") if kind == "head" else 0
        groups[kind].append({**row, "main_speed": main, "sub_speed": five_roll,
                             "bonus": round(main + five_roll, 6) if main is not None else None})
    for items in groups.values():
        items.sort(key=lambda row: (-row["sub_speed"], row["id"]))
    return {**groups, "unknown_count": unknown_count}


class PveMatrixRequest(BaseModel):
    four_sets: list[str] = Field(min_length=1, max_length=13)
    two_sets: list[str] = Field(min_length=1, max_length=4)
    target_score: float = Field(default=28000, ge=0, le=10_000_000)
    base_attack: float = Field(default=4154, gt=0, le=100_000)
    base_crit: float = Field(default=12, ge=0, le=100)
    base_crit_damage: float = Field(default=150, ge=100, le=1000)


PVE_MAIN_ATTRIBUTES = {2: ("攻击加成",), 4: ("攻击加成",), 6: ("暴击", "暴击伤害")}
PVE_ATTACK_SETS = frozenset("狂骨 隐念 心眼 兵主部 贝吹坊 阴摩罗 鸣屋 狰 轮入道 蝠翼 尘冢".split())
PVE_CRIT_SETS = frozenset("片叶之苇 片叶 破势 针女 海月火玉 青女房 镇墓兽 伤魂鸟 网切 三味 应声虫".split())
PVE_BOSS_SETS = ("土蜘蛛", "荒骷髅", "鬼灵歌伎", "地震鲶")
OFFENSE_MAIN_MAX = {"攻击": 486, "攻击加成": 55, "暴击": 55, "暴击伤害": 89}


class PanelTargets(BaseModel):
    base_attack: float = Field(gt=0, le=100_000)
    base_speed: float = Field(ge=0, le=1000)
    base_crit: float = Field(ge=0, le=100)
    base_crit_damage: float = Field(ge=100, le=1000)
    min_speed: float = Field(ge=0, le=1000)
    min_crit: float = Field(ge=0, le=100)
    min_crit_damage: float = Field(default=0, ge=0, le=1000)
    min_attack: float = Field(default=0, ge=0, le=100_000)
    min_output: float = Field(default=0, ge=0, le=10_000_000)
    four_set: str = Field(default="", max_length=200)
    two_set: str = Field(default="", max_length=200)
    enhanced_only: bool = True


class Bonus(NamedTuple):
    attack: float = 0
    attack_percent: float = 0
    crit: float = 0
    crit_damage: float = 0
    speed: float = 0

    def plus(self, other: "Bonus") -> "Bonus":
        return Bonus(*(a + b for a, b in zip(self, other)))


def offense_bonus(row: dict) -> Bonus | None:
    attributes = ("攻击", "攻击加成", "暴击", "暴击伤害", "速度")
    main = row.get("main_value")
    if row["main_attr"] in attributes and main is None:
        return None
    return Bonus(*(sub_value(row, attr) + (main if row["main_attr"] == attr else 0) for attr in attributes))


class Offense(NamedTuple):
    attack: float
    crit: float
    crit_damage: float

    def plus(self, other: "Offense") -> "Offense":
        return Offense(self.attack + other.attack, self.crit + other.crit, self.crit_damage + other.crit_damage)

    def minus(self, other: "Offense") -> "Offense":
        return Offense(self.attack - other.attack, self.crit - other.crit, self.crit_damage - other.crit_damage)

    @property
    def output(self) -> float:
        return self.attack * self.crit_damage / 100


def pve_frontier(candidates: list[tuple[Offense, dict]]) -> list[tuple[Offense, dict]]:
    # Within one set and slot, a piece no higher in any panel stat can never win.
    frontier: list[tuple[Offense, dict]] = []
    for stats, row in sorted(candidates, key=lambda item: item[0], reverse=True):
        if not any(other.crit >= stats.crit and other.crit_damage >= stats.crit_damage for other, _ in frontier):
            frontier.append((stats, row))
    return frontier


def pve_base(four_set: str, two_set: str, request: PveMatrixRequest) -> Offense:
    return Offense(
        request.base_attack * (1 + .15 * sum(name in PVE_ATTACK_SETS for name in (four_set, two_set))),
        request.base_crit + 15 * sum(name in PVE_CRIT_SETS for name in (four_set, two_set)),
        request.base_crit_damage + 20 * sum(name == "无刀取" for name in (four_set, two_set)),
    )


def pve_offense(row: dict, base_attack: float) -> Offense | None:
    bonus = offense_bonus(row)
    if bonus is None:
        return None
    return Offense(bonus.attack + base_attack * bonus.attack_percent / 100, bonus.crit, bonus.crit_damage)


def best_pve_pair(frontiers: dict, four_set: str, two_set: str, request: PveMatrixRequest) -> dict:
    four = frontiers.get(four_set, {})
    two = frontiers.get(two_set, {})
    base = pve_base(four_set, two_set, request)
    result = {"four_set": four_set, "two_set": two_set, "status": "missing_slots", "plan": None}
    best: Offense | None = None
    items: tuple[dict, ...] = ()
    for four_slots in combinations(SLOTS, 4):
        pools = [(four if slot in four_slots else two).get(slot, []) for slot in SLOTS]
        if not all(pools):
            continue
        result["status"] = "no_full_crit"
        pools.sort(key=len)
        maximum = [Offense(0, 0, 0)] * 7
        for index in range(5, -1, -1):
            pool = pools[index]
            maximum[index] = maximum[index + 1].plus(Offense(
                max(stats.attack for stats, _ in pool), max(stats.crit for stats, _ in pool),
                max(stats.crit_damage for stats, _ in pool),
            ))

        def search(index: int, total: Offense, chosen: tuple[dict, ...]) -> None:
            nonlocal best, items
            upper = total.plus(maximum[index])
            if upper.crit < 100 - 1e-8 or (best is not None and upper.output <= best.output):
                return
            if index == 6:
                best, items = total, chosen
                return
            for stats, row in pools[index]:
                search(index + 1, total.plus(stats), (*chosen, row))

        search(0, base, ())
    if best is not None:
        result.update(status="qualified" if best.output >= request.target_score else "below_target", plan={
            "attack": round(best.attack, 2), "crit": round(best.crit, 2),
            "crit_damage": round(best.crit_damage, 2), "output": round(best.output, 2),
            "items": sorted(items, key=lambda row: row["slot"]),
        })
    return result


def pve_matrix(rows: list[dict], request: PveMatrixRequest) -> dict:
    wanted = set(request.four_sets) | set(request.two_sets)
    buckets = defaultdict(lambda: defaultdict(list))
    excluded = 0
    for row in rows:
        slot, name = row["slot"], row["set"]
        if name not in wanted or row["star"] != 6 or row["level"] != 15:
            continue
        if slot in PVE_MAIN_ATTRIBUTES and row["main_attr"] not in PVE_MAIN_ATTRIBUTES[slot]:
            continue
        stats = pve_offense(row, request.base_attack)
        if stats is None:
            excluded += 1
            continue
        buckets[name][slot].append((stats, row))
    frontiers = {name: {slot: pve_frontier(items) for slot, items in slots.items()}
                 for name, slots in buckets.items()}
    return {"cells": [best_pve_pair(frontiers, four, two, request)
                      for four in request.four_sets for two in request.two_sets if four != two],
            "unknown_main_count": excluded}


def pve_upgrades(rows: list[dict], four_set: str, two_set: str) -> list[dict]:
    request = PveMatrixRequest(four_sets=[four_set], two_sets=[two_set])
    plan = pve_matrix(rows, request)["cells"][0]["plan"]
    if plan is None:
        return []
    chosen = {row["slot"]: row for row in plan["items"]}
    pieces = {slot: pve_offense(row, request.base_attack) for slot, row in chosen.items()}
    baseline = pve_base(four_set, two_set, request)
    for stats in pieces.values():
        baseline = baseline.plus(stats)
    maximum_roll = {"攻击": Offense(27, 0, 0), "攻击加成": Offense(request.base_attack * .03, 0, 0),
                    "暴击": Offense(0, 3, 0), "暴击伤害": Offense(0, 0, 4)}
    candidates = []
    for row in rows:
        slot = row["slot"]
        if row["star"] != 6 or row["level"] == 15 or row["set"] != chosen[slot]["set"]:
            continue
        if slot in PVE_MAIN_ATTRIBUTES and row["main_attr"] not in PVE_MAIN_ATTRIBUTES[slot]:
            continue
        details = row.get("sub_attr_details") or []
        normal = {name for index, (name, _, _) in enumerate(row["sub_attrs"])
                  if index >= len(details) or not details[index].get("fixed")}
        remaining = max(0, 5 - row["level"] // 3 - max(0, 4 - len(normal)))
        growable = sorted(normal.intersection(maximum_roll))
        if not remaining or not growable:
            continue
        projected_main = OFFENSE_MAIN_MAX.get(row["main_attr"], row.get("main_value"))
        projected_stats = pve_offense({**row, "main_value": projected_main}, request.base_attack)
        if projected_stats is None:
            continue
        start = baseline.minus(pieces[slot]).plus(projected_stats)
        best = baseline
        allocation: tuple[str, ...] = ()
        for rolls in combinations_with_replacement(growable, remaining):
            projected = start
            for attribute in rolls:
                projected = projected.plus(maximum_roll[attribute])
            if projected.crit >= 100 - 1e-8 and projected.output > best.output:
                best, allocation = projected, rolls
        if allocation:
            candidates.append({"item": row, "replaces": chosen[slot], "rolls": list(allocation),
                               "output": round(best.output, 2), "gain": round(best.output - baseline.output, 2),
                               "crit": round(best.crit, 2)})
    return sorted(candidates, key=lambda candidate: (-candidate["gain"], candidate["item"]["id"]))[:30]


def panel_values(bonus: Bonus, targets: PanelTargets) -> tuple[float, float, float, float, float]:
    attack = targets.base_attack * (1 + bonus.attack_percent / 100) + bonus.attack
    crit = min(100, targets.base_crit + bonus.crit)
    crit_damage = targets.base_crit_damage + bonus.crit_damage
    speed = targets.base_speed + bonus.speed
    output = attack * (1 + crit / 100 * (crit_damage / 100 - 1))
    return attack, crit, crit_damage, speed, output


def panel_gaps(values: tuple, targets: PanelTargets) -> tuple[float, float, float, float, float]:
    return (max(0, targets.min_crit - values[1]), max(0, targets.min_speed - values[3]),
            max(0, targets.min_output - values[4]), max(0, targets.min_attack - values[0]),
            max(0, targets.min_crit_damage - values[2]))


def option_shortlist(rows: list, targets: PanelTargets) -> list:
    if len(rows) <= 22:
        return rows
    priorities = (
        lambda item: panel_values(item[1], targets)[4],
        lambda item: item[1].crit,
        lambda item: item[1].speed,
        lambda item: item[1].crit_damage,
    )
    selected = {}
    for key in priorities:
        for item in sorted(rows, key=key, reverse=True)[:10]:
            selected[item[0]["id"]] = item
    return list(selected.values())


def pve_plans(rows: list[dict], targets: PanelTargets) -> dict:
    buckets = {slot: defaultdict(list) for slot in SLOTS}
    needed = (4 if targets.four_set else 0, 2 if targets.two_set else 0)
    excluded = 0
    for row in rows:
        if row["star"] != 6 or (targets.enhanced_only and row["level"] != 15):
            continue
        bonus = offense_bonus(row)
        if bonus is None:
            excluded += 1
            continue
        group = (int(row["set"] == targets.four_set), int(row["set"] == targets.two_set))
        buckets[row["slot"]][group].append((row, bonus))

    empty = {"items": [], "missing_slots": [slot for slot in SLOTS if not buckets[slot]], "unknown_main_count": excluded}
    if empty["missing_slots"]:
        return empty
    available = {
        slot: [(group, option) for group, candidates in slot_buckets.items()
               for option in option_shortlist(candidates, targets)]
        for slot, slot_buckets in buckets.items()
    }
    remaining = {
        slot: [sum(any(group[i] for group in buckets[later]) for later in SLOTS if later > slot) for i in range(2)]
        for slot in SLOTS
    }

    def priority(path):
        values = panel_values(path[0], targets)
        crit_gap, speed_gap, output_gap, attack_gap, crit_damage_gap = panel_gaps(values, targets)
        distance = crit_gap / max(1, targets.min_crit) + speed_gap / max(1, targets.min_speed)
        if output_gap:
            distance += output_gap / targets.min_output
        if attack_gap:
            distance += attack_gap / targets.min_attack
        if crit_damage_gap:
            distance += crit_damage_gap / max(1, targets.min_crit_damage)
        return distance, -values[4]

    paths = {(0, 0): [(Bonus(), ())]}
    for slot in SLOTS:
        expanded = defaultdict(list)
        for group, (row, bonus) in available[slot]:
            for count, candidates in paths.items():
                next_count = tuple(min(needed[i], count[i] + group[i]) for i in range(2))
                if any(next_count[i] + remaining[slot][i] < needed[i] for i in range(2)):
                    continue
                expanded[next_count].extend((total.plus(bonus), (*gear, row)) for total, gear in candidates)
        paths = {k: sorted(paths_at_count, key=priority)[:32] for k, paths_at_count in expanded.items()}
        if not paths:
            return empty
    result = []
    for bonus, gear in paths.get(needed, [])[:5]:
        values = panel_values(bonus, targets)
        gaps = panel_gaps(values, targets)
        result.append({"attack": round(values[0], 2), "crit": round(values[1], 2),
                       "crit_damage": round(values[2], 2), "speed": round(values[3], 2),
                       "output": round(values[4], 2), "meets_targets": all(gap < 1e-8 for gap in gaps),
                       "crit_gap": round(gaps[0], 2), "speed_gap": round(gaps[1], 2),
                       "output_gap": round(gaps[2], 2), "attack_gap": round(gaps[3], 2),
                       "crit_damage_gap": round(gaps[4], 2), "items": gear})
    return {**empty, "items": result}
