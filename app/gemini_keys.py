# -*- coding: utf-8 -*-
"""Gemini API 키 목록 + 429/차단 시 다음 키 폴백.

주 키(GEMINI_API_KEY / GOOGLE_API_KEY)가 막히면 GEMINI_API_KEY_2 등을 쓴다.
같은 Google 프로젝트 키는 쿼터를 공유하므로, 폴백은 다른 계정·프로젝트 키일 때만 효과가 있다.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from app.paths import PROJECT_ROOT

_COOLDOWN_PATH = PROJECT_ROOT / "data" / "gemini_key_cooldown.json"
_PLACEHOLDER = ("your_", "changeme", "xxx", "dummy")

_ENV_SINGLE = (
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GOOGLE_GENAI_API_KEY",
    "GEMINI_API_KEY_2",
    "GEMINI_API_KEY_3",
    "GEMINI_FALLBACK_KEY",
)


def _valid(raw: str) -> bool:
    key = (raw or "").strip().strip('"').strip("'")
    if len(key) < 12:
        return False
    low = key.lower()
    return not any(low.startswith(p) for p in _PLACEHOLDER)


def collect_gemini_keys() -> list[str]:
    """설정된 Gemini 키 (중복 제거, 주 키 → 폴백 순)."""
    out: list[str] = []
    seen: set[str] = set()

    def _add(raw: str) -> None:
        key = (raw or "").strip().strip('"').strip("'")
        if not _valid(key) or key in seen:
            return
        seen.add(key)
        out.append(key)

    for name in _ENV_SINGLE:
        _add(os.getenv(name, ""))
    try:
        from app.config import settings

        _add(getattr(settings, "GEMINI_API_KEY", "") or "")
        _add(getattr(settings, "GEMINI_API_KEY_2", "") or "")
    except Exception:
        pass
    csv = (os.getenv("GEMINI_API_KEYS") or "").strip()
    if csv:
        for part in csv.replace(";", ",").split(","):
            _add(part)
    return out


def has_gemini_key() -> bool:
    return bool(collect_gemini_keys())


def key_suffix(api_key: str) -> str:
    key = (api_key or "").strip()
    return f"...{key[-4:]}" if len(key) >= 4 else "(없음)"


def _read_cooldown() -> dict[str, Any]:
    try:
        if _COOLDOWN_PATH.is_file():
            data = json.loads(_COOLDOWN_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {"keys": {}}


def _write_cooldown(data: dict[str, Any]) -> None:
    try:
        _COOLDOWN_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = _COOLDOWN_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(_COOLDOWN_PATH)
    except Exception:
        pass


def _fingerprint(key: str) -> str:
    return f"k{len(key)}:{key[-6:]}" if len(key) >= 6 else key


def mark_key_blocked(api_key: str, reason: str = "429", retry_sec: float = 1800.0) -> None:
    """해당 키만 쿨다운. 다른 폴백 키는 계속 사용."""
    key = (api_key or "").strip()
    if not key:
        return
    sec = max(60.0, float(retry_sec or 1800.0))
    data = _read_cooldown()
    keys = data.setdefault("keys", {})
    fp = _fingerprint(key)
    prev = float((keys.get(fp) or {}).get("until") or 0)
    until = max(prev, time.time() + sec)
    keys[fp] = {"until": until, "reason": (reason or "429")[:120], "suffix": key_suffix(key)}
    data["updated"] = time.time()
    _write_cooldown(data)


def is_key_blocked(api_key: str) -> bool:
    key = (api_key or "").strip()
    if not key:
        return True
    data = _read_cooldown()
    rec = (data.get("keys") or {}).get(_fingerprint(key)) or {}
    until = float(rec.get("until") or 0)
    return bool(until and time.time() < until)


def live_gemini_keys() -> list[str]:
    """쿨다운되지 않은 키만."""
    return [k for k in collect_gemini_keys() if not is_key_blocked(k)]


def first_live_key() -> str:
    keys = live_gemini_keys()
    return keys[0] if keys else ""
