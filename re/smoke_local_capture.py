"""Exercise fresh source discovery, scoped reads and rollback over HTTP."""
from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from smoke_engine import engine


def make_source(captured_at: str, gold: int, done: bool, *, includes_souls: bool = True):
    return {
        "sourceKind": "mumu", "capturedAt": captured_at, "completeness": "partial",
        "normalizedSouls": [{"source_stable_id": "s1", "set_id": "破势", "slot": 2, "level": 15,
                            "quality": 6, "main_attr_type": "speed", "main_attr_value": 57,
                            "attributes": [{"attribute_type": "crit_rate", "value": 0.052}]}] if includes_souls else [],
        "normalizedItems": {"coin": gold},
        "sourcePayload": {"player": {"shortId": "local-test", "name": "本机测试角色", "serverName": "测试区"},
                          "scope": {"items": True, "taskRecords": True, "souls": includes_souls},
                          "taskRecords": {"daily": {"encounterDemon": {"available": True, "completed": done}}}},
    }


def run_check():
    original_setting = os.environ.get("YINYANGDAI_LOCAL_SOURCE_DIR")
    try:
        with TemporaryDirectory(prefix="yinyangdai-local-source-") as source_dir, TemporaryDirectory(prefix="yinyangdai-local-test-") as data_dir:
            os.environ["YINYANGDAI_LOCAL_SOURCE_DIR"] = source_dir
            source = Path(source_dir) / "current-data-test.json"
            first = make_source("2026-12-06T08:00:00Z", 100, False)
            source.write_text(json.dumps(first), encoding="utf-8")
            (source.parent / "current-data-test-snapshot-history.json").write_text(
                json.dumps(make_source("2026-12-07T08:00:00Z", 99, False)), encoding="utf-8")

            with engine(data_dir) as req:
                status = req("/characters/local-captures")
                assert status["available"] and len(status["items"]) == 1
                capture = status["items"][0]
                assert capture["soul_count"] == 1 and capture["last_read_capture"] is None
                req("/characters/local-captures/read", method="POST", body={
                    "revision": capture["revision"], "groups": ["御魂", "道具与外观", "任务记录"],
                })
                assert req("/souls/inventory?char_id=local-test")["items"][0]["sub_attrs"] == [["暴击", 5.2, "%"]]
                assert req("/assets/core?char_id=local-test")["gold"] == 100
                assert not req("/tasks/daily?char_id=local-test")["items"][0]["done"]
                previous = req("/characters/local-test")["last_update"]
                req("/tasks/toggle?char_id=local-test", method="POST", body={"scope": "daily", "no": "encounterDemon", "done": True})
                duplicate = req("/characters/local-captures/read", method="POST", body={
                    "revision": capture["revision"], "groups": ["任务记录"],
                })
                assert duplicate["unchanged"] and duplicate["missing_groups"] == []
                assert req("/characters/local-test")["last_update"] == previous
                assert req("/tasks/daily?char_id=local-test")["items"][0]["done"]

                second = make_source("2026-12-06T09:00:00+00:00", 250, True, includes_souls=False)
                source.write_text(json.dumps(second), encoding="utf-8")
                latest = req("/characters/local-captures")["items"][0]
                assert latest["id"] == capture["id"] and latest["captured_at"] > capture["captured_at"]
                req("/characters/local-captures/read", method="POST", status=409, body={
                    "revision": capture["revision"], "groups": ["任务记录"],
                })
                result = req("/characters/local-captures/read", method="POST", body={
                    "revision": latest["revision"], "groups": ["御魂", "任务记录"],
                })
                assert result["missing_groups"] == ["御魂"]
                assert req("/tasks/daily?char_id=local-test")["items"][0]["done"]
                assert req("/assets/core?char_id=local-test")["gold"] == 100
                assert req("/souls/stats?char_id=local-test")["total"] == 1

                account_b = make_source("2026-12-06T09:05:00Z", 871, False)
                account_b["sourcePayload"]["player"]["shortId"] = "local-test-b"
                source_b = source.parent / "current-data-other.json"
                source_b.write_text(json.dumps(account_b), encoding="utf-8")
                captures = req("/characters/local-captures")["items"]
                assert [item["id"] for item in captures] == ["local-test-b", "local-test"]
                req("/characters/local-captures/read", method="POST", body={
                    "revision": captures[0]["revision"], "groups": ["道具与外观", "任务记录"],
                })
                assert req("/assets/core?char_id=local-test-b")["gold"] == 871
                assert req("/assets/core?char_id=local-test")["gold"] == 100
                assert not req("/tasks/daily?char_id=local-test-b")["items"][0]["done"]
                source_b.unlink()

                source.write_text(json.dumps(first), encoding="utf-8")
                old = req("/characters/local-captures")["items"][0]
                req("/characters/local-captures/read", method="POST", status=409, body={
                    "revision": old["revision"], "groups": ["任务记录"],
                })
                source.write_text('{"capturedAt": ', encoding="utf-8")
                assert req("/characters/local-captures")["items"] == []
                assert req("/tasks/daily?char_id=local-test")["items"][0]["done"]
    finally:
        if original_setting is None:
            os.environ.pop("YINYANGDAI_LOCAL_SOURCE_DIR", None)
        else:
            os.environ["YINYANGDAI_LOCAL_SOURCE_DIR"] = original_setting
    print("OK: capture discovery, fresh file detection, scoped import, stale capture and incomplete file protection")


def check_owned_capture_directory():
    with TemporaryDirectory(prefix="yinyangdai-owned-source-") as directory:
        root = Path(directory)
        legacy = root / "com.yys.analysis"
        legacy.mkdir()
        (legacy / "current-data-legacy.json").write_text(
            json.dumps(make_source("2026-12-11T10:00:00Z", 99, False)), encoding="utf-8",
        )
        owned = root / "workbench"
        with patch.dict(os.environ, {"APPDATA": str(root), "YINYANGDAI_LOCAL_SOURCE_DIR": ""}), engine(str(owned)) as req:
            first = req("/characters/local-captures")
            assert Path(first["directory"]) == owned / "captures"
            assert first["available"] and first["items"] == []

            older = make_source("2026-12-10T09:00:00Z", 61, False)
            (owned / "captures" / "current-data-saved.json").write_text(json.dumps(older), encoding="utf-8")
            raw_name = "current-data-new-account.json"
            fixture = Path(__file__).with_name("fixtures") / "mumu-result-minimal.json"
            raw = json.loads(fixture.read_text(encoding="utf-8"))
            raw["capturedAt"] = "2026-12-10T10:00:00Z"
            (owned / "captures" / raw_name).write_text(json.dumps(raw), encoding="utf-8")

            items = req("/characters/local-captures")["items"]
            assert len(items) == 2 and items[0]["file"] == raw_name and items[0]["raw_mumu"]
            assert items[0]["soul_count"] == 1 and not items[1]["raw_mumu"]
            assert items[1]["last_read_capture"] is None
    print("OK: independent default folder, legacy directory ignored, newest raw snapshot discoverable")


def check_manual_capture_import():
    with TemporaryDirectory(prefix="yinyangdai-file-import-") as data_dir, engine(data_dir) as req:
        full = make_source("2026-12-06T11:41:00Z", 120, False)
        full["version"] = 1
        full["normalizedItems"].update(auto_point=0, ofuda=8, reverse_scale=21, medal=6, contrib=11)
        payload = full["sourcePayload"]
        payload["collections"] = {"kinds": {"skin": [
            {"id": "1", "ownership": "owned"}, {"id": "2", "ownership": "missing"},
            {"id": "3", "ownership": "unknown"}]}}
        payload["taskRecords"]["pvpProfile"] = {"available": True, "score": 1000}
        payload["taskRecords"]["daily"]["dashen"] = {"available": True, "completed": True}
        payload["scope"]["guild"] = True
        payload["guild"] = {"level": 2, "activeMemberCount": 1, "extra": {"name": "测试寮", "member_count": 3},
                            "members": [["test-member", 0, 0, 0, 0, 0, 12, 0, "", 0, "Member A"],
                                        {"name": "Member B", "weeklyHonor": 32, "active": True},
                                        {"name": "Member C"}]}
        partial = {**full, "sourcePayload": {**payload, "scope": {"taskRecords": True}}}
        path = "/characters/snapshots/import"
        first = req(path, method="POST", body={"data": partial, "groups": ["道具与外观", "任务记录"]})
        assert first["missing_groups"] == ["道具与外观"]
        assert first["captured_at"] == "2026-12-06T11:41:00+00:00"
        assert req("/assets/core?char_id=local-test") == {}
        tasks = {row["no"]: row for row in req("/tasks/daily?char_id=local-test")["items"]}
        assert tasks["dashen"]["game_done"] is True and tasks["encounterDemon"]["game_done"] is False
        req("/tasks/toggle?char_id=local-test", method="POST",
            body={"scope": "daily", "no": "encounterDemon", "done": True})

        result = req(path, method="POST", body={"data": full, "groups": ["御魂", "道具与外观", "任务记录", "寮信息"]})
        assert set(result["imported"][0]["domains"]) >= {"souls", "assets", "appearance", "guild"}
        assert "tasks_daily" not in result["imported"][0]["domains"]
        summary = req("/guild/summary?char_id=local-test")
        assert summary["members_active"] == 1 and [row["name"] for row in summary["leaders"]] == ["Member B", "Member A"]
        roster = req("/guild/roster?char_id=local-test&sort=contribution&q=member")
        assert [row["name"] for row in roster["items"]] == ["Member B", "Member A", "Member C"]
        assert "/membership" not in req("/openapi.json")["paths"]
        assert req("/assets/core?char_id=local-test") == {
            "gold": 120, "gold_label": "120", "arena_score": 1000, "skin": 1,
            "sakura_cake": 0, "ofuda": 8, "reverse_scale": 21, "medal": 6, "merit": 11,
        }
        assert req("/souls/stats?char_id=local-test")["total"] == 1
        assert req(path, method="POST", body={"data": full, "groups": ["御魂", "道具与外观"]})["unchanged"]
        req(path, method="POST", status=409, body={"data": {**full, "capturedAt": "2026-12-05T11:41:00Z"}})
        req(path, method="POST", status=422, body={"data": {**full, "capturedAt": "bad-timestamp"}})
        req(path, method="POST", status=422, body={"data": {**full, "version": 2}})
        task = next(row for row in req("/tasks/daily?char_id=local-test")["items"] if row["no"] == "encounterDemon")
        assert task["done"] and task["manual_done"] and task["game_done"] is False
    print("OK: saved snapshot file import, partial/full merge, new assets, repeat import and stale file protection")


if __name__ == "__main__":
    run_check()
    check_owned_capture_directory()
    check_manual_capture_import()
