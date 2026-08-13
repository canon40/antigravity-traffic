# -*- coding: utf-8 -*-
"""Buzz (block/buzz) — Slack-like + Claude/Hermes ACP 브릿지.

https://github.com/block/buzz
영상 가이드: Jack Dorsey's BUZZ (Open Source Slack + Hermes + Claude Code)

경로 A) Docker + Hermit/just
경로 B) Non-Docker: Postgres+Redis+MinIO + cargo build --release
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BUZZ = Path(os.environ.get("BUZZ_ROOT") or r"D:\@code\buzz")
META = ROOT / "data" / "buzz.json"
GUIDE = ROOT / ".agents" / "workflows" / "buzz.md"


def _out(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        sys.stdout.buffer.write((text + "\n").encode("utf-8", errors="replace"))
        sys.stdout.buffer.flush()


def _json_out(obj: Any) -> None:
    _out(json.dumps(obj, ensure_ascii=False, indent=2))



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


def _release_bins() -> dict[str, bool]:
    rel = BUZZ / "target" / "release"
    names = ("buzz-relay", "buzz", "buzz-admin", "buzz-acp")
    out: dict[str, bool] = {}
    for n in names:
        out[n] = (rel / n).is_file() or (rel / f"{n}.exe").is_file() or bool(_which(n))
    return out


def check_environment() -> dict[str, Any]:
    bins = _release_bins() if BUZZ.is_dir() else {}
    rust = bool(_which("rustc") and _which("cargo"))
    docker = bool(_which("docker"))
    return {
        "repo": str(BUZZ) if BUZZ.is_dir() else "",
        "readme": (BUZZ / "README.md").is_file() if BUZZ.is_dir() else False,
        "docker": docker,
        "just": bool(_which("just")),
        "rust_cargo": rust,
        "postgres_cli": bool(_which("psql")),
        "redis_cli": bool(_which("redis-cli") or _which("redis-server")),
        "hermit_activate": (BUZZ / "bin" / "activate-hermit").is_file() if BUZZ.is_dir() else False,
        "bash": _bash() or "",
        "node": bool(_which("node")),
        "pnpm": bool(_which("pnpm") or _which("pnpm.cmd")),
        "compose": (BUZZ / "docker-compose.yml").is_file() if BUZZ.is_dir() else False,
        "env_file": (BUZZ / ".env").is_file() if BUZZ.is_dir() else False,
        "release_bins": bins,
        "path_ready": {
            "docker_path": docker,
            "nondocker_path": rust and bool(_which("psql")),  # redis/minio는 수동 확인
        },
        "ports": {
            "relay": "0.0.0.0:3000",
            "ws": "ws://localhost:3000",
            "health_hint": ["http://localhost:8080/_readiness", "http://localhost:9090/health"],
            "conflict": "Orca AI Company web also uses :3000 - do not run both",
        },
        "github": "https://github.com/block/buzz",
        "workflow": str(GUIDE),
        "stack": ["buzz-relay", "PostgreSQL", "Redis", "MinIO", "Desktop/CLI", "buzz-acp"],
        "agents": ["Claude Code (ACP)", "Hermes", "Goose"],
        "note_ko": (
            "A) Docker+just setup/dev  B) cargo build --release + Postgres/Redis/MinIO. "
            "detail: .agents/workflows/buzz.md"
        ),
    }


def ensure_clone() -> Path:
    if BUZZ.is_dir() and (BUZZ / "README.md").is_file():
        return BUZZ
    BUZZ.parent.mkdir(parents=True, exist_ok=True)
    subprocess.check_call(
        ["git", "clone", "--depth", "1", "https://github.com/block/buzz.git", str(BUZZ)],
    )
    return BUZZ


def ensure_env() -> None:
    ensure_clone()
    ex, env = BUZZ / ".env.example", BUZZ / ".env"
    if ex.is_file() and not env.is_file():
        shutil.copy2(ex, env)


def _save_meta(extra: dict | None = None) -> dict:
    data = check_environment()
    if extra:
        data.update(extra)
    META.parent.mkdir(parents=True, exist_ok=True)
    META.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def print_guide() -> int:
    ensure_clone()
    text = GUIDE.read_text(encoding="utf-8") if GUIDE.is_file() else ""
    # 콘솔용 짧은 요약
    summary = f"""
=== Buzz quick guide (YouTube summary) ===
Repo: {BUZZ}
GitHub: https://github.com/block/buzz  (Apache 2.0)

[Architecture] Desktop/CLI/ACP -> Relay(:3000) -> Postgres + Redis + MinIO

[Path A - Docker]
  cd {BUZZ}
  . ./bin/activate-hermit
  just setup && just build && just dev

[Path B - Non-Docker]
  1) Install Postgres/Redis/MinIO + Rust
  2) cargo build --release
  3) buzz-admin keygen -> .env (DATABASE_URL, REDIS_URL, BUZZ_BIND_ADDR, BUZZ_RELAY_PRIVATE_KEY)
  4) buzz-relay
  5) curl health -> buzz channels list / messages send
  6) buzz-acp for Claude/Hermes agents

[Note] Orca blog web also uses :3000 - do not run both
Full doc: {GUIDE}
"""
    _out(summary.strip())
    if text:
        _out("\n--- workflow excerpt ---\n")
        _out("\n".join(text.splitlines()[:40]))
    _save_meta({"guide_shown_at": time.strftime("%Y-%m-%d %H:%M:%S")})
    return 0


def open_docs() -> None:
    ensure_clone()
    webbrowser.open("https://github.com/block/buzz")
    if GUIDE.is_file():
        if os.name == "nt":
            os.startfile(str(GUIDE))  # type: ignore[attr-defined]
    if os.name == "nt":
        os.startfile(str(BUZZ))  # type: ignore[attr-defined]


def try_cargo_release() -> int:
    """Non-Docker: cargo build --release (Postgres 등은 사용자가 준비)."""
    ensure_env()
    if not _which("cargo"):
        print("[buzz] Rust/cargo 없음 — https://rustup.rs 또는 Docker 경로(A) 사용")
        print_guide()
        return 2
    bash = _bash()
    flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
    # Windows: cargo directly
    print("[buzz] cargo build --release (수 분 소요)…")
    return subprocess.call(
        ["cargo", "build", "--release"],
        cwd=str(BUZZ),
    )


def try_setup() -> int:
    """just setup — docker/hermit 필요. 없으면 Non-Docker 안내."""
    ensure_env()
    env = _save_meta()
    if not env["docker"]:
        print("[buzz] Docker Desktop 미설치")
        if env["rust_cargo"]:
            print("[buzz] Rust 감지 → Non-Docker: python -m app.buzz_bridge build")
        else:
            print("[buzz] https://docs.docker.com/get-docker/ 또는 https://rustup.rs")
        print_guide()
        return 2
    bash = _bash()
    if not bash:
        print("[buzz] Git Bash 필요")
        return 3
    cmd = (
        f'cd "{BUZZ.as_posix()}" && '
        f'[ -f ./bin/activate-hermit ] && . ./bin/activate-hermit; '
        f'just setup && just build'
    )
    return subprocess.call([bash, "-lc", cmd])


def try_dev() -> int:
    ensure_env()
    env = check_environment()
    if env["docker"]:
        bash = _bash()
        if not bash:
            return 3
        flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        cmd = (
            f'cd "{BUZZ.as_posix()}" && '
            f'[ -f ./bin/activate-hermit ] && . ./bin/activate-hermit; '
            f'just dev'
        )
        subprocess.Popen([bash, "-lc", cmd], creationflags=flags)
        print(json.dumps({"started": "just dev", "relay": "ws://localhost:3000"}, ensure_ascii=False, indent=2))
        return 0
    # Non-docker: try release buzz-relay
    relay = BUZZ / "target" / "release" / ("buzz-relay.exe" if os.name == "nt" else "buzz-relay")
    if relay.is_file():
        flags = subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0
        subprocess.Popen([str(relay)], cwd=str(BUZZ), creationflags=flags)
        print(json.dumps({"started": str(relay), "hint": "health curl localhost:8080/_readiness"}, ensure_ascii=False, indent=2))
        return 0
    print("[buzz] Docker 없거나 release 바이너리 없음 — guide / setup / build 참고")
    print_guide()
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or sys.argv[1:])
    if not argv or argv[0] in ("status", "check"):
        _json_out(check_environment())
        return 0
    cmd = argv[0]
    if cmd in ("guide", "help", "youtube"):
        return print_guide()
    if cmd == "open":
        open_docs()
        return 0
    if cmd == "setup":
        return try_setup()
    if cmd == "build":
        return try_cargo_release()
    if cmd == "dev":
        return try_dev()
    _out("usage: buzz_bridge.py [status|guide|open|setup|build|dev]")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
