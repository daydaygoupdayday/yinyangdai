"""Validate and archive the workbench's locally staged MuMu exports."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import logging
import os
import sqlite3
import time
from uuid import UUID

from fastapi import HTTPException

from . import local_capture
from .snapshots import GROUPS, save_snapshots

logger = logging.getLogger(__name__)
LABELS = {"souls": "御魂", "heroes": "式神与契灵", "items": "道具与外观", "realmCards": "结界卡",
          "guild": "寮信息", "taskRecords": "任务记录"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshot (
    id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, raw_sha256 TEXT NOT NULL,
    content_fingerprint TEXT NOT NULL, scope_fingerprint TEXT NOT NULL,
    source_kind TEXT NOT NULL, completeness TEXT NOT NULL, scope_json TEXT NOT NULL,
    captured_at TEXT NOT NULL, parser_version TEXT NOT NULL, created_at TEXT NOT NULL,
    UNIQUE (profile_id, content_fingerprint, scope_fingerprint, completeness)
);
CREATE TABLE IF NOT EXISTS snapshot_soul (
    snapshot_id TEXT NOT NULL REFERENCES snapshot(id), internal_id TEXT NOT NULL,
    source_stable_id TEXT NOT NULL, identity_quality TEXT NOT NULL, set_id TEXT NOT NULL,
    slot INTEGER NOT NULL, quality INTEGER NOT NULL, level INTEGER NOT NULL,
    main_attr_type TEXT NOT NULL, main_attr_value REAL NOT NULL, initial_substat_count INTEGER,
    locked_in_source INTEGER, equipped_state TEXT, source_json TEXT NOT NULL, discarded_in_source INTEGER,
    PRIMARY KEY (snapshot_id, internal_id)
);
CREATE TABLE IF NOT EXISTS soul_attribute (
    snapshot_id TEXT NOT NULL, soul_internal_id TEXT NOT NULL, attribute_index INTEGER NOT NULL,
    attribute_type TEXT NOT NULL, value REAL NOT NULL, enhancement_count INTEGER,
    count_provenance TEXT, fixed_attribute INTEGER NOT NULL,
    PRIMARY KEY (snapshot_id, soul_internal_id, attribute_index),
    FOREIGN KEY (snapshot_id, soul_internal_id) REFERENCES snapshot_soul(snapshot_id, internal_id)
);
CREATE TABLE IF NOT EXISTS profile_current_snapshot (
    profile_id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES snapshot(id),
    selected_at TEXT NOT NULL, source_captured_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inventory_item (
    profile_id TEXT NOT NULL, soul_key TEXT NOT NULL, snapshot_id TEXT NOT NULL REFERENCES snapshot(id),
    soul_internal_id TEXT NOT NULL, first_seen_snapshot_id TEXT NOT NULL REFERENCES snapshot(id),
    last_seen_snapshot_id TEXT NOT NULL REFERENCES snapshot(id), presence_state TEXT NOT NULL,
    updated_at TEXT NOT NULL, PRIMARY KEY (profile_id, soul_key)
);
CREATE TABLE IF NOT EXISTS snapshot_inventory_item (
    snapshot_id TEXT NOT NULL REFERENCES snapshot(id), profile_id TEXT NOT NULL, soul_key TEXT NOT NULL,
    presence_state TEXT NOT NULL, PRIMARY KEY (snapshot_id, profile_id, soul_key)
);
CREATE TABLE IF NOT EXISTS snapshot_group (
    snapshot_id TEXT NOT NULL REFERENCES snapshot(id), group_key TEXT NOT NULL, data_json TEXT NOT NULL,
    PRIMARY KEY (snapshot_id, group_key)
);
CREATE TABLE IF NOT EXISTS profile_current_mumu_group (
    profile_id TEXT NOT NULL, group_key TEXT NOT NULL, snapshot_id TEXT NOT NULL REFERENCES snapshot(id),
    PRIMARY KEY (profile_id, group_key)
);
"""


def content_hash(rows: list[dict]) -> str:
    fields = ("set_id", "slot", "quality", "level", "main_attr_type", "main_attr_value",
              "initial_substat_count", "locked_in_source", "equipped_state", "discarded_in_source")
    digest = sha256()
    for row in sorted(rows, key=lambda item: str(item["source_stable_id"])):
        values = [row.get(key) for key in fields]
        values[0] = str(values[0])
        values[5] = float(values[5])
        attributes = [[attr["attribute_type"], float(attr["value"]), attr["enhancement_count"],
                       attr["fixed_attribute"]] for attr in row["attributes"]]
        digest.update(json.dumps([str(row["source_stable_id"]), values, attributes],
                                 ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode())
    return digest.hexdigest()


def same_souls(existing: dict, snapshot) -> bool:
    fields = ("set", "slot", "level", "star", "main_attr", "main_value", "sub_attrs")

    def values(rows):
        return {row["id"]: tuple(row.get(key) for key in fields) for row in rows}

    return values(existing.get("souls", [])) == values(soul.model_dump(mode="json") for soul in snapshot.souls)


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def group_data(document: dict, effective: list[str]) -> dict[str, str]:
    payload = document["sourcePayload"]
    data = {
        "heroes": {"roster": document.get("normalizedShikigami"), "shards": payload.get("heroBookShards"),
                   "bagCount": payload.get("heroesBagCount"), "bagEntries": payload.get("heroesBagEntries"),
                   "hunlings": payload.get("hunlings")},
        "items": {"currency": document.get("normalizedItems"), "appearance": payload.get("collections", {}).get("kinds")},
        "realmCards": {"inventory": document.get("normalizedRealmCards"),
                       "status": payload.get("taskRecords", {}).get("realmCardStatus")},
        "guild": payload.get("guild"),
        "taskRecords": {key: value for key, value in payload.get("taskRecords", {}).items() if key != "realmCardStatus"},
    }
    return {group: canonical(data[group]) for group in effective if group != "souls"}


def same_business_data(existing: dict, snapshot, labels: list[str]) -> bool:
    current = snapshot.model_dump(mode="json", by_alias=True, exclude_none=True, exclude_unset=True)
    return all(existing.get(domain) == current[domain]
               for label in labels if label not in ("御魂", "任务记录")
               for domain in GROUPS[label] if domain in current)


def archive_souls(db, snapshot_id, profile_id, rows):
    db.executemany("INSERT INTO snapshot_soul VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   ((snapshot_id, str(row["source_stable_id"]), str(row["source_stable_id"]),
                     row["identity_quality"], str(row["set_id"]), row["slot"], row["quality"], row["level"],
                     row["main_attr_type"], row["main_attr_value"], row["initial_substat_count"],
                     row["locked_in_source"], row["equipped_state"], row["source_json"], row["discarded_in_source"])
                    for row in rows))
    db.executemany("INSERT INTO soul_attribute VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   ((snapshot_id, str(row["source_stable_id"]), attr["attribute_index"], attr["attribute_type"],
                     attr["value"], attr["enhancement_count"], attr["enhancement_count_provenance"],
                     attr["fixed_attribute"]) for row in rows for attr in row["attributes"]))
    db.execute("""INSERT INTO snapshot_inventory_item
                  SELECT snapshot_id, ?, internal_id, 'present' FROM snapshot_soul WHERE snapshot_id = ?""",
               (profile_id, snapshot_id))


def activate_souls(db, snapshot_id, profile_id, now):
    db.execute("""UPDATE inventory_item SET presence_state = 'missing', updated_at = ?
                  WHERE profile_id = ? AND presence_state = 'present' AND NOT EXISTS (
                    SELECT 1 FROM snapshot_soul WHERE snapshot_id = ? AND internal_id = inventory_item.soul_key
                  )""", (now, profile_id, snapshot_id))
    db.execute("""INSERT INTO inventory_item
                  SELECT ?, internal_id, snapshot_id, internal_id, snapshot_id, snapshot_id, 'present', ?
                  FROM snapshot_soul WHERE snapshot_id = ?
                  ON CONFLICT (profile_id, soul_key) DO UPDATE SET snapshot_id = excluded.snapshot_id,
                    soul_internal_id = excluded.soul_internal_id, last_seen_snapshot_id = excluded.last_seen_snapshot_id,
                    presence_state = excluded.presence_state, updated_at = excluded.updated_at""",
               (profile_id, now, snapshot_id))


def activate(db, snapshot_id, profile_id, captured_at, now, effective):
    if "souls" in effective:
        activate_souls(db, snapshot_id, profile_id, now)
    db.execute("""INSERT INTO profile_current_snapshot VALUES (?, ?, ?, ?)
                  ON CONFLICT (profile_id) DO UPDATE SET snapshot_id = excluded.snapshot_id,
                    selected_at = excluded.selected_at, source_captured_at = excluded.source_captured_at""",
               (profile_id, snapshot_id, now, captured_at))
    db.executemany("""INSERT INTO profile_current_mumu_group VALUES (?, ?, ?)
                      ON CONFLICT (profile_id, group_key) DO UPDATE SET snapshot_id = excluded.snapshot_id""",
                   ((profile_id, group, snapshot_id) for group in effective))


def read_staged(store, snapshot_id: UUID, file_sha256: str, budget_ms: int, task_id: UUID, groups: list[str]):
    start = time.monotonic()
    deadline = start + budget_ms / 1000
    folder = local_capture.source_directory(store.data_dir)
    filename = f"{local_capture.MUMU_OUTPUT_PREFIX}{snapshot_id}.json"
    staged = folder / f"{filename}.tmp"
    final = folder / filename

    def check_deadline():
        if time.monotonic() >= deadline:
            raise HTTPException(408, "读取超时，请重试")

    logger.info("task_id=%s stage=importing", task_id)
    published = False
    try:
        info = staged.lstat()
        if staged.is_symlink() or not staged.is_file() or not 0 < info.st_size <= local_capture.MAX_CAPTURE_BYTES:
            raise ValueError("读取结果无效")
        document = local_capture.read_document(staged, info.st_mtime_ns, info.st_size, file_sha256)
        if (document["snapshotId"] != str(snapshot_id) or document["fileName"] != filename
                or document["sourceKind"] != "mumu" or document["completeness"] not in ("complete", "partial")):
            raise ValueError("读取结果无效")
        groups = list(dict.fromkeys(groups))
        scope = document["sourcePayload"]["scope"]
        selected = [LABELS[key] for key in groups if scope.get(key) is True]
        if not selected:
            raise ValueError("这个快照缺少所选数据组")
        rows = document.get("normalizedSouls", []) if "御魂" in selected else []
        if "御魂" in selected and (not rows or len(rows) != document["soulCount"]):
            raise ValueError("读取结果无效")
        snapshot = local_capture.convert_capture(document, folder, selected)
        effective = [key for key in groups if LABELS[key] in selected
                     and snapshot.model_fields_set.intersection(GROUPS[LABELS[key]])]
        labels = [LABELS[key] for key in effective]
        missing = [LABELS[key] for key in groups if key not in effective]
        profile_id = snapshot.character.id
        captured_at = local_capture.capture_time(document["capturedAt"]).isoformat()
        scope_text = canonical(dict.fromkeys(effective, True))
        scope_hash = sha256(scope_text.encode()).hexdigest()
        archived_data = group_data(document, effective)
        fingerprints = {key: sha256(data.encode()).hexdigest() for key, data in archived_data.items()}
        if rows:
            fingerprints["souls"] = content_hash(rows)
        fingerprint = fingerprints["souls"] if effective == ["souls"] else sha256(canonical(fingerprints).encode()).hexdigest()
        completeness = "partial" if missing else "complete"
        hunlings = document["sourcePayload"].get("hunlings")
        counts = {"souls": len(rows), "heroes": len(document.get("normalizedShikigami", [])),
                  "hunlings": len(hunlings) if isinstance(hunlings, list) else 0,
                  "realmCards": len(document.get("normalizedRealmCards", []))}
        now = datetime.now(timezone.utc).isoformat()
        check_deadline()
        with closing(sqlite3.connect(store.data_dir / "mumu-snapshots.sqlite3", timeout=min(5, budget_ms / 1000))) as db:
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA)
            with db:
                db.execute("BEGIN IMMEDIATE")
                archived = db.execute("""SELECT id FROM snapshot WHERE profile_id = ? AND content_fingerprint = ?
                                         AND scope_fingerprint = ? AND completeness = ?""",
                                      (profile_id, fingerprint, scope_hash, completeness)).fetchone()
                active = dict(db.execute("SELECT group_key, snapshot_id FROM profile_current_mumu_group WHERE profile_id = ?",
                                         (profile_id,)))
                existing = store.read("snapshots", {}).get(profile_id, {})
                current = existing.get("character", {})
                previous = current.get("source_captured_at")
                same_inventory = not rows or same_souls(existing, snapshot)
                same_data = same_inventory and same_business_data(existing, snapshot, labels)
                if archived and previous and same_data and all(active.get(key) == archived[0] for key in effective):
                    check_deadline()
                    return {"ok": True, "imported": [{"id": profile_id, "name": current["name"], "domains": []}],
                            "captured_at": previous, "unchanged": True, "soul_count": len(rows),
                            "counts": counts, "missing_groups": missing}
                if previous and local_capture.capture_time(previous) > local_capture.capture_time(captured_at):
                    raise HTTPException(409, "工作台已保存更新的快照，请刷新来源")
                if (current.get("source_captured_at") == captured_at and not same_inventory
                        and "souls" in (current.get("source_domains") or existing)):
                    raise HTTPException(409, "同一采集时间的御魂内容不一致，请重新导出")
                if previous == captured_at:
                    covered = current.get("source_domains") or existing
                    for key, value in archived_data.items():
                        if key in active and any(domain in covered for domain in GROUPS[LABELS[key]]):
                            old = db.execute("SELECT data_json FROM snapshot_group WHERE snapshot_id = ? AND group_key = ?",
                                             (active[key], key)).fetchone()
                            if old and old[0] != value:
                                raise HTTPException(409, f"同一采集时间的{LABELS[key]}内容不一致，请重新导出")
                canonical_id = archived[0] if archived else str(snapshot_id)
                legacy = None
                if archived and same_inventory and effective == ["souls"] and "souls" not in active:
                    legacy = db.execute("SELECT snapshot_id, source_captured_at FROM profile_current_snapshot WHERE profile_id = ?",
                                        (profile_id,)).fetchone()
                if archived and previous and legacy == (archived[0], previous):
                    # Adopt a soul-only archive written by the first desktop release.
                    activate(db, canonical_id, profile_id, captured_at, now, effective)
                    return {"ok": True, "imported": [{"id": profile_id, "name": current["name"], "domains": []}],
                            "captured_at": previous, "unchanged": True, "soul_count": len(rows),
                            "counts": counts, "missing_groups": missing}
                if not archived:
                    db.execute("INSERT INTO snapshot VALUES (?, ?, ?, ?, ?, 'mumu', ?, ?, ?, '2', ?)",
                               (canonical_id, profile_id, document["rawSha256"], fingerprint, scope_hash,
                                completeness, scope_text, captured_at, now))
                    if rows:
                        archive_souls(db, canonical_id, profile_id, rows)
                    db.executemany("INSERT INTO snapshot_group VALUES (?, ?, ?)",
                                   ((canonical_id, key, value) for key, value in archived_data.items()))
                activate(db, canonical_id, profile_id, captured_at, now, effective)
                check_deadline()
                if final.exists():
                    raise ValueError("快照文件已存在")
                os.replace(staged, final)
                published = True
                result = save_snapshots(store, [snapshot], labels, "模拟器快照", captured_at)
        logger.info("task_id=%s stage=importing elapsed_ms=%d souls=%d", task_id,
                    (time.monotonic() - start) * 1000, len(rows))
        return {**result, "captured_at": captured_at, "soul_count": len(rows),
                "unchanged": not result["imported"][0]["domains"], "counts": counts, "missing_groups": missing}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, sqlite3.Error) as error:
        if published:
            final.unlink(missing_ok=True)
        logger.warning("task_id=%s stage=importing error_type=%s", task_id, type(error).__name__)
        if isinstance(error, sqlite3.Error):
            raise HTTPException(500, "无法保存本地 SQLite 快照") from error
        if type(error) is ValueError and str(error) in ("快照完整性校验失败", "这个快照缺少所选数据组"):
            raise HTTPException(422, str(error)) from error
        raise HTTPException(422, "读取结果无效或快照未完整保存") from error
    except HTTPException:
        if published:
            final.unlink(missing_ok=True)
        raise
