"""Validate scoped MuMu imports, SQLite history and retry behavior over HTTP."""
import json
import os
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from smoke_engine import engine


def stage(folder, day, speed=57, *, extra_id=None):
    fixture = Path(__file__).with_name("fixtures") / "mumu-result-minimal.json"
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    payload["capturedAt"] = f"2026-12-{day:02d}T08:00:00Z"
    raw = payload["hero_equips"][0]
    raw["mainAttrValue"] = speed
    row = {
        "source_stable_id": raw["id"], "set_id": raw["setId"], "slot": 2, "quality": 6, "level": 15,
        "main_attr_type": "speed", "main_attr_value": speed, "initial_substat_count": None,
        "identity_quality": "stable", "locked_in_source": None, "equipped_state": "inventory",
        "discarded_in_source": False, "source_json": json.dumps(raw),
        "attributes": [{"attribute_index": i, "attribute_type": attr["type"], "value": attr["value"],
                        "enhancement_count": attr["enhancementCount"], "fixed_attribute": i == 1,
                        "enhancement_count_provenance": "source" if i == 0 else None}
                       for i, attr in enumerate(raw["subAttributes"])],
    }
    rows = [row] if extra_id is None else [{**row, "source_stable_id": extra_id}, row]
    return write_staged(folder, payload, soulCount=len(rows), normalizedSouls=rows)


def write_staged(folder, payload, *, completeness="complete", **normalized):
    snapshot_id = uuid4()
    name = f"current-data-yinyangdai-mumu-{snapshot_id}.json"
    document = {"snapshotId": str(snapshot_id), "fileName": name, "capturedAt": payload["capturedAt"],
                "sourceKind": "mumu", "completeness": completeness, "sourcePayload": payload,
                "rawSha256": sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest(), **normalized}
    data = json.dumps(document).encode()
    staged = folder / f"{name}.tmp"
    staged.write_bytes(data)
    return staged, {"snapshot_id": str(snapshot_id), "file_sha256": sha256(data).hexdigest(),
                    "task_id": str(uuid4()), "budget_ms": 30_000}


def main():
    endpoint = "/characters/local-captures/mumu/read"
    with TemporaryDirectory() as root:
        folder = Path(root) / "exports"
        folder.mkdir()
        data_dir = Path(root) / "profiles"
        with patch.dict(os.environ, {"YINYANGDAI_LOCAL_SOURCE_DIR": str(folder)}), engine(str(data_dir)) as req:
            first, body = stage(folder, 6, extra_id="00002")
            invalid = req(endpoint, method="POST", body={**body, "file_sha256": "0" * 64}, status=422)
            assert invalid["detail"] == "快照完整性校验失败"
            assert not list(folder.glob("*.json"))
            assert req(endpoint, method="POST", body=body)["soul_count"] == 2
            assert first.with_suffix("").is_file() and not first.exists()
            capture = req("/characters/local-captures")["items"][0]
            assert req("/characters/local-captures/read", method="POST", body={
                "revision": capture["revision"], "groups": ["御魂"],
            })["unchanged"]
            rows = req("/souls/inventory?char_id=mumu-test")["items"]
            assert rows[0]["sub_attrs"] == [["生命加成", 1.71, "%"], ["速度", 10, ""]]

            staged, body = stage(folder, 7, extra_id="00002")
            assert req(endpoint, method="POST", body=body)["unchanged"]
            assert not staged.with_suffix("").exists()
            staged.unlink()

            changed, body = stage(folder, 8, speed=58)
            assert not req(endpoint, method="POST", body=body)["unchanged"]
            conflict, body = stage(folder, 8, speed=59)
            req(endpoint, method="POST", body=body, status=409)
            assert not conflict.with_suffix("").exists()
            conflict.unlink()
            older, body = stage(folder, 5, speed=56)
            req(endpoint, method="POST", body=body, status=409)
            assert not older.with_suffix("").exists()
            older.unlink(missing_ok=True)
            assert changed.with_suffix("").is_file()
            assert len(list(folder.glob("*.json"))) == 2
            with closing(sqlite3.connect(data_dir / "mumu-snapshots.sqlite3")) as db:
                assert db.execute("SELECT COUNT(*) FROM snapshot").fetchone() == (2,)
                assert db.execute("SELECT COUNT(*) FROM snapshot_soul").fetchone() == (3,)
                assert db.execute("SELECT COUNT(*) FROM soul_attribute").fetchone() == (6,)
                assert db.execute("SELECT soul_key, presence_state FROM inventory_item ORDER BY soul_key").fetchall() == [
                    ("00001", "present"), ("00002", "missing"),
                ]
            fixture = Path(__file__).with_name("fixtures") / "mumu-result-groups.json"
            payload = json.loads(fixture.read_text(encoding="utf-8"))
            payload["player"]["shortId"] = "mumu-test"
            payload["capturedAt"] = "2026-12-09T08:00:00Z"
            groups = ["souls", "heroes", "items", "realmCards", "guild", "taskRecords"]
            _, body = write_staged(folder, payload, completeness="partial", soulCount=0,
                                  normalizedShikigami=[{"instanceId": "hero-1", "shikigamiId": "217", "star": 6, "level": 40}],
                                  normalizedItems=payload["currency"], normalizedRealmCards=[{"id": "card-1"}])
            result = req(endpoint, method="POST", body={**body, "groups": groups})
            assert result["missing_groups"] == ["御魂"] and result["counts"]["hunlings"] == 1
            assert req("/souls/inventory?char_id=mumu-test")["items"][0]["main_value"] == 58
            stats = req("/analysis/shikigami?char_id=mumu-test")["stats"]
            assert stats["total"] == 1 and stats["bag_count"] == 2
            assert stats["hunling_count"] == 1
            assert req("/assets/core?char_id=mumu-test")["gold"] == 1200
            assert req("/assets/appearance?char_id=mumu-test")["skins"] == 1
            assert req("/assets/barrier-cards?char_id=mumu-test")["items"][0]["expire"].endswith("+00:00")
            assert req("/guild/roster?char_id=mumu-test")["total"] == 1
            assert req("/tasks/daily?char_id=mumu-test")["items"][0]["done"]

            payload["capturedAt"] = "2026-12-10T08:00:00Z"
            payload["taskRecords"]["daily"]["bossRetreat"]["challengeCompleted"] = False
            staged, body = write_staged(folder, payload)
            assert req(endpoint, method="POST", body={**body, "groups": ["taskRecords"]})["missing_groups"] == []
            assert not staged.exists()
            assert not req("/tasks/daily?char_id=mumu-test")["items"][0]["done"]
            assert req("/assets/core?char_id=mumu-test")["gold"] == 1200
            assert req("/assets/barrier-cards?char_id=mumu-test")["items"][0]["expire"].endswith("+00:00")
            with closing(sqlite3.connect(data_dir / "mumu-snapshots.sqlite3")) as db:
                assert db.execute("SELECT COUNT(*) FROM snapshot_group").fetchone() == (6,)
                assert db.execute("SELECT presence_state FROM inventory_item WHERE soul_key = '00001'").fetchone() == ("present",)
    print("OK: staged file SHA-256, scope/units, dedupe, 409 rollback, SQLite inventory")


if __name__ == "__main__":
    main()
