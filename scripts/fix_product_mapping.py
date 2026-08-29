# -*- coding: utf-8 -*-
"""상품ID·상품명 오매핑 교정.

스토어 실측 결과 (2026-08-29):
    10713170202  듀라코트 리빙코트   (욕실·주방·싱크대)
    12639296730  퍼마코트 바이크     (퀵 바이크 초발수)
    12809532969  퍼마코트 자동차     (티탄 9H 유리막)

기존 설정은 ``12639296730`` 을 자동차로 적어 두고 자동차 키워드를 전부 거기에
묶어 두었다. 실제로는 바이크 상품이므로 자동차 키워드의 순위를 엉뚱한 상품
기준으로 조회해 왔다. 여기서 상품명과 키워드 소속을 함께 바로잡는다.

없는 상품(나눔랩 코팅제 A~D 등)에 붙어 있던 키워드도 3종 중 하나로 옮긴다.

기본은 미리보기다. 실제로 쓰려면 ``--apply`` 를 준다.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

LIVING = "10713170202"
BIKE = "12639296730"
CAR = "12809532969"

PRODUCTS = [
    {
        "id": LIVING,
        "name": "듀라코트 리빙코트",
        "url": f"https://smartstore.naver.com/nanumlab/products/{LIVING}",
    },
    {
        "id": BIKE,
        "name": "퍼마코트 바이크",
        "url": f"https://smartstore.naver.com/nanumlab/products/{BIKE}",
    },
    {
        "id": CAR,
        "name": "퍼마코트 자동차",
        "url": f"https://smartstore.naver.com/nanumlab/products/{CAR}",
    },
]

_BIKE_TOKENS = ("바이크", "오토바이", "헬멧", "스쿠터", "카울", "머플러", "라이딩")
_LIVING_TOKENS = (
    "리빙", "듀라", "욕실", "주방", "싱크", "가구", "타일", "소파", "대리석",
    "물때", "세면대", "식탁", "인덕션", "가전", "원목", "나무", "곰팡이",
    "입주청소", "상판", "실내코팅", "샤워",
)

# 상품명이 키워드 자리에 잘못 들어간 항목 — 검색어로서 의미가 없다.
_JUNK = ("나눔랩 관련 상품", "나눔랩 코팅제 A", "나눔랩 코팅제 B",
         "나눔랩 코팅제 C", "나눔랩 코팅제 D", "나눔랩 코팅 상품")


def classify(keyword: str) -> str:
    """키워드 → 3종 상품ID. 애매하면 자동차(주력)로 보낸다."""
    blob = (keyword or "").lower()
    if any(t in blob for t in _BIKE_TOKENS):
        return BIKE
    if any(t in blob for t in _LIVING_TOKENS):
        return LIVING
    return CAR


def is_junk(keyword: str) -> bool:
    kw = (keyword or "").strip()
    return not kw or any(j in kw for j in _JUNK)


def _fix_keyword_list(entries, store_name: str) -> tuple[list[dict], list[dict], list[str]]:
    """(교정된 목록, 변경 내역, 제거된 키워드)."""
    fixed: list[dict] = []
    changes: list[dict] = []
    dropped: list[str] = []
    seen: set[tuple[str, str]] = set()

    for entry in entries or []:
        if isinstance(entry, str):
            keyword, old_pid = entry.strip(), ""
        elif isinstance(entry, dict):
            keyword = str(entry.get("keyword") or "").strip()
            old_pid = str(entry.get("product_id") or "").strip()
        else:
            continue

        if is_junk(keyword):
            dropped.append(keyword)
            continue

        new_pid = classify(keyword)
        key = (keyword, new_pid)
        if key in seen:
            dropped.append(f"{keyword} (중복)")
            continue
        seen.add(key)

        if old_pid != new_pid:
            changes.append({"keyword": keyword, "from": old_pid, "to": new_pid})
        fixed.append({"keyword": keyword, "store_name": store_name, "product_id": new_pid})

    return fixed, changes, dropped


def fix_config(data: dict) -> tuple[dict, dict]:
    store_name = data.get("store_name") or "나눔랩"
    out = dict(data)
    report: dict = {"products_before": [], "changes": {}, "dropped": {}}

    for product in data.get("products") or []:
        report["products_before"].append(f"{product.get('id')} = {product.get('name')}")
    out["products"] = [dict(p) for p in PRODUCTS]

    for key in ("priority_keywords", "keywords"):
        fixed, changes, dropped = _fix_keyword_list(data.get(key), store_name)
        out[key] = fixed
        report["changes"][key] = changes
        report["dropped"][key] = dropped

    out["product_urls"] = {p["id"]: p["url"] for p in PRODUCTS}
    out["product_mapping_fixed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return out, report


def _summarize(path: Path, report: dict, out: dict) -> None:
    print(f"\n===== {path.name}")
    print("  상품명 교정:")
    for line in report["products_before"]:
        print(f"    - {line}")
    print("  →")
    for product in PRODUCTS:
        print(f"    + {product['id']} = {product['name']}")

    for key in ("priority_keywords", "keywords"):
        changes = report["changes"][key]
        dropped = report["dropped"][key]
        print(f"\n  {key}: {len(out[key])}개 (소속변경 {len(changes)} · 제거 {len(dropped)})")
        for change in changes:
            print(f"    {change['from'] or '(없음)'} → {change['to']}  {change['keyword']}")
        for kw in dropped:
            print(f"    제거: {kw}")

    counts: dict[str, int] = {}
    for entry in out["keywords"]:
        counts[entry["product_id"]] = counts.get(entry["product_id"], 0) + 1
    print("\n  최종 keywords 분포:")
    names = {p["id"]: p["name"] for p in PRODUCTS}
    for pid, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(f"    {names.get(pid, pid)}: {n}개")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="상품ID·상품명 오매핑 교정")
    parser.add_argument("--apply", action="store_true", help="실제로 파일에 쓴다 (기본은 미리보기)")
    parser.add_argument("--files", nargs="*", default=["config.json", "config.defaults.json"])
    args = parser.parse_args(argv)

    for name in args.files:
        path = _ROOT / name
        if not path.is_file():
            print(f"[SKIP] 없음: {path}")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        out, report = fix_config(data)
        _summarize(path, report, out)

        if args.apply:
            backup = path.with_suffix(path.suffix + f".bak-{datetime.now():%Y%m%d_%H%M%S}")
            shutil.copy2(path, backup)
            path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"\n  ✅ 적용 완료 (백업: {backup.name})")
        else:
            print("\n  (미리보기 — 적용하려면 --apply)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
