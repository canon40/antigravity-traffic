"""수요 상위 일반 검색어에서 우리 상품의 실제 순위를 잰다.

브랜드 검색어 1위는 유입을 만들지 못한다. 상품을 모르는 사람이 치는 일반
검색어에서 몇 위인지가 실제 SEO 성적표다. 그걸 처음으로 측정한다.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import keyword_demand
from rank_tracker import append_history, check_product_rank, load_config

# 검색어에 들어 있는 말로 어느 상품을 붙일지 정한다.
CAR_TOKENS = ("자동차", "차량", "카", "유리막", "발수코팅", "워터스팟", "세차", "차")
BIKE_TOKENS = ("바이크", "오토바이", "헬멧")
LIVING_TOKENS = ("욕실", "싱크대", "주방", "가구", "타일", "세면대", "생활")

MAX_PAGES = 5  # 200위까지. 5위권 판단에는 충분하고 조회 부담이 작다.
DELAY_SEC = 5.0
WORK_TYPE = "수요 검색어 실측"


def product_for(keyword: str, products: dict[str, str]) -> tuple[str, str]:
    folded = keyword.replace(" ", "")
    for token in BIKE_TOKENS:
        if token in folded:
            return products["bike"], "퍼마코트 바이크"
    for token in LIVING_TOKENS:
        if token in folded:
            return products["living"], "듀라코트 리빙코트"
    for token in CAR_TOKENS:
        if token in folded:
            return products["car"], "퍼마코트 자동차"
    # 카테고리가 불분명하면 취급 폭이 가장 넓은 리빙코트로 본다.
    return products["living"], "듀라코트 리빙코트"


def main() -> int:
    config = load_config()
    products = {
        "living": "10713170202",
        "bike": "12639296730",
        "car": "12809532969",
    }

    payload = keyword_demand.discover(keyword_demand.default_seeds(config), config=config)
    top = payload[: int(sys.argv[1]) if len(sys.argv) > 1 else 14]
    print(f"수요 상위 {len(top)}개 실측 시작\n", flush=True)

    results = []
    blocked = 0
    for index, row in enumerate(top, 1):
        keyword = row["keyword"]
        product_id, product_name = product_for(keyword, products)
        rank, status = check_product_rank(keyword, product_id, max_pages=MAX_PAGES)

        if status == "blocked":
            blocked += 1
            print(f"[{index}/{len(top)}] {keyword} — 차단", flush=True)
            if blocked >= 2:
                print("연속 차단 — 중단", flush=True)
                break
            time.sleep(120)
            continue
        blocked = 0

        if status in ("timeout", "connection", "error"):
            print(f"[{index}/{len(top)}] {keyword} — 조회 실패({status})", flush=True)
            continue

        label = f"{rank}위" if rank else f"{MAX_PAGES * 40}위 밖"
        print(
            f"[{index}/{len(top)}] 수요 {row['demand_score']:>5}  {keyword} — {label}"
            f"  [{product_name}]",
            flush=True,
        )
        results.append({**row, "rank": rank, "product_name": product_name})

        append_history(
            keyword,
            config.get("store_name") or "나눔랩",
            rank if rank is not None else 10001,
            None,
            WORK_TYPE,
            f"상품 {product_id} · 수요 {row['demand_score']}",
        )
        time.sleep(DELAY_SEC)

    ranked = [r for r in results if r["rank"] is not None]
    print(f"\n■ 결과: {len(results)}개 측정 중 노출 {len(ranked)}개", flush=True)
    for row in sorted(ranked, key=lambda r: r["rank"]):
        print(f"    {row['rank']:>4}위  수요 {row['demand_score']:>5}  {row['keyword']}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
