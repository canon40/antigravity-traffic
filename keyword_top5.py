# -*- coding: utf-8 -*-
"""5위권 진입 공략 플랜.

이미 상위에 올라 있는 키워드를 골라 목표 순위(기본 5위) 안으로 밀어 넣는
작업 순서를 만든다. 순위 조회·이력은 ``rank_tracker`` 를 그대로 재사용한다.

전략: 미노출 키워드를 새로 띄우는 비용이 상위권 키워드를 몇 계단 올리는
비용보다 훨씬 크다. 그래서 목표에 가까운 키워드부터 공략한다.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime

from app_resources import get_storage_dir
from rank_tracker import (
    check_product_rank,
    format_rank_label,
    get_keyword_rank_summary,
    load_config,
    load_rank_overview,
    normalize_rank,
)

DEFAULT_TARGET = 5

# (상한 순위, 티어 키, 라벨, 권장 액션) — 목표 순위 대비 남은 거리로 판정한다.
_TIERS = (
    (3, "locked", "목표 달성", "유지 트래픽만"),
    (10, "strike", "즉시 공략", "집중 트래픽 + 상품명·태그 정밀 교정"),
    (30, "near", "단기 공략", "트래픽 + 블로그 백링크 2~3건"),
    (100, "mid", "중기 공략", "블로그 시리즈 + 리뷰 유입"),
)
_FALLBACK_TIER = ("long", "장기 공략", "신규 콘텐츠부터 구축")

_TIER_ORDER = {"strike": 0, "near": 1, "mid": 2, "long": 3, "locked": 4}

# 자사 브랜드·상품명 토큰. 이걸 포함한 검색어는 사실상 우리 상품만 걸리므로
# 1위를 해도 SEO 성과가 아니다. 검색하는 사람이 이미 상품을 알고 있다는 뜻이다.
BRAND_TOKENS = (
    "퍼마코트",
    "듀라코트",
    "리빙코트",
    "나눔랩",
    "permacoat",
    "duracoat",
    "nanumlab",
)


def brand_tokens_from_config(config=None) -> list[str]:
    """설정의 스토어명·상품명에서 브랜드 토큰을 추가로 끌어온다."""
    config = config or load_config()
    tokens: list[str] = []
    store = str(config.get("store_name") or "").strip()
    if store:
        tokens.append(store)
    for product in config.get("products") or []:
        name = str((product or {}).get("name") or "").strip()
        if name:
            tokens.append(name)
    tokens.extend(str(t).strip() for t in (config.get("brand_tokens") or []) if str(t).strip())
    return tokens


def is_brand_keyword(keyword: str, extra_tokens=()) -> bool:
    """브랜드·상품명이 박힌 검색어인지."""
    folded = str(keyword or "").replace(" ", "").lower()
    if not folded:
        return False
    tokens = list(BRAND_TOKENS) + [str(t).replace(" ", "").lower() for t in extra_tokens if t]
    return any(token and token in folded for token in tokens)


def _tier_for(rank: int | None, target: int) -> tuple[str, str, str]:
    """현재 순위를 티어로 분류. rank 는 정규화된 값 또는 None(미노출)."""
    if rank is None:
        return _FALLBACK_TIER
    if rank <= target:
        return _TIERS[0][1], _TIERS[0][2], _TIERS[0][3]
    for limit, key, label, action in _TIERS[1:]:
        if rank <= limit:
            return key, label, action
    return _FALLBACK_TIER


def _priority(rank: int | None, target: int) -> float:
    """낮을수록 먼저 공략. 목표까지 남은 계단 수가 곧 비용이다."""
    if rank is None:
        return 9999.0
    if rank <= target:
        return -1.0
    return float(rank - target)


def build_top5_plan(
    rows: list[dict],
    *,
    target: int = DEFAULT_TARGET,
    brand_tokens=(),
) -> dict:
    """순위 행 목록 → 공략 플랜.

    rows 의 각 항목은 ``keyword`` 와 순위 필드(``rank`` 또는 ``last_rank``)를
    가져야 한다. ``product_id`` / ``product_name`` / ``store_name`` 은 있으면 쓴다.

    브랜드 검색어는 따로 표시하고 성과 집계에서 뺀다. 자기 상품명으로 1위를
    하는 건 검색 유입을 만들지 못하므로 SEO 지표로 쓸 수 없다.
    """
    target = max(1, int(target or DEFAULT_TARGET))
    items: list[dict] = []
    for row in rows or []:
        keyword = str(row.get("keyword") or "").strip()
        if not keyword:
            continue
        raw = row.get("rank") if "rank" in row else row.get("last_rank")
        rank = normalize_rank(raw)
        tier, tier_label, action = _tier_for(rank, target)
        brand = is_brand_keyword(keyword, brand_tokens)
        items.append({
            "keyword": keyword,
            "store_name": row.get("store_name") or "",
            "product_id": str(row.get("product_id") or ""),
            "product_name": row.get("product_name") or "",
            "rank": rank,
            "rank_label": format_rank_label(raw),
            "gap": None if rank is None else max(0, rank - target),
            "tier": tier,
            "tier_label": tier_label,
            "action": action,
            "brand": brand,
            "priority": _priority(rank, target),
        })

    # 브랜드 검색어를 뒤로 밀어 일반 검색어가 먼저 공략되게 한다.
    items.sort(key=lambda x: (x["brand"], _TIER_ORDER.get(x["tier"], 9), x["priority"], x["keyword"]))
    counts = {key: 0 for key in _TIER_ORDER}
    generic_counts = {key: 0 for key in _TIER_ORDER}
    for item in items:
        counts[item["tier"]] = counts.get(item["tier"], 0) + 1
        if not item["brand"]:
            generic_counts[item["tier"]] += 1

    generic = [i for i in items if not i["brand"]]
    return {
        "target": target,
        "built_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total": len(items),
        "counts": counts,
        "generic_counts": generic_counts,
        "generic_total": len(generic),
        "brand_total": len(items) - len(generic),
        # 성과는 일반 검색어 기준으로만 센다.
        "in_target": generic_counts.get("locked", 0),
        "in_target_brand": counts.get("locked", 0) - generic_counts.get("locked", 0),
        "queue": [i for i in items if i["tier"] != "locked" and not i["brand"]],
        "items": items,
    }


def _overview_ranks() -> dict[str, int]:
    """``rank_latest_summary.json`` 의 키워드별 순위.

    ``get_keyword_rank_summary`` 는 이력 CSV 만 보므로 마지막 전수 스캔 결과가
    누락된다. 둘을 합쳐야 실제 최신 순위가 나온다.
    """
    overview = load_rank_overview()
    ranks: dict[str, int] = {}
    for row in overview.get("top100_keywords") or []:
        keyword = str(row.get("keyword") or "").strip()
        rank = normalize_rank(row.get("rank"))
        if keyword and rank is not None:
            ranks[keyword] = rank
    return ranks


def collect_rows(
    config=None,
    *,
    live: bool = False,
    product_ids: set[str] | None = None,
    limit: int | None = None,
    logger=None,
) -> list[dict]:
    """공략 대상 키워드의 현재 순위를 모은다.

    live=False 면 저장된 이력과 마지막 전수 스캔 결과를 합쳐 즉시 끝난다.
    live=True 면 네이버를 직접 조회해 최신 순위로 갱신한다.
    """
    config = config or load_config()
    rows = get_keyword_rank_summary(config)
    blocked = {str(k).strip() for k in (config.get("keyword_blocklist") or []) if str(k).strip()}
    if blocked:
        rows = [r for r in rows if str(r.get("keyword") or "").strip() not in blocked]
    cached = _overview_ranks()
    if cached:
        merged = []
        for row in rows:
            if normalize_rank(row.get("last_rank")) is None:
                hit = cached.get(str(row.get("keyword") or "").strip())
                if hit is not None:
                    row = {**row, "last_rank": hit}
            merged.append(row)
        rows = merged
    if product_ids:
        rows = [r for r in rows if str(r.get("product_id") or "") in product_ids]
    if not live:
        return rows[:limit] if limit else rows

    # 조회 예산이 한정적이므로 일반 검색어를, 그중에서도 상위인 것부터 재조회한다.
    # 브랜드 검색어는 이미 1위라 다시 재도 얻는 정보가 없다.
    tokens = brand_tokens_from_config(config)
    rows.sort(key=lambda r: (
        is_brand_keyword(r.get("keyword"), tokens),
        _priority(normalize_rank(r.get("last_rank")), DEFAULT_TARGET),
    ))
    if limit:
        rows = rows[:limit]

    fresh: list[dict] = []
    for row in rows:
        pid = str(row.get("product_id") or "").strip()
        if not pid:
            fresh.append(row)
            continue
        rank, status = check_product_rank(row["keyword"], pid, logger=logger, config=config)
        if status in ("blocked", "timeout", "connection", "error"):
            if logger:
                logger(f"      ⚠️ {row['keyword']} 조회 실패({status}) — 저장된 순위 사용")
            fresh.append(row)
            continue
        fresh.append({**row, "last_rank": rank})
    return fresh


def render_report(plan: dict) -> str:
    target = plan["target"]
    counts = plan["counts"]
    generic = plan.get("generic_counts") or counts
    lines = [
        f"■ {target}위권 진입 공략 플랜  ({plan['built_at']})",
        f"  일반 검색어 {plan.get('generic_total', plan['total'])}개"
        f" · {target}위권 달성 {plan['in_target']}개",
        f"  즉시 {generic.get('strike', 0)} · 단기 {generic.get('near', 0)}"
        f" · 중기 {generic.get('mid', 0)} · 장기 {generic.get('long', 0)}",
        f"  (브랜드 검색어 {plan.get('brand_total', 0)}개는 집계 제외"
        f" — {target}위권 {plan.get('in_target_brand', 0)}개)",
        "",
    ]
    shown = {"locked": "✅ 이미 목표 달성", "strike": "🔥 즉시 공략", "near": "⚡ 단기 공략",
             "mid": "🌱 중기 공략", "long": "🧱 장기 공략"}
    for tier in ("locked", "strike", "near", "mid", "long"):
        group = [i for i in plan["items"] if i["tier"] == tier and not i.get("brand")]
        if not group:
            continue
        lines.append(f"{shown[tier]} ({len(group)}개)")
        for item in group:
            gap = "-" if item["gap"] is None else f"{item['gap']:+d}계단"
            name = item["product_name"] or item["product_id"] or "-"
            lines.append(f"    {item['rank_label']:>18}  {gap:>9}  {item['keyword']}  [{name}]")
            if tier not in ("locked",):
                lines.append(f"{'':>32}→ {item['action']}")
        lines.append("")

    brand = [i for i in plan["items"] if i.get("brand")]
    if brand:
        lines.append(f"🏷️ 브랜드 검색어 ({len(brand)}개) — 참고용, 성과 아님")
        for item in brand:
            name = item["product_name"] or item["product_id"] or "-"
            lines.append(f"    {item['rank_label']:>18}  {item['keyword']}  [{name}]")
        lines.append("")
    return "\n".join(lines)


def plan_path() -> str:
    return os.path.join(get_storage_dir(), "data", "keyword_top5_plan.json")


def save_plan(plan: dict) -> str:
    path = plan_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    return path


def load_plan() -> dict:
    path = plan_path()
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def block_keyword(keyword: str, reason: str = "") -> bool:
    """쇼핑 상품이 노출되지 않는 검색어를 공략 대상에서 제외한다.

    상품 카드가 없는 검색어는 몇 위를 목표로 삼는 것 자체가 불가능하므로
    트래픽·콘텐츠 예산을 쓰면 그대로 낭비다.
    """
    from rank_tracker import save_config

    keyword = (keyword or "").strip()
    if not keyword:
        return False
    config = load_config()
    blocked = list(config.get("keyword_blocklist") or [])
    if keyword in blocked:
        return False
    blocked.append(keyword)
    config["keyword_blocklist"] = blocked
    notes = dict(config.get("keyword_blocklist_notes") or {})
    notes[keyword] = reason or "상품 검색 결과가 아님"
    config["keyword_blocklist_notes"] = notes
    save_config(config)
    return True


def focus_keywords_from_plan(plan: dict, *, tiers=("strike", "near", "mid"), limit: int | None = None) -> list[str]:
    """플랜에서 트래픽을 몰아줄 키워드를 공략 순서대로 뽑는다.

    브랜드 검색어는 제외한다. 이미 1위인 자사 상품명에 트래픽을 쓰면 검색
    유입이 늘지 않는다.
    """
    picks = [
        i["keyword"]
        for i in plan.get("items") or []
        if i.get("tier") in tiers and not i.get("brand")
    ]
    return picks[:limit] if limit else picks


def apply_focus(plan: dict, *, tiers=("strike", "near", "mid"), limit: int | None = None) -> list[str]:
    """공략 대상을 ``config["focus_keywords"]`` 에 기록.

    ``pick_traffic_target`` 이 이 목록을 최우선으로 읽어 트래픽을 배분한다.
    """
    from rank_tracker import save_config

    keywords = focus_keywords_from_plan(plan, tiers=tiers, limit=limit)
    config = load_config()
    config["focus_keywords"] = keywords
    config["focus_target_rank"] = plan.get("target", DEFAULT_TARGET)
    config["focus_updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    save_config(config)
    return keywords


def _resolve_product_ids(config, names: list[str] | None) -> set[str]:
    """--product 인자(상품명 조각 또는 ID) → product_id 집합."""
    if not names:
        return set()
    wanted = set()
    products = config.get("products") or []
    for token in names:
        needle = token.strip().lower()
        if not needle:
            continue
        if needle.isdigit():
            wanted.add(needle)
            continue
        for product in products:
            if needle in str(product.get("name") or "").lower():
                wanted.add(str(product.get("id") or ""))
    return {p for p in wanted if p}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="키워드 5위권 진입 공략 플랜 생성")
    parser.add_argument("--target", type=int, default=DEFAULT_TARGET, help="목표 순위 (기본 5)")
    parser.add_argument("--live", action="store_true", help="네이버를 직접 조회해 최신 순위로 갱신")
    parser.add_argument("--limit", type=int, default=None, help="조회할 키워드 수 상한")
    parser.add_argument("--product", action="append", default=None,
                        help="상품명 조각 또는 상품ID로 대상 한정 (반복 지정 가능)")
    parser.add_argument("--json", action="store_true", help="플랜 JSON 을 표준출력으로")
    parser.add_argument("--set-focus", action="store_true",
                        help="공략 대상을 config.focus_keywords 에 기록해 트래픽을 몰아준다")
    parser.add_argument("--focus-limit", type=int, default=None, help="집중 공략 키워드 수 상한")
    args = parser.parse_args(argv)

    config = load_config()
    product_ids = _resolve_product_ids(config, args.product)
    if args.product and not product_ids:
        print(f"[ERR] --product 값을 상품으로 해석하지 못했습니다: {args.product}")
        return 1

    def log(msg):
        print(msg, flush=True)

    rows = collect_rows(
        config,
        live=args.live,
        product_ids=product_ids or None,
        limit=args.limit,
        logger=log if args.live else None,
    )
    plan = build_top5_plan(rows, target=args.target, brand_tokens=brand_tokens_from_config(config))
    path = save_plan(plan)

    focus: list[str] = []
    if args.set_focus:
        focus = apply_focus(plan, limit=args.focus_limit)

    if args.json:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
    else:
        print(render_report(plan))
        print(f"플랜 저장: {path}")
        if args.set_focus:
            print(f"집중 공략 {len(focus)}개를 config.focus_keywords 에 기록:")
            for i, keyword in enumerate(focus, 1):
                print(f"    {i}. {keyword}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
