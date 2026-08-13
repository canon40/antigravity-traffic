# -*- coding: utf-8 -*-
"""Orca AI Company (TOKTOKHAN) — 블로그 웹(:3000) + admin(:3001) 브릿지.

https://github.com/TOKTOKHAN-DEV/orca-ai-company
블로그는 Next.js 프로그램(web+admin+blog-writer 에이전트).
AUTO BLOG 네이버 발행과 병행 가능(별도 프로세스).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ORCA = Path(os.environ.get("ORCA_AI_COMPANY_ROOT") or r"D:\@code\orca-ai-company")
META = ROOT / "data" / "orca_ai_company.json"


def _which(cmd: str) -> str | None:
    return shutil.which(cmd)


def _bash() -> str | None:
    for p in (
        r"C:\Program Files\Git\bin\bash.exe",
        r"C:\Program Files (x86)\Git\bin\bash.exe",
        _which("bash"),
    ):
        if p and Path(p).is_file():
            return p
    return None


def _pnpm() -> str | None:
    return _which("pnpm") or _which("pnpm.cmd")


def check_environment() -> dict[str, Any]:
    node = _which("node")
    pnpm = _pnpm()
    git = _which("git")
    bash = _bash()
    claude = _which("claude")
    codex = _which("codex")
    return {
        "repo": str(ORCA) if ORCA.is_dir() else "",
        "readme": (ORCA / "README.md").is_file() if ORCA.is_dir() else False,
        "node": bool(node),
        "pnpm": bool(pnpm),
        "git": bool(git),
        "bash": bash or "",
        "claude": bool(claude),
        "codex": bool(codex),
        "node_modules": (ORCA / "node_modules").is_dir() if ORCA.is_dir() else False,
        "env_file": (ORCA / ".env").is_file() if ORCA.is_dir() else False,
        "ready_minimal": bool(ORCA.is_dir() and node and pnpm and (ORCA / "node_modules").is_dir()),
        "urls": {"web": "http://127.0.0.1:3000", "admin": "http://127.0.0.1:3001"},
    }


def ensure_clone() -> Path:
    if ORCA.is_dir() and (ORCA / "package.json").is_file():
        return ORCA
    ORCA.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        ["git", "clone", "--depth", "1", "https://github.com/TOKTOKHAN-DEV/orca-ai-company.git", str(ORCA)],
    )
    return ORCA


def ensure_env() -> None:
    ensure_clone()
    ex = ORCA / ".env.example"
    env = ORCA / ".env"
    if ex.is_file() and not env.is_file():
        shutil.copy2(ex, env)
    for rel in ("content/posts", "apps/web/public/images/posts", ".orca/state"):
        (ORCA / rel).mkdir(parents=True, exist_ok=True)


def pnpm_install() -> int:
    ensure_env()
    pnpm = _pnpm()
    if not pnpm:
        print("[orca] pnpm 없음 — npm i -g pnpm 또는 corepack prepare pnpm@latest --activate")
        return 2
    return subprocess.call([pnpm, "install"], cwd=str(ORCA))


def start_dev(mode: str = "all") -> dict[str, Any]:
    """pnpm dev / dev:web / dev:admin — 새 콘솔."""
    ensure_env()
    pnpm = _pnpm()
    if not pnpm:
        raise RuntimeError("pnpm required")
    if not (ORCA / "node_modules").is_dir():
        pnpm_install()
    script = {"web": "dev:web", "admin": "dev:admin"}.get(mode, "dev")
    flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
    proc = subprocess.Popen([pnpm, script], cwd=str(ORCA), creationflags=flags)
    info = {
        "pid": proc.pid,
        "cwd": str(ORCA),
        "script": script,
        "web": "http://127.0.0.1:3000",
        "admin": "http://127.0.0.1:3001",
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    META.parent.mkdir(parents=True, exist_ok=True)
    META.write_text(json.dumps({**check_environment(), **info}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return info


def run_blog_writer(task: str, dry_run: bool = False) -> int:
    """pnpm agent blog-writer — Git Bash 필요."""
    ensure_env()
    bash = _bash()
    pnpm = _pnpm()
    if not bash:
        print("[orca] Git Bash 필요 (scripts/run-agent.sh)")
        return 3
    if not pnpm:
        return 2
    q = task.replace('"', '\\"')
    extra = " --dry-run" if dry_run else ""
    cmd = f'cd "{ORCA.as_posix()}" && pnpm agent blog-writer "{q}"{extra}'
    return subprocess.call([bash, "-lc", cmd])


def open_repo() -> None:
    ensure_clone()
    if os.name == "nt":
        os.startfile(str(ORCA))  # type: ignore[attr-defined]


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or sys.argv[1:])
    if not argv or argv[0] in ("status", "check"):
        print(json.dumps(check_environment(), ensure_ascii=False, indent=2))
        return 0 if check_environment().get("ready_minimal") else 2
    cmd = argv[0]
    if cmd == "install":
        ensure_env()
        return pnpm_install()
    if cmd == "dev":
        mode = argv[1] if len(argv) > 1 else "all"
        start_dev(mode)
        return 0
    if cmd == "web":
        start_dev("web")
        return 0
    if cmd == "admin":
        start_dev("admin")
        return 0
    if cmd == "writer":
        task = " ".join(argv[1:]) or "코팅 제품 SEO 블로그 초안 하나"
        return run_blog_writer(task, dry_run="--dry-run" in argv)
    if cmd == "open":
        open_repo()
        return 0
    print("usage: orca_ai_company.py [status|install|dev|web|admin|writer|open]")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
