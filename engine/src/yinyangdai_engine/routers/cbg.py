# -*- coding: utf-8 -*-
"""藏宝阁公开链接预检与导入。

网易藏宝阁的详情接口要求登录态，因此这里支持可选的 Cookie。无法匿名查看时
会返回明确提示，绝不会覆盖本地已有档案。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request as UrlRequest, urlopen

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from ..snapshots import Snapshot, save_snapshots, soul_counts, timestamp

router = APIRouter()
DETAIL_API = "https://yys.cbg.163.com/cgi/api/get_equip_detail"
URL_RE = re.compile(r"/cgi/mweb/equip/(?P<server>[^/?#]+)/(?P<order>[^/?#]+)")

PROP_NAMES = {
    1: "攻击", 2: "攻击加成", 3: "生命", 4: "生命加成", 5: "防御", 6: "防御加成",
    7: "速度", 8: "暴击", 9: "暴击伤害", 10: "效果命中", 11: "效果抵抗",
}
PERCENT_PROPS = {"攻击加成", "生命加成", "防御加成", "暴击", "暴击伤害", "效果命中", "效果抵抗"}


class CbgRequest(BaseModel):
    url: str = Field(min_length=10, max_length=2048)
    cookie: str = Field(default="", max_length=12000)


class CbgImportRequest(CbgRequest):
    groups: list[str] | None = None


def _parse_url(url: str) -> tuple[str, str]:
    match = URL_RE.search(url.strip())
    if not match:
        raise HTTPException(422, "请粘贴藏宝阁角色详情的公开链接")
    return match.group("server"), match.group("order")


def _number(value: Any, default: float = 0) -> float:
    if value is None or isinstance(value, bool):
        return default
    try:
        if isinstance(value, str):
            value = value.strip().replace("%", "").replace(",", "")
            if not value:
                return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    text = str(value).strip()
    return text or default


def _name(value: Any, default: str = "") -> str:
    if isinstance(value, (int, float)) and int(value) in PROP_NAMES:
        return PROP_NAMES[int(value)]
    return _text(value, default)


def _attr_pair(value: Any) -> tuple[str, float] | None:
    if isinstance(value, list) and len(value) == 1 and isinstance(value[0], (list, tuple, dict)):
        value = value[0]
    if isinstance(value, dict):
        name = _name(value.get("prop") or value.get("name") or value.get("attr") or value.get("key"))
        number = _number(value.get("val") or value.get("value") or value.get("num"))
    elif isinstance(value, (list, tuple)) and len(value) >= 2:
        name = _name(value[0])
        number = _number(value[1])
    else:
        return None
    if not name:
        return None
    if name in PERCENT_PROPS and 0 < number < 1:
        number *= 100
    return name, round(number, 4)


def _flatten_inventory(raw: Any) -> list[dict]:
    if isinstance(raw, dict):
        rows = []
        for key, value in raw.items():
            if isinstance(value, dict):
                rows.append({"id": str(key), **value})
        return rows
    return [row for row in raw if isinstance(row, dict)] if isinstance(raw, list) else []


def _souls(desc: dict) -> list[dict]:
    raw = desc.get("inventory") or desc.get("mitama") or desc.get("souls") or []
    rows = []
    for index, row in enumerate(_flatten_inventory(raw), 1):
        slot = int(_number(row.get("pos") or row.get("slot"), (index - 1) % 6 + 1))
        slot = min(6, max(1, slot))
        star = int(_number(row.get("star"), 6))
        star = min(6, max(1, star))
        level = int(_number(row.get("level"), 15))
        level = min(15, max(0, level))
        attrs = row.get("attrs") or row.get("attr") or []
        if isinstance(attrs, dict):
            attrs = list(attrs.items())
        pairs = [pair for item in attrs if (pair := _attr_pair(item))]
        main = _attr_pair(row.get("single_attr") or row.get("main_attr"))
        if main:
            pairs = [item for item in pairs if item[0] != main[0]]
            main_name, main_value = main
        elif pairs:
            main_name, main_value = pairs.pop(0)
        else:
            main_name, main_value = "攻击", 0
        sub = [{"name": name, "value": value} for name, value in pairs[:5]]
        rolls = row.get("rattr") or row.get("rolls") or []
        details = []
        for item in rolls[:len(sub)]:
            count = item.get("roll") if isinstance(item, dict) else (item[1] if isinstance(item, (list, tuple)) and len(item) > 1 else None)
            details.append({"enhancement_count": int(min(5, max(0, _number(count)))), "fixed": False})
        soul_id = _text(row.get("id") or row.get("uuid") or row.get("uid"), f"cbg-{index}")
        set_name = _text(row.get("name") or row.get("set") or row.get("suit"), f"御魂{index}")
        rows.append({
            "id": soul_id[:200],
            "set": set_name[:200],
            "slot": slot,
            "level": level,
            "star": star,
            "main_attr": main_name[:200],
            "main_value": main_value,
            "sub_attrs": [[item["name"], item["value"], ""] for item in sub],
            "sub_attr_details": details or None,
            "score": 0,
            "captured_at": "",
        })
    return rows


def _fetch(url: str, cookie: str) -> tuple[dict, dict, list[dict]]:
    server_id, ordersn = _parse_url(url)
    body = urlencode({"serverid": server_id, "ordersn": ordersn}).encode()
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/x-www-form-urlencoded",
        "Referer": "https://yys.cbg.163.com/",
        "User-Agent": "Mozilla/5.0 YinYangDai/1.0",
    }
    if cookie.strip():
        headers["Cookie"] = cookie.strip()
    try:
        with urlopen(UrlRequest(DETAIL_API, data=body, headers=headers), timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        raise HTTPException(502, f"藏宝阁接口返回 HTTP {error.code}") from error
    except (URLError, TimeoutError, OSError) as error:
        raise HTTPException(502, "无法连接藏宝阁，请检查网络后重试") from error
    except (ValueError, UnicodeDecodeError) as error:
        raise HTTPException(502, "藏宝阁返回了无法解析的数据") from error
    if not isinstance(payload, dict):
        raise HTTPException(502, "藏宝阁返回了未知格式的数据")
    status_code = str(payload.get("status_code") or "")
    if status_code == "SESSION_TIMEOUT" or payload.get("status") == 2:
        raise HTTPException(401, "藏宝阁要求先登录：请在网易藏宝阁网页登录后复制 Cookie，或使用公开可见的链接")
    equip = payload.get("equip") if isinstance(payload.get("equip"), dict) else payload
    desc = equip.get("equip_desc") if isinstance(equip, dict) else None
    if isinstance(desc, str):
        try:
            desc = json.loads(desc)
        except ValueError as error:
            raise HTTPException(422, "该链接的装备详情无法解析，请确认是角色详情页") from error
    if not isinstance(desc, dict):
        raise HTTPException(422, "该链接没有返回角色装备详情，请确认链接未过期")
    return equip, desc, _souls(desc)


def _role(equip: dict, desc: dict) -> dict:
    for key in ("role", "player", "roleInfo", "role_info", "equip_role"):
        value = desc.get(key) or equip.get(key)
        if isinstance(value, dict):
            return value
    return {}


def _preview(server_id: str, ordersn: str, equip: dict, desc: dict, souls: list[dict]) -> dict:
    role = _role(equip, desc)
    heroes = desc.get("heroes") or desc.get("hero_list") or []
    name = (_text(role.get("nickname") or role.get("name") or role.get("roleName")
                  or equip.get("equip_name") or equip.get("name"), f"藏宝阁角色{ordersn[-6:]}"))
    server = _text(role.get("server_name") or role.get("serverName") or role.get("server")
                   or equip.get("server_name") or equip.get("serverName"), f"服务器 {server_id}")
    price = (equip.get("price") or equip.get("equip_price") or equip.get("price_desc")
             or role.get("price") or "")
    return {
        "name": name,
        "server": server,
        "level": int(_number(role.get("level") or role.get("roleLevel") or equip.get("level"))),
        "price": price,
        "server_id": server_id,
        "ordersn": ordersn,
        "soul_count": len(souls),
        "hero_count": len(heroes) if isinstance(heroes, list) else 0,
        "source": "藏宝阁导出",
    }


@router.post("/precheck")
def precheck(payload: CbgRequest):
    server_id, ordersn = _parse_url(payload.url)
    equip, desc, souls = _fetch(payload.url, payload.cookie)
    preview = _preview(server_id, ordersn, equip, desc, souls)
    return {"ok": True, "preview": preview,
            "available_keys": sorted(desc)[:40],
            "notice": "预检不会写入数据；确认导入后才会新增或更新该角色档案。"}


@router.post("/import")
def import_listing(request: Request, payload: CbgImportRequest):
    server_id, ordersn = _parse_url(payload.url)
    equip, desc, souls = _fetch(payload.url, payload.cookie)
    preview = _preview(server_id, ordersn, equip, desc, souls)
    if not souls and not preview["hero_count"]:
        raise HTTPException(422, "该链接没有可导入的御魂或式神数据")
    role = _role(equip, desc)
    captured = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    character = {
        "id": _text(role.get("roleid") or role.get("roleId") or role.get("id"), ordersn),
        "name": preview["name"],
        "server": preview["server"],
        "platform": _text(role.get("platform") or role.get("platformName")),
        "source": "藏宝阁导出",
        "last_update": timestamp(),
        "source_captured_at": captured,
        "source_domains": ["souls", "shikigami_stats"] if preview["hero_count"] else ["souls"],
    }
    data: dict[str, Any] = {"character": character, "souls": souls,
                            "soul_stats": soul_counts(souls)}
    if preview["hero_count"]:
        data["shikigami_stats"] = {"total": preview["hero_count"]}
    try:
        snapshot = Snapshot.model_validate(data)
    except Exception as error:  # noqa: BLE001 - surfaced as user-facing validation error
        raise HTTPException(422, f"藏宝阁数据字段不完整：{error}") from error
    groups = payload.groups or ["御魂", "式神与契灵"]
    result = save_snapshots(request.app.state.store, [snapshot], groups, "藏宝阁导出", captured)
    return {**result, "preview": preview}


@router.get("/goods")
def goods(request: Request, sort: str = "price", limit: int = 20):
    rows = request.app.state.store.read("cbg_goods", [])
    reverse = sort != "rank"
    return {"items": sorted(rows, key=lambda row: row.get(sort, 0), reverse=reverse)[:max(1, min(limit, 100))]}


@router.get("/goods/{item_id}")
def good(request: Request, item_id: str):
    row = next((item for item in request.app.state.store.read("cbg_goods", []) if str(item.get("id")) == item_id), None)
    if row is None:
        raise HTTPException(404, "找不到该藏宝阁条目")
    return row
