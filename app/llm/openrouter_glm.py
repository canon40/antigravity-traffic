# -*- coding: utf-8 -*-
"""OpenRouter → GLM-5.2. 키는 .env OPENROUTER_API_KEY 만 사용."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
try:
    from dotenv import load_dotenv

    _have = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    _bad = (not _have.startswith("sk-or-")) or len(_have) < 20
    if _ENV_FILE.is_file():
        load_dotenv(_ENV_FILE, override=_bad)
except Exception:
    pass


def _load_key_from_file() -> str:
    if not _ENV_FILE.is_file():
        return ""
    for line in _ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if s.startswith("OPENROUTER_API_KEY="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

DEFAULT_MODEL = "z-ai/glm-5.2"
DEFAULT_BASE = "https://openrouter.ai/api/v1"


def _key() -> str:
    k = (os.getenv("OPENROUTER_API_KEY") or "").strip().strip('"').strip("'")
    if k.startswith("sk-or-") and len(k) > 20:
        return k
    return _load_key_from_file()


def _model() -> str:
    return (os.getenv("OPENROUTER_MODEL") or DEFAULT_MODEL).strip() or DEFAULT_MODEL


def _base() -> str:
    return (os.getenv("OPENROUTER_BASE_URL") or DEFAULT_BASE).rstrip("/")


def configured() -> bool:
    k = _key()
    return bool(k) and k.startswith("sk-or-")


def ask_glm(
    prompt: str,
    *,
    system_prompt: str = "당신은 한국어 블로그·이미지 프롬프트 전문가입니다. 요청에만 답하세요.",
    temperature: float = 0.7,
    reasoning_effort: str = "high",
    timeout: int = 120,
) -> str:
    if not configured():
        raise RuntimeError("OPENROUTER_API_KEY 없음 — .env에 넣으세요")
    import requests

    payload: Dict[str, Any] = {
        "model": _model(),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "max_tokens": int(os.getenv("OPENROUTER_MAX_TOKENS") or "2048"),
        "extra_body": {"reasoning_effort": reasoning_effort},
    }
    res = requests.post(
        f"{_base()}/chat/completions",
        headers={
            "Authorization": f"Bearer {_key()}",
            "Content-Type": "application/json",
            "HTTP-Referer": os.getenv("OPENROUTER_REFERER") or "https://localhost",
            "X-Title": os.getenv("OPENROUTER_APP_TITLE") or "AUTO-BLOG-GLM-Agent",
        },
        json=payload,
        timeout=timeout,
    )
    if res.status_code != 200:
        raise RuntimeError(f"OpenRouter HTTP {res.status_code}: {res.text[:400]}")
    msg = ((res.json().get("choices") or [{}])[0].get("message") or {})
    text = (msg.get("content") or "").strip()
    if not text and msg.get("reasoning"):
        text = str(msg.get("reasoning") or "").strip()[-4000:]
    return text


def sdxl_prompt(concept: str) -> str:
    raw = ask_glm(
        f"Create a detailed SDXL prompt for: {concept}",
        system_prompt=(
            "You are a professional Stable Diffusion prompt engineer. "
            "Return ONLY the English prompt string without quotes or extra text."
        ),
        reasoning_effort="disabled",
        temperature=0.8,
    )
    return " ".join((raw or "").replace("\n", " ").split()).strip().strip('"')


def main(argv: Optional[List[str]] = None) -> int:
    import sys

    args = list(argv or sys.argv[1:])
    if args[:1] == ["--check"]:
        print("configured" if configured() else "missing_key", _model())
        return 0 if configured() else 2
    prompt = " ".join(args) or "GLM-5.2 연결 확인. 한 줄로 한국어 인사만."
    print(ask_glm(prompt))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
