# -*- coding: utf-8 -*-
"""阴阳代复刻引擎入口。

握手协议（Rust 侧解析，stdout 一行 JSON）::

    {"ready": true, "port": 52341, "token": "...", "version": "1.0.0"}

用法::

    python -m yinyangdai_engine --port 0 --token XXX --data-dir C:\\...\\yinyangdai-data
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

import uvicorn

from . import __version__
from .app import create_app
from .seed import seed
from .storage import init_store


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="yinyangdai_engine")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=0, help="0 = OS 分配随机端口")
    p.add_argument("--token", default="", help="REST 鉴权令牌（Rust 注入）")
    p.add_argument("--data-dir", default="", help="模拟存储目录")
    return p.parse_args(argv)


def _default_data_dir() -> Path:
    base = Path.home() / "AppData" / "Local"
    if not base.exists():  # 非 Windows 兜底
        base = Path.home() / ".local" / "share"
    return base / "com.yinyangdai.clone"


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    data_dir = Path(args.data_dir) if args.data_dir else _default_data_dir()

    import os
    os.environ["YINYANGDAI_ENGINE_TOKEN"] = args.token

    store = init_store(data_dir)
    seed(store)

    app = create_app(store)

    should_exit = threading.Event()
    app.state.should_exit = should_exit

    config = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning", access_log=False)
    with config.bind_socket() as listener:
        port = listener.getsockname()[1]
        server = uvicorn.Server(config)
        runner = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, name="uvicorn", daemon=True)
        runner.start()
        try:
            while runner.is_alive() and not server.started:
                time.sleep(0.01)
            if not server.started:
                return 1
            print(json.dumps({"ready": True, "port": port, "token": args.token, "version": __version__}),
                  file=sys.stdout, flush=True)
            while runner.is_alive():
                if should_exit.wait(0.25):
                    return 0
            return 1
        except KeyboardInterrupt:
            return 0
        finally:
            server.should_exit = True
            runner.join(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
