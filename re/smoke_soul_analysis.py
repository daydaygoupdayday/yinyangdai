"""Regression checks for six-slot planning and reversible local inventory review."""
from tempfile import TemporaryDirectory
from urllib.parse import urlencode

from smoke_engine import engine


def gear(prefix: str, slot: int, sub_speed: int) -> dict:
    return {"id": f"{prefix}-{slot}", "set": prefix, "slot": slot, "star": 6, "level": 15,
            "main_attr": "速度" if slot == 2 else "攻击",
            "main_value": 57 if slot == 2 else 20,
            "sub_attrs": [["速度", sub_speed, ""], ["暴击", 15, "%"]]}


def check_analysis_modes(req, import_path):
    cid = "soul-matrix"
    souls = []
    for name in ("狂骨", "破势", "土蜘蛛"):
        for slot in range(1, 7):
            main, value = {1: ("攻击", 20), 2: ("攻击加成", 50), 4: ("攻击加成", 50),
                           6: ("暴击", 55)}.get(slot, ("生命", 50))
            souls.append({**gear(name, slot, 0), "main_attr": main, "main_value": value,
                          "sub_attrs": [["暴击", 7, "%"], ["暴击伤害", 8, "%"]]})
    for name, slot, main, count in [("头", 2, "速度", 5), ("尾", 4, "效果命中", 5),
                                    ("脚", 4, "效果抵抗", 5), ("旧快照", 2, "速度", None),
                                    ("四手", 4, "效果命中", 4)]:
        souls.append({**gear(name, slot, 16), "main_attr": main,
                      "sub_attr_details": [{"enhancement_count": count}, {}]})
    souls.append({**gear("狂骨", 4, 19), "id": "bad-main", "main_attr": "速度", "main_value": 100,
                  "sub_attrs": [["暴击伤害", 100, "%"], ["攻击加成", 99, "%"]]})
    souls.append({**gear("低星", 1, 30), "star": 5})
    souls.append({**gear("狂骨", 1, 0), "id": "potential-attack", "level": 12, "main_value": 405,
                  "sub_attrs": [["暴击", 7, "%"], ["暴击伤害", 8, "%"], ["生命", 100, ""], ["防御", 5, ""]]})
    req(import_path, method="POST", body={"data": {"character": {"id": cid, "name": "配装"}, "souls": souls}})

    rankings = req(f"/souls/head-tail-rankings?char_id={cid}")
    assert [rankings[key][0]["set"] for key in ("head", "tail", "foot")] == ["头", "尾", "脚"]
    assert all(len(rankings[key]) == 1 for key in ("head", "tail", "foot")) and rankings["unknown_count"] == 1
    speed = req(f"/souls/speed-candidates?char_id={cid}&slot=1&enhanced_only=true")
    assert all(row["star"] == 6 and row["level"] == 15 for row in speed["items"])

    matrix = req(f"/souls/pve-matrix?char_id={cid}", method="POST", body={
        "four_sets": ["狂骨", "破势"], "two_sets": ["土蜘蛛", "空套装"],
        "target_score": 4200, "base_attack": 1000,
    })["cells"]
    assert [cell["status"] for cell in matrix] == ["qualified", "missing_slots", "below_target", "missing_slots"]
    plan = matrix[0]["plan"]
    assert plan["attack"] == 2170 and plan["crit"] == 109 and plan["crit_damage"] == 198 and plan["output"] == 4296.6
    assert [item["slot"] for item in plan["items"]] == list(range(1, 7))
    assert sum(item["set"] == "狂骨" for item in plan["items"]) == 4
    assert all(item["id"] != "bad-main" for item in plan["items"])
    params = urlencode({"char_id": cid, "four_set": "狂骨", "two_set": "土蜘蛛"})
    upgrades = req(f"/souls/pve-upgrades?{params}")["items"]
    assert upgrades[0]["item"]["id"] == "potential-attack" and upgrades[0]["gain"] > 0
    assert upgrades[0]["crit"] >= 100 and len(upgrades[0]["rolls"]) == 1

    params = urlencode({"char_id": cid, "group_sets": "true", "enhanced_only": "true", "main_4": "攻击加成"})
    radar = req(f"/souls/radar?{params}")
    assert radar["items"][3]["total"] == 3 and radar["items"][3]["crit_damage"] == 8
    assert next(s for s in radar["sets"] if s["name"] == "狂骨")["slots"][3]["total"] == 1


def main():
    souls = [gear(name, slot, sub_speed)
             for name, values in {"甲": (8, 9, 10, 0, 7, 6), "乙": (12, 10, 9, 15, 4, 3)}.items()
             for slot, sub_speed in enumerate(values, 1)]
    path = "/characters/snapshots/import"
    cid = "soul-planner"
    with TemporaryDirectory(prefix="yinyangdai-planner-") as data, engine(data) as req:
        req(path, method="POST", body={"data": {"character": {"id": cid, "name": "测试"}, "souls": souls}})
        speed = req(f"/souls/speed-loadouts?char_id={cid}&base_speed=100")
        assert speed["loose"]["speed"] == 217
        plan = next(item for item in speed["sets"] if item["set_name"] == "甲")
        assert plan["speed"] == 216
        assert [row["slot"] for row in plan["items"] if row["set"] == "甲"] == [2, 3, 5, 6]
        assert plan["items"][1]["main_speed"] == 57 and plan["items"][1]["sub_speed"] == 9

        args = {"base_attack": 1000, "base_speed": 100, "base_crit": 10, "base_crit_damage": 150,
                "min_speed": 210, "min_crit": 100, "four_set": "甲", "two_set": "乙"}
        options = req(f"/souls/pve-plans?char_id={cid}", method="POST", body=args)["items"]
        assert options[0]["meets_targets"] and options[0]["output"] == 1650
        assert [item["slot"] for item in options[0]["items"]] == list(range(1, 7))
        assert sum(item["set"] == "甲" for item in options[0]["items"]) == 4
        req(f"/souls/pve-plans?char_id={cid}", method="POST", status=422, body={**args, "two_set": "甲"})

        mark = f"/souls/local-review?char_id={cid}"
        req(mark, method="POST", body={"ids": ["甲-3"], "discarded": True})
        assert req(f"/souls/inventory?char_id={cid}&review=discarded")["items"][0]["id"] == "甲-3"
        assert req(f"/souls/inventory?char_id={cid}&review=inventory")["total"] == 11
        req(mark, method="POST", body={"ids": ["甲-3"], "discarded": False})
        assert req(f"/souls/inventory?char_id={cid}&review=inventory")["total"] == 12
        check_analysis_modes(req, path)
    print("OK: four-piece speed, full-crit PVE matrix, five-roll speed rankings and local review")


if __name__ == "__main__":
    main()
