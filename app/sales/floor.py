# -*- coding: utf-8 -*-
"""영업 플로어 — 총괄 지휘로 하루 5건 슬롯 + 방문자 1,000 파이프라인 기동."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List

from app.paths import PROJECT_ROOT
from app.sales.playbook import huddle_minutes, DAILY_SLOTS, VISITOR_GOAL, DAILY_SALES_TARGET
from app.sales.quota import load, save, summary, _empty


def reset_quota_for_today(*, force: bool = True) -> Dict[str, Any]:
    """가짜 DONE을 지우고 오늘 슬롯을 PENDING으로 연다."""
    if force:
        data = _empty()
        save(data)
        return data
    return load()


def brief_sales_team() -> Dict[str, Any]:
    """부장3 영업 회의 브리핑 + 인사 충원."""
    try:
        from app.org.personnel import ensure_staff

        ensure_staff("sales_floor")
    except Exception:
        pass
    h = huddle_minutes()
    q = summary()
    return {
        "commander": h["commander"],
        "visitor_goal": VISITOR_GOAL,
        "sales_target": DAILY_SALES_TARGET,
        "huddle": h["decision"],
        "slots": h["slots"],
        "icp": h["icp"],
        "quota": q,
        "livingcoat_truth": (
            "듀라코트 리빙코트는 벽/벽지용이 아니다. "
            "욕실·유리·타일·수전·세면대·싱크볼·가전에만 바른다."
        ),
    }


def assign_slots() -> List[Dict[str, Any]]:
    data = load()
    out = []
    for s in data.get("slots") or []:
        if s.get("status") == "PENDING":
            s["status"] = "ASSIGNED"
            s["assigned_at"] = time.strftime("%H:%M:%S")
            out.append(dict(s))
    save(data)
    return out


def run_sales_day(*, publish: bool = True, upload_video: bool = False) -> Dict[str, Any]:
    """
    1) 회의 브리핑
    2) 쿼터 리셋·슬롯 배정
    3) 제품3+유입2 원클릭 일괄 (방문자 1,000 퍼널)
    """
    brief = brief_sales_team()
    reset_quota_for_today(force=True)
    assigned = assign_slots()
    print("[영업] 총괄 브리핑", flush=True)
    print(f"  목표 방문자 {VISITOR_GOAL} · 판매 {DAILY_SALES_TARGET}건", flush=True)
    print(f"  {brief['livingcoat_truth']}", flush=True)
    print(f"  슬롯 배정 {len(assigned)}건", flush=True)
    for s in assigned:
        print(f"    - {s.get('id')} {s.get('product')} → {s.get('platform')} ({s.get('persona')})", flush=True)

    from app.circuit_breaker import clear_stop
    from app.pipeline.one_click_pipeline import run_one_click_batch_sync

    clear_stop()
    os.environ.setdefault("AUTO_CONFIRM", "1")
    os.environ.setdefault("ONE_CLICK_FANOUT_PLATFORMS", "1")
    os.environ.setdefault("ONE_CLICK_UPLOAD_VIDEO", "0" if not upload_video else "1")
    # 쇼츠는 폴더에서 환류. Studio는 네이버 글쓰기와 충돌 방지
    os.environ.setdefault("YOUTUBE_SKIP_STUDIO", "1")
    os.environ.setdefault("SHORTS_PREFER_EXISTING", "1")

    print("[영업] 원클릭 배치 시작 (제품3+유입2 × 플랫폼)", flush=True)
    res = run_one_click_batch_sync(unique_count=5, publish=publish, upload_video=upload_video)

    # 성공한 플랫폼만큼 슬롯 클로즈 시도
    try:
        from app.sales.quota import record_close

        ok_n = int((res or {}).get("success") or 0)
        for i, s in enumerate(DAILY_SLOTS):
            if i < ok_n:
                record_close(s["product"], s["platform"], note="sales_floor_batch")
    except Exception:
        pass

    out = {
        "brief": brief,
        "assigned": assigned,
        "batch": {
            "success": (res or {}).get("success"),
            "total": (res or {}).get("total"),
            "ok": (res or {}).get("ok"),
        },
        "quota": summary(),
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    report = PROJECT_ROOT / "data" / "sales_floor_report.json"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[영업] 종료 success={(res or {}).get('success')}/{(res or {}).get('total')} → {report}", flush=True)
    return out


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--brief", action="store_true")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--run", action="store_true")
    p.add_argument("--no-publish", action="store_true")
    args = p.parse_args()
    if args.reset:
        print(json.dumps(reset_quota_for_today(), ensure_ascii=False, indent=2))
    if args.brief or not (args.run or args.reset):
        print(json.dumps(brief_sales_team(), ensure_ascii=False, indent=2))
    if args.run:
        run_sales_day(publish=not args.no_publish, upload_video=False)
