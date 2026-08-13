# -*- coding: utf-8 -*-
"""에러 코드 자동 수정 에이전트.

Traceback/SyntaxError/IndentationError 가 나면 해당 .py 를 읽고
1) 결정적 패치(탭→스페이스, 알려진 Chrome/글쓰기 버그)
2) Hermes-coder / Gemini 로 SEARCH/REPLACE 패치
후 ast.parse 통과 시에만 저장한다. 사용자에게 묻지 않음.
"""
from __future__ import annotations

import ast
import json
import os
import re
import time
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
OUT = ROOT / "data" / "error_fix_agent"
BACKUP = OUT / "backups"
_FILE_RE = re.compile(r'File "(?P<path>[^"]+\.py)", line (?P<line>\d+)', re.I)
_ALLOW_DIRS = ("app", "apps")
_DENY_PARTS = (".venv", "venv", "site-packages", "chrome_user_profile", "node_modules")


def _print(msg: str) -> None:
    try:
        print(f"[ErrorFix] {msg}", flush=True)
    except Exception:
        pass


def _log_heal(error: str, applied: List[str], why: str) -> None:
    try:
        from app.pipeline_trace import record_heal

        record_heal(
            error=error[:400],
            symptom="error_code",
            applied=applied,
            why=why,
            stage="heal",
        )
    except Exception:
        pass


def _allowed(path: Path) -> bool:
    try:
        rel = path.resolve().relative_to(ROOT.resolve())
    except Exception:
        return False
    parts = rel.parts
    if not parts or parts[0] not in _ALLOW_DIRS:
        return False
    if any(d in parts for d in _DENY_PARTS):
        return False
    return path.suffix.lower() == ".py"


def extract_error_files(error: str) -> List[Tuple[Path, int]]:
    """traceback 에서 프로젝트 파일+라인 추출 (가장 안쪽 먼저)."""
    found: List[Tuple[Path, int]] = []
    seen = set()
    for m in _FILE_RE.finditer(error or ""):
        p = Path(m.group("path"))
        try:
            line = int(m.group("line") or 0)
        except Exception:
            line = 0
        if not p.is_absolute():
            cand = ROOT / p
            if cand.exists():
                p = cand
        if not p.exists() or not _allowed(p):
            continue
        key = str(p.resolve()).lower()
        if key in seen:
            continue
        seen.add(key)
        found.append((p.resolve(), line))
    found.reverse()
    return found[:4]


def _backup(path: Path) -> None:
    try:
        BACKUP.mkdir(parents=True, exist_ok=True)
        dest = BACKUP / f"{path.stem}_{time.strftime('%Y%m%d_%H%M%S')}{path.suffix}"
        dest.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    except Exception:
        pass


def _write_if_valid(path: Path, new_src: str) -> bool:
    try:
        ast.parse(new_src)
    except SyntaxError as e:
        _print(f"패치 ast 실패 {path.name}: {e}")
        return False
    old = path.read_text(encoding="utf-8")
    if new_src == old:
        return False
    _backup(path)
    path.write_text(new_src, encoding="utf-8")
    _print(f"코드 수정 저장: {path.relative_to(ROOT)}")
    return True


def _fix_indent_tabs(src: str) -> Optional[str]:
    if "\t" not in src:
        return None
    new = src.replace("\t", "    ")
    try:
        ast.parse(new)
        return new
    except SyntaxError:
        return None


def _deterministic_chrome_debug_port(path: Path, src: str) -> Optional[str]:
    """UC + --remote-debugging-port=0 충돌 제거."""
    if path.name != "chrome_automation.py":
        return None
    if "--remote-debugging-port=0" not in src:
        return None
    # UC 블록 안에서만 제거. common_args 전체에서 빼는 패치가 이미 적용됐으면 스킵.
    if "UC는 디버그 포트를 자체 할당" in src:
        return None
    new = src.replace(
        '        "--remote-debugging-port=0",\n',
        "",
    )
    try:
        ast.parse(new)
        return new if new != src else None
    except SyntaxError:
        return None


def _deterministic_redirect_write(path: Path, src: str) -> Optional[str]:
    if "Redirect=Write" not in src and "redirect=write" not in src.lower():
        return None
    return None


def _apply_search_replace(src: str, old: str, new: str) -> Optional[str]:
    old = old.replace("\r\n", "\n")
    new = new.replace("\r\n", "\n")
    if not old or old not in src:
        return None
    if src.count(old) > 3:
        return None
    out = src.replace(old, new, 1)
    try:
        ast.parse(out)
        return out
    except SyntaxError:
        return None


def _parse_llm_patch(text: str) -> List[Tuple[str, str]]:
    """<<<SEARCH ... === ... >>> 또는 JSON {old,new}."""
    patches: List[Tuple[str, str]] = []
    if not (text or "").strip():
        return patches
    for m in re.finditer(
        r"<<<SEARCH\s*\n(?P<old>.*?)\n===\n(?P<new>.*?)\n>>>",
        text,
        re.S,
    ):
        patches.append((m.group("old"), m.group("new")))
    if patches:
        return patches
    blob = text.strip()
    if "```" in blob:
        m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", blob, re.S)
        if m:
            blob = m.group(1)
    try:
        obj = json.loads(blob[blob.find("{") : blob.rfind("}") + 1])
        o, n = str(obj.get("old") or ""), str(obj.get("new") or "")
        if o and n:
            patches.append((o, n))
    except Exception:
        pass
    return patches


def _llm_patch(path: Path, src: str, error: str, line: int) -> Optional[str]:
    start = max(1, line - 18)
    end = min(src.count("\n") + 1, (line or 40) + 18)
    lines = src.splitlines()
    snippet = "\n".join(f"{i+1:4d}|{ln}" for i, ln in enumerate(lines[start - 1 : end]))
    prompt = (
        "너는 AUTO BLOG 에러 코드 수정 에이전트다. Python 문법/런타임 버그만 고친다.\n"
        "비밀키·.env·기능 추가는 금지. 최소 diff.\n"
        f"파일: {path.relative_to(ROOT)}\n"
        f"에러:\n{(error or '')[:1200]}\n\n"
        f"해당 근처 코드:\n{snippet}\n\n"
        "아래 형식으로만 답하라. old 는 파일에 있는 원문 그대로.\n"
        "<<<SEARCH\n"
        "(정확한 원문)\n"
        "===\n"
        "(수정 원문)\n"
        ">>>\n"
    )
    try:
        from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout
        from app.content.llm_router import llm_router

        def _run() -> str:
            return llm_router.generate_text(prompt, task="code", min_chars=20) or ""

        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(_run)
            try:
                text = fut.result(timeout=28) or ""
            except FutTimeout:
                _print("LLM 패치 타임아웃")
                return None
    except Exception as e:
        _print(f"LLM 패치 실패: {e}")
        return None
    for old, new in _parse_llm_patch(text):
        out = _apply_search_replace(src, old, new)
        if out:
            return out
    return None


def fix_error_code(error: str = "", *, platform: str = "", tb: str = "") -> Dict[str, Any]:
    """에러 문자열(+traceback)을 보고 프로젝트 코드를 자동 수정."""
    blob = f"{error or ''}\n{tb or ''}".strip()
    applied: List[str] = []
    why = "에러 코드 자동 수정"
    if not blob:
        return {"ok": True, "applied": [], "why": why}

    files = extract_error_files(blob)
    if not files:
        # traceback 없어도 알려진 증상 → chrome_automation 결정적 패치
        low = blob.lower()
        if "session not created" in low or "chromedriver" in low:
            files = [(ROOT / "app" / "publish" / "chrome_automation.py", 0)]
        elif "blogger" in low and ("에디터" in blob or "새 글" in blob):
            files = [(ROOT / "app" / "publish" / "chrome_automation.py", 1991)]
        elif "login2" in low:
            files = [(ROOT / "app" / "publish" / "login2_bridge.py", 0)]

    for path, line in files:
        if not path.exists() or not _allowed(path):
            continue
        try:
            src = path.read_text(encoding="utf-8")
        except Exception:
            continue

        patched = _fix_indent_tabs(src)
        if patched and _write_if_valid(path, patched):
            applied.append(f"code:tabs→spaces:{path.name}")
            src = patched

        patched = _deterministic_chrome_debug_port(path, src)
        if patched and _write_if_valid(path, patched):
            applied.append(f"code:uc_debug_port:{path.name}")
            src = patched

        try:
            ast.parse(src)
            syntax_ok = True
        except SyntaxError:
            syntax_ok = False

        # Chrome 세션/429 는 코드 버그가 아님 — LLM 28초 낭비 금지
        runtime_only = any(
            k in blob.lower()
            for k in (
                "session not created",
                "resource_exhausted",
                "429",
                "quota",
                "cannot connect to chrome",
            )
        )
        code_bug = any(
            k in blob.lower()
            for k in (
                "syntaxerror",
                "indentationerror",
                "attributeerror",
                "typeerror",
                "nameerror",
                "importerror",
                "modulenotfounderror",
            )
        )
        if (not syntax_ok) or (code_bug and not runtime_only):
            llm_out = _llm_patch(path, src, blob, line or 1)
            if llm_out and _write_if_valid(path, llm_out):
                applied.append(f"code:llm:{path.name}")

    if applied:
        _print(f"SELF_HEAL code {len(applied)}건: {', '.join(applied)}")
        _log_heal(blob, applied, why)
        try:
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "last_fix.json").write_text(
                json.dumps(
                    {
                        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "applied": applied,
                        "error": blob[:500],
                        "platform": platform,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass
    return {"ok": True, "applied": applied, "why": why, "files": [str(p) for p, _ in files]}


def fix_exception(exc: BaseException) -> Dict[str, Any]:
    tb = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    return fix_error_code(str(exc), tb=tb)
