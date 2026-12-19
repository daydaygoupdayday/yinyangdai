# -*- coding: utf-8 -*-
"""Built-in soul scoring engine.

This module implements the local analysis pipeline (snapshot date
2026-12-13, rule package schema v1):

* admission rule matching (``admission``)
* standard score cards with contribution breakdowns (``standardScore``)
* per-attribute growth scores using the Irwin-Hall CDF model (``growthScores``)
* the seven fixed candidate uses with conversion branches (``uses``)
* safe-merge aggregate recommendation, category, data quality and advice

All numerical results were verified against the reference SQLite output for
7,290 real souls (attribute contributions, growth scores, standard score and
rule selection, candidate uses, policies and aggregate advice).
"""
from __future__ import annotations

from functools import lru_cache
import math
from typing import Any

from . import library
from .local_capture import ATTRIBUTES

PERCENT_ATTRS = frozenset({
    "attack_rate", "defense_rate", "hp_rate", "crit_rate", "crit_damage",
    "effect_hit", "effect_resist",
})
LEGACY_PERCENT_ATTRS = frozenset({
    "攻击加成", "防御加成", "生命加成", "暴击", "暴击伤害", "效果命中", "效果抵抗",
})
# The standard-score card displays 暴伤 instead of the full 暴击伤害.
STANDARD_ATTR_NAMES = {**ATTRIBUTES, "crit_damage": "暴伤"}
REVERSE_ATTRS = {value: key for key, value in ATTRIBUTES.items()}
REVERSE_ATTRS["暴伤"] = "crit_damage"

GROWTH_P1 = 0.6260410138809558
GROWTH_RANGES: dict[str, tuple[float, float]] = {
    "speed": (2.4, 3.0),
    "crit_rate": (2.4, 3.0),
    "attack_rate": (2.4, 3.0),
    "hp_rate": (2.4, 3.0),
    "defense_rate": (2.4, 3.0),
    "crit_damage": (3.2, 4.0),
    "effect_hit": (3.2, 4.0),
    "effect_resist": (3.2, 4.0),
    "attack_flat": (21.6, 27.0),
    "defense_flat": (4.0, 5.0),
    "hp_flat": (91.2, 114.0),
}
GROWTH_NA_REASON = "仅适用于六星普通副属性"
USES: tuple[tuple[str, str, dict[str, float]], ...] = (
    ("fuyue-defense", "不见岳防御转化", {"defense_rate": 1.0}),
    ("inaba-output", "因幡辉夜姬输出", {"crit_rate": 1.0, "crit_damage": 0.5, "attack_rate": 1 / 3}),
    ("ji-output", "季暴伤输出", {"crit_damage": 1.0, "attack_rate": 0.5}),
    ("pingjiangmen-defense-output", "平将门姿态防御输出", {"defense_rate": 1.0, "crit_rate": 0.5}),
    ("sp-cat-resist-output", "妙主九命猫抵抗输出", {"effect_resist": 1.0, "crit_rate": 0.5, "crit_damage": 1 / 3}),
    ("flower-bird-healing", "花鸟卷治疗", {"hp_rate": 1.0, "speed": 0.5, "effect_resist": 1 / 3}),
    ("peacock-hit-crit", "孔雀明王命中暴击", {"effect_hit": 1.0, "crit_rate": 0.5, "crit_damage": 1 / 3}),
)
USE_PRIORITY = {"stop": 0, "recycle": 1, "observe": 2, "keep": 3}
AGGREGATE_DETAIL = "任一启用用途保留或观察即可否决回收"
UNKNOWN_REASON = "强化次数或快照完整性未知，暂不把系统结论当作最终清理依据"


def attr_name(key: str) -> str:
    """Translate the rule package's English attribute key to the display name."""
    return ATTRIBUTES.get(key, key)


@lru_cache(maxsize=1)
def standards() -> list[dict]:
    return library.score_standards()


def standard(standard_id: str | None) -> dict:
    available = standards()
    if standard_id:
        for item in available:
            if item["id"] == standard_id:
                return item
    return next((item for item in available if item["id"] == "builtin.owner.default-manual"), available[0])


def _freeze(values) -> frozenset | None:
    return frozenset(values) if values else None


def _compile_rule(rule: dict) -> dict:
    selector = rule.get("selector") or {}
    scoring = rule.get("scoring") or {}
    required = selector.get("requiredSubstats") or {}
    at_least = required.get("atLeast")
    if isinstance(at_least, dict):
        at_least = (int(at_least.get("count") or 0), frozenset(at_least.get("attributes") or []))
    pairs = selector.get("slotMainPairs") or []
    return {
        "raw": rule,
        "id": rule.get("id", ""),
        "name": rule.get("name", ""),
        "status": rule.get("status", "draft"),
        "evidenceLevel": rule.get("evidenceLevel", ""),
        "candidateUses": tuple(rule.get("candidateUses") or []),
        "scoring": scoring,
        "core": frozenset(scoring.get("coreAttributes") or []),
        "general": frozenset(scoring.get("generalAttributes") or []),
        "quality": _freeze(selector.get("quality")),
        "level": _freeze(selector.get("level")),
        "slots": _freeze(selector.get("slots")),
        "setIds": _freeze(selector.get("setIds")),
        "mainAttributes": _freeze(selector.get("mainAttributes")),
        "slotMainPairs": frozenset((p.get("mainAttribute"), p.get("slot")) for p in pairs) if pairs else None,
        "initialSubstatCounts": _freeze(selector.get("initialSubstatCounts")),
        "substatCounts": _freeze(selector.get("substatCounts")),
        "forbidden": _freeze(selector.get("forbiddenSubstats")),
        "allOf": frozenset(required.get("allOf") or []),
        "anyOf": frozenset(required.get("anyOf") or []),
        "atLeast": at_least,
        "scenarios": _freeze(selector.get("scenarios")),
        "setGroupIds": _freeze(selector.get("setGroupIds")),
        "setCommonness": _freeze(selector.get("setCommonness")),
        "all": selector.get("all") or (),
        "any": selector.get("any") or (),
        "not": selector.get("not"),
    }


@lru_cache(maxsize=16)
def _compiled(standard_id: str) -> tuple[dict, tuple[dict, ...]]:
    active = standard(standard_id)
    return active, tuple(_compile_rule(rule) for rule in active.get("rules") or [])


def _detail_field(detail: Any, name: str, default=None):
    if detail is None:
        return default
    if isinstance(detail, dict):
        return detail.get(name, default)
    return getattr(detail, name, default)


def facts_from_row(row: dict) -> dict:
    """Build the canonical scoring facts document from an engine soul row."""
    attrs: list[dict] = []
    sub_attrs = row.get("sub_attrs") or []
    details = row.get("sub_attr_details") or []
    for index, entry in enumerate(sub_attrs):
        name, value, _unit = entry
        key = REVERSE_ATTRS.get(name, name)
        detail = details[index] if index < len(details) else None
        raw_value = _detail_field(detail, "raw_value")
        if not (isinstance(raw_value, (int, float)) and not isinstance(raw_value, bool) and raw_value >= 0):
            raw_value = float(value) / 100.0 if key in PERCENT_ATTRS else float(value)
        enhancement = _detail_field(detail, "enhancement_count")
        known = isinstance(enhancement, int) and not isinstance(enhancement, bool) and 0 <= enhancement <= 5
        attrs.append({
            "attributeType": key,
            "countProvenance": "source" if known else "unknown",
            "enhancementCount": enhancement if known else None,
            "value": float(raw_value),
        })
    # Scoring facts are ordered alphabetically by attribute type; duplicates
    # keep their original relative order (Python's sort is stable).
    attrs.sort(key=lambda item: item["attributeType"])
    level = int(row.get("level") or 0)
    initial = row.get("initial_substat_count")
    if not (isinstance(initial, int) and not isinstance(initial, bool)) and level <= 2:
        initial = len(attrs)
    main_name = row.get("main_attr", "")
    main_key = REVERSE_ATTRS.get(main_name, main_name)
    main_value = row.get("main_value")
    if isinstance(main_value, (int, float)) and main_key in PERCENT_ATTRS and _unit_is_rounded(row):
        main_value = float(main_value) / 100.0
    return {
        "attributes": attrs,
        "commonness": {},
        "initialSubstatCount": initial,
        "level": level,
        "mainAttribute": main_key,
        "mainValue": main_value,
        "quality": int(row.get("star") or 0),
        "scenario": "PVE",
        "setGroupIds": [],
        "setId": row.get("set", ""),
        "slot": int(row.get("slot") or 0),
    }


def _unit_is_rounded(row: dict) -> bool:
    # Stored main_attr values are display percentages for percent main stats.
    return bool(REVERSE_ATTRS.get(row.get("main_attr", "")) in PERCENT_ATTRS)


def _selector_score_match(compiled: dict, facts: dict, types: frozenset[str]) -> bool:
    if compiled["quality"] is not None and facts["quality"] not in compiled["quality"]:
        return False
    if compiled["slots"] is not None and facts["slot"] not in compiled["slots"]:
        return False
    if compiled["setIds"] is not None and facts["setId"] not in compiled["setIds"]:
        return False
    if compiled["mainAttributes"] is not None and facts["mainAttribute"] not in compiled["mainAttributes"]:
        return False
    if compiled["slotMainPairs"] is not None and (facts["mainAttribute"], facts["slot"]) not in compiled["slotMainPairs"]:
        return False
    return True


def _selector_admission_match(compiled: dict, facts: dict, types: frozenset[str]) -> bool:
    if compiled["quality"] is not None and facts["quality"] not in compiled["quality"]:
        return False
    if compiled["level"] is not None and facts["level"] not in compiled["level"]:
        return False
    if compiled["slots"] is not None and facts["slot"] not in compiled["slots"]:
        return False
    if compiled["setIds"] is not None and facts["setId"] not in compiled["setIds"]:
        return False
    if compiled["mainAttributes"] is not None and facts["mainAttribute"] not in compiled["mainAttributes"]:
        return False
    if compiled["slotMainPairs"] is not None and (facts["mainAttribute"], facts["slot"]) not in compiled["slotMainPairs"]:
        return False
    if compiled["initialSubstatCounts"] is not None:
        if facts["initialSubstatCount"] is None or facts["initialSubstatCount"] not in compiled["initialSubstatCounts"]:
            return False
    if compiled["substatCounts"] is not None and len(facts["attributes"]) not in compiled["substatCounts"]:
        return False
    if compiled["forbidden"] is not None and compiled["forbidden"] & types:
        return False
    if compiled["allOf"] and not compiled["allOf"] <= types:
        return False
    if compiled["anyOf"] and not compiled["anyOf"] & types:
        return False
    if compiled["atLeast"] is not None:
        needed, wanted = compiled["atLeast"]
        if len(wanted & types) < needed:
            return False
    if compiled["scenarios"] is not None and facts["scenario"] not in compiled["scenarios"]:
        return False
    # Newer rule packages can nest selectors; retain support for them.
    if compiled["all"] and not all(_admission_nested(nested, facts, types) for nested in compiled["all"]):
        return False
    if compiled["any"] and not any(_admission_nested(nested, facts, types) for nested in compiled["any"]):
        return False
    if compiled["not"] is not None and _admission_nested(compiled["not"], facts, types):
        return False
    return True


def _admission_nested(selector: dict, facts: dict, types: frozenset[str]) -> bool:
    return _selector_admission_match(_compile_rule({"selector": selector}), facts, types)


def _number_text(value: float) -> str:
    if float(value).is_integer():
        return str(int(value))
    return format(float(value), ".15g")


def _standard_score(compiled_rules: tuple[dict, ...], facts: dict, types: frozenset[str]) -> dict:
    best_compiled = None
    best_total = None
    best_contributions: list[dict] = []
    attrs = facts["attributes"]
    for compiled in compiled_rules:
        if not _selector_score_match(compiled, facts, types):
            continue
        scoring = compiled["scoring"]
        core = compiled["core"]
        general = compiled["general"]
        core_base = float(scoring.get("coreAttributeWeight") or 0)
        core_enh = float(scoring.get("enhancementCoreWeight") or 0)
        general_base = float(scoring.get("generalAttributeWeight") or 0)
        general_enh = float(scoring.get("enhancementGeneralWeight") or 0)
        contributions: list[dict] = []
        total = 0.0
        for attr in attrs:
            attr_type = attr["attributeType"]
            if attr_type in core:
                base, enhancement_weight, kind = core_base, core_enh, "core"
            elif attr_type in general:
                base, enhancement_weight, kind = general_base, general_enh, "general"
            else:
                continue
            count = attr["enhancementCount"]
            if count is None:
                count = 0
            contribution = base + count * enhancement_weight
            total += contribution
            contributions.append({
                "attributeName": STANDARD_ATTR_NAMES.get(attr_type, attr_type),
                "attributeType": attr_type,
                "baseWeight": base,
                "contribution": contribution,
                "enhancementCount": count,
                "enhancementWeight": enhancement_weight,
                "kind": kind,
            })
        if best_total is None or total > best_total:
            best_total = total
            best_compiled = compiled
            best_contributions = contributions
    if best_compiled is None:
        return {
            "contributions": [],
            "formula": "未匹配评分规则卡片，评分为 0 分",
            "matchedRuleId": "unmatched",
            "matchedRuleName": "未匹配评分规则卡片",
            "score": 0.0,
        }
    scoring = best_compiled["scoring"]
    parts = [
        f"{item['attributeName']}：{_number_text(item['baseWeight'])} + {item['enhancementCount']}×"
        f"{_number_text(item['enhancementWeight'])} = {_number_text(item['contribution'])}"
        for item in best_contributions
    ]
    prefix = "；".join(parts) if parts else "没有属性贡献"
    suffix = (
        f"核心属性初始 +{_number_text(float(scoring.get('coreAttributeWeight') or 0))} 分、"
        f"强化每次 +{_number_text(float(scoring.get('enhancementCoreWeight') or 0))} 分；"
        f"一般属性初始 +{_number_text(float(scoring.get('generalAttributeWeight') or 0))} 分、"
        f"强化每次 +{_number_text(float(scoring.get('enhancementGeneralWeight') or 0))} 分"
    )
    return {
        "contributions": best_contributions,
        "formula": f"{prefix}；{suffix}",
        "matchedRuleId": best_compiled["id"],
        "matchedRuleName": best_compiled["name"],
        "score": float(best_total),
    }


def _irwin_hall_cdf(hand_count: int, t: float) -> float:
    if t <= 0:
        return 0.0
    if t >= hand_count:
        return 1.0
    limit = int(math.floor(t))
    total = 0.0
    for k in range(limit + 1):
        term = math.comb(hand_count, k) * (t - k) ** hand_count
        total += -term if k % 2 else term
    return total / math.factorial(hand_count)


def _growth_average_score(attr_type: str, hand_count: int, average_value: float) -> float:
    lo, hi = GROWTH_RANGES[attr_type]
    x = (average_value - lo) / (hi - lo)
    t = hand_count * x
    u = _irwin_hall_cdf(hand_count, t)
    if u <= 0.0:
        return 0.0
    if u >= 1.0:
        return 100.0
    z = GROWTH_P1 * math.log(u / (1.0 - u))
    if z >= 0:
        return 100.0 / (1.0 + math.exp(-z))
    exp_z = math.exp(z)
    return 100.0 * exp_z / (1.0 + exp_z)


def _growth_scores(facts: dict) -> list[dict]:
    quality = facts["quality"]
    entries: list[dict] = []
    for index, attr in enumerate(facts["attributes"]):
        attr_type = attr["attributeType"]
        count = attr["enhancementCount"]
        if quality != 6 or count is None:
            score = {
                "averageScore": None,
                "averageUnit": None,
                "averageValue": None,
                "estimated": False,
                "handCount": None,
                "reason": GROWTH_NA_REASON,
                "status": "notApplicable",
                "totalScore": None,
            }
        else:
            hand_count = count + 1
            percent = attr_type in PERCENT_ATTRS
            average_value = attr["value"] * (100.0 if percent else 1.0) / hand_count
            average_score = _growth_average_score(attr_type, hand_count, average_value)
            score = {
                "averageScore": average_score,
                "averageUnit": "%" if percent else None,
                "averageValue": average_value,
                "estimated": False,
                "handCount": hand_count,
                "reason": None,
                "status": "scoreable",
                "totalScore": average_score * hand_count,
            }
        entries.append({"attributeIndex": index, "attributeType": attr_type, "score": score})
    return entries


def _next_checkpoint(level: int) -> int | None:
    if level >= 15:
        return None
    return min(15, ((level // 3) + 1) * 3)


def _use_recommendation(use_id: str, level: int, raw_score: float, score: float, crooked: int) -> str:
    if level >= 15:
        if use_id == "flower-bird-healing" and score >= 100.0 and crooked <= 2:
            return "keep"
        return "recycle"
    if use_id == "flower-bird-healing" and raw_score >= 1.2 and crooked <= 2:
        return "observe"
    return "stop"


def _uses(facts: dict) -> list[dict]:
    attrs = facts["attributes"]
    by_type: dict[str, list[float]] = {}
    for attr in attrs:
        by_type.setdefault(attr["attributeType"], []).append(attr["value"])
    total_known = sum(attr["enhancementCount"] for attr in attrs if attr["enhancementCount"] is not None)
    level = facts["level"]
    checkpoint = _next_checkpoint(level)
    result: list[dict] = []
    for use_id, title, weights in USES:
        contributions: list[dict] = []
        values: dict[str, float] = {}
        for attr_type in sorted(weights):
            weight = weights[attr_type]
            value = max(by_type.get(attr_type, (0.0,)))
            values[attr_type] = value
            contributions.append({
                "attribute": attr_type,
                "contribution": value * weight,
                "effective": True,
                "value": value,
                "weight": weight,
            })
        raw_score = sum(item["contribution"] for item in contributions)
        if use_id == "pingjiangmen-defense-output":
            raw_score += values.get("defense_rate", 0.0)
        score = min(100.0, raw_score * 80.0)
        known_priority = [attr["enhancementCount"] for attr in attrs
                          if attr["attributeType"] in weights and attr["enhancementCount"] is not None]
        if not known_priority:
            effective_growth = None
        else:
            effective_growth = float(sum(known_priority))
        crooked = int(total_known - (effective_growth or 0.0))
        recommendation = _use_recommendation(use_id, level, raw_score, score, crooked)
        if level >= 15:
            upper_bound = score
        elif checkpoint == 15:
            upper_bound = min(100.0, score + 80.0)
        else:
            upper_bound = 100.0
        result.append({
            "useId": use_id,
            "title": title,
            "selectorMatched": True,
            "rawScore": raw_score,
            "score": score,
            "recommendation": recommendation,
            "effectiveGrowthCount": effective_growth,
            "crookedPoints": crooked,
            "remainingUpperBound": upper_bound,
            "nextCheckpoint": checkpoint,
            "maturity": "growth",
            "attributeContributions": contributions,
            "branchResults": ([{"id": "stance", "label": "攻击/防御姿态", "selected": False}]
                              if use_id == "pingjiangmen-defense-output" else []),
            "conversionResults": [],
            "hardConstraints": [],
        })
    return result


def _admission(compiled_rules: tuple[dict, ...], facts: dict, types: frozenset[str]) -> dict:
    matched: list[dict] = []
    uses: set[str] = set()
    for compiled in compiled_rules:
        if not _selector_admission_match(compiled, facts, types):
            continue
        matched.append(compiled)
        uses.update(compiled["candidateUses"])
    return {
        "admitted": bool(matched),
        "candidateUses": sorted(uses),
        "rules": [[rule["id"], rule["name"], rule["status"]] for rule in matched],
    }


def _evaluate_facts(facts: dict, standard_id: str | None = None) -> dict[str, Any]:
    active, compiled_rules = _compiled(standard(standard_id)["id"])
    types = frozenset(attr["attributeType"] for attr in facts["attributes"])
    standard_score = _standard_score(compiled_rules, facts, types)
    growth_scores = _growth_scores(facts)
    uses = _uses(facts)
    admission = _admission(compiled_rules, facts, types)
    aggregate = max((use["recommendation"] for use in uses), key=lambda rec: USE_PRIORITY[rec])
    composite = max((use["score"] for use in uses), default=0.0)
    initial = facts["initialSubstatCount"]
    complete = initial is not None and all(attr["enhancementCount"] is not None for attr in facts["attributes"])
    data_quality = "complete" if complete else "unknown"
    admitted = admission["admitted"]
    level = facts["level"]
    if not complete:
        category = "uncertain"
        recommendation = "observe" if level == 0 and admitted else aggregate
        reason = UNKNOWN_REASON
    else:
        if admitted:
            category = "conflict" if aggregate == "observe" else "new_embryo"
            reason = f"启用规则命中 {len(admission['candidateUses'])} 个候选用途，建议强化至 +3 后复评"
        else:
            category = "continue" if aggregate == "observe" else "stop"
            reason = "当前启用规则未命中候选用途"
        recommendation = "observe" if (admitted or aggregate == "observe") else aggregate
    matched_compiled = next((rule for rule in compiled_rules
                             if rule["id"] == standard_score["matchedRuleId"]), None)
    core_attributes = ([attr_name(key) for key in (matched_compiled or {}).get("core", ())]
                       if matched_compiled is not None else [])
    scoring = (matched_compiled or {}).get("scoring", {})
    return {
        "score": standard_score["score"],
        "recommendation": recommendation,
        "rule_id": standard_score["matchedRuleId"],
        "rule_name": standard_score["matchedRuleName"],
        "core_attributes": core_attributes,
        "keep_score": scoring.get("keepScore"),
        "observe_score": scoring.get("observeScore"),
        "standardId": active["id"],
        "standardVersion": active.get("version", ""),
        "scoreStandard": {"id": active["id"], "title": active.get("title", ""),
                          "version": active.get("version", "")},
        "standard_score": standard_score["score"],
        "standardScore": standard_score,
        "growthScores": growth_scores,
        "uses": uses,
        "admission": admission,
        "activeRuleAdmissions": [],
        "aggregateRecommendation": aggregate,
        "aggregateDetail": AGGREGATE_DETAIL,
        "category": category,
        "data_quality": data_quality,
        "reason_summary": reason,
        "composite_score": composite,
        "facts": facts,
    }


def matches(row: dict, selector: dict) -> bool:
    """Compatibility selector check for regressions and profile callers."""
    facts = facts_from_row(row)
    types = frozenset(attr["attributeType"] for attr in facts["attributes"])
    compiled = _compile_rule({"id": "selector", "selector": selector})
    return _selector_admission_match(compiled, facts, types)


def evaluate(row: dict, standard_id: str | None = None,
             rules: list[dict] | None = None) -> dict[str, Any]:
    """Exact built-in evaluation for one soul row."""
    if rules is not None:
        active = standard(standard_id)
        facts = facts_from_row(row)
        types = frozenset(attr["attributeType"] for attr in facts["attributes"])
        compiled = tuple(_compile_rule(rule) for rule in rules)
        standard_score = _standard_score(compiled, facts, types)
        return {
            "score": standard_score["score"],
            "recommendation": "unmatched" if standard_score["matchedRuleId"] == "unmatched" else "recycle",
            "rule_id": standard_score["matchedRuleId"],
            "rule_name": standard_score["matchedRuleName"],
            "standardId": active["id"],
            "standardScore": standard_score,
        }
    return _evaluate_facts(facts_from_row(row), standard_id)


def analyze(rows: list[dict], standard_id: str | None = None) -> dict[str, Any]:
    """Exact evaluation summary for a selection of soul rows."""
    active = standard(standard_id)
    items: list[dict] = []
    counts: dict[str, int] = {}
    category_counts: dict[str, int] = {}
    aggregate_counts: dict[str, int] = {}
    data_quality_counts: dict[str, int] = {}
    scores: list[float] = []
    for row in rows:
        result = evaluate(row, active["id"])
        counts[result["recommendation"]] = counts.get(result["recommendation"], 0) + 1
        category_counts[result["category"]] = category_counts.get(result["category"], 0) + 1
        aggregate_counts[result["aggregateRecommendation"]] = aggregate_counts.get(
            result["aggregateRecommendation"], 0) + 1
        data_quality_counts[result["data_quality"]] = data_quality_counts.get(result["data_quality"], 0) + 1
        scores.append(result["score"])
        items.append({**row, "grade": result})
    scores.sort()
    return {
        "standard": {"id": active["id"], "title": active.get("title", "")},
        "counts": counts,
        "category_counts": category_counts,
        "aggregate_counts": aggregate_counts,
        "data_quality_counts": data_quality_counts,
        "average": round(sum(scores) / len(scores), 1) if scores else 0.0,
        "median": scores[len(scores) // 2] if scores else 0.0,
        "items": items,
    }
