# -*- coding: utf-8 -*-
"""상품명 변경의 전후 효과를 같은 잣대로 재는 고정 관찰 목록.

`measure_demand_keywords.py` 는 관찰 대상을 매번 네이버 자동완성에서 새로
뽑는다. 수요 상위를 따라가는 용도로는 맞지만, 상품명 변경의 효과를 재는 데는
쓸 수 없다. 자동완성 결과가 바뀌면 전후로 측정한 키워드 집합이 달라져
비교가 성립하지 않는다.

그래서 이 모듈은 목록을 코드에 고정한다. 상품명에서 **빠지는 토큰**도 같이
관찰하는 게 핵심이다. 추가한 토큰의 상승만 보면 잃은 것을 놓친다.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app_resources import get_storage_dir  # noqa: E402
from rank_tracker import append_history, check_product_rank, load_config  # noqa: E402

MAX_PAGES = 5
DELAY_SEC = 8
WORK_TYPE = "상품명관찰"

LIVING = "10713170202"
CAR = "12809532969"
BIKE = "12639296730"

# group: added(추가 토큰·상승 기대) / removed(삭제 토큰·하락 위험) / kept(유지·안정 기대)
WATCH: dict[str, list[tuple[str, str, str]]] = {
    "living": [
        # 개편안이 새로 넣는 토큰 — 화장실, 포세린타일
        ("화장실 코팅제", LIVING, "added"),
        ("화장실코팅", LIVING, "added"),
        ("포세린타일 코팅", LIVING, "added"),
        ("포세린타일 코팅제", LIVING, "added"),
        # 개편안에서 빠지는 토큰 — 발수코팅, 3중막
        ("발수코팅제", LIVING, "removed"),
        ("유리발수코팅제", LIVING, "removed"),
        ("발수코팅", LIVING, "removed"),
        # 그대로 두는 토큰 — 흔들리면 개편이 해를 끼친 것이다
        ("싱크대 코팅제", LIVING, "kept"),
        ("주방 코팅제", LIVING, "kept"),
        ("주방 코팅", LIVING, "kept"),
        ("주방욕실코팅", LIVING, "kept"),
        ("싱크대 코팅", LIVING, "kept"),
        ("욕실 코팅제", LIVING, "kept"),
        ("욕실 코팅", LIVING, "kept"),
        ("나노코팅", LIVING, "kept"),
    ],
    "car": [
        ("자동차 유리막코팅제", CAR, "kept"),
        ("자동차 발수코팅제", CAR, "kept"),
        ("셀프코팅", CAR, "kept"),
        ("차량 초발수", CAR, "kept"),
        ("물왁스", CAR, "added"),
        ("셀프 유리막코팅", CAR, "added"),
    ],
    "bike": [
        # 바이크는 일반 검색어 발판이 없다. 오토바이 계열이 이번 개편의 전부다.
        ("오토바이 코팅제", BIKE, "added"),
        ("오토바이코팅", BIKE, "added"),
        ("오토바이 발수코팅", BIKE, "added"),
        ("바이크 코팅제", BIKE, "kept"),
        ("바이크 초발수", BIKE, "kept"),
    ],
}


def baseline_path() -> str:
    return os.path.join(get_storage_dir(), "data", "title_watch_baseline.json")


def load_baseline() -> dict | None:
    try:
        with open(baseline_path(), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    return payload if payload.get("ranks") else None


def save_baseline(rows: list[dict], *, note: str) -> str:
    path = baseline_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "measured_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": note,
        "ranks": {row["keyword"]: row["rank"] for row in rows},
        "groups": {row["keyword"]: row["group"] for row in rows},
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return path


def _label(rank) -> str:
    return f"{rank}위" if rank else f"{MAX_PAGES * 40}위 밖"


def _delta(before, after) -> str:
    """순위는 작을수록 좋다. 표시는 사람이 읽는 방향에 맞춘다."""
    if before is None and after is None:
        return "변화 없음 (둘 다 권외)"
    if before is None:
        return f"신규 진입 → {after}위"
    if after is None:
        return f"이탈 ({before}위 → 권외)"
    if after == before:
        return f"{after}위 유지"
    if after < before:
        return f"▲ {before}위 → {after}위 ({before - after}계단 상승)"
    return f"▼ {before}위 → {after}위 ({after - before}계단 하락)"


def targets(products: list[str] | None) -> list[tuple[str, str, str, str]]:
    wanted = set(products) if products else set(WATCH)
    rows = []
    for key, entries in WATCH.items():
        if key not in wanted:
            continue
        for keyword, product_id, group in entries:
            rows.append((key, keyword, product_id, group))
    return rows


def measure(rows, *, verbose: bool = True) -> list[dict]:
    results: list[dict] = []
    blocked = 0
    config = load_config()
    store = config.get("store_name") or "나눔랩"

    for index, (key, keyword, product_id, group) in enumerate(rows, 1):
        rank, status = check_product_rank(keyword, product_id, max_pages=MAX_PAGES)

        if status == "blocked":
            blocked += 1
            if verbose:
                print(f"[{index}/{len(rows)}] {keyword} — 차단", flush=True)
            # 차단 상태에서 계속 두드리면 차단이 길어진다.
            if blocked >= 2:
                print("연속 차단 — 중단한다. 측정값이 없으면 기준선을 쓰지 않는다.", flush=True)
                break
            time.sleep(120)
            continue
        blocked = 0

        if status in ("timeout", "connection", "error"):
            if verbose:
                print(f"[{index}/{len(rows)}] {keyword} — 조회 실패({status})", flush=True)
            continue

        if verbose:
            print(
                f"[{index}/{len(rows)}] {key:6} {group:7} {keyword} — {_label(rank)}",
                flush=True,
            )
        results.append({"product": key, "keyword": keyword, "rank": rank, "group": group})
        append_history(keyword, store, rank if rank is not None else 10001, None, WORK_TYPE, key)
        time.sleep(DELAY_SEC)

    return results


def render(results: list[dict], baseline: dict | None) -> str:
    lines: list[str] = []
    by_group: dict[str, list[dict]] = {}
    for row in results:
        by_group.setdefault(row["group"], []).append(row)

    heading = {
        "added": "추가 토큰 — 상승을 기대하는 검색어",
        "removed": "삭제 토큰 — 하락 위험을 감시하는 검색어",
        "kept": "유지 토큰 — 흔들리면 안 되는 검색어",
    }
    for group in ("added", "removed", "kept"):
        rows = by_group.get(group)
        if not rows:
            continue
        lines.append(f"\n■ {heading[group]}")
        for row in sorted(rows, key=lambda r: (r["rank"] is None, r["rank"] or 0)):
            text = f"    {row['keyword']:20} {_label(row['rank']):>10}"
            if not baseline:
                pass
            elif row["keyword"] in baseline["ranks"]:
                text += f"   {_delta(baseline['ranks'][row['keyword']], row['rank'])}"
            else:
                # 기준선에 없는 건 변경 전에 재보지 못한 것이다. 비교할 수 없음을
                # 밝혀야 상승으로 잘못 읽지 않는다.
                text += "   기준선 없음 (변경 전 미측정)"
            lines.append(text)
    return "\n".join(lines)


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="상품명 변경 전후 고정 관찰")
    parser.add_argument("--product", action="append", help="living/car/bike")
    parser.add_argument(
        "--set-baseline",
        action="store_true",
        help="이번 측정을 기준선으로 저장한다 (상품명 변경 전에 한 번)",
    )
    parser.add_argument("--list", action="store_true", help="관찰 목록만 출력")
    args = parser.parse_args(argv)

    rows = targets(args.product)
    if args.list:
        for key, keyword, product_id, group in rows:
            print(f"  {key:6} {group:7} {keyword}")
        print(f"\n총 {len(rows)}개")
        return 0

    baseline = load_baseline()
    if baseline:
        print(f"기준선: {baseline['measured_at']} ({len(baseline['ranks'])}개)")
    else:
        print("기준선 없음")

    print(f"\n{len(rows)}개 측정 시작 (건당 {DELAY_SEC}초 대기)\n", flush=True)
    results = measure(rows)

    if not results:
        print("\n측정된 항목이 없다. 차단 상태이면 시간을 두고 다시 실행한다.")
        return 1

    print(render(results, baseline))

    if args.set_baseline:
        if baseline:
            print(
                f"\n기준선이 이미 있다({baseline['measured_at']}). 새로 잡으려면"
                f" {baseline_path()} 를 지운다."
            )
        else:
            path = save_baseline(results, note="상품명 변경 전 기준선")
            print(f"\n기준선 저장: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
