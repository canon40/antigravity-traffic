# -*- coding: utf-8 -*-
"""Antigravity(blogauto/login2) 연동 상태·사전점검."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

from app.paths import PROJECT_ROOT

DEFAULT_LOGIN2 = Path(r"D:\@code\antigravity\blogauto\login2")
DEFAULT_ANTIGRAVITY = Path(r"D:\@code\antigravity\blogauto")


def login2_root() -> Path | None:
    try:
        from app.publish.login2_paths import resolve_login2_root

        return resolve_login2_root(need="naver")
    except Exception:
        env = (os.getenv("LOGIN2_PATH") or "").strip()
        for p in (Path(env) if env else None, DEFAULT_LOGIN2, Path(PROJECT_ROOT)):
            if p is None:
                continue
            if (p / "naver_module.py").exists():
                return p
        return None


def antigravity_root() -> Path | None:
    root = login2_root()
    if root:
        return root.parent if root.name.lower() == "login2" else root
    if DEFAULT_ANTIGRAVITY.exists():
        return DEFAULT_ANTIGRAVITY
    return None


def status() -> Dict[str, Any]:
    root = login2_root()
    ag = antigravity_root()
    use = (os.getenv("USE_LOGIN2_WRITER") or "1").strip() not in ("0", "false", "False", "no")
    tistory = (os.getenv("USE_LOGIN2_TISTORY") or "1").strip() not in ("0", "false", "False", "no")
    accounts = []
    for i in (1, 2, 3):
        nid = (os.getenv(f"NAVER_ID_{i}") or "").strip()
        if nid:
            accounts.append(f"NAVER{i}:{nid[:3]}…")
    return {
        "ready": bool(root) and use,
        "login2_path": str(root) if root else "",
        "antigravity_path": str(ag) if ag else "",
        "use_login2_writer": use,
        "use_login2_tistory": tistory,
        "naver_accounts": accounts,
        "project": str(PROJECT_ROOT),
        "message": (
            f"OK login2={root} · 계정 {len(accounts)}개"
            if root and use
            else "login2 미가용 — LOGIN2_PATH / USE_LOGIN2_WRITER=1 확인"
        ),
    }


def ensure_antigravity_ready() -> Dict[str, Any]:
    """글쓰기 전 호출. 가능하면 .env 기본값을 맞춰 두고 상태 반환."""
    st = status()
    env_path = PROJECT_ROOT / ".env"
    fixes = 0
    try:
        text = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
        lines = []
        changed = False
        if "USE_LOGIN2_WRITER" not in text:
            lines.append("USE_LOGIN2_WRITER=1")
            changed = True
        if "LOGIN2_PATH" not in text:
            root = login2_root()
            if root:
                lines.append(f"LOGIN2_PATH={root}")
                changed = True
            elif DEFAULT_LOGIN2.exists() and (DEFAULT_LOGIN2 / "naver_module.py").exists():
                lines.append(f"LOGIN2_PATH={DEFAULT_LOGIN2}")
                changed = True
            elif (PROJECT_ROOT / "naver_module.py").exists():
                lines.append(f"LOGIN2_PATH={PROJECT_ROOT}")
                changed = True
        if "USE_LOGIN2_TISTORY" not in text:
            lines.append("USE_LOGIN2_TISTORY=1")
            changed = True
        if changed and lines:
            with open(env_path, "a", encoding="utf-8") as f:
                f.write("\n" + "\n".join(lines) + "\n")
            fixes = len(lines)
            try:
                from dotenv import load_dotenv

                load_dotenv(env_path, override=True)
            except Exception:
                pass
            st = status()
    except Exception:
        pass
    st["fixes"] = fixes
    return st
