# -*- coding: utf-8 -*-
"""SEO 허브 Windows EXE·설치파일 빌드."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP = "PermacoatSEOHub"
SETUP = "PermacoatSEOHub_Setup"


def _py() -> str:
    venv = ROOT / ".venv" / "Scripts" / "python.exe"
    return str(venv) if venv.is_file() else sys.executable


def _run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(ROOT))


def _stage_javis() -> Path | None:
    src = ROOT / "javis"
    if not src.is_dir():
        return None
    dest = BUILD / "javis_pack"
    if dest.exists():
        shutil.rmtree(dest, ignore_errors=True)

    def _ignore(_directory: str, names: list[str]) -> set[str]:
        skip = {".git", "__pycache__", ".venv", "node_modules", ".pytest_cache"}
        return {n for n in names if n in skip or n.endswith(".pyc")}

    shutil.copytree(src, dest, ignore=_ignore)
    return dest


def main() -> int:
    py = _py()
    _run([py, "-m", "pip", "install", "pyinstaller>=6.0", "-q"])
    BUILD.mkdir(parents=True, exist_ok=True)

    for folder in (DIST / APP, BUILD / APP, DIST / SETUP):
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)

    sep = ";" if os.name == "nt" else ":"
    add_data = [
        f"--add-data=templates{sep}templates",
        f"--add-data=static{sep}static",
        f"--add-data=data{sep}data",
        f"--add-data=vercel_traffic{sep}vercel_traffic",
        f"--add-data=config.defaults.json{sep}.",
        f"--add-data=products.json{sep}.",
        f"--add-data=.env.example{sep}.",
    ]
    staged = _stage_javis()
    if staged is not None:
        add_data.append(f"--add-data={staged}{sep}javis")

    cmd = [
        py, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name", APP,
        "--console",
        "--paths", str(ROOT),
        "--hidden-import", "flask",
        "--hidden-import", "dotenv",
        "--hidden-import", "bs4",
        "--hidden-import", "httpx",
        "--hidden-import", "requests",
        "--exclude-module", "playwright",
        "--exclude-module", "gunicorn",
        "--collect-submodules", "flask",
        *add_data,
        str(ROOT / "hub_desktop.py"),
    ]
    _run(cmd)

    app_dir = DIST / APP
    exe = app_dir / f"{APP}.exe"
    if not exe.is_file():
        print("EXE 생성 실패")
        return 1

    zip_path = BUILD / "hub_payload.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in app_dir.rglob("*"):
            if path.is_file():
                zf.write(path, path.relative_to(app_dir).as_posix())

    _run([
        py, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--name", SETUP,
        "--console",
        f"--add-data={zip_path}{sep}.",
        str(ROOT / "installer" / "setup_hub.py"),
    ])

    setup_exe = DIST / f"{SETUP}.exe"
    korean = DIST / "PermacoatSEOHub_설치.exe"
    if setup_exe.is_file():
        shutil.copy2(setup_exe, korean)

    print()
    print("=" * 56)
    print(f"  포터블: {exe}")
    print(f"  설치파일: {korean if korean.is_file() else setup_exe}")
    print("  다른 PC: 설치파일 실행 → 바로가기 생성 → 허브 자동 시작")
    print("=" * 56)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
