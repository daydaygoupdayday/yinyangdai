# -*- coding: utf-8 -*-
"""模拟存储层：以 JSON 文件持久化，替代原程序的 SQLite。

设计要点（贴合原程序「本地数据工作台」定位）：
- 单一数据目录（默认 %LOCALAPPDATA%\\com.yinyangdai.clone），可被 --data-dir 覆盖。
- 每个业务域一个 JSON 文件；读取时惰性加载 + 进程内缓存，写入原子替换。
- 提供 seed()：首次运行写入一套贴近原程序的演示数据（角色/御魂/式神/资产/寮/任务）。
"""
from __future__ import annotations

import json
from copy import deepcopy
import os
import threading
import time
from pathlib import Path
from typing import Any


class MockStore:
    """线程安全的 JSON 文件存储。"""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._cache: dict[str, Any] = {}
        self._lock = threading.RLock()

    # ---------- 基础读写 ----------
    def _path(self, key: str) -> Path:
        return self.data_dir / f"{key}.json"

    def read(self, key: str, default: Any = None) -> Any:
        with self._lock:
            if key in self._cache:
                return self._cache[key]
            p = self._path(key)
            if p.exists():
                try:
                    data = json.loads(p.read_text(encoding="utf-8"))
                except (json.JSONDecodeError, OSError):
                    data = default
            else:
                data = default
            self._cache[key] = data
            return data

    def write(self, key: str, value: Any) -> None:
        with self._lock:
            p = self._path(key)
            tmp = p.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
            )
            os.replace(tmp, p)
            self._cache[key] = value

    def edit(self, key: str, default: Any, change, *, write_if_changed: bool = False):
        with self._lock:
            original = self.read(key, default)
            value = deepcopy(original)
            result = change(value)
            if not write_if_changed or value != original:
                self.write(key, value)
            return result

    def update_meta(self, **fields: Any) -> dict:
        with self._lock:
            meta = self.read("meta", {}) or {}
            meta.update(fields)
            meta["updated_at"] = int(time.time())
            self.write("meta", meta)
            return meta

    def is_seeded(self) -> bool:
        return self._path("characters").exists()


# 全局单例，由 __main__ 注入
_store: MockStore | None = None


def init_store(data_dir: Path) -> MockStore:
    global _store
    _store = MockStore(data_dir)
    return _store


def store() -> MockStore:
    if _store is None:
        raise RuntimeError("store 尚未初始化")
    return _store
