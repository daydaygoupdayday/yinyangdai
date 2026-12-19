# -*- coding: utf-8 -*-
"""阴阳代复刻引擎 HTTP 服务。

- 令牌鉴权中间件（X-Engine-Token），与 Rust 侧 proxy 协议一致。
- 各业务域 REST 路由，数据来自 MockStore（模拟存储）。
- /health 供 Rust 握手后确认就绪；/shutdown 供优雅停止。
"""
from __future__ import annotations

import os
from hmac import compare_digest
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import __version__
from .local_capture import source_directory
from .storage import MockStore

def create_app(store: MockStore) -> FastAPI:
    app = FastAPI(title="阴阳代复刻引擎", version=__version__)
    app.state.store = store
    if not os.environ.get("YINYANGDAI_LOCAL_SOURCE_DIR"):
        source_directory(store.data_dir).mkdir(exist_ok=True)
    token = os.environ.get("YINYANGDAI_ENGINE_TOKEN", "")

    # ---------------------------------------------------------- 鉴权中间件 ----
    @app.middleware("http")
    async def auth(request: Request, call_next):
        path = request.url.path
        # 握手/健康检查放行，便于 Rust 探测
        if path in ("/health", "/"):
            return await call_next(request)
        # 只读图标/头像资源由 WebView 的 <img> 直接加载，无法携带令牌头。
        if path.startswith(("/catalog/assets/", "/catalog/collection-images/")):
            return await call_next(request)
        if token:
            given = request.headers.get("X-Engine-Token", "")
            if not compare_digest(given.encode(), token.encode()):
                return JSONResponse({"detail": "invalid token"}, status_code=401)
        return await call_next(request)

    # -------------------------------------------------------------- 基础 ----
    @app.get("/")
    def root() -> dict[str, Any]:
        return {"app": "阴阳代复刻引擎", "version": __version__, "ready": True}

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "seeded": store.is_seeded(),
                "data_dir": str(store.data_dir)}

    @app.post("/shutdown")
    def shutdown(request: Request):
        ev = getattr(request.app.state, "should_exit", None)
        if ev is not None:
            ev.set()
        else:  # 兜底（独立跑 uvicorn 调试时）
            import threading
            threading.Thread(target=_graceful_exit, daemon=True).start()
        return {"ok": True}

    # -------------------------------------------------------------- 路由 ----
    # 藏宝阁功能已注释禁用
    # from .routers import (analysis, assets, cbg, catalog, characters, guild, pinganzhi, profile,
    #                       souls, tasks, tools)
    from .routers import (analysis, assets, catalog, characters, guild, pinganzhi, profile,
                          souls, tasks, tools)

    app.include_router(characters.router, prefix="/characters", tags=["角色"])
    app.include_router(souls.router, prefix="/souls", tags=["御魂"])
    app.include_router(analysis.router, prefix="/analysis", tags=["分析"])
    app.include_router(assets.router, prefix="/assets", tags=["资产"])
    app.include_router(guild.router, prefix="/guild", tags=["寮"])
    app.include_router(tasks.router, prefix="/tasks", tags=["任务"])
    # 藏宝阁路由已注释禁用
    # app.include_router(cbg.router, prefix="/cbg", tags=["藏宝阁"])
    app.include_router(tools.router, prefix="/tools", tags=["小工具"])
    app.include_router(catalog.router, prefix="/catalog", tags=["图鉴"])
    app.include_router(profile.router, prefix="/profile", tags=["档案"])
    app.include_router(pinganzhi.router, prefix="/pinganzhi", tags=["公开数据"])

    return app


def _graceful_exit() -> None:
    import time
    time.sleep(0.3)
    os._exit(0)
