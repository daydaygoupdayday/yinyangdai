"""Verify that the PingAnZhi proxy forwards frontend query parameters upstream."""
from __future__ import annotations

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from yinyangdai_engine.app import create_app
from yinyangdai_engine.routers import pinganzhi
from yinyangdai_engine.storage import MockStore


def main() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def fake_cached(base: str, path: str, params: dict | None = None, ttl: int = 120):
        calls.append((base, path, params))
        return {"ok": True}

    with TemporaryDirectory(prefix="yinyangdai-pinganzhi-") as data_dir:
        os.environ.pop("YINYANGDAI_ENGINE_TOKEN", None)
        app = create_app(MockStore(Path(data_dir)))
        with patch.object(pinganzhi, "_cached_json", fake_cached):
            client = TestClient(app)

            response = client.get("/pinganzhi/leaderboards/boards/panel-0",
                                  params={"offset": 10, "serverId": "10001"})
            assert response.status_code == 200, response.text
            assert calls[-1][1].endswith("/boards/panel-0"), calls[-1]
            assert calls[-1][2] == {"offset": 10, "serverId": "10001"}, calls[-1]

            response = client.get("/pinganzhi/leaderboards/boards/panel-0",
                                  params={"offset": 0})
            assert response.status_code == 200, response.text
            assert calls[-1][2] == {"offset": 0}, calls[-1]

            response = client.get("/pinganzhi/scrolls/servers/10001",
                                  params={"period": "issue-85-hero-612"})
            assert response.status_code == 200, response.text
            assert calls[-1][2] == {"period": "issue-85-hero-612"}, calls[-1]

    print("OK: leaderboard serverId and scroll period forwarding")


if __name__ == "__main__":
    main()
