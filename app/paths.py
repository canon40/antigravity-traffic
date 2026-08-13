# -*- coding: utf-8 -*-
"""프로젝트 루트 경로 — app/* 하위 패키지에서 공통 사용."""
from __future__ import annotations

import os
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = APP_DIR.parent
ROOT = str(PROJECT_ROOT)  # 하위호환 str

# 숏폼 저장·YouTube 업로드 단일 폴더 (기본 D:\쇼츠영상)
DEFAULT_SHORTS_VIDEO_DIR = Path(r"D:\쇼츠영상")


def shorts_video_dir() -> Path:
    """모든 숏폼 mp4 저장/업로드 소스. SHORTS_VIDEO_DIR 로 덮어쓸 수 있다."""
    raw = (os.getenv("SHORTS_VIDEO_DIR") or "").strip()
    p = Path(raw) if raw else DEFAULT_SHORTS_VIDEO_DIR
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    return p
