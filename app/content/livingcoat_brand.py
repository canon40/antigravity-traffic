# -*- coding: utf-8 -*-
"""듀라코트 리빙코트(DuraCoat LIVINGCOAT) 브랜드·비주얼 키트.

광고 비주얼 기준:
- 슬로건: 하나로 시작해, 집 안 전체로
- 라벨: 프리미엄 가정용 코팅제 · 3.38oz / 100ml
- 히어로: assets/products/duracoat_livingcoat_hero.png
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from app.paths import PROJECT_ROOT

ROOT = PROJECT_ROOT
HERO_IMAGE = ROOT / "assets" / "products" / "duracoat_livingcoat_hero.png"
VIDEO_DIR = ROOT / "assets" / "products" / "livingcoat_videos"
# Higgsfield 제공 숏폼 (Downloads → assets 복사본)
_DEFAULT_VIDEO_NAMES = (
    "hf_20260806_014525_38ce91df-89c7-4a8a-b4f5-a13709cf8d7a.mp4",
    "hf_20260806_014524_bd82ea1f-be35-4f91-a97e-65c0a7f08242.mp4",
    "hf_20260806_022916_c2abbe4c-ee4b-455b-82f5-2780b358324f.mp4",
    "hf_20260806_022916_3f79176c-abe9-4375-81b3-508865005a8b.mp4",
)

LIVINGCOAT_BRAND: dict[str, Any] = {
    "brand_en": "DuraCoat",
    "product_en": "LIVINGCOAT",
    "name": "듀라코트 리빙코트",
    "label_ko": "프리미엄 가정용 코팅제",
    "slogan_ko": "욕실부터 가전까지, 한 병으로",
    "volume": "3.38oz / 100ml",
    "surfaces": [
        "욕실",
        "유리·거울",
        "타일",
        "수전",
        "세면대",
        "싱크볼",
        "가전",
    ],
    "not_for": ["벽", "벽지", "벽면"],
    "visual_mood": (
        "밝은 욕실·주방, 유리·타일·수전·세면대·싱크볼·가전 클로즈업, "
        "프리미엄 가정용 코팅제 병(투명액·블랙캡), 깨끗한 홈케어 분위기"
    ),
    "hero_image": str(HERO_IMAGE) if HERO_IMAGE.is_file() else "",
    "hashtags_extra": [
        "#듀라코트",
        "#리빙코트",
        "#LIVINGCOAT",
        "#프리미엄가정용코팅제",
        "#하나로시작해집안전체로",
        "#홈케어",
        "#셀프코팅",
    ],
}


def is_livingcoat(product_name: str = "", slot: str = "", keyword: str = "") -> bool:
    sl = (slot or "").strip().lower()
    if sl in ("car", "bike", "traffic_auto"):
        return False
    if sl in ("living", "traffic_home"):
        return True
    try:
        from app.content.product_content_manager import canonicalize, slot_of

        if product_name:
            s = slot_of(product_name, "")
            if s in ("car", "bike"):
                return False
            return canonicalize(product_name, "") == "듀라코트 리빙코트"
    except Exception:
        pass
    blob = f"{product_name} {slot}".lower()
    keys = ("리빙코트", "livingcoat", "living coat", "듀라코트", "duracoat", "traffic_home")
    return any(k.lower() in blob for k in keys)


def brand_prompt_block(product_name: str = "", slot: str = "", keyword: str = "") -> str:
    if not is_livingcoat(product_name, slot, keyword):
        return ""
    b = LIVINGCOAT_BRAND
    surfaces = " · ".join(b["surfaces"])
    return f"""
[듀라코트 리빙코트 브랜드 키트 — 반드시 반영]
- 영문 브랜드/제품: {b['brand_en']} / {b['product_en']}
- 한글 제품명: {b['name']}
- 라벨 카피: {b['label_ko']}
- 핵심 슬로건(본문 도입 또는 중반에 1회 자연스럽게): "{b['slogan_ko']}"
- 용량 표기(1회): {b['volume']}
- 사용 장면: {surfaces}
- 금지: 벽·벽지·벽면에 바른다고 쓰지 말 것
- 비주얼 무드(묘사에 활용): {b['visual_mood']}
- 톤: 프리미엄·가정용·셀프시공 가능. 자동차용 디테일링 말투로 쓰지 말 것.
- '욕실·유리·타일·수전·세면대·싱크볼·가전' 경험 서사로 녹일 것.
""".strip()


def livingcoat_image_hint() -> str:
    b = LIVINGCOAT_BRAND
    return (
        f"photoreal product hero of {b['brand_en']} {b['product_en']} "
        f"premium home coating bottle 100ml on white marble kitchen counter, "
        f"soft daylight, Korean home care lifestyle, {b['slogan_ko']}"
    )


def hero_image_path() -> str:
    p = LIVINGCOAT_BRAND.get("hero_image") or ""
    return p if p and os.path.isfile(p) else ""


def livingcoat_video_paths() -> list[str]:
    """리빙코트 글에 첨부할 동영상 풀 (존재하는 파일만)."""
    out: list[str] = []
    seen: set[str] = set()
    # 1) 지정 파일명 우선
    for name in _DEFAULT_VIDEO_NAMES:
        p = VIDEO_DIR / name
        if p.is_file():
            s = str(p.resolve())
            if s not in seen:
                seen.add(s)
                out.append(s)
    # 2) 폴더 내 기타 mp4
    if VIDEO_DIR.is_dir():
        for p in sorted(VIDEO_DIR.glob("*.mp4")):
            s = str(p.resolve())
            if s not in seen:
                seen.add(s)
                out.append(s)
    try:
        max_n = int((os.getenv("LIVINGCOAT_VIDEO_MAX") or "4").strip() or "4")
    except Exception:
        max_n = 4
    return out[: max(1, max_n)] if out else []


def pick_livingcoat_video(seed: str = "") -> str:
    """글마다 1개 순환 선택 (DraftPost.video 필드용)."""
    paths = livingcoat_video_paths()
    if not paths:
        return ""
    idx = abs(hash(seed or "livingcoat")) % len(paths)
    return paths[idx]


def ensure_livingcoat_videos_for_post(
    product_name: str = "",
    slot: str = "",
    keyword: str = "",
    existing: str = "",
) -> tuple[str, list[str]]:
    """리빙코트면 (대표 영상, 전체 첨부 목록). 아니면 (existing, [])."""
    if not is_livingcoat(product_name, slot, keyword):
        return (existing if existing and os.path.isfile(existing) else ""), []
    all_v = livingcoat_video_paths()
    if not all_v:
        return (existing if existing and os.path.isfile(existing) else ""), []
    primary = existing if existing and os.path.isfile(existing) else pick_livingcoat_video(keyword or product_name)
    if primary and primary not in all_v:
        all_v = [primary] + all_v
    # 대표를 맨 앞으로
    if primary in all_v:
        all_v = [primary] + [p for p in all_v if p != primary]
    return primary, all_v


def livingcoat_youtube_urls() -> list[str]:
    """리빙코트 글에 넣을 유튜브 URL (최신 업로드 우선 + 맵 + 기본 쇼츠)."""
    urls: list[str] = []
    seen: set[str] = set()

    # 1) 파이프라인 업로드 환류
    try:
        from app.media.youtube_url_store import get_latest_youtube_url, list_registered_urls

        for u in [get_latest_youtube_url("리빙코트", "리빙코트")] + list_registered_urls(6):
            if u and "youtu" in u.lower() and u not in seen:
                seen.add(u)
                urls.append(u)
    except Exception:
        pass

    map_path = VIDEO_DIR / "youtube_url_map.json"
    if map_path.is_file():
        try:
            import json

            data = json.loads(map_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                # _latest 우선
                latest = data.get("_latest") or data.get("_default_shorts") or ""
                if isinstance(latest, str) and "youtu" in latest.lower() and latest not in seen:
                    seen.add(latest)
                    urls.insert(0, latest)
                for v in data.values():
                    if isinstance(v, str) and "youtu" in v.lower() and v.strip() and v not in seen:
                        seen.add(v)
                        urls.append(v)
            elif isinstance(data, list):
                for v in data:
                    if isinstance(v, str) and "youtu" in v.lower() and v not in seen:
                        seen.add(v)
                        urls.append(v)
        except Exception:
            pass
    # 기본 리빙코트 시연 쇼츠 (업로드가 없을 때만)
    if not urls:
        defaults = [
            "https://youtube.com/shorts/S_h_s4NwHko",
        ]
        for u in defaults:
            if u not in seen:
                seen.add(u)
                urls.append(u)
    return urls
