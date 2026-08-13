# -*- coding: utf-8 -*-
"""YouTube 업로드 URL 저장소 — 콘티/영상 업로드 결과를 글쓰기에 환류."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
LIVING_MAP = ROOT / "assets" / "products" / "livingcoat_videos" / "youtube_url_map.json"
LATEST_FILE = ROOT / "data" / "latest_youtube_urls.json"


def _read_json(path: Path) -> Any:
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def normalize_yt(url: str) -> str:
    """실제 시청 URL만 허용. Google 로그인/Studio 페이지는 거부."""
    u = (url or "").strip()
    if not u:
        return ""
    low = u.lower()
    if "accounts.google." in low or "signin" in low.split("youtube.com", 1)[0]:
        return ""
    path = low.split("?", 1)[0]
    if any(
        x in path
        for x in (
            "youtube.com/watch",
            "youtube.com/shorts/",
            "youtube.com/live/",
            "m.youtube.com/watch",
            "m.youtube.com/shorts/",
            "youtu.be/",
        )
    ):
        return u
    return ""


def register_youtube_url(
    url: str,
    *,
    video_path: str = "",
    product: str = "",
    keyword: str = "",
    title: str = "",
    source: str = "upload",
) -> str:
    """업로드 성공 URL을 맵·latest·환경변수에 기록. 정규화된 URL 반환."""
    url = normalize_yt(url)
    if not url:
        return ""

    # livingcoat 맵
    data = _read_json(LIVING_MAP)
    if not isinstance(data, dict):
        data = {}
    key = Path(video_path).name if video_path else f"upload_{int(time.time())}"
    data[key] = url
    data["_latest"] = url
    data["_latest_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    data["_latest_keyword"] = keyword or ""
    data["_latest_product"] = product or ""
    data["_latest_title"] = title or ""
    if not data.get("_default_shorts"):
        data["_default_shorts"] = url
    _write_json(LIVING_MAP, data)

    # 전역 latest (제품군별)
    latest = _read_json(LATEST_FILE)
    if not isinstance(latest, dict):
        latest = {}
    prod_key = "living"
    blob = f"{product} {keyword}".lower()
    if any(x in blob for x in ("바이크", "오토바이", "bike")):
        prod_key = "bike"
    elif any(x in blob for x in ("자동차", "세차", "유리막", "퍼마", "car")):
        prod_key = "car"
    entry = {
        "url": url,
        "video_path": video_path or "",
        "product": product or "",
        "keyword": keyword or "",
        "title": title or "",
        "source": source,
        "at": time.time(),
    }
    latest[prod_key] = entry
    latest["latest"] = entry
    _write_json(LATEST_FILE, latest)

    # 세션 env — resolve_youtube_shorts 가 즉시 사용
    env_map = {
        "living": "YOUTUBE_SHORTS_LIVING",
        "car": "YOUTUBE_SHORTS_CAR",
        "bike": "YOUTUBE_SHORTS_BIKE",
    }
    os.environ[env_map.get(prod_key, "YOUTUBE_SHORTS_LIVING")] = url
    os.environ["YOUTUBE_SHORTS_LATEST"] = url
    return url


def get_latest_youtube_url(product: str = "", keyword: str = "") -> str:
    """글쓰기용 최신 YouTube URL (업로드 환류 우선)."""
    env = (os.getenv("YOUTUBE_SHORTS_LATEST") or "").strip()
    if "youtu" in env.lower():
        return env

    latest = _read_json(LATEST_FILE)
    if isinstance(latest, dict):
        blob = f"{product} {keyword}".lower()
        prefer = "living"
        if any(x in blob for x in ("바이크", "오토바이", "bike")):
            prefer = "bike"
        elif any(x in blob for x in ("자동차", "세차", "유리막", "퍼마", "car")):
            prefer = "car"
        for key in (prefer, "latest", "living", "car", "bike"):
            ent = latest.get(key)
            if isinstance(ent, dict):
                u = normalize_yt(ent.get("url") or "")
                if u:
                    return u
            elif isinstance(ent, str):
                u = normalize_yt(ent)
                if u:
                    return u

    data = _read_json(LIVING_MAP)
    if isinstance(data, dict):
        u = normalize_yt(data.get("_latest") or data.get("_default_shorts") or "")
        if u:
            return u
        # 비어 있지 않은 값 중 최신
        for k, v in reversed(list(data.items())):
            if str(k).startswith("_"):
                continue
            u = normalize_yt(v if isinstance(v, str) else "")
            if u:
                return u
    return ""


def list_registered_urls(limit: int = 8) -> List[str]:
    out: List[str] = []
    seen = set()
    latest = get_latest_youtube_url()
    if latest:
        out.append(latest)
        seen.add(latest)
    data = _read_json(LIVING_MAP)
    if isinstance(data, dict):
        for k, v in reversed(list(data.items())):
            if str(k).startswith("_"):
                continue
            u = normalize_yt(v if isinstance(v, str) else "")
            if u and u not in seen:
                seen.add(u)
                out.append(u)
            if len(out) >= limit:
                break
    return out
