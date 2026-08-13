# -*- coding: utf-8 -*-
"""하루 5주제 × 5플랫폼 = 25카드 파이프라인 상태.

첨부 v2.6 PRO 대시보드와 같은 격자.
제품 3편은 플랫폼 공유, 유입 2편은 플랫폼별 개별 톤.
서이추 순서: NAVER1 → NAVER2 → NAVER3 → TISTORY.
"""
from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.paths import PROJECT_ROOT

STATE_PATH = PROJECT_ROOT / "data" / "pipeline_matrix.json"

PLATFORMS = [
    {"id": "NAVER1", "label": "네이버1"},
    {"id": "NAVER2", "label": "네이버2"},
    {"id": "NAVER3", "label": "네이버3"},
    {"id": "TISTORY", "label": "티스토리"},
    {"id": "BLOGGER", "label": "구글 블로거"},
]

TOPICS = [
    {"id": "living", "label": "듀라코트 리빙코트", "kind": "product", "share": True},
    {"id": "car", "label": "퍼마코트 자동차", "kind": "product", "share": True},
    {"id": "bike", "label": "퍼마코트 바이크", "kind": "product", "share": True},
    {"id": "life", "label": "라이프·콘텐츠 유입", "kind": "inflow", "share": False},
    {"id": "trip", "label": "여행·맛집 유입", "kind": "inflow", "share": False},
]

SEICHU_ORDER = ["NAVER1", "NAVER2", "NAVER3", "TISTORY"]

# 발행 순서: vertical = 플랫폼 고정(세로) · horizontal = 주제 고정(가로)
# 세로: NAVER1에 리빙→차→바이크→유입2 후 NAVER2 … (로그인·창 전환 최소)
DEFAULT_WRITE_ORDER = "vertical"


def write_order_mode() -> str:
    import os

    raw = (os.getenv("BATCH_WRITE_ORDER") or DEFAULT_WRITE_ORDER).strip().lower()
    if raw in ("horizontal", "row", "topic", "가로"):
        return "horizontal"
    return "vertical"


def iter_write_pairs(
    topic_ids: Optional[List[str]] = None,
    platforms: Optional[List[str]] = None,
    *,
    order: Optional[str] = None,
) -> List[Dict[str, str]]:
    """글쓰기 작업 쌍 (topic_id, platform). 기본 세로=플랫폼 우선."""
    plats = [str(p).upper() for p in (platforms or [x["id"] for x in PLATFORMS])]
    topics = list(topic_ids or [t["id"] for t in TOPICS])
    mode = (order or write_order_mode()).lower()
    pairs: List[Dict[str, str]] = []
    if mode == "horizontal":
        for tid in topics:
            for plat in plats:
                pairs.append({"topic_id": tid, "platform": plat})
    else:
        for plat in plats:
            for tid in topics:
                pairs.append({"topic_id": tid, "platform": plat})
    return pairs


def _empty_cards() -> List[Dict[str, Any]]:
    cards = []
    for topic in TOPICS:
        for plat in PLATFORMS:
            cards.append(
                {
                    "id": f"{topic['id']}:{plat['id']}",
                    "topic_id": topic["id"],
                    "topic": topic["label"],
                    "kind": topic["kind"],
                    "platform": plat["id"],
                    "platform_label": plat["label"],
                    "status": "PENDING",
                    "title": "",
                    "chars": 0,
                    "seo": 92,
                    "retry": 0,
                    "agent": "AgentOrchestra",
                    "error": "",
                }
            )
    return cards


def load_state() -> Dict[str, Any]:
    today = date.today().isoformat()
    if STATE_PATH.is_file():
        try:
            data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
            if data.get("date") == today and len(data.get("cards") or []) == 25:
                return data
        except Exception:
            pass
    data = {
        "date": today,
        "goal_visitors": 1000,
        "cards": _empty_cards(),
        "circuit": {p["id"]: {"ok": True, "today": 0, "pct": 100} for p in PLATFORMS},
        "seichu_order": list(SEICHU_ORDER),
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    save_state(data)
    return data


def save_state(data: Dict[str, Any]) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    data["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    STATE_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def summary(data: Optional[Dict[str, Any]] = None) -> Dict[str, int]:
    data = data or load_state()
    cards = data.get("cards") or []
    done = sum(1 for c in cards if c.get("status") == "DONE")
    run = sum(1 for c in cards if c.get("status") in ("RUNNING", "WRITING"))
    err = sum(1 for c in cards if c.get("status") == "FAILED")
    return {
        "total": len(cards) or 25,
        "done": done,
        "running": run,
        "failed": err,
        "pending": max(0, (len(cards) or 25) - done - run - err),
        "pct": int(round(100 * done / max(1, len(cards) or 25))),
    }


def update_card(card_id: str, **fields) -> Dict[str, Any]:
    data = load_state()
    for c in data["cards"]:
        if c["id"] == card_id:
            c.update({k: v for k, v in fields.items() if v is not None})
            break
    save_state(data)
    return data


def topic_id_for_slot(slot: str) -> str:
    s = (slot or "").strip().lower()
    if s in ("living", "livingcoat"):
        return "living"
    if s in ("car", "auto"):
        return "car"
    if s in ("bike",):
        return "bike"
    if "home" in s or s == "life":
        return "life"
    if s.startswith("traffic") or "trip" in s or "travel" in s:
        return "trip"
    return "living"


def card_id(topic_id: str, platform: str) -> str:
    return f"{topic_id}:{str(platform or '').upper()}"


def reset_crash_cards() -> Dict[str, Any]:
    """프로세스 사망·UnboundLocal 실패는 회로를 열지 않고 PENDING으로 되돌린다."""
    data = load_state()
    n = 0
    for c in data.get("cards") or []:
        err = str(c.get("error") or "").lower()
        st = c.get("status")
        crash = (
            st == "RUNNING"
            or "shutdown" in err
            or "not associated with a value" in err
            or "unboundlocal" in err
        )
        if crash and st in ("FAILED", "RUNNING"):
            c["status"] = "PENDING"
            c["error"] = ""
            n += 1
    for row in (data.get("circuit") or {}).values():
        if isinstance(row, dict):
            row["ok"] = True
            row["pct"] = 100
    save_state(data)
    if n:
        try:
            print(f"[매트릭스] 크래시 카드 {n}장 PENDING 복구 · 회로 CLOSE", flush=True)
        except Exception:
            pass
    return data


def mark_platform_fail(platform: str) -> None:
    data = load_state()
    row = data.setdefault("circuit", {}).setdefault(
        platform, {"ok": True, "today": 0, "pct": 100}
    )
    row["ok"] = False
    row["pct"] = 0
    save_state(data)


def mark_platform_ok(platform: str, posted: bool = True) -> None:
    data = load_state()
    row = data.setdefault("circuit", {}).setdefault(
        platform, {"ok": True, "today": 0, "pct": 100}
    )
    if posted:
        row["today"] = int(row.get("today") or 0) + 1
    row["ok"] = True
    row["pct"] = 100
    save_state(data)
