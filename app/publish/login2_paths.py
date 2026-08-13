# -*- coding: utf-8 -*-
"""login2 / Antigravity 경로 해석.

antigravity\\blogauto\\login2 가 비어 있어도
프로젝트 루트 naver_module.py · tistory_module.py 로 글쓰기 가능.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from app.paths import PROJECT_ROOT

DEFAULT_LOGIN2 = Path(r"D:\@code\antigravity\blogauto\login2")


def resolve_login2_root(*, need: str = "naver") -> Optional[Path]:
    """need: 'naver' → naver_module.py, 'tistory' → tistory_module.py, 'any' → 둘 중 하나."""
    names = {
        "naver": ("naver_module.py",),
        "tistory": ("tistory_module.py",),
        "any": ("naver_module.py", "tistory_module.py"),
    }.get(need, ("naver_module.py",))

    candidates = []
    env = (os.getenv("LOGIN2_PATH") or "").strip()
    if env:
        candidates.append(Path(env))
    candidates.append(DEFAULT_LOGIN2)
    candidates.append(Path(PROJECT_ROOT))

    seen = set()
    for p in candidates:
        try:
            ap = p.resolve()
        except Exception:
            ap = p
        key = str(ap).lower()
        if key in seen:
            continue
        seen.add(key)
        if not ap.is_dir():
            continue
        if any((ap / n).is_file() for n in names):
            return ap
    return None


def naver_profile_dir(naver_id: str, login2_root: Optional[Path] = None) -> str:
    """NAVER1/2/3 격리 프로필 우선, 없으면 login2 chrome_profiles."""
    nid = (naver_id or "").strip()
    for i in (1, 2, 3):
        if (os.getenv(f"NAVER_ID_{i}") or "").strip() == nid:
            p = Path(PROJECT_ROOT) / f"chrome_user_profile_naver{i}"
            if p.is_dir():
                return str(p)
            p.mkdir(parents=True, exist_ok=True)
            return str(p)
    root = login2_root or resolve_login2_root(need="naver") or Path(PROJECT_ROOT)
    legacy = root / "chrome_profiles" / f"naver_{nid or 'default'}"
    legacy.mkdir(parents=True, exist_ok=True)
    return str(legacy)
