# -*- coding: utf-8 -*-
"""전 에이전트 연결 + 빠른 레이스 허브.

Fable / Hermes / DeepSeek / Qwen / Gemini / Claude / OpenAI 를 프로브하고
짧은 타임아웃 병렬 레이스로 코딩·글쓰기를 처리한다.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
OUT = ROOT / "data" / "fast_agent_hub"
STATUS_FILE = OUT / "ACTIVE_AGENTS.json"

FAST_ENV = {
    "FAST_AGENTS": "1",
    "FAST_MODE": "1",
    "AGENT_RACE": "1",
    "AGENT_RACE_COUNT": "4",
    "AGENT_RACE_TIMEOUT": "90",
    "OLLAMA_CHAT_TIMEOUT": "120",
    "AGENT_FAST_LOCAL": "1",
    "LOCAL_IF_GOOD": "1",
}


def apply_fast_runtime() -> Dict[str, str]:
    """세션 환경만 빠르게 (비밀키 출력 없음)."""
    applied = {}
    for k, v in FAST_ENV.items():
        os.environ[k] = v
        applied[k] = v
    try:
        from app import config as cfg

        if hasattr(cfg, "settings"):
            cfg.settings.AGENT_RACE = True
            cfg.settings.AGENT_RACE_COUNT = 4
            cfg.settings.AGENT_RACE_TIMEOUT = 18
    except Exception:
        pass
    return applied


def _ok_path(p: str) -> bool:
    return bool(p and Path(p).exists())


def probe_agents() -> Dict[str, Any]:
    """연결된 에이전트 목록 (살아있는지)."""
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=True)
    except Exception:
        pass
    apply_fast_runtime()
    ollama_models: List[str] = []
    ollama_up = False
    try:
        r = subprocess.run(
            ["ollama", "list"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
        if r.returncode == 0:
            ollama_up = True
            for line in (r.stdout or "").splitlines()[1:]:
                name = (line.split() or [""])[0].strip()
                if name:
                    ollama_models.append(name)
    except Exception:
        pass

    want_local = (
        "hermes3:latest",
        "gemma4:e2b",
        "hermes-qwen-coder:latest",
        "qwen3:8b",
        "qwen3:4b",
        "deepseek-r1:8b",
        "gemma2:2b",
    )
    local_ready = [m for m in want_local if any(m in x or x.startswith(m.split(":")[0]) for x in ollama_models)]

    try:
        from app.gemini_keys import has_gemini_key

        gemini = has_gemini_key()
    except Exception:
        gemini = bool((os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY_2") or "").strip())
    openai = bool((os.getenv("OPENAI_API_KEY") or "").strip())
    claude = bool((os.getenv("NGHIMMO_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or "").strip())
    fable = _ok_path(str(Path.home() / ".claude" / "fable" / "bin" / "fable.ps1"))
    hermes_dir = _ok_path(str(Path(os.environ.get("LOCALAPPDATA", "")) / "hermes"))
    orca_repo = _ok_path(r"D:\@code\orca-ai-company")

    connected = []
    if gemini:
        connected.append("gemini")
    if openai:
        connected.append("openai")
    if claude:
        connected.append("claude")
    if ollama_up:
        connected.extend([f"ollama:{m}" for m in local_ready[:8]])
    if fable:
        connected.append("fable5")
    if hermes_dir:
        connected.append("hermes-runtime")
    if orca_repo:
        connected.append("orca-ai-company")

    report = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "fast_env": FAST_ENV,
        "ollama_up": ollama_up,
        "ollama_models": ollama_models[:20],
        "local_ready": local_ready,
        "cloud": {"gemini": gemini, "openai": openai, "claude": claude},
        "fable5": fable,
        "hermes_runtime": hermes_dir,
        "orca_ai_company": orca_repo,
        "connected": connected,
        "race_n": int(os.getenv("AGENT_RACE_COUNT") or "4"),
        "race_timeout": int(os.getenv("AGENT_RACE_TIMEOUT") or "18"),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    STATUS_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def _print(msg: str) -> None:
    print(f"[FastHub] {msg}", flush=True)


def fast_generate(prompt: str, *, task: str = "code", min_chars: int = 200) -> Dict[str, Any]:
    """연결된 에이전트 병렬 레이스 — 첫 승자 채택."""
    apply_fast_runtime()
    t0 = time.time()
    from app.llm_router import llm_router

    text = llm_router.generate_text(prompt, task=task, min_chars=min_chars) or ""
    return {
        "ok": len(text.strip()) >= min(80, min_chars // 4),
        "text": text,
        "provider": getattr(llm_router, "active_provider", "") or "",
        "seconds": round(time.time() - t0, 2),
    }


def fast_build_program(goal: str) -> Dict[str, Any]:
    """프로그램/코드 빠르게: 브리프(원격) → 구현 레이스 → 저장."""
    goal = (goal or "").strip()
    if not goal:
        return {"ok": False, "error": "목표가 비어 있습니다"}
    apply_fast_runtime()
    status = probe_agents()
    _print(f"연결 {len(status.get('connected') or [])}개: {', '.join(status.get('connected') or [])}")
    _print(f"레이스 n={status['race_n']} timeout={status['race_timeout']}s")

    brief_prompt = (
        "당신은 소프트웨어 팀장입니다. 한국어로 아주 짧게.\n"
        f"목표: {goal}\n"
        "1) 한 줄 목표\n2) 만들 파일 경로 2~5개\n3) 성공 기준 3개\n코드 블록 금지."
    )
    _print("① 브리프 (병렬 레이스)")
    brief = fast_generate(brief_prompt, task="verify", min_chars=80)

    impl_prompt = (
        "당신은 구현 담당 대리입니다. 목표를 바로 동작하는 코드로 작성하세요.\n"
        "설명은 최소, 완전한 파일 단위 코드를 마크다운 ```언어 블록으로.\n"
        f"목표:\n{goal}\n\n팀장 브리프:\n{(brief.get('text') or '')[:2500]}\n"
    )
    _print("② 구현 (전 에이전트 레이스)")
    impl = fast_generate(impl_prompt, task="code", min_chars=200)

    OUT.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    md = OUT / f"build_{stamp}.md"
    md.write_text(
        f"# Fast Agent Build — {stamp}\n\n"
        f"**목표:** {goal}\n\n"
        f"**연결:** {', '.join(status.get('connected') or [])}\n\n"
        f"## 브리프 ({brief.get('provider')}, {brief.get('seconds')}s)\n\n"
        f"{brief.get('text') or ''}\n\n"
        f"## 구현 ({impl.get('provider')}, {impl.get('seconds')}s)\n\n"
        f"{impl.get('text') or ''}\n",
        encoding="utf-8",
    )
    _print(f"저장: {md}")
    return {
        "ok": bool(impl.get("ok")),
        "path": str(md),
        "brief": brief,
        "impl": impl,
        "connected": status.get("connected") or [],
        "seconds": round((brief.get("seconds") or 0) + (impl.get("seconds") or 0), 2),
    }


def ensure_fable_on() -> str:
    ps1 = Path.home() / ".claude" / "fable" / "bin" / "fable.ps1"
    if not ps1.is_file():
        return "missing"
    try:
        subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(ps1),
                "on",
            ],
            timeout=20,
            capture_output=True,
        )
        return "on"
    except Exception:
        return "error"


def main(argv: List[str] | None = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="Fast Agent Hub — 전 에이전트 연결·빠른 코딩")
    p.add_argument("cmd", nargs="?", default="status", help="status | build | blog | fable")
    p.add_argument("rest", nargs="*", help="목표/주제")
    args = p.parse_args(argv)
    cmd = (args.cmd or "status").lower()
    if cmd == "fable":
        print(json.dumps({"fable": ensure_fable_on()}, ensure_ascii=False))
        return 0
    if cmd == "status":
        r = probe_agents()
        print(json.dumps({k: r[k] for k in ("connected", "ollama_up", "local_ready", "cloud", "race_n", "race_timeout")}, ensure_ascii=False, indent=2))
        return 0 if r.get("connected") else 1
    if cmd == "build":
        goal = " ".join(args.rest).strip() or "AUTO BLOG에 상태 API GET /api/v2/health 추가"
        out = fast_build_program(goal)
        print(json.dumps({"ok": out.get("ok"), "path": out.get("path"), "seconds": out.get("seconds"), "provider": (out.get("impl") or {}).get("provider")}, ensure_ascii=False, indent=2))
        return 0 if out.get("ok") else 1
    if cmd == "blog":
        topic = " ".join(args.rest).strip() or "리빙코트 셀프코팅"
        from app.pipeline.one_click_pipeline import run_one_click_sync

        apply_fast_runtime()
        r = run_one_click_sync(topic, publish=False, upload_video=False)
        print(json.dumps({"ok": r.get("ok"), "path": r.get("package_path"), "sec": r.get("elapsed_sec")}, ensure_ascii=False))
        return 0 if r.get("ok") else 1
    p.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
