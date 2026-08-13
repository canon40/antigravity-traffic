# -*- coding: utf-8 -*-
"""하루 판매 5건 쿼터 상태. 실제 결제 웹훅이 없으면 클로즈 액션(CTA 부착·스토어 클릭 유도)을 기록한다."""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.paths import PROJECT_ROOT
from app.sales.playbook import DAILY_SALES_TARGET, DAILY_SLOTS

STATE_PATH = PROJECT_ROOT / "data" / "sales_quota.json"


def _empty() -> Dict[str, Any]:
    return {
        "date": date.today().isoformat(),
        "target": DAILY_SALES_TARGET,
        "closes": [],
        "slots": [{**s, "status": "PENDING"} for s in DAILY_SLOTS],
    }


def load() -> Dict[str, Any]:
    today = date.today().isoformat()
    if STATE_PATH.is_file():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if data.get("date") == today:
                data.setdefault("target", DAILY_SALES_TARGET)
                data.setdefault("closes", [])
                if len(data.get("slots") or []) != DAILY_SALES_TARGET:
                    data["slots"] = [{**s, "status": "PENDING"} for s in DAILY_SLOTS]
                return data
        except Exception:
            pass
    data = _empty()
    save(data)
    return data


def save(data: Dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    data["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def remaining(data: Optional[Dict[str, Any]] = None) -> int:
    data = data or load()
    done = sum(1 for s in data.get("slots") or [] if s.get("status") == "DONE")
    return max(0, int(data.get("target") or DAILY_SALES_TARGET) - done)


def mark_slot(slot_id: str, **fields) -> Dict[str, Any]:
    data = load()
    for s in data.get("slots") or []:
        if s.get("id") == slot_id:
            s.update({k: v for k, v in fields.items() if v is not None})
            break
    save(data)
    return data


def record_close(product: str, platform: str, note: str = "") -> Dict[str, Any]:
    """클로즈 액션 1건. 빈 슬롯을 DONE으로 채운다."""
    data = load()
    data.setdefault("closes", []).append(
        {
            "at": time.strftime("%H:%M:%S"),
            "product": product,
            "platform": platform,
            "note": (note or "")[:120],
        }
    )
    for s in data.get("slots") or []:
        if s.get("status") != "DONE":
            s["status"] = "DONE"
            s["closed_product"] = product
            s["closed_platform"] = platform
            break
    save(data)
    return data


def summary() -> Dict[str, int]:
    data = load()
    done = sum(1 for s in data.get("slots") or [] if s.get("status") == "DONE")
    target = int(data.get("target") or DAILY_SALES_TARGET)
    return {"target": target, "done": done, "left": max(0, target - done)}
