"""추적 중인 키워드를 실측해 이력을 갱신한다.

2026-06-29 전수 스캔은 상품 ID 매핑을 바로잡기 전에 측정된 값이라 자동차·
바이크 키워드가 엉뚱한 상품으로 조회됐을 수 있다. 실제로 `퍼마코트 자동차`는
기록상 1위였지만 실측은 4위였다. 그래서 이력에 의존하지 않고 다시 잰다.

목표 순위에 가까운 키워드부터 재므로, 중간에 차단되더라도 가장 중요한 값은
확보된다.
"""

from __future__ import annotations

import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import keyword_top5 as top5
from rank_tracker import append_history, check_product_rank, load_config

# 페이지 사이 간격. 짧게 하면 403 이 빨라진다.
DELAY_SEC = 6.0
MAX_PAGES = 13
WORK_TYPE = "매핑 교정 후 실측"


def targets(config: dict) -> list[dict]:
    plan = top5.build_top5_plan(top5.collect_rows(config), target=5)
    rows = [item for item in plan["items"] if item["tier"] != "long"]
    rows.sort(key=lambda item: (item["gap"] if item["gap"] is not None else 9999))
    return rows


def main() -> int:
    config = load_config()
    rows = targets(config)
    print(f"실측 대상 {len(rows)}개 (목표 근접순)", flush=True)

    blocked = 0
    for index, item in enumerate(rows, 1):
        keyword = item["keyword"]
        product_id = str(item.get("product_id") or "").strip()
        if not product_id:
            print(f"[{index}/{len(rows)}] {keyword} — 상품 ID 없음, 건너뜀", flush=True)
            continue

        rank, status = check_product_rank(keyword, product_id, max_pages=MAX_PAGES)
        old = item["rank"]

        if status == "blocked":
            blocked += 1
            print(f"[{index}/{len(rows)}] {keyword} — 차단", flush=True)
            if blocked >= 2:
                print("연속 차단 — 중단한다. 남은 키워드는 나중에 다시 잰다.", flush=True)
                return 2
            time.sleep(120)
            continue
        blocked = 0

        if status in ("timeout", "connection", "error"):
            print(f"[{index}/{len(rows)}] {keyword} — 조회 실패({status})", flush=True)
            continue

        # 미노출은 이력 형식에 맞춰 10001 로 적는다.
        recorded = rank if rank is not None else 10001
        delta = "" if old is None else f" (기록 {old}위)"
        label = f"{rank}위" if rank else "미노출"
        print(f"[{index}/{len(rows)}] {keyword} — {label}{delta}", flush=True)

        append_history(
            keyword,
            config.get("store_name") or "나눔랩",
            recorded,
            old,
            WORK_TYPE,
            f"상품 {product_id}",
        )
        time.sleep(DELAY_SEC)

    print("실측 완료", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
