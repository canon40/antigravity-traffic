# -*- coding: utf-8 -*-
"""Paperclip Zero Human Trading Firm — AUTO BLOG 런처 브릿지."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = Path(r"D:\@code\paperclip-zero-human-trading-firm")
PROMPT = REPO / "prompts" / "windows.md"
META = ROOT / "data" / "paperclip_trading_firm.json"


def _which(cmd: str) -> str | None:
    return shutil.which(cmd)


def check_env() -> dict:
    node = _which("node")
    git = _which("git")
    claude = _which("claude")
    key = (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
    key_ok = key.startswith("sk-ant") and len(key) > 20
    return {
        "win32": sys.platform == "win32",
        "node": bool(node),
        "git": bool(git),
        "claude_cli": bool(claude),
        "anthropic_key": key_ok,
        "prompt": PROMPT.is_file(),
        "repo": str(REPO) if REPO.is_dir() else "",
        "ready": bool(node and git and PROMPT.is_file() and (key_ok or claude)),
    }


def extract_prompt_body(text: str) -> str:
    """첫 --- 아래부터 Claude Code에 붙여넣을 본문."""
    if "\n---\n" in text:
        return text.split("\n---\n", 1)[1].strip() + "\n"
    if text.startswith("---\n"):
        return text.split("\n", 1)[-1].strip() + "\n"
    return text


def copy_prompt_to_clipboard() -> str:
    raw = PROMPT.read_text(encoding="utf-8")
    body = extract_prompt_body(raw)
    # PowerShell Set-Clipboard (UTF-8)
    ps = (
        "$t = Get-Content -LiteralPath $env:PROMPT_PATH -Raw -Encoding UTF8; "
        "if ($t -match '(?s)\\r?\\n---\\r?\\n(.*)') { $body = $Matches[1].Trim() + \"`n\" } else { $body = $t }; "
        "Set-Clipboard -Value $body; Write-Output ('chars=' + $body.Length)"
    )
    env = os.environ.copy()
    env["PROMPT_PATH"] = str(PROMPT)
    r = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps],
        capture_output=True,
        text=True,
        env=env,
        encoding="utf-8",
        errors="replace",
    )
    if r.returncode != 0:
        raise RuntimeError(r.stderr or r.stdout or "clipboard failed")
    return (r.stdout or "").strip()


def open_prompt_notepad() -> None:
    subprocess.Popen(["notepad", str(PROMPT)], shell=False)


def try_open_claude() -> bool:
    claude = _which("claude")
    if not claude:
        return False
    try:
        subprocess.Popen([claude], cwd=str(REPO), shell=False)
        return True
    except Exception:
        return False


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or sys.argv[1:])
    env = check_env()
    print(json.dumps(env, ensure_ascii=False, indent=2))
    if not env["prompt"]:
        print("[ERR] prompts/windows.md 없음 — 저장소를 클론하세요.")
        return 1
    if "check" in argv:
        return 0 if env["ready"] else 2

    META.parent.mkdir(parents=True, exist_ok=True)
    META.write_text(
        json.dumps(
            {
                "repo": "https://github.com/jackson-video-resources/paperclip-zero-human-trading-firm",
                "local": str(REPO),
                "prompt": str(PROMPT),
                "env": env,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    open_prompt_notepad()
    info = copy_prompt_to_clipboard()
    print(f"[OK] Windows 온보딩 프롬프트 클립보드 복사 ({info})")
    print("→ Claude Code에 Ctrl+V 후 Enter")
    if try_open_claude():
        print("[OK] Claude Code CLI 실행")
    else:
        print("[안내] claude CLI 없으면 Cursor/Claude Code 창에 직접 붙여넣기")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
