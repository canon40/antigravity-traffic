# -*- coding: utf-8 -*-
"""제품별 스마트스토어 구매 링크 + 유튜브 쇼츠 첨부."""
from __future__ import annotations

import os
import re
from typing import Dict, Optional

# 나눔랩 공식 3종 (듀라코트 리빙코트 / 퍼마코트 자동차 / 퍼마코트 바이크)
OFFICIAL_PRODUCT_NAMES = {
    "living": "듀라코트 리빙코트",
    "car": "퍼마코트 자동차",
    "bike": "퍼마코트 바이크",
}
OFFICIAL_STORE_URLS = {
    "living": "https://smartstore.naver.com/nanumlab/products/10713170202",
    "car": "https://smartstore.naver.com/nanumlab/products/12809532969",
    "bike": "https://smartstore.naver.com/nanumlab/products/12639296730",
}

_URL_IN_TEXT_RE = re.compile(r"https?://[^\s\)\]>\'\"]+", re.I)
_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\((https?://[^\)]+)\)", re.I)

# 제품군 3종만 (리빙 / 자동차 / 바이크)
_ENV_MAP = {
    "living": ("STORE_LINK_LIVING", "STORE_LINK_DURACOAT", "STORE_LINK"),
    "car": ("STORE_LINK_CAR", "STORE_LINK_PERMACOAT", "STORE_LINK"),
    "bike": ("STORE_LINK_BIKE", "STORE_LINK_PERMACOAT", "STORE_LINK"),
    "clear": ("STORE_LINK_CAR", "STORE_LINK_CLEAR", "STORE_LINK"),
    "resin": ("STORE_LINK_CAR", "STORE_LINK_RESIN", "STORE_LINK"),
}

# 제품군별 기본 유튜브 쇼츠 (본문 첨부 / 네이버 임베드용 URL)
_DEFAULT_SHORTS = {
    "living": "https://youtube.com/shorts/S_h_s4NwHko",  # 듀라코트
    "car": "https://youtube.com/shorts/dcDDiTu7HuE",  # 퍼마코트 자동차
    "bike": "https://youtube.com/shorts/dcDDiTu7HuE",  # 퍼마코트 바이크
    "clear": "https://youtube.com/shorts/dcDDiTu7HuE",
    "resin": "https://youtube.com/shorts/dcDDiTu7HuE",
}

_ENV_SHORTS = {
    "living": ("YOUTUBE_SHORTS_LIVING", "YOUTUBE_SHORTS_DURACOAT"),
    "car": ("YOUTUBE_SHORTS_CAR", "YOUTUBE_SHORTS_PERMACOAT"),
    "bike": ("YOUTUBE_SHORTS_BIKE", "YOUTUBE_SHORTS_PERMACOAT"),
    "clear": ("YOUTUBE_SHORTS_PERMACOAT",),
    "resin": ("YOUTUBE_SHORTS_PERMACOAT",),
}


def _env_first(*keys: str) -> str:
    for k in keys:
        v = (os.getenv(k) or "").strip()
        if v and not v.startswith("your_"):
            return v
    try:
        from app.config import settings

        return (settings.STORE_LINK or "").strip()
    except Exception:
        return ""


def official_product_label(key: str = "", *, product: str = "", keyword: str = "") -> str:
    pk = (key or product_key(product, keyword) or "car").strip().lower()
    return OFFICIAL_PRODUCT_NAMES.get(pk) or OFFICIAL_PRODUCT_NAMES["car"]


def _is_allowed_purchase_url(url: str) -> bool:
    u = (url or "").strip().lower().rstrip(".,;:)")
    if not u.startswith("http"):
        return False
    if "smartstore.naver.com/nanumlab/" in u:
        return True
    if "youtube.com/shorts/" in u or "youtu.be/" in u:
        return True
    if "youtube.com/watch" in u:
        return True
    return False


def strip_foreign_purchase_links(content: str) -> str:
    """타사·경쟁사 구매 링크 제거. 나눔랩 스마트스토어·유튜브만 유지."""
    text = (content or "").strip()
    if not text:
        return text

    def _md_sub(match: re.Match) -> str:
        label, url = match.group(1), match.group(2)
        return match.group(0) if _is_allowed_purchase_url(url) else (label or "").strip()

    text = _MD_LINK_RE.sub(_md_sub, text)

    def _url_sub(match: re.Match) -> str:
        url = match.group(0).rstrip(".,;:)")
        return url if _is_allowed_purchase_url(url) else ""

    text = _URL_IN_TEXT_RE.sub(_url_sub, text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def product_key(product: str = "", keyword: str = "") -> str:
    """living / car / bike 중 하나."""
    blob = f"{product} {keyword}".lower()
    if any(x in blob for x in ("리빙", "듀라", "소파", "싱크", "식탁", "가전", "욕실", "인덕션", "물때", "가구", "세면대", "타일")):
        return "living"
    if any(x in blob for x in ("바이크", "오토바이", "헬멧", "스쿠터", "카울")):
        return "bike"
    try:
        from app.content.product_content_manager import slot_of

        if product:
            s = slot_of(product, keyword)
            if s in ("living", "traffic_home"):
                return "living"
            if s == "bike":
                return "bike"
            if s in ("car", "traffic_auto"):
                return "car"
    except Exception:
        pass
    return "car"


def resolve_store_link(product: str = "", keyword: str = "", fallback: str = "") -> str:
    key = product_key(product, keyword)
    keys = _ENV_MAP.get(key) or ("STORE_LINK",)
    link = _env_first(*keys)
    if not link:
        link = (fallback or "").strip()
    if not link:
        link = _env_first("STORE_LINK")
    if not link or "smartstore.naver.com/nanumlab/" not in link.lower():
        link = OFFICIAL_STORE_URLS.get(key) or OFFICIAL_STORE_URLS["car"]
    try:
        from app.config import sanitize_url

        link = sanitize_url(link) if link else ""
    except Exception:
        pass
    if link and "smartstore.naver.com/nanumlab/" not in link.lower():
        link = OFFICIAL_STORE_URLS.get(key) or OFFICIAL_STORE_URLS["car"]
    return link


def resolve_youtube_shorts(product: str = "", keyword: str = "") -> str:
    """듀라코트→리빙 쇼츠, 퍼마코트→자동차/바이크 쇼츠 URL.
    방금 업로드한 URL(youtube_url_store)이 있으면 최우선.
    """
    try:
        from app.media.youtube_url_store import get_latest_youtube_url

        latest = get_latest_youtube_url(product, keyword)
        if latest:
            return latest
    except Exception:
        pass
    env_latest = (os.getenv("YOUTUBE_SHORTS_LATEST") or "").strip()
    if env_latest.startswith("http") and "youtu" in env_latest.lower():
        return env_latest
    key = product_key(product, keyword)
    env_keys = _ENV_SHORTS.get(key) or ()
    for k in env_keys:
        v = (os.getenv(k) or "").strip()
        if v.startswith("http"):
            return v
    return (_DEFAULT_SHORTS.get(key) or _DEFAULT_SHORTS.get("car") or "").strip()


def normalize_youtube_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    # shorts / watch → 짧은 공유형 유지
    m = re.search(r"(?:youtube\.com/shorts/|youtu\.be/)([A-Za-z0-9_-]{6,})", u)
    if m:
        return f"https://youtube.com/shorts/{m.group(1)}"
    m = re.search(r"[?&]v=([A-Za-z0-9_-]{6,})", u)
    if m:
        return f"https://youtube.com/shorts/{m.group(1)}"
    return u


def youtube_attach_block(product: str = "", keyword: str = "", youtube_url: str = "") -> str:
    url = normalize_youtube_url(youtube_url or resolve_youtube_shorts(product, keyword))
    if not url:
        return ""
    key = product_key(product, keyword)
    label = "듀라코트 리빙코트 시연 영상" if key == "living" or key.startswith("living") else "퍼마코트 시연 영상"
    return (
        f"\n\n[{label} — 유튜브 쇼츠]\n"
        f"{url}\n"
        f"(위 링크를 누르면 시연 영상을 바로 볼 수 있습니다.)\n"
    )


def purchase_cta_block(product: str = "", keyword: str = "", store_link: str = "", *, for_naver_body: bool = False) -> str:
    """구매 유도 문구. 네이버·티스토리·블로거 모두 가능하면 URL을 본문에 노출.

    NAVER_STORE_IN_BODY=0 이면 네이버 본문은 URL 없이 댓글 유도만 (레거시).
    기본값 1: 본문에 구매 링크를 넣고, 첫 댓글에도 동일 링크를 남긴다.
    """
    link = (store_link or resolve_store_link(product, keyword)).strip()
    name = (product or "공식 제품").strip()
    if for_naver_body:
        put_url = (os.getenv("NAVER_STORE_IN_BODY") or "1").strip().lower() not in (
            "0",
            "false",
            "no",
            "off",
        )
        if put_url and link:
            return (
                f"\n\n[{name} 공식 스토어 — 구매·혜택 안내]\n"
                f"{link}\n"
                f"증정·혜택 상세는 이 글 첫 댓글에도 남겨 두었습니다.\n"
            )
        if link:
            return (
                f"\n\n구매·혜택 안내는 이 글 첫 고정 댓글에 남겨 두었습니다. "
                f"{name} 공식 스토어 링크를 확인해 주세요."
            )
        return (
            f"\n\n구매·혜택 안내는 이 글 첫 고정 댓글에 남겨 두었습니다. "
            f"{name} 공식 스토어 링크를 설정에서 확인해 주세요."
        )
    if not link:
        return f"\n\n[{name} 공식 스토어]\n(스토어 링크를 설정에서 확인해 주세요.)"
    return f"\n\n[{name} 공식 스토어 — 구매 링크]\n{link}\n"


def comment_funnel_text(
    product: str = "",
    keyword: str = "",
    store_link: str = "",
    youtube_url: str = "",
) -> str:
    link = (store_link or resolve_store_link(product, keyword)).strip()
    yt = normalize_youtube_url(youtube_url or resolve_youtube_shorts(product, keyword))
    name = (product or "제품").strip()
    parts = []
    if link:
        parts.append(f'💧 "{name} 공식 스토어 — 구매·증정 혜택 안내"\n👉 {link}')
    if yt:
        label = "듀라코트 시연" if product_key(product, keyword) == "living" else "퍼마코트 시연"
        parts.append(f"🎬 {label} 유튜브 쇼츠\n👉 {yt}")
    if parts:
        return "\n\n".join(parts)
    return f'💧 "{name} 공식 스토어 안내는 프로필/고정 댓글을 확인해 주세요."'


def _strip_existing_cta(content: str) -> str:
    """이전 발행·공유 시 붙은 구매 CTA/영상 안내를 제거 후 재부착."""
    text = (content or "").rstrip()
    patterns = [
        r"\n\n구매·혜택 안내는 이 글 첫 고정 댓글에 남겨 두었습니다\.[^\n]*",
        r"\n\n\[.*?공식 스토어[^\]]*\]\nhttps?://\S+\n?(?:증정·혜택 상세는[^\n]*\n?)?",
        r"\n\n\[.*?공식 스토어[^\]]*\]\n\(스토어 링크를 설정에서 확인해 주세요\.\)",
        r"\n\n\[(?:듀라코트|퍼마코트)[^\]]*유튜브 쇼츠\]\nhttps?://\S+\n?(?:\(위 링크를 누르면[^\)]*\)\n?)?",
        r"\n\nhttps://(?:www\.)?youtube\.com/shorts/[A-Za-z0-9_-]+\n?",
    ]
    for p in patterns:
        text = re.sub(p, "", text, flags=re.I)
    return text.rstrip()


def attach_link_to_article(
    content: str,
    *,
    product: str = "",
    keyword: str = "",
    platform: str = "",
    store_link: str = "",
    youtube_url: str = "",
) -> Dict[str, str]:
    """플랫폼별 본문/댓글에 구매 링크 + 제품 유튜브 쇼츠 부착.

    - 듀라코트(리빙): 스토어 링크 + https://youtube.com/shorts/S_h_s4NwHko
    - 퍼마코트(자동차/바이크): 스토어 링크 + https://youtube.com/shorts/dcDDiTu7HuE
    """
    link = (store_link or resolve_store_link(product, keyword)).strip()
    yt = normalize_youtube_url(youtube_url or resolve_youtube_shorts(product, keyword))
    plat = (platform or "").upper()
    body = strip_foreign_purchase_links(_strip_existing_cta(content or ""))
    is_naver = "NAVER" in plat or "네이버" in (platform or "")

    # 유튜브 쇼츠: 모든 플랫폼 본문에 첨부 (네이버는 URL 붙여넣기 시 임베드)
    if yt and yt not in body:
        body = body + youtube_attach_block(product, keyword, yt)

    if link and link in body:
        return {
            "content": body.strip(),
            "store_link": link,
            "youtube_url": yt,
            "comment_funnel": comment_funnel_text(product, keyword, link, yt),
        }

    if is_naver:
        body = body + purchase_cta_block(product, keyword, link, for_naver_body=True)
    else:
        body = body + purchase_cta_block(product, keyword, link, for_naver_body=False)

    return {
        "content": body.strip(),
        "store_link": link,
        "youtube_url": yt,
        "comment_funnel": comment_funnel_text(product, keyword, link, yt),
    }
