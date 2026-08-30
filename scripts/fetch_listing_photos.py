# -*- coding: utf-8 -*-
"""스마트스토어 리스팅의 상품 사진을 내려받아 카드 배경으로 쓸 수 있게 만든다.

상세페이지 카드에는 실사가 들어가야 전환이 붙는다. 그런데 상품 사진의 원본은
스토어 리스팅에 이미 올라가 있으므로 새로 촬영하거나 생성할 필요가 없다.

주의: 스토어 페이지(smartstore.naver.com)는 IP 단위로 429 를 맞는 일이 잦다.
이미지 CDN(pstatic.net)은 별개 호스트라 차단과 무관하니, URL 만 확보되면
내려받기는 대체로 성공한다.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.content.product_links import OFFICIAL_STORE_URLS  # noqa: E402
from app_resources import get_storage_dir  # noqa: E402

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Accept": "text/html,application/xhtml+xml,image/avif,image/webp,*/*",
}

# 썸네일 리사이즈 접미사. 원본을 받으려면 떼어내야 한다.
_RESIZE_SUFFIX = re.compile(r"\?type=.*$")


def photos_dir() -> str:
    path = os.path.join(get_storage_dir(), "photos")
    os.makedirs(path, exist_ok=True)
    return path


def fetch_page(url: str, *, attempts: int = 3) -> str | None:
    """스토어 페이지 HTML. 429 면 백오프 후 재시도하고 끝까지 막히면 None."""
    delay = 4.0
    for attempt in range(1, attempts + 1):
        try:
            response = requests.get(url, headers=HEADERS, timeout=25)
        except requests.RequestException as error:
            print(f"  요청 실패({attempt}/{attempts}): {error}")
            time.sleep(delay)
            delay *= 2
            continue
        if response.status_code == 200:
            return response.text
        print(f"  HTTP {response.status_code} ({attempt}/{attempts})")
        if response.status_code != 429:
            return None
        time.sleep(delay)
        delay *= 2
    return None


def image_urls(html: str, *, limit: int = 12) -> list[str]:
    """HTML 에서 상품 이미지 URL 을 뽑는다.

    스마트스토어는 마크업 구조를 자주 바꾸므로 DOM 경로에 의존하지 않고
    CDN 호스트 패턴으로 긁는다. 구조가 바뀌어도 계속 동작한다.
    """
    found: list[str] = []
    seen: set[str] = set()
    pattern = re.compile(
        r"https?://[\w.-]*(?:phinf|pstatic)\.net/[^\s\"'\\)<>]+?\.(?:jpe?g|png|webp)[^\s\"'\\<>]*",
        re.IGNORECASE,
    )
    for raw in pattern.findall(html):
        url = raw.replace("\\/", "/")
        # 리사이즈 파라미터를 떼어 원본을 받는다. 카드 배경은 860px 이상 필요하다.
        url = _RESIZE_SUFFIX.sub("", url)
        if url in seen:
            continue
        # 로고·아이콘 같은 잡동사니는 상품 사진이 아니다.
        if any(token in url.lower() for token in ("profile", "logo", "icon", "common")):
            continue
        seen.add(url)
        found.append(url)
        if len(found) >= limit:
            break
    return found


def download(url: str, dest: str) -> bool:
    try:
        response = requests.get(url, headers=HEADERS, timeout=30)
    except requests.RequestException as error:
        print(f"    받기 실패: {error}")
        return False
    if response.status_code != 200 or len(response.content) < 8000:
        print(f"    건너뜀 (HTTP {response.status_code}, {len(response.content)}B)")
        return False
    with open(dest, "wb") as handle:
        handle.write(response.content)
    return True


def harvest(key: str, url: str, *, limit: int = 6) -> list[str]:
    print(f"[{key}] {url}")
    html = fetch_page(url)
    if not html:
        print("  페이지를 가져오지 못했다. IP 차단이면 잠시 후 다시 시도한다.")
        return []
    urls = image_urls(html, limit=limit)
    if not urls:
        print("  이미지 URL 을 찾지 못했다.")
        return []
    saved: list[str] = []
    for index, image_url in enumerate(urls, 1):
        ext = os.path.splitext(image_url.split("?")[0])[1] or ".jpg"
        dest = os.path.join(photos_dir(), f"{key}_{index}{ext}")
        if download(image_url, dest):
            size = os.path.getsize(dest) // 1024
            print(f"    저장 {os.path.basename(dest)}  {size}KB")
            saved.append(dest)
        time.sleep(0.4)
    return saved


def _product_names() -> dict[str, str]:
    """상품키 → 등록 상품명. API 검색 질의로 쓴다."""
    from rank_tracker import load_config

    by_id = {
        str(item.get("id")): str(item.get("name") or "")
        for item in (load_config().get("products") or [])
    }
    names: dict[str, str] = {}
    for key, url in OFFICIAL_STORE_URLS.items():
        match = re.search(r"/products/(\d+)", url)
        if match:
            names[key] = by_id.get(match.group(1), "")
    return names


def harvest_via_api(key: str, *, limit: int = 6) -> list[str]:
    """검색 API 로 우리 상품을 찾아 이미지를 받는다.

    스토어 페이지가 429 로 막혔을 때의 우회로다. 단, API 는 상품당 대표
    이미지 하나만 돌려주므로 상세 갤러리 전체를 받을 수는 없다.
    """
    from rank_tracker import _naver_api_credentials

    cid, secret = _naver_api_credentials()
    if not cid or not secret:
        print("  NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 이 없다. .env 에 넣어야 한다.")
        return []

    product_id = re.search(r"/products/(\d+)", OFFICIAL_STORE_URLS.get(key, "") or "")
    if not product_id:
        print(f"  {key}: 상품 ID 를 찾지 못했다.")
        return []
    product_id = product_id.group(1)

    query = _product_names().get(key) or ""
    if not query:
        print(f"  {key}: 상품명을 찾지 못했다.")
        return []

    print(f"[{key}] API 검색: {query}")
    try:
        response = requests.get(
            "https://openapi.naver.com/v1/search/shop.json",
            params={"query": query, "display": 100, "sort": "sim"},
            headers={
                "X-Naver-Client-Id": cid,
                "X-Naver-Client-Secret": secret,
                "User-Agent": HEADERS["User-Agent"],
            },
            timeout=20,
        )
    except requests.RequestException as error:
        print(f"  API 요청 실패: {error}")
        return []
    if response.status_code != 200:
        print(f"  API HTTP {response.status_code}: {response.text[:200]}")
        return []

    for item in response.json().get("items") or []:
        if product_id not in (item.get("link") or "") and product_id != str(
            item.get("productId") or ""
        ):
            continue
        raw = (item.get("image") or "").replace("\\/", "/")
        if not raw:
            continue
        # 썸네일 파라미터를 떼면 원본이 내려온다. 카드 배경은 860px 이상 필요하다.
        url = _RESIZE_SUFFIX.sub("", raw)
        ext = os.path.splitext(url.split("?")[0])[1] or ".jpg"
        dest = os.path.join(photos_dir(), f"{key}_1{ext}")
        if not download(url, dest):
            continue
        try:
            from PIL import Image

            with Image.open(dest) as opened:
                print(f"    저장 {os.path.basename(dest)}  {opened.width}x{opened.height}")
                if opened.width < 860:
                    print("    주의: 폭이 860px 미만이라 카드 배경으로는 흐릴 수 있다.")
        except Exception:
            pass
        return [dest]

    print(f"  검색 결과 100건 안에 상품 {product_id} 가 없다. 순위가 낮으면 못 찾는다.")
    return []


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="리스팅 상품 사진 내려받기")
    parser.add_argument(
        "--via-api",
        action="store_true",
        help="스토어 페이지가 429 일 때 검색 API 로 대표 이미지만 받는다",
    )
    parser.add_argument("--product", action="append", help="living/car/bike")
    parser.add_argument("--limit", type=int, default=6, help="상품당 최대 장수")
    parser.add_argument("--url", help="URL 직접 지정 (--product 하나와 함께)")
    args = parser.parse_args(argv)

    targets = dict(OFFICIAL_STORE_URLS)
    if args.url:
        if not args.product or len(args.product) != 1:
            print("--url 은 --product 를 하나만 지정해야 한다.")
            return 2
        targets = {args.product[0]: args.url}
    elif args.product:
        targets = {k: v for k, v in targets.items() if k in set(args.product)}

    total: list[str] = []
    for key, url in targets.items():
        if args.via_api:
            total.extend(harvest_via_api(key, limit=args.limit))
        else:
            total.extend(harvest(key, url, limit=args.limit))

    if not total:
        print(
            "\n받은 사진이 없다. 스토어가 429 로 막힌 상태면 사진을 직접"
            f" 내려받아 {photos_dir()} 에 넣어도 된다."
        )
        return 1

    print(f"\n{len(total)}장 저장 → {photos_dir()}")
    print("data/card_sections.json 의 image 값에 photos/<파일명> 을 넣고")
    print("python card_sections.py 로 다시 뽑는다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
