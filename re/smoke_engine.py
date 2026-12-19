"""Exercise the real HTTP engine in an isolated directory, including restart and backup."""
from __future__ import annotations

from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
TOKEN = "local-smoke-token"


@contextmanager
def engine(data_dir: str):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    executable = os.environ.get("YINYANGDAI_SMOKE_PYTHON", sys.executable)
    run_source = "import sys; sys.path.insert(0, sys.argv.pop(1)); from yinyangdai_engine.__main__ import main; sys.exit(main())"
    with subprocess.Popen([executable, "-B", "-c", run_source, str(ROOT / "engine" / "src"), "--port", "0", "--token", TOKEN,
                           "--data-dir", data_dir], env=env, stdout=subprocess.PIPE, text=True) as process:
        ready = json.loads(process.stdout.readline())
        assert ready["ready"] and ready["port"]

        def request(path, *, method="GET", body=None, token=TOKEN, status=200):
            url = f"http://127.0.0.1:{ready['port']}{path}"
            headers = {"X-Engine-Token": token, "Content-Type": "application/json"}
            payload = json.dumps(body).encode() if body is not None else None
            try:
                with urlopen(Request(url, payload, headers, method=method), timeout=10) as response:
                    assert response.status == status, (path, response.status, status)
                    return json.load(response)
            except HTTPError as error:
                assert error.code == status, (path, error.code, error.read().decode())
                return json.load(error)

        try:
            yield request
        finally:
            if process.poll() is None:
                try:
                    request("/shutdown", method="POST")
                    process.wait(timeout=10)
                finally:
                    if process.poll() is None:
                        process.kill()


def snapshot(cid: str, speed: int, gold: int):
    return {
        "character": {"id": cid, "name": f"测试角色 {cid}"},
        "souls": [
            {"id": "s2", "set": "破势", "slot": 2, "level": 15, "star": 6,
             "main_attr": "速度", "main_value": 50, "sub_attrs": [["速度", speed, ""]], "score": gold},
            {"id": "s4", "set": "破势", "slot": 4, "level": 0, "star": 6, "main_attr": "攻击加成"},
        ],
        "assets": {"gold": gold},
        "appearance": {"avatar_frames": gold},
        "barrier_cards": [{"id": "one", "name": f"{cid} 的结界卡"}],
        "guild": {"name": f"{cid} 的寮", "roster": [{"name": "一号成员"}]},
        "shikigami_stats": {"total": gold},
        "shikigami_collected": {"SSR": ["玉藻前"]},
        "fragments": [{"shikigami": "玉藻前", "rarity": "SSR", "have": speed, "need": 50}],
        "tasks_daily": [{"no": "01", "title": "签到"}, {"no": "02", "title": "结界"}],
    }


def main():
    with TemporaryDirectory(prefix="yinyangdai-smoke-") as data_dir:
        with engine(data_dir) as req:
            assert req("/health")["ok"]
            assert req("/characters")[0]["demo"]
            req("/characters", token="invalid", status=401)
            req("/shutdown", token="invalid", method="POST", status=401)
            assert "character" in req("/characters/import-schema")["properties"]
            result = req("/characters/snapshots/import", method="POST", body={"data": {"snapshots": [snapshot("a", 17, 42), snapshot("b", 2, 11)]}})
            assert result["added"] == 2
            assert req("/assets/core?char_id=a")["gold"] == 42
            assert req("/assets/core?char_id=b")["gold"] == 11
            assert req("/assets/appearance?char_id=a")["avatar_frames"] == 42
            assert req("/assets/barrier-cards?char_id=b")["items"][0]["name"] == "b 的结界卡"
            assert req("/guild/roster?char_id=a&q=missing")["total"] == 0
            assert req("/analysis/shikigami?char_id=b")["stats"]["rarity_counts"]["SSR"] == [1, 1]
            assert req("/assets/fragments?char_id=b")["items"][0]["have"] == 2
            overview = req("/assets/fragments/overview")["items"][0]
            assert (overview["have"], len(overview["accounts"])) == (19, 2)
            assert req("/souls/stats?char_id=a") == {"total": 2, "shown": 2, "six_star": 2, "enhanced15": 1, "baby": 1}
            assert req("/souls/inventory?char_id=b&baby_only=true")["total"] == 1
            panel = req("/souls/speed-panel?char_id=a&base_speed=100&target=180")
            assert (panel["speed"], panel["gap"], len(panel["loadout"])) == (167, 13, 2)
            assert req("/souls/pve-panel?char_id=b")["items"][0]["slots"] == [2]
            standard = req("/souls/score-standards")["standards"][0]["id"]
            req("/souls/score-standards/activate", method="POST", body={"id": standard})
            scored = req("/souls/inventory?char_id=a")["items"]
            assert all("recommendation" in row for row in scored)
            compare = req("/analysis/compare", method="POST", body={"char_ids": ["b", "a", "b"], "standard": "speed"})
            assert [row["avg_score"] for row in compare["items"]] == [1, 8.5]
            assert req("/analysis/preview?char_id=b")["cards"][0]["value"] == 2
            req("/tasks/toggle?char_id=a", method="POST", body={"scope": "daily", "no": "01", "done": True})
            assert req("/tasks/daily?char_id=a")["items"][0]["done"]
            assert not req("/tasks/daily?char_id=b")["items"][0]["done"]
            req("/characters/b/toggle?enabled=false", method="PATCH")
            assert req("/characters/b")["enabled"] is False
            assert req("/assets/fragments/overview")["items"][0]["have"] == 17
            assert req("/tools/catalog?q=%E7%8E%89%E8%97%BB")["items"][0]["name"] == "玉藻前"
            invalid = {"character": {"id": "bad", "name": "无效"}, "souls": [{"slot": 7}]}
            req("/characters/snapshots/import", method="POST", body={"data": [snapshot("a", 1, 9), invalid]}, status=422)
            assert req("/assets/core?char_id=a")["gold"] == 42
            req("/characters/snapshots/import", method="POST", body={"data": snapshot("a", 1, 80), "groups": ["道具与外观"]})
            assert req("/assets/core?char_id=a")["gold"] == 80
            assert req("/souls/fastest?char_id=a")["items"][0]["speed"] == 17
            assert req("/tasks/daily?char_id=a")["items"][0]["done"]
            req("/characters/import", method="POST", body={"id": 10001, "name": "只有档案"})
            assert req("/souls/inventory?char_id=10001")["total"] == 0
            assert req("/guild?char_id=10001") is None
            assert req("/characters/10001")["id"] == "10001"
            backup = req("/characters/snapshots/export")

        with engine(data_dir) as req:
            assert req("/assets/core?char_id=a")["gold"] == 80
            assert req("/tasks/daily?char_id=a")["items"][0]["done"]
            assert not req("/characters/b")["enabled"]

    with TemporaryDirectory(prefix="yinyangdai-restore-") as data_dir:
        with engine(data_dir) as req:
            req("/characters/snapshots/import", method="POST", body={"data": backup})
            assert req("/souls/fastest?char_id=a")["items"][0]["speed"] == 17
            assert req("/tasks/daily?char_id=a")["items"][0]["done"]
            assert req("/characters")[0]["demo"]
    print("OK: import, isolation, analysis, task persistence, auth, backup and restore")


if __name__ == "__main__":
    main()
