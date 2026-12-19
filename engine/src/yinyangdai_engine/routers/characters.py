"""Character records and user-provided snapshot imports."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError

from .. import capture_extra, local_capture, mumu_capture
from ..snapshots import GROUPS, Snapshot, profiles, save_snapshots, stored_snapshot

router = APIRouter()


class ImportRequest(BaseModel):
    data: dict | list[dict]
    groups: list[str] | None = None
    # 藏宝阁导入已注释禁用，手动导入来源不再包含“藏宝阁导出”
    # source: Literal["本地 JSON", "桌面版导出", "模拟器导出", "藏宝阁导出"] = "本地 JSON"
    source: Literal["本地 JSON", "桌面版导出", "模拟器导出"] = "本地 JSON"


class LocalReadRequest(BaseModel):
    revision: str = Field(pattern=r"^[a-f0-9]{64}$")
    groups: list[str] = Field(min_length=1, max_length=len(GROUPS))


class MumuReadRequest(BaseModel):
    snapshot_id: UUID
    file_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    budget_ms: int = Field(ge=1, le=30_000)
    task_id: UUID
    groups: list[Literal["souls", "heroes", "items", "realmCards", "guild", "taskRecords"]] = Field(
        default_factory=lambda: ["souls"], min_length=1, max_length=len(GROUPS),
    )


@router.get("")
def list_characters(request: Request):
    store = request.app.state.store
    rows = profiles(store)
    for cid, row in rows.items():
        groups = capture_extra.active_groups(store, cid)
        roster = (groups.get("heroes") or {}).get("roster")
        if isinstance(roster, list):
            row["shikigami_count"] = len(roster)
    return list(rows.values())


@router.get("/import-schema")
def import_schema():
    return Snapshot.model_json_schema(by_alias=True)


@router.get("/local-captures")
def local_sources(request: Request):
    store = request.app.state.store
    folder = local_capture.source_directory(store.data_dir)
    existing = profiles(store)
    return {
        "directory": str(folder),
        "available": folder.is_dir(),
        "items": [{**header, "last_read_capture": existing.get(header["id"], {}).get("source_captured_at")}
                  for header, _ in local_capture.latest_captures(folder)],
    }


@router.post("/local-captures/mumu/read")
def read_staged_mumu_source(request: Request, payload: MumuReadRequest):
    return mumu_capture.read_staged(request.app.state.store, **payload.model_dump())


def save_local_capture(store, snapshot: Snapshot, groups: list[str], source: str, captured_at: str):
    result = save_snapshots(store, [snapshot], groups, source, captured_at)
    available = snapshot.model_fields_set
    return {**result, "captured_at": captured_at,
            "unchanged": not result["imported"][0]["domains"],
            "missing_groups": [group for group in groups if not available.intersection(GROUPS[group])]}


@router.post("/local-captures/read")
def read_local_source(request: Request, payload: LocalReadRequest):
    if any(group not in GROUPS for group in payload.groups):
        raise HTTPException(422, "请选择有效的数据范围")
    store = request.app.state.store
    folder = local_capture.source_directory(store.data_dir)
    for header, candidate in local_capture.latest_captures(folder):
        if header["revision"] == payload.revision:
            break
    else:
        raise HTTPException(409, "快照已变更或已移除，请刷新来源后重试")
    if header["raw_mumu"]:
        raise HTTPException(422, "原始 MuMu 快照请在桌面版读取")
    try:
        document = local_capture.read_document(*candidate)
        snapshot = local_capture.convert_capture(document, folder, payload.groups)
    except ValidationError as error:
        field = ".".join(map(str, error.errors()[0]["loc"]))
        raise HTTPException(422, f"快照字段 {field} 无效，已保留现有档案") from error
    except (OSError, KeyError, ValueError, TypeError, AttributeError, OverflowError) as error:
        message = str(error) if type(error) is ValueError and str(error) == "这个快照缺少所选数据组" else "快照格式无效或仍在写入，已保留现有档案"
        raise HTTPException(422, message) from error
    source = "模拟器快照" if header["origin"] == "mumu" else "本机快照"
    return save_local_capture(store, snapshot, payload.groups, source, header["captured_at"])


def parse_import(data: dict | list[dict]) -> list[Snapshot]:
    if isinstance(data, dict):
        if "snapshots" in data:
            data = data["snapshots"]
        elif "characters" in data:
            data = data["characters"]
        else:
            data = [data]
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise HTTPException(422, "JSON 必须包含一个或多个角色快照")
    result = []
    for index, row in enumerate(data, 1):
        if "character" not in row:
            row = {"character": row}
        try:
            result.append(Snapshot.model_validate(row))
        except ValidationError as error:
            problem = error.errors()[0]
            field = ".".join(map(str, problem["loc"]))
            raise HTTPException(422, f"第 {index} 个快照的 {field} 字段无效：{problem['msg']}") from error
    return result


@router.post("/snapshots/import")
def import_snapshot(request: Request, payload: ImportRequest):
    data = payload.data
    if isinstance(data, dict) and "sourcePayload" in data and not {"snapshots", "characters", "character"}.intersection(data):
        store = request.app.state.store
        groups = list(GROUPS) if payload.groups is None else payload.groups
        if not groups or any(group not in GROUPS for group in groups):
            raise HTTPException(422, "请选择有效的数据范围")
        version = data.get("version", 1)
        if type(version) is not int or version != 1:
            raise HTTPException(422, "该文件的快照版本暂不支持")
        try:
            captured_at = local_capture.capture_time(data["capturedAt"]).isoformat()
            snapshot = local_capture.convert_capture(data, local_capture.source_directory(store.data_dir), groups)
        except ValidationError as error:
            field = ".".join(map(str, error.errors()[0]["loc"]))
            raise HTTPException(422, f"快照字段 {field} 无效，已保留现有档案") from error
        except (KeyError, ValueError, TypeError, AttributeError, OverflowError) as error:
            message = str(error) if str(error) == "这个快照缺少所选数据组" else "快照文件格式无效，已保留现有档案"
            raise HTTPException(422, message) from error
        source = "本机快照" if payload.source == "本地 JSON" else payload.source
        return save_local_capture(store, snapshot, groups, source, captured_at)
    incoming = parse_import(payload.data)
    backup = isinstance(payload.data, dict) and payload.data.get("format_version") == 1 and "snapshots" in payload.data
    source = None if backup and payload.source == "本地 JSON" else payload.source
    return save_snapshots(request.app.state.store, incoming, payload.groups, source)


@router.get("/snapshots/export")
def export_snapshots(request: Request, char_id: str | None = None):
    store = request.app.state.store
    ids = [char_id] if char_id else list(profiles(store))
    return {"format_version": 1, "snapshots": [stored_snapshot(store, cid) for cid in ids]}


@router.post("/import")
def import_json(request: Request, payload: dict):
    return save_snapshots(request.app.state.store, parse_import(payload), None)


@router.post("/read")
def read_data(request: Request, payload: ImportRequest):
    return import_snapshot(request, payload)


@router.get("/{char_id:path}")
def get_character(request: Request, char_id: str):
    return stored_snapshot(request.app.state.store, char_id)["character"]


@router.patch("/{char_id:path}/toggle")
def toggle(request: Request, char_id: str, enabled: bool):
    store = request.app.state.store

    def change(saved):
        snapshot = saved.get(char_id) or stored_snapshot(store, char_id)
        saved[char_id] = {**snapshot, "character": {**snapshot["character"], "enabled": enabled}}

    store.edit("snapshots", {}, change)
    return {"ok": True}
