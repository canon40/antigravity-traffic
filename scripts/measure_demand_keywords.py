"""수요 상위 일반 검색어에서 우리 상품의 실제 순위를 잰다.

브랜드 검색어 1위는 유입을 만들지 못한다. 상품을 모르는 사람이 치는 일반
검색어에서 몇 위인지가 실제 SEO 성적표다. 그걸 처음으로 측정한다.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import keyword_demand
from app_resources import get_storage_dir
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


def baseline_path() -> str:
    return os.path.join(get_storage_dir(), "data", "demand_rank_baseline.json")


def load_baseline() -> dict | None:
    try:
        with open(baseline_path(), encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, ValueError):
        return None
    return payload if payload.get("ranks") else None


def save_baseline(results: list[dict], *, replace: bool) -> str | None:
    """기준선은 처음 한 번만 쓴다.

    상품명을 바꾼 뒤의 측정으로 기준선을 덮으면 비교 대상이 사라진다. 새
    기준선을 잡으려면 파일을 지우고 다시 측정한다.
    """
    if not replace:
        return None
    path = baseline_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "measured_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "note": "상품명 변경 전 기준선. 새로 잡으려면 이 파일을 삭제한다.",
        "ranks": {row["keyword"]: row["rank"] for row in results},
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return path


def _label(rank) -> str:
    return f"{rank}위" if rank else f"{MAX_PAGES * 40}위 밖"


def render_diff(before: dict, results: list[dict]) -> str:
    lines = []
    for row in results:
        keyword = row["keyword"]
        if keyword not in before:
            lines.append(f"    {_label(row['rank']):>10}  {keyword}  (신규)")
            continue
        old, new = before[keyword], row["rank"]
        if old == new:
            lines.append(f"    {_label(new):>10}  {keyword}  변동 없음")
        elif old is None:
            lines.append(f"    {_label(new):>10}  {keyword}  ▲ 신규 진입")
        elif new is None:
            lines.append(f"    {_label(new):>10}  {keyword}  ▼ 이탈 (이전 {old}위)")
        else:
            arrow = "▲" if new < old else "▼"
            lines.append(
                f"    {_label(new):>10}  {keyword}  {arrow} {abs(old - new)}계단 (이전 {old}위)"
            )
    return "\n".join(lines) if lines else "    비교할 항목이 없다."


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

    baseline = load_baseline()
    if baseline:
        print(f"\n■ 기준선 대비 ({baseline['measured_at']})", flush=True)
        print(render_diff(baseline["ranks"], results), flush=True)
    else:
        print("\n■ 기준선이 없어 이번 측정을 기준선으로 저장한다.", flush=True)

    path = save_baseline(results, replace=not baseline)
    if path:
        print(f"기준선: {path}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
