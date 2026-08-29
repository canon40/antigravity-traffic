# -*- coding: utf-8 -*-
"""상위 노출 상품의 SEO 역분석.

키워드로 네이버 쇼핑 검색 결과를 받아 상위 노출 상품의 상품명·몰·리뷰수를
뽑고, 우리 상품명과 비교해 빠진 토큰을 알려준다. 상품명 교정의 근거 자료.

모바일 검색 페이지에 박혀 있는 ``newshopping[...]._INITIAL_STATE`` 블롭을
읽는다. 이 블롭은 순수 JSON 이 아니라 ``undefined`` 와 ``new Date(...)`` 가
섞인 JS 리터럴이므로 파싱 전에 정규화한다.
"""
from __future__ import annotations

import argparse
import json
import re
import time
from collections import Counter

import requests

MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36"
)
_SEARCH_URL = "https://m.search.naver.com/search.naver"
_BLOB_KEYS = ("shopping", "nstore")

# 상품명 토큰으로 의미 없는 조각
_STOPWORDS = {
    "개", "세트", "무료", "증정", "쿠폰", "할인", "당일", "즉시", "이상", "전용",
    "네이버플러스", "멤버십", "본품", "리필", "종", "＋", "+",
}

_DECODER = json.JSONDecoder()


def _normalize_js(text: str) -> str:
    """JS 리터럴을 JSON 으로 읽을 수 있게 다듬는다."""
    text = re.sub(r"\bundefined\b", "null", text)
    return re.sub(r'new Date\((\"[^\"]*\"|\d+)\)', r"\1", text)


def fetch_serp_html(keyword: str, *, start: int = 1, timeout: float = 25.0) -> tuple[int, str]:
    response = requests.get(
        _SEARCH_URL,
        params={"query": keyword, "where": "m_shop", "start": max(1, int(start))},
        headers={
            "User-Agent": MOBILE_UA,
            "Referer": "https://m.naver.com/",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8",
        },
        timeout=timeout,
    )
    return response.status_code, response.text


def _blobs(html: str) -> list[dict]:
    normalized = _normalize_js(html)
    found = []
    for key in _BLOB_KEYS:
        match = re.search(r'newshopping\["' + key + r'"\]\._INITIAL_STATE=', normalized)
        if not match:
            continue
        try:
            start = normalized.index("{", match.end() - 1)
            found.append(_DECODER.raw_decode(normalized, start)[0])
        except (ValueError, json.JSONDecodeError):
            continue
    return found


def _strip_marks(text: str) -> str:
    return re.sub(r"</?mark>", "", text or "").strip()


def _harvest(node, out: list[dict]) -> None:
    if isinstance(node, dict):
        title = node.get("productTitle") or node.get("productName") or node.get("title")
        if isinstance(title, str) and len(title) > 8:
            extra = node.get("nStoreExtraInfo")
            out.append({
                "title": _strip_marks(title),
                "mall": node.get("mallName") or "",
                "price": node.get("discountedSalePrice") or node.get("price"),
                "reviews": (extra or {}).get("totalReviewCount6Month") if isinstance(extra, dict)
                else node.get("reviewCount"),
                "product_id": str(node.get("productId") or node.get("nvMid") or ""),
            })
        for value in node.values():
            _harvest(value, out)
    elif isinstance(node, list):
        for value in node:
            _harvest(value, out)


def top_products(keyword: str, *, limit: int = 12) -> tuple[int, list[dict]]:
    """(HTTP 상태, 상위 노출 상품 목록)."""
    status, html = fetch_serp_html(keyword)
    if status != 200:
        return status, []
    rows: list[dict] = []
    for blob in _blobs(html):
        _harvest(blob, rows)

    seen: set[str] = set()
    unique: list[dict] = []
    for row in rows:
        title = row["title"]
        if not title or title in seen:
            continue
        seen.add(title)
        unique.append(row)
        if len(unique) >= limit:
            break
    return status, unique


def tokens(title: str) -> list[str]:
    raw = re.split(r"[\s,·/\[\]()]+", _strip_marks(title))
    return [t for t in (x.strip() for x in raw) if len(t) > 1 and t not in _STOPWORDS]


def gap_report(keyword: str, our_title: str, *, limit: int = 12) -> dict:
    """상위 노출 상품명에 흔한데 우리 상품명에는 없는 토큰."""
    status, products = top_products(keyword, limit=limit)
    counter: Counter[str] = Counter()
    for product in products:
        counter.update(set(tokens(product["title"])))

    ours = set(tokens(our_title))
    missing = [(token, n) for token, n in counter.most_common() if token not in ours and n >= 2]
    compound = keyword.replace(" ", "")
    return {
        "keyword": keyword,
        "status": status,
        "products": products,
        "our_title": our_title,
        "our_has_compound": compound in our_title.replace(" ", ""),
        "compound_in_top": sum(1 for p in products if compound in p["title"].replace(" ", "")),
        "missing_tokens": missing[:20],
        "common_tokens": counter.most_common(20),
    }


def render(report: dict) -> str:
    lines = [f"■ '{report['keyword']}' 상위 노출 역분석  (HTTP {report['status']})"]
    if not report["products"]:
        lines.append("  상품 카드를 찾지 못했습니다. 상품 검색 결과가 아닐 수 있습니다.")
        return "\n".join(lines)

    lines.append(f"  상위 {len(report['products'])}개:")
    for i, product in enumerate(report["products"], 1):
        reviews = f"리뷰 {product['reviews']}" if product["reviews"] else "리뷰 -"
        price = f"{product['price']:,}원" if isinstance(product["price"], int) else "-"
        lines.append(f"   {i:2}. [{product['mall'] or '?'}] {product['title']}")
        lines.append(f"       {price} · {reviews}")

    compound = report["keyword"].replace(" ", "")
    lines += [
        "",
        f"  '{compound}' 를 상품명에 붙여 쓴 상위 상품: {report['compound_in_top']}/{len(report['products'])}개",
        f"  우리 상품명에 붙여 쓰였는가: {'예' if report['our_has_compound'] else '아니오'}",
        "",
        "  상위권에 흔한데 우리에게 없는 토큰:",
    ]
    if report["missing_tokens"]:
        for token, n in report["missing_tokens"]:
            lines.append(f"    {n}개 상품이 사용 — {token}")
    else:
        lines.append("    없음")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="상위 노출 상품 SEO 역분석")
    parser.add_argument("keywords", nargs="+", help="분석할 키워드")
    parser.add_argument("--our-title", default="", help="비교 기준이 될 우리 상품명")
    parser.add_argument("--limit", type=int, default=12, help="상위 몇 개까지 볼지")
    parser.add_argument("--delay", type=float, default=8.0, help="키워드 사이 대기 초 (차단 회피)")
    parser.add_argument("--out", default="", help="결과 JSON 저장 경로")
    args = parser.parse_args(argv)

    reports = []
    for i, keyword in enumerate(args.keywords):
        if i:
            time.sleep(args.delay)
        report = gap_report(keyword, args.our_title, limit=args.limit)
        reports.append(report)
        print(render(report))
        print()

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(reports, f, ensure_ascii=False, indent=2)
        print(f"저장: {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
