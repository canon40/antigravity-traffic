# -*- coding: utf-8 -*-
"""EXE·소스 공통 경로. 쓰기는 %LOCALAPPDATA%\\PermacoatSEOHub, 읽기는 번들."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

APP_NAME = "PermacoatSEOHub"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def resource_root() -> Path:
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def writable_root() -> Path:
    override = (os.environ.get("HUB_HOME") or "").strip()
    if override:
        path = Path(override)
        path.mkdir(parents=True, exist_ok=True)
        return path
    if is_frozen():
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        path = base / APP_NAME
        path.mkdir(parents=True, exist_ok=True)
        return path
    return resource_root()


def install_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return resource_root()


def bootstrap_user_files() -> Path:
    """최초 실행 시 설정 파일을 사용자 폴더로 복사."""
    src = resource_root()
    dst = writable_root()
    os.environ["HUB_HOME"] = str(dst)
    os.chdir(str(dst))
    copies = (
        ".env.example",
        "config.defaults.json",
        "products.json",
    )
    for name in copies:
        s, d = src / name, dst / name
        if s.is_file() and not d.is_file():
            shutil.copy2(s, d)
    env_src = dst / ".env.example"
    env_dst = dst / ".env"
    if env_src.is_file() and not env_dst.is_file():
        shutil.copy2(env_src, env_dst)
    data_src, data_dst = src / "data", dst / "data"
    if data_src.is_dir():
        data_dst.mkdir(parents=True, exist_ok=True)
        for item in data_src.iterdir():
            target = data_dst / item.name
            if item.is_file() and not target.exists():
                shutil.copy2(item, target)
    return dst
