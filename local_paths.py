# -*- coding: utf-8 -*-
"""타 PC에서도 동작하는 프로젝트·JARVIS 경로 해석."""

from __future__ import annotations

import os
from pathlib import Path

from hub_paths import resource_root, writable_root

_PROJECT_ROOT = resource_root()


def project_root() -> Path:
    return resource_root()


def _is_jarvis_dir(path: Path) -> bool:
    if not path.is_dir():
        return False
    return (path / "integrations").is_dir() or any(path.glob("run_*.bat"))


def resolve_jarvis_root() -> Path:
    """우선순위: JARVIS_ROOT 환경변수 → 번들 javis/ → 형제 ../javis."""
    env = (os.environ.get("JARVIS_ROOT") or "").strip()
    bundled = resource_root() / "javis"
    sibling = writable_root().parent / "javis"
    candidates: list[Path] = []
    if env:
        candidates.append(Path(env))
    candidates.extend([bundled, sibling])
    for cand in candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            continue
        if _is_jarvis_dir(resolved):
            return resolved
    if bundled.is_dir():
        return bundled.resolve()
    return bundled


def apply_jarvis_root_env() -> Path:
    root = resolve_jarvis_root()
    if root.is_dir():
        # 잘못된 JARVIS_ROOT 가 남아 있으면 이후 resolve도 env를 우선해 계속 실패한다.
        os.environ["JARVIS_ROOT"] = str(root)
    return root
