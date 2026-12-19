# -*- coding: utf-8 -*-
"""Static game catalogs packaged with the engine.

The documents under ``resources`` are extracted from the reference data
package that ships with the original desktop client (shikigami panels,
soul set effects, contract spirits, collections, biographies, bounty
targets, lineup feeds and the score-standard rule package).
"""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
from typing import Any

RESOURCE_DIR = Path(__file__).with_name("resources")
ASSET_DIR = RESOURCE_DIR / "assets"
COLLECTION_IMAGE_DIR = RESOURCE_DIR / "collection-images"


@lru_cache(maxsize=None)
def _document(name: str) -> Any:
    return json.loads((RESOURCE_DIR / name).read_text(encoding="utf-8"))


def reference() -> dict:
    return _document("reference.json")


def soul_sets() -> list[dict]:
    return _document("soul_sets.json")


def score_standards() -> list[dict]:
    return _document("score_standards.json")["standards"]


def lineup_catalog() -> dict:
    return _document("lineup_catalog.json")


@lru_cache(maxsize=1)
def shikigami_by_id() -> dict[str, dict]:
    return {str(entry["shikigamiId"]): entry for entry in reference()["shikigami"]["entries"]}


def shikigami_entries() -> list[dict]:
    return reference()["shikigami"]["entries"]


@lru_cache(maxsize=1)
def rarity_catalog() -> dict[str, list[str]]:
    grouped: dict[str, set[str]] = {}
    for entry in shikigami_entries():
        grouped.setdefault(entry.get("rarity", ""), set()).add(entry.get("name", ""))
    return {rarity: sorted(names) for rarity, names in grouped.items()}


def rarity_collected(roster: list[dict]) -> dict[str, list[str]]:
    catalog = shikigami_by_id()
    grouped: dict[str, set[str]] = {}
    for row in roster:
        meta = catalog.get(str(row.get("shikigamiId")))
        if meta:
            grouped.setdefault(meta.get("rarity", ""), set()).add(meta.get("name", ""))
    return {rarity: sorted(names) for rarity, names in grouped.items()}


@lru_cache(maxsize=1)
def soul_set_index() -> dict[str, dict]:
    merged: dict[str, dict] = {}
    for entry in soul_sets():
        name = entry.get("name") or entry.get("id")
        if not name:
            continue
        previous = merged.get(name)
        if previous is None or _soul_richness(entry) > _soul_richness(previous):
            merged[name] = entry
    return merged


def _soul_richness(entry: dict) -> int:
    return sum(bool(entry.get(key)) for key in ("two", "four", "six", "icon"))


@lru_cache(maxsize=1)
def contract_spirits() -> dict[str, dict]:
    return reference()["contractSpirits"]["entries"]


@lru_cache(maxsize=1)
def cosmetics_by_key() -> dict[tuple[str, str], dict]:
    return {(entry.get("kind", ""), str(entry.get("id"))): entry
            for entry in reference()["cosmetics"]["entries"]}


@lru_cache(maxsize=1)
def biographies() -> dict[str, dict]:
    return reference()["biographies"]["heroes"]


@lru_cache(maxsize=1)
def biography_rules() -> dict[str, dict]:
    return reference()["biographyRules"]["rules"]


@lru_cache(maxsize=1)
def realm_cards_by_id() -> dict[int, dict]:
    return {int(entry["id"]): entry for entry in reference()["realmCards"]}


def asset_path(sha: str) -> Path | None:
    """Return the packaged avatar file for a sha256 name, if present."""
    if not sha or not all(char in "0123456789abcdefABCDEF" for char in sha):
        return None
    path = ASSET_DIR / f"{sha.lower()}.webp"
    return path if path.is_file() else None


def avatar_url(sha: str) -> str:
    return f"/catalog/assets/{sha.lower()}.webp" if asset_path(sha) else ""


def collection_image_name(image: str) -> str:
    """Normalise a reference image path (``/collection-images/battle-1.webp``)."""
    name = Path(image or "").name
    return name if re.fullmatch(r"[a-z]+-\d+\.webp", name) else ""


def collection_image_path(image: str) -> Path | None:
    name = collection_image_name(image)
    if not name:
        return None
    path = COLLECTION_IMAGE_DIR / name
    return path if path.is_file() else None


def collection_image_url(image: str) -> str:
    path = collection_image_path(image)
    return f"/catalog/collection-images/{path.name}" if path else ""
