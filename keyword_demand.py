# -*- coding: utf-8 -*-
"""수요 기반 일반 검색어 발굴.

브랜드명으로 1위를 하는 건 SEO 성과가 아니다. 그 검색어를 치는 사람은 이미
상품을 알고 있어서 새 유입이 생기지 않는다. 실제로 필요한 건 상품을 모르는
사람이 치는 일반 검색어에서 올라오는 것이다.

네이버 검색광고 API 자격증명이 없어 정확한 월 검색량은 못 가져온다. 대신 두
가지 공개 신호를 쓴다.

- **자동완성 순서** — 네이버가 실제 검색 빈도 순으로 내려준다. 앞에 나올수록
  수요가 크다. 완벽한 절대값은 아니지만 상대 우선순위로는 충분하다.
- **쇼핑 상품 수** — 그 검색어로 팔려는 판매자가 몇이나 되는지. 많으면 상업적
  가치가 검증된 동시에 경쟁도 세다.

수요가 있고 경쟁이 감당할 만한 검색어를 골라내는 것이 이 모듈의 목적이다.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from datetime import datetime

import httpx

from app_resources import get_storage_dir
from keyword_top5 import brand_tokens_from_config, is_brand_keyword
from rank_tracker import load_config

_AC_URL = "https://ac.search.naver.com/nx/ac"
_SHOP_URL = "https://search.shopping.naver.com/search/all"
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
    ),
    "Referer": "https://search.naver.com/",
    "Accept-Language": "ko-KR,ko;q=0.9",
}

# 자동완성·상품수 조회 사이 간격. 줄이면 차단이 빨라진다.
DELAY_SEC = 1.5
TIMEOUT = 15.0


def autocomplete(keyword: str, *, client: httpx.Client | None = None) -> list[str]:
    """자동완성 제안을 수요 순서대로 반환."""
    params = {
        "q": keyword,
        "con": "0",
        "frm": "nv",
        "ans": "2",
        "r_format": "json",
        "r_enc": "UTF-8",
        "q_enc": "UTF-8",
        "st": "100",
        "r_lt": "100",
    }
    owned = client is None
    client = client or httpx.Client(headers=_HEADERS, timeout=TIMEOUT)
    try:
        response = client.get(_AC_URL, params=params)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return []
    finally:
        if owned:
            client.close()

    out: list[str] = []
    for group in payload.get("items") or []:
        for row in group or []:
            text = row[0] if isinstance(row, list) and row else row
            if isinstance(text, str) and text.strip():
                out.append(text.strip())
    # 자동완성은 띄어쓰기를 넣어 돌려주지만 실제 검색은 붙여 쓰는 경우가 많다.
    # 중복은 앞선 순서(=높은 수요)를 남긴다.
    seen: set[str] = set()
    deduped = []
    for text in out:
        key = text.replace(" ", "")
        if key in seen:
            continue
        seen.add(key)
        deduped.append(text)
    return deduped


_COUNT_PATTERNS = (
    re.compile(r'"productCount"\s*:\s*(\d+)'),
    re.compile(r'"total"\s*:\s*(\d+)'),
)


def product_count(keyword: str, *, client: httpx.Client | None = None) -> int | None:
    """쇼핑 검색 결과의 총 상품 수. 상업적 수요와 경쟁 강도의 대리 지표."""
    owned = client is None
    client = client or httpx.Client(headers=_HEADERS, timeout=TIMEOUT)
    try:
        response = client.get(_SHOP_URL, params={"query": keyword})
        if response.status_code != 200:
            return None
        html = response.text
    except httpx.HTTPError:
        return None
    finally:
        if owned:
            client.close()

    for pattern in _COUNT_PATTERNS:
        match = pattern.search(html)
        if match:
            try:
                return int(match.group(1))
            except ValueError:
                continue
    return None


def _demand_score(position: int, seeds: int) -> float:
    """자동완성 순위를 0~100 수요 점수로. 앞에 나올수록 높다.

    여러 시드에서 반복 등장하면 그만큼 수요가 넓다는 뜻이므로 가산한다.
    """
    base = max(0.0, 100.0 - position * 6.0)
    return round(min(100.0, base + (seeds - 1) * 8.0), 1)


def discover(
    seeds: list[str],
    *,
    config=None,
    with_competition: bool = False,
    logger=None,
) -> list[dict]:
    """시드 검색어를 자동완성으로 확장해 수요순 후보를 만든다."""
    config = config or load_config()
    tokens = brand_tokens_from_config(config)
    # 검색 의도가 다르다고 판정해 제외한 검색어는 다시 후보로 올리지 않는다.
    blocked = {
        str(k).strip().replace(" ", "")
        for k in (config.get("keyword_blocklist") or [])
        if str(k).strip()
    }

    def log(message):
        if logger:
            logger(message)

    # keyword -> (최소 등장 위치, 등장한 시드 수)
    found: dict[str, list] = {}
    with httpx.Client(headers=_HEADERS, timeout=TIMEOUT) as client:
        for seed in seeds:
            log(f"🔎 '{seed}' 자동완성 확장...")
            suggestions = autocomplete(seed, client=client)
            if not suggestions:
                log(f"   ⚠️ '{seed}' 제안 없음 (차단 또는 결과 없음)")
            for position, text in enumerate(suggestions):
                if is_brand_keyword(text, tokens):
                    continue
                if text.replace(" ", "") in blocked:
                    continue
                entry = found.get(text)
                if entry is None:
                    found[text] = [position, 1]
                else:
                    entry[0] = min(entry[0], position)
                    entry[1] += 1
            time.sleep(DELAY_SEC)

        rows = [
            {
                "keyword": text,
                "position": position,
                "seeds": seeds_hit,
                "demand_score": _demand_score(position, seeds_hit),
            }
            for text, (position, seeds_hit) in found.items()
        ]
        rows.sort(key=lambda r: (-r["demand_score"], r["keyword"]))

        if with_competition:
            for row in rows:
                count = product_count(row["keyword"], client=client)
                row["product_count"] = count
                log(f"   📊 {row['keyword']} — 상품 {count if count is not None else '조회 실패'}")
                time.sleep(DELAY_SEC)

    return rows


def render(rows: list[dict], *, limit: int = 40) -> str:
    lines = [
        f"■ 수요순 일반 검색어 후보  ({datetime.now().strftime('%Y-%m-%d %H:%M')})",
        f"  {len(rows)}개 발굴 · 상위 {min(limit, len(rows))}개 표시",
        "  수요점수는 자동완성 노출 순서 기반 상대값이다. 월 검색량이 아니다.",
        "",
        f"  {'수요':>4}  {'상품수':>9}  검색어",
    ]
    for row in rows[:limit]:
        count = row.get("product_count")
        shown = f"{count:,}" if isinstance(count, int) else "-"
        lines.append(f"  {row['demand_score']:>4}  {shown:>9}  {row['keyword']}")
    return "\n".join(lines)


def output_path() -> str:
    return os.path.join(get_storage_dir(), "keyword_demand.json")


def save(rows: list[dict]) -> str:
    path = output_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "built_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(rows),
        "rows": rows,
    }
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    return path


def default_seeds(config=None) -> list[str]:
    """설정에 시드가 없을 때 쓰는 카테고리 시드.

    브랜드를 뺀 순수 카테고리 표현이어야 한다. 상품을 모르는 사람이 치는 말.
    """
    config = config or load_config()
    seeds = [str(s).strip() for s in (config.get("demand_seeds") or []) if str(s).strip()]
    if seeds:
        return seeds
    return [
        "욕실코팅",
        "싱크대코팅",
        "주방코팅",
        "가구코팅",
        "자동차 유리막코팅",
        "자동차 발수코팅",
        "바이크 코팅",
        "오토바이 코팅",
        "발수코팅제",
        "생활방수코팅",
    ]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="수요 기반 일반 검색어 발굴")
    parser.add_argument("--seed", action="append", help="시드 검색어 (여러 번 지정 가능)")
    parser.add_argument("--competition", action="store_true", help="쇼핑 상품 수까지 조회 (느림)")
    parser.add_argument("--limit", type=int, default=40, help="표시 개수")
    parser.add_argument("--json", action="store_true", help="JSON 출력")
    args = parser.parse_args(argv)

    config = load_config()
    seeds = args.seed or default_seeds(config)
    rows = discover(
        seeds,
        config=config,
        with_competition=args.competition,
        logger=None if args.json else print,
    )
    save(rows)
    print(json.dumps(rows, ensure_ascii=False, indent=2) if args.json else render(rows, limit=args.limit))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
