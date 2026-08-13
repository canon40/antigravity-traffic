# -*- coding: utf-8 -*-
"""원클릭 파이프라인 와이어프레임 + 에이전트/직렬·병렬 + 셀프힐 저널."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.paths import PROJECT_ROOT

_LOCK = threading.Lock()
_TRACE_PATH = Path(PROJECT_ROOT) / "data" / "pipeline_trace.json"

STAGES: List[Dict[str, str]] = [
    {
        "id": "plan",
        "label": "1 기획·콘티",
        "mode": "직렬",
        "default_agent": "Qwen/콘티",
        "framework": "one_click_plan_v1",
    },
    {
        "id": "write",
        "label": "2a 본문",
        "mode": "직렬",
        "default_agent": "Gemini/Qwen/Hermes",
        "framework": "HumanizedCopywriter",
    },
    {
        "id": "images",
        "label": "2b 이미지",
        "mode": "병렬",
        "default_agent": "NanoBanana/Higgsfield",
        "framework": "hyperreal_images",
    },
    {
        "id": "video",
        "label": "2c 영상",
        "mode": "병렬",
        "default_agent": "ffmpeg/YouTube",
        "framework": "conti_youtube",
    },
    {
        "id": "heal",
        "label": "3 Self-Heal",
        "mode": "직렬",
        "default_agent": "SelfHealAgent",
        "framework": "@self_healing",
    },
    {
        "id": "publish",
        "label": "4 발행",
        "mode": "직렬",
        "default_agent": "login2/Chrome",
        "framework": "chrome_automation",
    },
    {
        "id": "seichu",
        "label": "5 서이추",
        "mode": "직렬(슬롯)",
        "default_agent": "SeichuBot",
        "framework": "seichu+tistory",
    },
]

WHY_KO = {
    "429": "이미지/LLM API 쿼터 초과 (429 RESOURCE_EXHAUSTED)",
    "chrome": "ChromeDriver 좀비 프로세스 또는 프로필 잠금",
    "login2": "네이버 Playwright(login2) 글쓰기 실패 — 캡차·세션·에디터",
    "blogger": "Blogger draft 에디터 진입/이미지 삽입 실패",
    "device_confirm": "네이버 새 기기 등록 확인창",
    "redirect_write": "Redirect=Write 잘못된 글쓰기 URL",
    "offline": "로컬 LLM(Ollama) 오프라인 또는 원고가 너무 짧음",
    "ollama_timeout": "Ollama 타임아웃/과부하 쿨다운",
    "editor": "네이버 스마트에디터 로드/진입 실패",
    "editor_entry": "네이버 스마트에디터 로드/진입 실패",
    "publish": "발행 버튼·레이어 클릭 실패",
    "publish_btn": "발행 버튼·레이어 클릭 실패",
    "login": "네이버/플랫폼 로그인 실패",
    "circuit": "연속실패 회로차단 또는 정지 플래그",
    "write": "글쓰기 미완료(본문/게시 확정 실패)",
    "write_generic": "글쓰기 일반 오류 — 환경·크롬·계정 점검",
    "nano_quota": "Nano Banana/Gemini 이미지 쿼터 소진",
    "youtube_hijack": "YouTube Studio/구글 로그인이 네이버 글쓰기 창을 가로챔",
}

_state: Dict[str, Any] = {
    "step": "대기 중",
    "detail": "",
    "agent": "",
    "mode": "",
    "stage": "",
    "framework": "",
    "updated": 0.0,
    "stages": {
        s["id"]: {
            "id": s["id"],
            "label": s["label"],
            "mode": s["mode"],
            "agent": s["default_agent"],
            "framework": s["framework"],
            "status": "idle",
            "detail": "",
        }
        for s in STAGES
    },
    "heals": [],
}


def explain_why(symptom: str = "", error: str = "") -> str:
    sym = (symptom or "").strip().lower()
    if sym in WHY_KO:
        return WHY_KO[sym]
    err = (error or "").lower()
    if "429" in err or "resource_exhausted" in err or "quota" in err:
        return WHY_KO["429"]
    if "chromedriver" in err or "session not created" in err:
        return WHY_KO["chrome"]
    if "accounts.google" in err or "studio.youtube" in err or "youtube_hijack" in err:
        return WHY_KO["youtube_hijack"]
    if "login2" in err or "playwright" in err:
        return WHY_KO["login2"]
    if "timeout" in err or "타임아웃" in error:
        return WHY_KO["ollama_timeout"]
    if "offline" in err:
        return WHY_KO["offline"]
    return (error or symptom or "원인 미분류")[:160]


def _persist() -> None:
    try:
        _TRACE_PATH.parent.mkdir(parents=True, exist_ok=True)
        snap = snapshot()
        _TRACE_PATH.write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def reset(reason: str = "") -> None:
    with _LOCK:
        _state["step"] = "대기 중" if not reason else reason
        _state["detail"] = ""
        _state["agent"] = ""
        _state["mode"] = ""
        _state["stage"] = ""
        _state["framework"] = ""
        _state["updated"] = time.time()
        for s in STAGES:
            st = _state["stages"][s["id"]]
            st["status"] = "idle"
            st["detail"] = ""
            st["agent"] = s["default_agent"]
    _persist()


def update(
    *,
    step: str = "",
    detail: str = "",
    agent: str = "",
    mode: str = "",
    stage: str = "",
    framework: str = "",
    status: str = "",
) -> None:
    with _LOCK:
        if step:
            _state["step"] = step
        if detail:
            _state["detail"] = str(detail)[:160]
        if agent:
            _state["agent"] = agent
        if mode:
            _state["mode"] = mode
        if stage:
            _state["stage"] = stage
        if framework:
            _state["framework"] = framework
        _state["updated"] = time.time()
        sid = (stage or "").strip()
        if sid and sid in _state["stages"]:
            st = _state["stages"][sid]
            if agent:
                st["agent"] = agent
            if mode:
                st["mode"] = mode
            if framework:
                st["framework"] = framework
            if detail:
                st["detail"] = str(detail)[:120]
            st["status"] = status or "run"
            # 이전 단계 done 처리 (plan→write 등 순서)
            order = [s["id"] for s in STAGES]
            try:
                idx = order.index(sid)
                for prev in order[:idx]:
                    if _state["stages"][prev]["status"] == "run":
                        _state["stages"][prev]["status"] = "done"
            except ValueError:
                pass
        # 병렬 쌍: images/video 동시 run 허용
        if sid in ("images", "video"):
            other = "video" if sid == "images" else "images"
            if _state["stages"][other]["status"] == "idle" and status == "run":
                pass
    _persist()


def mark_done(stage: str = "") -> None:
    with _LOCK:
        sid = (stage or _state.get("stage") or "").strip()
        if sid and sid in _state["stages"]:
            _state["stages"][sid]["status"] = "done"
        _state["updated"] = time.time()
    _persist()


def mark_error(stage: str = "", detail: str = "") -> None:
    with _LOCK:
        sid = (stage or _state.get("stage") or "").strip()
        if sid and sid in _state["stages"]:
            _state["stages"][sid]["status"] = "error"
            if detail:
                _state["stages"][sid]["detail"] = str(detail)[:120]
        _state["updated"] = time.time()
    _persist()


def record_heal(
    *,
    error: str = "",
    symptom: str = "",
    applied: Optional[List[str]] = None,
    why: str = "",
    stage: str = "heal",
) -> Dict[str, Any]:
    why = why or explain_why(symptom, error)
    fixes = [str(x) for x in (applied or []) if x][:12]
    rec = {
        "at": time.strftime("%H:%M:%S"),
        "error": (error or "")[:220],
        "code": symptom or "",
        "why": why,
        "fixes": fixes,
        "stage": stage or "heal",
    }
    with _LOCK:
        _state["heals"] = (_state.get("heals") or [])[-39:] + [rec]
        _state["agent"] = "SelfHealAgent"
        _state["mode"] = "직렬"
        _state["stage"] = "heal"
        st = _state["stages"].get("heal") or {}
        st["status"] = "run"
        st["agent"] = "SelfHealAgent"
        st["detail"] = (why or error)[:120]
        _state["step"] = f"Self-Heal · {symptom or 'fix'}"
        _state["detail"] = why
        _state["updated"] = time.time()
    _persist()
    try:
        print(
            f"[셀프힐] 원인={why} | 조치={', '.join(fixes) or '-'} | 에러={(error or '')[:80]}",
            flush=True,
        )
    except Exception:
        pass
    return rec


def snapshot() -> Dict[str, Any]:
    with _LOCK:
        stages = []
        for meta in STAGES:
            st = dict(_state["stages"].get(meta["id"]) or {})
            st.setdefault("label", meta["label"])
            st.setdefault("mode", meta["mode"])
            st.setdefault("framework", meta["framework"])
            st.setdefault("agent", meta["default_agent"])
            st.setdefault("status", "idle")
            stages.append(st)
        return {
            "step": _state.get("step") or "대기 중",
            "detail": _state.get("detail") or "",
            "agent": _state.get("agent") or "",
            "mode": _state.get("mode") or "",
            "stage": _state.get("stage") or "",
            "framework": _state.get("framework") or "",
            "updated": _state.get("updated") or 0,
            "stages": stages,
            "heals": list(_state.get("heals") or [])[-20:],
        }
