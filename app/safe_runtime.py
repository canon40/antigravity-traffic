# -*- coding: utf-8 -*-
"""모듈 격리 실행 — 한 기능 실패가 다른 기능을 죽이지 않게."""
from __future__ import annotations

import importlib
import traceback
from typing import Any, Callable, Dict, Optional, Tuple


def soft_import(module_path: str) -> Tuple[Optional[Any], Optional[str]]:
    """모듈 import. 실패해도 예외를 밖으로 안 던짐."""
    try:
        return importlib.import_module(module_path), None
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def isolated_call(fn: Callable, *args, label: str = "", default=None, **kwargs):
    """함수 실행. 예외 시 (False, error, default) / 성공 시 (True, None, result)."""
    tag = label or getattr(fn, "__name__", "call")
    try:
        return True, None, fn(*args, **kwargs)
    except Exception as e:
        err = f"[{tag}] {type(e).__name__}: {e}"
        try:
            print(err, flush=True)
            print(traceback.format_exc()[-800:], flush=True)
        except Exception:
            pass
        return False, err, default


# 모듈 맵 (논리 그룹)
MODULE_MAP: Dict[str, str] = {
    "content": "app.content",
    "publish": "app.publish",
    "media": "app.media",
    "social": "app.social",
    "core": "app.core",
    "copywriter": "app.content.copywriter",
    "drafts": "app.content.draft_archive",
    "naver": "app.publish.login2_bridge",
    "tistory": "app.publish.tistory_bridge",
    "blogger": "app.publish.blogger_api",
    "chrome": "app.publish.chrome_automation",
    "social_ad": "app.media.daily_social_ad",
    "higgsfield": "app.media.higgsfield_media",
    "engagement": "app.social.social_engagement",
    "publishers": "app.social.social_publishers",
    "breaker": "app.core.circuit_breaker",
    "heal": "app.core.self_heal_agent",
}


def load_module(name: str) -> Tuple[Optional[Any], Optional[str]]:
    path = MODULE_MAP.get(name) or name
    return soft_import(path)


def module_health() -> Dict[str, Any]:
    """각 모듈 import 가능 여부만 점검 (실행은 안 함)."""
    report = {}
    for key, path in MODULE_MAP.items():
        mod, err = soft_import(path)
        report[key] = {"ok": mod is not None, "path": path, "error": err}
    return report
