"""Auxiliary shikigami loadouts over the same six-slot inventory as the PVE matrix."""

from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations, product
from typing import NamedTuple

from .soul_planner import PVE_ATTACK_SETS, PVE_CRIT_SETS, SLOTS, sub_value


DEFENSE_SETS = frozenset("雪幽魂 招财猫 反枕 日女巳时 木魅 珍珠 魅妖 雨降 出世螺 火之车 奉海图".split())
SPEED_MAIN = {2: ("速度",)}
DAMAGE_MAIN = {6: ("暴击伤害",)}
DEFENSE_MAIN = {2: ("防御加成",), 4: ("防御加成",), 6: ("防御加成",)}
SP_DEFENSE_MAIN = {**DEFENSE_MAIN, 6: ("暴击", "暴击伤害")}


@dataclass(frozen=True)
class SupportRule:
    hero: str
    label: str
    attribute: str
    base: float
    target: int
    graduate: int
    main: dict[int, tuple[str, ...]] = field(default_factory=dict)
    four: str = ""
    two: str = ""
    base_crit: float | None = None


# Six-star base panels follow the public shikigami encyclopedia. Thresholds are
# the presets used in the local PVE overview; they do not include combat buffs.
SUPPORT_RULES = (
    SupportRule("因幡辉夜姬", "散件", "暴击伤害", 165, 370, 400, DAMAGE_MAIN),
    SupportRule("因幡辉夜姬", "火灵四件套", "暴击伤害", 165, 360, 380, DAMAGE_MAIN, "火灵"),
    SupportRule("不见岳", "三组防御两件套", "防御", 538, 2200, 2500, DEFENSE_MAIN),
    *(SupportRule("云间不见岳", f"{name}四件套＋荒骷髅", "防御", 595, 1300, 1500, SP_DEFENSE_MAIN, name, "荒骷髅", 10)
      for name in ("狂骨", "片叶之苇", "招财猫")),
    *(SupportRule("纺愿缘结神", f"{name}四件套＋任意两件", "暴击伤害", 150, 260, 275, SPEED_MAIN, name, base_crit=10)
      for name in ("火灵", "遗念火", "招财猫", "钓瓶火")),
    SupportRule("思金神", "隐念四件套＋鬼灵歌伎", "攻击", 2144, 8000, 8500, four="隐念", two="鬼灵歌伎"),
    SupportRule("伊邪那美", "元兴寺四件套＋夜荒魂", "效果命中", 20, 150, 200,
                {**SPEED_MAIN, 4: ("效果命中",)}, "元兴寺", "夜荒魂"),
    *(SupportRule("丑时之女", f"{name}四件套＋荒骷髅", "效果命中", 0, 150, 180, SPEED_MAIN, name, "荒骷髅")
      for name in ("狂骨", "隐念")),
    SupportRule("卑弥呼", "散件御魂速度", "速度", 0, 159, 161, SPEED_MAIN),
)


class Loadout(NamedTuple):
    value: float
    crit: float
    items: tuple[dict, ...]


def support_bonus(rule: SupportRule, name: str) -> float:
    if rule.attribute == "攻击" and name in PVE_ATTACK_SETS:
        return .15 * rule.base
    if rule.attribute == "防御" and name in DEFENSE_SETS:
        return .30 * rule.base
    if rule.attribute == "暴击伤害" and name == "无刀取":
        return 20
    if rule.attribute == "效果命中" and name in {"蚌精", "火灵", "飞缘魔", "遗念火", "油赤子", "元兴寺"}:
        return 15
    return 0


def support_candidates(rows: list[dict], rule: SupportRule) -> dict:
    buckets = {slot: defaultdict(list) for slot in SLOTS}
    scale_attribute = f"{rule.attribute}加成" if rule.attribute in {"防御", "攻击"} else None
    relevant = {rule.attribute, scale_attribute, "暴击" if rule.base_crit is not None else None}
    for row in rows:
        slot, main = row["slot"], row["main_attr"]
        if slot in rule.main and main not in rule.main[slot]:
            continue
        if row.get("main_value") is None and (main in relevant or slot in rule.main):
            continue
        main_value = row.get("main_value") or 0
        value = sub_value(row, rule.attribute) + (main_value if main == rule.attribute else 0)
        if scale_attribute:
            value += rule.base * (sub_value(row, scale_attribute) + (main_value if main == scale_attribute else 0)) / 100
        crit = 0. if rule.base_crit is None else sub_value(row, "暴击") + (main_value if main == "暴击" else 0)
        buckets[slot][row["set"]].append(Loadout(value, crit, (row,)))
    return {slot: {name: frontier(choices) for name, choices in by_set.items()} for slot, by_set in buckets.items()}


def frontier(choices: list[Loadout]) -> list[Loadout]:
    result = []
    best_crit = float("-inf")
    for choice in sorted(choices, key=lambda p: (p.value, p.crit), reverse=True):
        if choice.crit > best_crit:
            result.append(choice)
            best_crit = choice.crit
    return result


def linear_loadout(buckets: dict, rule: SupportRule, two: str) -> Loadout | None:
    required = (4 if rule.four else 0, 2 if two else 0)
    names = (rule.four, two)
    base = rule.base + sum(support_bonus(rule, name) for name in names)
    crit = (rule.base_crit or 0) + 15 * sum(name in PVE_CRIT_SETS for name in names) if rule.base_crit is not None else 0
    states = {(0, 0): [Loadout(base, crit, ())]}
    for slot in SLOTS:
        by_count = defaultdict(list)
        for name, choices in buckets[slot].items():
            group = (name == rule.four, name == two)
            by_count[group].extend(choices)
        updated = defaultdict(list)
        for group, choices in by_count.items():
            options = frontier(choices)
            for count, plans in states.items():
                next_count = tuple(min(required[i], count[i] + group[i]) for i in range(2))
                if sum(required[i] - next_count[i] for i in range(2)) > 6 - slot:
                    continue
                updated[next_count].extend(Loadout(p.value + c.value, p.crit + c.crit, (*p.items, *c.items))
                                           for p in plans for c in options)
        states = {count: frontier(plans) for count, plans in updated.items()}
    minimum = 100 if rule.base_crit is not None else 0
    return next((plan for plan in states.get(required, []) if plan.crit >= minimum - 1e-8), None)


def defense_pairs(buckets: dict, rule: SupportRule) -> Loadout | None:
    pairs = {}
    for left, right in combinations(SLOTS, 2):
        choices = []
        for name in DEFENSE_SETS & buckets[left].keys() & buckets[right].keys():
            first, second = buckets[left][name][0], buckets[right][name][0]
            choices.append((first.value + second.value, name, (*first.items, *second.items)))
        # There are only two other set names to avoid, so each pair needs its top three choices.
        pairs[left, right] = sorted(choices, key=lambda entry: (-entry[0], entry[1]))[:3]
    best = None
    for first in combinations(SLOTS, 2):
        if 1 not in first:
            continue
        rest = [slot for slot in SLOTS if slot not in first]
        for second in combinations(rest, 2):
            if rest[0] not in second:
                continue
            third = tuple(slot for slot in rest if slot not in second)
            for entries in product(pairs[first], pairs[second], pairs[third]):
                if len({entry[1] for entry in entries}) < 3:
                    continue
                value = rule.base + sum(entry[0] + support_bonus(rule, entry[1]) for entry in entries)
                if best is None or value > best.value:
                    best = Loadout(value, 0, tuple(row for entry in entries for row in entry[2]))
    return best


def support_plans(rows: list[dict]) -> list[dict]:
    enhanced = [row for row in rows if row["star"] == 6 and row["level"] == 15]
    result = []
    for rule in SUPPORT_RULES:
        buckets = support_candidates(enhanced, rule)
        if rule.hero == "不见岳":
            plan = defense_pairs(buckets, rule)
        else:
            partner_sets = {rule.two}
            if not rule.two and rule.attribute == "暴击伤害":
                partner_sets.add("无刀取")
                if rule.base_crit is not None:
                    partner_sets.update(PVE_CRIT_SETS)
            plan = max((candidate for name in sorted(partner_sets) if name != rule.four or not name
                        if (candidate := linear_loadout(buckets, rule, name)) is not None),
                       key=lambda candidate: candidate.value, default=None)
        result.append({"hero": rule.hero, "label": rule.label, "attribute": rule.attribute,
                       "unit": "%" if rule.attribute in {"效果命中", "暴击伤害"} else "",
                       "target": rule.target, "graduate": rule.graduate, "requires_crit": rule.base_crit is not None,
                       "mains": rule.main, "items": sorted(plan.items, key=lambda row: row["slot"]) if plan else [],
                       "value": round(plan.value, 2) if plan else None,
                       "crit": round(plan.crit, 2) if plan and rule.base_crit is not None else None})
    return result
