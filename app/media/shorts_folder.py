# -*- coding: utf-8 -*-
"""숏폼 폴더 계약 — 모든 영상은 SHORTS_VIDEO_DIR(기본 D:\\쇼츠영상)에 두고 올린다."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import List, Optional

from app.paths import PROJECT_ROOT, shorts_video_dir

ROOT = Path(PROJECT_ROOT)
UPLOADED_LOG = ROOT / "data" / "shorts_uploaded.json"


def shorts_dir() -> Path:
    return shorts_video_dir()


def list_mp4s(*, include_subdirs: bool = True) -> List[Path]:
    d = shorts_dir()
    if not d.is_dir():
        return []
    if include_subdirs:
        files = list(d.rglob("*.mp4"))
    else:
        files = list(d.glob("*.mp4"))
    out: List[Path] = []
    for p in files:
        name = p.name.lower()
        if name.endswith(".crdownload") or name.endswith(".tmp"):
            continue
        if p.is_file() and p.stat().st_size > 20_000:
            out.append(p)
    out.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return out


def _load_uploaded() -> dict:
    if not UPLOADED_LOG.is_file():
        return {"items": {}}
    try:
        data = json.loads(UPLOADED_LOG.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"items": {}}
        data.setdefault("items", {})
        return data
    except Exception:
        return {"items": {}}


def _save_uploaded(data: dict) -> None:
    UPLOADED_LOG.parent.mkdir(parents=True, exist_ok=True)
    UPLOADED_LOG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def mark_uploaded(path: str | Path, *, youtube_url: str = "") -> None:
    p = Path(path)
    data = _load_uploaded()
    key = str(p.resolve()) if p.exists() else str(p)
    data["items"][key] = {
        "name": p.name,
        "url": youtube_url or "",
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    data["_latest"] = youtube_url or data.get("_latest") or ""
    data["_latest_file"] = key
    _save_uploaded(data)


def pick_for_upload(*, prefer_unuploaded: bool = True) -> Optional[Path]:
    """업로드할 mp4 하나. 미업로드 우선, 없으면 최신."""
    files = list_mp4s()
    if not files:
        return None
    if prefer_unuploaded:
        done = _load_uploaded().get("items") or {}
        for p in files:
            key = str(p.resolve())
            if key not in done and str(p) not in done:
                return p
    return files[0]


def ensure_in_shorts(src: str | Path, *, name: str = "") -> str:
    """생성 영상을 쇼츠 폴더로 복사(이미 안에 있으면 그대로). 경로 반환."""
    src_p = Path(src or "")
    if not src_p.is_file():
        return ""
    dest_dir = shorts_dir()
    try:
        if src_p.resolve().is_relative_to(dest_dir.resolve()):
            return str(src_p.resolve())
    except Exception:
        try:
            if str(dest_dir.resolve()).lower() in str(src_p.resolve()).lower():
                return str(src_p.resolve())
        except Exception:
            pass
    dest_name = (name or src_p.name).strip() or f"short_{int(time.time())}.mp4"
    if not dest_name.lower().endswith(".mp4"):
        dest_name += ".mp4"
    dest = dest_dir / dest_name
    if dest.exists() and dest.stat().st_size == src_p.stat().st_size:
        return str(dest)
    # 충돌 시 타임스탬프
    if dest.exists():
        dest = dest_dir / f"{dest.stem}_{time.strftime('%H%M%S')}{dest.suffix}"
    shutil.copy2(str(src_p), str(dest))
    return str(dest)


def video_out_path(stem: str) -> Path:
    """새 생성물 저장 경로 (쇼츠 폴더)."""
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (stem or "short"))[:80]
    return shorts_dir() / f"{safe}_{time.strftime('%Y%m%d_%H%M%S')}.mp4"
