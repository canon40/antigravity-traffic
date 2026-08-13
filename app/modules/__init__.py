# -*- coding: utf-8 -*-
"""AUTO BLOG 모듈 레지스트리 — GUI/파이프라인이 여기만 보면 됨."""
from __future__ import annotations

from typing import Any, Dict

from app.safe_runtime import load_module, module_health, isolated_call


def status() -> Dict[str, Any]:
    return module_health()


def print_status() -> None:
    h = module_health()
    ok_n = sum(1 for v in h.values() if v.get("ok"))
    print(f"[modules] {ok_n}/{len(h)} OK")
    for k, v in h.items():
        mark = "OK" if v.get("ok") else "FAIL"
        print(f"  [{mark}] {k:12} {v.get('path')}" + (f" — {v.get('error')}" if v.get("error") else ""))


__all__ = ["status", "print_status", "load_module", "isolated_call", "module_health"]
