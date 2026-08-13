# -*- coding: utf-8 -*-
"""작업 진행 표시 — GUI 상태줄 + 와이어프레임 + 에이전트."""
from __future__ import annotations

from typing import Callable, Optional

_hook: Optional[Callable[[str], None]] = None
_last = ""


def set_hook(fn: Optional[Callable[[str], None]]) -> None:
    global _hook
    _hook = fn


def current() -> str:
    return _last


def report(
    step: str,
    detail: str = "",
    *,
    agent: str = "",
    mode: str = "",
    stage: str = "",
    framework: str = "",
    status: str = "",
) -> None:
    """지금 하는 일을 한 줄로 알림 (+에이전트/직렬·병렬/단계)."""
    global _last
    msg = (step or "").strip()
    if detail:
        msg = f"{msg} · {str(detail).strip()[:80]}"
    extra = []
    if agent:
        extra.append(f"agent={agent}")
    if mode:
        extra.append(mode)
    if extra:
        msg = f"{msg} · {' · '.join(extra)}"
    if not msg:
        return
    _last = msg
    try:
        print(f"[작업] {msg}", flush=True)
    except Exception:
        pass
    try:
        from app.pipeline_trace import update

        update(
            step=step,
            detail=detail,
            agent=agent,
            mode=mode,
            stage=stage,
            framework=framework,
            status=status or ("run" if step else ""),
        )
    except Exception:
        pass
    h = _hook
    if h:
        try:
            h(msg)
        except Exception:
            pass
