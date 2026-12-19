# -*- coding: utf-8 -*-
"""Read the full archive of the active MuMu snapshot.

The JSON snapshot keeps the analysed domains (souls, roster summary, guild,
tasks).  Everything else the reference client shows — equipment presets,
lineup presets, per-shikigami skill levels, collection ownership — lives in
the archived ``snapshot_group`` rows and in the original capture file.
"""
from __future__ import annotations

from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import sqlite3

from . import local_capture


def database_path(store) -> Path:
    return store.data_dir / "mumu-snapshots.sqlite3"


def _connect(store):
    path = database_path(store)
    if not path.is_file():
        return None
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def active_groups(store, profile_id: str) -> dict[str, object]:
    """Return the archived group payloads of the profile's active snapshot."""
    db = _connect(store)
    if db is None:
        return {}
    with db as conn:
        rows = conn.execute(
            """SELECT g.group_key, g.data_json
               FROM profile_current_mumu_group p
               JOIN snapshot_group g ON g.snapshot_id = p.snapshot_id AND g.group_key = p.group_key
               WHERE p.profile_id = ?""",
            (profile_id,),
        ).fetchall()
    result = {}
    for key, text in rows:
        try:
            result[key] = json.loads(text)
        except json.JSONDecodeError:
            continue
    return result


def latest_snapshot(store, profile_id: str) -> dict | None:
    db = _connect(store)
    if db is None:
        return None
    with db as conn:
        row = conn.execute(
            """SELECT id, captured_at, completeness, scope_json, source_kind
               FROM snapshot WHERE profile_id = ? ORDER BY captured_at DESC LIMIT 1""",
            (profile_id,),
        ).fetchone()
    if row is None:
        return None
    return {"id": row[0], "captured_at": row[1], "completeness": row[2],
            "scope": json.loads(row[3]), "source": row[4]}


@lru_cache(maxsize=4)
def _read_capture(path_str: str, modified: int, size: int) -> dict:
    return local_capture.read_document(Path(path_str), modified, size)


def capture_document(store, profile_id: str) -> dict | None:
    """Return the newest staged capture belonging to the profile."""
    folder = local_capture.source_directory(store.data_dir)
    if not folder.is_dir():
        return None
    for header, candidate in local_capture.latest_captures(folder):
        if header["id"] != profile_id:
            continue
        path, modified, size = candidate
        try:
            return _read_capture(str(path), modified, size)
        except (OSError, ValueError):
            return None
    return None


def player_meta(store, profile_id: str) -> dict:
    document = capture_document(store, profile_id)
    payload = (document or {}).get("sourcePayload") or {}
    return payload.get("player") or {}


def equip_presets(store, profile_id: str) -> list[dict]:
    document = capture_document(store, profile_id)
    payload = (document or {}).get("sourcePayload") or {}
    rows = payload.get("equipPresets")
    if not isinstance(rows, list):
        return []
    presets = []
    for row in rows:
        if not isinstance(row, list) or len(row) < 2 or not isinstance(row[1], list):
            continue
        name = str(row[0]).strip()
        ids = [str(item) for item in row[1] if type(item) in (str, int)]
        presets.append({"name": name, "souls": ids})
    return presets


def equipped_map(store, profile_id: str) -> dict[str, str]:
    """Map soul id -> preset name (the in-game equipment preset it belongs to)."""
    mapping: dict[str, str] = {}
    for preset in equip_presets(store, profile_id):
        for soul_id in preset["souls"]:
            mapping.setdefault(soul_id, preset["name"])
    return mapping


def lineup_presets(store, profile_id: str) -> dict:
    document = capture_document(store, profile_id)
    payload = (document or {}).get("sourcePayload") or {}
    return payload.get("lineupPresets") or {}
