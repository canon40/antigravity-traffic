# -*- coding: utf-8 -*-
"""연속 실패 회로차단기 — 실패를 무시하고 무한 재시도하지 않는다."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Optional


def _env_int(key: str, default: int) -> int:
    try:
        return int(os.getenv(key) or default)
    except Exception:
        return default


@dataclass
class CircuitBreaker:
    """연속 실패 N회면 OPEN(중단). 성공하면 리셋."""

    name: str = "default"
    max_consecutive: int = field(default_factory=lambda: _env_int("MAX_CONSECUTIVE_FAILS", 3))
    consecutive: int = 0
    total_fail: int = 0
    total_ok: int = 0
    opened: bool = False
    open_reason: str = ""
    last_error: str = ""
    opened_at: float = 0.0

    def record_ok(self):
        self.consecutive = 0
        self.total_ok += 1
        if self.opened:
            # 성공하면 닫힘(반쯤 열림 없이 즉시 닫기)
            self.opened = False
            self.open_reason = ""

    def record_fail(self, error: str = "") -> bool:
        """실패 기록. True면 회로 OPEN → 호출측이 중단해야 함."""
        self.consecutive += 1
        self.total_fail += 1
        self.last_error = (error or "")[:300]
        if self.consecutive >= max(1, self.max_consecutive):
            self.opened = True
            self.opened_at = time.time()
            self.open_reason = (
                f"[{self.name}] 연속 실패 {self.consecutive}회 "
                f"(한도 {self.max_consecutive}) - 작업 중단. 마지막: {self.last_error}"
            )
            return True
        return False

    def should_stop(self) -> bool:
        return self.opened

    def status(self) -> dict:
        return {
            "name": self.name,
            "opened": self.opened,
            "consecutive": self.consecutive,
            "max": self.max_consecutive,
            "ok": self.total_ok,
            "fail": self.total_fail,
            "reason": self.open_reason,
            "last_error": self.last_error,
        }


# 공유 인스턴스 (GUI 정지와 연동)
_pipeline_breaker = CircuitBreaker(name="publish")
_draft_breaker = CircuitBreaker(name="draft_llm", max_consecutive=_env_int("MAX_OFFLINE_DRAFTS", 2))
_platform_breakers: dict = {}
_stop_requested = False


def request_stop(reason: str = "user"):
    global _stop_requested
    _stop_requested = True
    try:
        print(f"[중단] 정지 요청: {reason}", flush=True)
    except Exception:
        pass


def clear_stop():
    global _stop_requested
    _stop_requested = False
    _pipeline_breaker.opened = False
    _pipeline_breaker.consecutive = 0
    _pipeline_breaker.open_reason = ""
    _draft_breaker.opened = False
    _draft_breaker.consecutive = 0
    for b in _platform_breakers.values():
        b.opened = False
        b.consecutive = 0
        b.open_reason = ""


def stop_requested() -> bool:
    """사용자 정지 또는(비격리 모드) 전역 회로 OPEN."""
    if _stop_requested:
        return True
    # 플랫폼 격리 모드에서는 전역 breaker로 전체를 죽이지 않음
    if platform_fail_isolation():
        return False
    return _pipeline_breaker.opened or _draft_breaker.opened


def platform_fail_isolation() -> bool:
    """기본 ON — 한 플랫폼 실패가 다른 플랫폼 발행을 막지 않음."""
    return (os.getenv("ISOLATE_PLATFORM_FAILS") or "1").strip() not in ("0", "false", "False", "no")


def platform_breaker(platform: str) -> CircuitBreaker:
    """플랫폼별 회로 — NAVER1/2/3 는 계정별로 분리 (한 계정 실패 ≠ 전체 네이버 중단)."""
    key = (platform or "UNKNOWN").upper().strip()
    if key in ("NAVER1", "NAVER2", "NAVER3", "NAVER4"):
        pass  # keep slot
    elif "TIST" in key:
        key = "TISTORY"
    elif "BLOG" in key:
        key = "BLOGGER"
    elif key in ("NAVER", "N"):
        key = "NAVER1"
    elif key.startswith("N") and key[1:].isdigit():
        key = f"NAVER{key[1:]}"
    if key not in _platform_breakers:
        _platform_breakers[key] = CircuitBreaker(
            name=f"plat:{key}",
            max_consecutive=_env_int("MAX_PLATFORM_FAILS", 3),
        )
    return _platform_breakers[key]


def pipeline_breaker() -> CircuitBreaker:
    return _pipeline_breaker


def draft_breaker() -> CircuitBreaker:
    return _draft_breaker


def log_stop(msg: str):
    try:
        print(f"[중단] {msg}", flush=True)
    except Exception:
        pass


def user_stop_only() -> bool:
    """격리 모드용 — 사용자 정지 버튼만 반영."""
    return _stop_requested
