# -*- coding: utf-8 -*-
"""Google AI Studio Build 슬롯 + 블로그/앱빌드 Gemini 쿼터 분리.

- Build: 브라우저 SaaS (aistudio.google.com) — 앱 생성
- Blog: Gemini API (generativelanguage) — 원고/SEO
동일 Google 계정·키면 429가 겹칠 수 있어 파일 락으로 소유권을 나눔.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from typing import Any

from app.paths import PROJECT_ROOT

LOCK_PATH = PROJECT_ROOT / "data" / "gemini_quota_lock.json"
# 사용자 AI Studio 앱 (글쓰기와 분리해서 브라우저로만 열기)
DEFAULT_APP_URL = (
    "https://aistudio.google.com/apps/6a68a68f-d57d-4115-a215-8896f7f25061"
    "?project=project-bd1b62ac-d0b0-4cb9-8db&showAssistant=true&showCode=true"
)
DEFAULT_BUILD_URL = DEFAULT_APP_URL
DEFAULT_STUDIO_URL = "https://aistudio.google.com/"

OWNERS = ("blog", "build", "idle")


def _env_bool(name: str, default: bool = True) -> bool:
    v = (os.getenv(name) or "").strip().lower()
    if not v:
        return default
    return v in ("1", "true", "yes", "on")


def build_url() -> str:
    return (os.getenv("GEMINI_BUILD_URL") or DEFAULT_BUILD_URL).strip() or DEFAULT_BUILD_URL


def studio_url() -> str:
    return (os.getenv("GEMINI_STUDIO_URL") or DEFAULT_STUDIO_URL).strip() or DEFAULT_STUDIO_URL


def app_url() -> str:
    """지정 AI Studio 앱 URL."""
    return (os.getenv("GEMINI_APP_URL") or build_url() or DEFAULT_APP_URL).strip()


def split_enabled() -> bool:
    # 기본 OFF — Build 락이 글쓰기(Gemini 원고)를 막지 않음
    return _env_bool("GEMINI_QUOTA_SPLIT", False)


def _default_ttl(owner: str) -> int:
    if owner == "build":
        try:
            return max(60, int(os.getenv("GEMINI_BUILD_TTL_SEC") or 1800))
        except Exception:
            return 1800
    try:
        return max(30, int(os.getenv("GEMINI_BLOG_TTL_SEC") or 600))
    except Exception:
        return 600


def _read_lock() -> dict[str, Any]:
    if not LOCK_PATH.is_file():
        return {"owner": "idle", "expires_at": 0.0, "note": "", "updated_at": 0.0}
    try:
        data = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"owner": "idle", "expires_at": 0.0}
        return data
    except Exception:
        return {"owner": "idle", "expires_at": 0.0}


def _write_lock(data: dict[str, Any]) -> None:
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = LOCK_PATH.with_suffix(".tmp")
    payload = dict(data)
    payload["updated_at"] = time.time()
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(LOCK_PATH)


def _lock_snapshot() -> dict[str, Any]:
    data = _read_lock()
    now = time.time()
    owner = str(data.get("owner") or "idle")
    exp = float(data.get("expires_at") or 0)
    if owner != "idle" and exp and now > exp:
        owner = "idle"
        data = {"owner": "idle", "expires_at": 0.0, "note": "expired", "updated_at": now}
        _write_lock(data)
        exp = 0.0
    remaining = max(0, int(exp - now)) if owner != "idle" and exp else 0
    return {
        "owner": owner,
        "expires_at": exp,
        "remaining_sec": remaining,
        "note": data.get("note") or "",
        "split_enabled": split_enabled(),
        "build_url": build_url(),
    }


def status() -> dict[str, Any]:
    st = _lock_snapshot()
    owner = st["owner"]
    split = st["split_enabled"]
    st["blog_gemini_allowed"] = (not split) or owner in ("idle", "blog")
    st["build_gemini_allowed"] = (not split) or owner in ("idle", "build")
    return st


def can_use_gemini_api(requester: str = "blog") -> bool:
    """블로그 API 호출 전 검사. Build 잠금 중이면 blog는 False."""
    if not split_enabled():
        return True
    owner = _lock_snapshot()["owner"]
    if owner in ("idle", requester):
        return True
    return False


def acquire(owner: str, ttl_sec: int | None = None, note: str = "", force: bool = False) -> dict[str, Any]:
    owner = (owner or "").strip().lower()
    if owner not in ("blog", "build"):
        raise ValueError("owner must be blog|build")
    ttl = int(ttl_sec if ttl_sec is not None else _default_ttl(owner))
    now = time.time()
    st = _lock_snapshot()
    cur = st["owner"]
    if cur not in ("idle", owner) and not force:
        return {
            "ok": False,
            "owner": cur,
            "remaining_sec": st["remaining_sec"],
            "message": f"Gemini 쿼터 잠금 중: {cur} (남은 {st['remaining_sec']}s). force=1 또는 release 후 재시도.",
        }
    data = {
        "owner": owner,
        "expires_at": now + ttl,
        "note": note or f"{owner} session",
        "acquired_at": now,
    }
    _write_lock(data)
    return {"ok": True, "owner": owner, "ttl_sec": ttl, "expires_at": data["expires_at"], "message": f"acquired:{owner}"}


def release(owner: str | None = None, force: bool = False) -> dict[str, Any]:
    st = _lock_snapshot()
    cur = st["owner"]
    if cur == "idle":
        return {"ok": True, "owner": "idle", "message": "already idle"}
    if owner and cur != owner and not force:
        return {"ok": False, "owner": cur, "message": f"lock held by {cur}, not {owner}"}
    _write_lock({"owner": "idle", "expires_at": 0.0, "note": "released"})
    return {"ok": True, "owner": "idle", "message": f"released from {cur}"}


def heartbeat(owner: str, ttl_sec: int | None = None) -> dict[str, Any]:
    """실행 중 TTL 연장."""
    st = _lock_snapshot()
    if st["owner"] != owner and st["owner"] != "idle":
        return {"ok": False, **status()}
    return acquire(owner, ttl_sec=ttl_sec, note=f"heartbeat:{owner}", force=(st["owner"] == "idle"))


def open_build(acquire_lock: bool = False, ttl_sec: int | None = None) -> dict[str, Any]:
    """AI Studio 앱/Build 페이지 열기.

    기본: 락 없음 (글쓰기 Gemini와 충돌 방지).
    acquire_lock=True 는 GEMINI_QUOTA_SPLIT=1 일 때만 의미 있음.
    """
    url = app_url()
    result: dict[str, Any] = {"url": url, "opened": False, "lock": None}
    want_lock = acquire_lock and split_enabled()
    if want_lock:
        lock = acquire("build", ttl_sec=ttl_sec, note="AI Studio Build browser")
        result["lock"] = lock
        if not lock.get("ok"):
            result["message"] = lock.get("message")
            result["warn"] = True
    try:
        webbrowser.open(url)
        result["opened"] = True
    except Exception as e:
        result["error"] = str(e)
        try:
            subprocess.Popen(["cmd", "/c", "start", "", url], shell=False)
            result["opened"] = True
        except Exception as e2:
            result["error"] = f"{e}; {e2}"
    return result


def open_app() -> dict[str, Any]:
    """지정 AI Studio 앱만 연다 (쿼터 락 없음)."""
    url = app_url()
    try:
        webbrowser.open(url)
        return {"url": url, "opened": True, "lock": None}
    except Exception as e:
        try:
            subprocess.Popen(["cmd", "/c", "start", "", url], shell=False)
            return {"url": url, "opened": True}
        except Exception as e2:
            return {"url": url, "opened": False, "error": f"{e}; {e2}"}


def open_studio() -> dict[str, Any]:
    url = studio_url()
    webbrowser.open(url)
    return {"url": url, "opened": True}


def blog_acquire_for_pipeline(ttl_sec: int | None = None) -> dict[str, Any]:
    """글쓰기 파이프라인 시작 시 호출."""
    if not split_enabled():
        return {"ok": True, "skipped": True, "message": "GEMINI_QUOTA_SPLIT off"}
    return acquire("blog", ttl_sec=ttl_sec, note="AUTO BLOG pipeline")


def ensure_blog_gemini_or_skip() -> bool:
    """llm_router용: True면 Gemini API 호출 허용. 글쓰기 방해 금지 — 기본 항상 True."""
    if not split_enabled():
        return True
    st = _lock_snapshot()
    if st["owner"] == "build":
        # 분리 모드여도 글쓰기를 막지 않음 — 경고만(호출측 로그)
        return True
    if st["owner"] == "idle":
        acquire("blog", ttl_sec=min(120, _default_ttl("blog")), note="blog gemini call")
    return True


def print_status() -> None:
    st = status()
    print(json.dumps(st, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="gemini_build — AI Studio Build + quota split")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="쿼터 락 상태")
    sub.add_parser("studio", help="AI Studio 홈 열기")
    sub.add_parser("app", help="지정 AI Studio 앱 열기 (락 없음)")

    pb = sub.add_parser("open", help="AI Studio 앱 열기 (기본 락 없음)")
    pb.add_argument("--no-lock", action="store_true", help="(호환) 락 안 함")
    pb.add_argument("--lock", action="store_true", help="쿼터 분리 모드에서만 build 락")
    pb.add_argument("--ttl", type=int, default=None)
    pb.add_argument("--force", action="store_true")

    pa = sub.add_parser("acquire", help="락 획득 blog|build")
    pa.add_argument("owner", choices=["blog", "build"])
    pa.add_argument("--ttl", type=int, default=None)
    pa.add_argument("--force", action="store_true")
    pa.add_argument("--note", default="")

    pr = sub.add_parser("release", help="락 해제")
    pr.add_argument("--owner", choices=["blog", "build"], default=None)
    pr.add_argument("--force", action="store_true")

    ph = sub.add_parser("heartbeat", help="TTL 연장")
    ph.add_argument("owner", choices=["blog", "build"])
    ph.add_argument("--ttl", type=int, default=None)

    args = p.parse_args(argv)
    if args.cmd == "status":
        print_status()
        return 0
    if args.cmd == "studio":
        print(json.dumps(open_studio(), ensure_ascii=False))
        return 0
    if args.cmd == "app":
        print(json.dumps(open_app(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "open":
        if args.force and split_enabled():
            acquire("build", ttl_sec=args.ttl, note="force open", force=True)
        out = open_build(acquire_lock=bool(getattr(args, "lock", False)), ttl_sec=args.ttl)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out.get("opened") else 1
    if args.cmd == "acquire":
        out = acquire(args.owner, ttl_sec=args.ttl, note=args.note, force=args.force)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out.get("ok") else 2
    if args.cmd == "release":
        out = release(owner=args.owner, force=args.force)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out.get("ok") else 2
    if args.cmd == "heartbeat":
        out = heartbeat(args.owner, ttl_sec=args.ttl)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0 if out.get("ok") else 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
