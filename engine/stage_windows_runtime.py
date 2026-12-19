"""Stage an isolated Windows Python runtime for the desktop installer."""
from __future__ import annotations

import argparse
import importlib.metadata
import shutil
import sys
from pathlib import Path


DEPENDENCIES = (
    "annotated-doc", "annotated-types", "anyio", "click", "colorama", "fastapi",
    "h11", "idna", "opentelemetry-api", "pydantic", "pydantic-core", "starlette", "typing-extensions",
    "typing-inspection", "uvicorn",
)


def stage(target: Path):
    if sys.platform != "win32" or sys.version_info < (3, 11):
        raise SystemExit("需要 Windows CPython 3.11 或更新版本")
    source = Path(__file__).resolve().parent
    runtime = Path(sys.base_prefix)
    target.mkdir(parents=True, exist_ok=True)
    for item in runtime.iterdir():
        if item.is_file() and (item.suffix.lower() == ".dll" or item.name in {"python.exe", "LICENSE.txt"}):
            shutil.copy2(item, target)
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "site-packages", "ensurepip", "idlelib", "tkinter", "turtledemo", "test")
    for dirname in ("Lib", "DLLs"):
        shutil.copytree(runtime / dirname, target / dirname, dirs_exist_ok=True, ignore=ignore)
    shutil.copytree(source / "src" / "yinyangdai_engine", target / "src" / "yinyangdai_engine",
                    dirs_exist_ok=True, ignore=ignore)
    for dependency in DEPENDENCIES:
        try:
            distribution = importlib.metadata.distribution(dependency)
        except importlib.metadata.PackageNotFoundError:
            if dependency in {"opentelemetry-api", "colorama", "annotated-doc"}:
                continue
            raise
        for relative in distribution.files or ():
            if ".." in relative.parts or relative.suffix == ".pyc":
                continue
            origin = Path(distribution.locate_file(relative))
            if origin.is_file():
                destination = target / "site-packages" / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(origin, destination)
    dll_version = f"{sys.version_info.major}{sys.version_info.minor}"
    paths = ".\nDLLs\nLib\nsite-packages\nsrc\n"
    (target / f"python{dll_version}._pth").write_text(paths, encoding="ascii")
    (target / "python._pth").write_text(paths, encoding="ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("target", type=Path)
    stage(parser.parse_args().target)
