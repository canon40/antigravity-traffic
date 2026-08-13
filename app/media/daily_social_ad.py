# -*- coding: utf-8 -*-
"""일 최대 2개 Higgsfield 숏폼 → YouTube / Instagram / TikTok (+ 구매링크).

규칙 (당분간):
- 제품 고정: 듀라코트 리빙 코트
- 주제: 사람들이 궁금해하는 질문/고민 위주
- 길이: 약 10초
- 하루 최대 2개 (SOCIAL_AD_DAILY_COUNT)

CLI:
  python -m app.daily_social_ad
  python -m app.daily_social_ad --fill     # 남은 슬롯까지(최대 2)
  python -m app.daily_social_ad --force
  python -m app.daily_social_ad --skip-upload
"""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import json
import os
import random
import re
import time
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = PROJECT_ROOT
OUT_DIR = ROOT / "archive" / "social_ads"
STATE_FILE = OUT_DIR / "daily_state.json"
HISTORY_FILE = OUT_DIR / "history.jsonl"

LIVING_PRODUCT = {
    "name": "듀라코트 리빙코트",
    "type": "프리미엄 가정용 코팅제",
    "brand_en": "DuraCoat",
    "product_en": "LIVINGCOAT",
    "slogan_ko": "하나로 시작해, 집 안 전체로",
    "label_ko": "프리미엄 가정용 코팅제",
    "volume": "3.38oz / 100ml",
}

# 사람들이 궁금해하는 질문·고민 (리빙코트)
LIVING_CURIOSITY = [
    {
        "keyword": "싱크대 물때 왜 금방 다시 생기나요",
        "hook": "싱크대 물때, 닦아도 왜 또 생길까요?",
        "visual": "싱크대 물방울·물때 대비 발수 광택 변화",
        "related": ["싱크대 코팅", "주방 상판 오염", "물때 방지", "셀프 코팅"],
    },
    {
        "keyword": "가죽 소파 코팅해도 되나요",
        "hook": "가죽 소파, 코팅해도 괜찮은지 궁금했죠?",
        "visual": "가죽 소파 표면 광택·오염 방지 비포애프터",
        "related": ["가죽소파 관리", "소파 코팅", "생활오염", "리빙코트"],
    },
    {
        "keyword": "인덕션 탄자국 미리 막을 수 있나",
        "hook": "인덕션 탄 자국, 생기기 전에 막을 수 있을까요?",
        "visual": "인덕션 상판 발수·오염 방지 클로즈업",
        "related": ["인덕션 관리", "가전 코팅", "탄자국 방지", "셀프시공"],
    },
    {
        "keyword": "식탁 유분때 코팅으로 줄일 수 있나",
        "hook": "식탁 유분 때, 매번 닦기만 하세요?",
        "visual": "식탁 오일·얼룩 vs 코팅 후 쉽게 닦이는 장면",
        "related": ["식탁 코팅", "유분 오염", "주방가구", "리빙코트"],
    },
    {
        "keyword": "욕실 선반 물때 방지 정말 되나요",
        "hook": "욕실 선반 물때, 정말 줄어들까요?",
        "visual": "욕실 선반 물방울 맺힘·물때 방지",
        "related": ["욕실 코팅", "물때 방지", "선반 관리", "리빙코트"],
    },
    {
        "keyword": "리빙코트 셀프시공 어렵지 않나",
        "hook": "리빙코트 셀프, 생각보다 어렵지 않아요",
        "visual": "얇게 바르고 버핑하는 10초 시공 컷",
        "related": ["셀프코팅", "시공방법", "초보코팅", "듀라코트"],
    },
    {
        "keyword": "코팅 후 얼마나 유지되나요",
        "hook": "한 번 바르면 얼마나 갈까요? 궁금하죠",
        "visual": "일상 사용·물방울 유지 장면",
        "related": ["유지기간", "코팅 효과", "관리팁", "리빙코트"],
    },
    {
        "keyword": "아이 있는 집 가구 오염 어떻게",
        "hook": "아이 있는 집, 가구 얼룩이 고민이라면",
        "visual": "생활 얼룩이 쉽게 닦이는 가구 표면",
        "related": ["육아홈케어", "가구코팅", "오염방지", "리빙코트"],
    },
]


def _print(msg: str) -> None:
    try:
        print(f"[소셜광고] {msg}", flush=True)
    except Exception:
        pass


def _kst_today() -> str:
    try:
        from app.kst import now_kst

        return now_kst().date().isoformat()
    except Exception:
        return date.today().isoformat()


def daily_quota() -> int:
    try:
        raw = os.getenv("SOCIAL_AD_DAILY_COUNT") or os.getenv("SOCIAL_AD_DAILY") or "2"
        return max(1, min(5, int(raw)))
    except Exception:
        return 2


def _store_link() -> str:
    try:
        from app.product_links import resolve_store_link

        link = resolve_store_link(LIVING_PRODUCT["name"], "리빙코트")
        if link:
            return link
    except Exception:
        pass
    try:
        from app.config import settings

        link = (settings.STORE_LINK or "").strip()
        if link:
            return link
    except Exception:
        pass
    return (os.getenv("STORE_LINK_LIVING") or os.getenv("STORE_LINK") or "").strip()


def _load_state() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if STATE_FILE.is_file():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def _save_state(data: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def todays_packages() -> List[dict]:
    st = _load_state()
    if st.get("date") != _kst_today():
        return []
    pkgs = st.get("packages")
    if isinstance(pkgs, list) and pkgs:
        return [p for p in pkgs if p.get("video") and Path(p["video"]).is_file()]
    # 구버전 단일 패키지 호환
    if st.get("video") and Path(st["video"]).is_file():
        return [st]
    return []


def slots_remaining() -> int:
    return max(0, daily_quota() - len(todays_packages()))


def already_made_today() -> Optional[dict]:
    """블로그 재사용용 — 오늘 만든 영상 중 최신 1개."""
    pkgs = todays_packages()
    return pkgs[-1] if pkgs else None


def _used_curiosity_keys() -> set:
    used = set()
    for p in todays_packages():
        used.add((p.get("keyword") or "").strip())
    try:
        if HISTORY_FILE.is_file():
            for line in HISTORY_FILE.read_text(encoding="utf-8").splitlines()[-40:]:
                try:
                    used.add((json.loads(line).get("keyword") or "").strip())
                except Exception:
                    pass
    except Exception:
        pass
    return {u for u in used if u}


def pick_keyword_cluster(seed: int = 0) -> Dict[str, Any]:
    """리빙코트 고정 + 궁금증 주제 1개."""
    used = _used_curiosity_keys()
    pool = [c for c in LIVING_CURIOSITY if c["keyword"] not in used]
    if not pool:
        pool = list(LIVING_CURIOSITY)
    rng = random.Random((seed or int(time.time())) % 9973)
    topic = rng.choice(pool)
    return {
        "product_name": LIVING_PRODUCT["name"],
        "product_type": LIVING_PRODUCT["type"],
        "keyword": topic["keyword"],
        "related_keywords": list(topic.get("related") or [])[:4],
        "curiosity_hook": topic.get("hook") or topic["keyword"],
        "visual_cue": topic.get("visual") or "",
    }


def build_curiosity_narration(cluster: Dict[str, Any], store_link: str = "") -> str:
    """~10초 궁금증 훅 멘트."""
    hook = (cluster.get("curiosity_hook") or cluster.get("keyword") or "").strip()
    prod = LIVING_PRODUCT["name"]
    slogan = LIVING_PRODUCT.get("slogan_ko") or "하나로 시작해, 집 안 전체로"
    cta = "설명란 구매 링크로 확인하세요!" if store_link else "지금 바로 확인해 보세요!"
    return f"{hook} {prod} — {slogan}. {cta}"


def build_captions(
    *,
    product_name: str,
    keyword: str,
    related: List[str],
    store_link: str,
    hook: str = "",
) -> Dict[str, str]:
    hook = (hook or f"아직도 {keyword} 궁금하셨죠?").strip()
    proof = f"{product_name} — 궁금했던 포인트만 10초로"
    cta = f"구매 링크 👇\n{store_link}" if store_link else "프로필/고정댓글 구매 링크 확인"
    hashtags = _hashtags(keyword, related, product_name)

    title = f"{keyword} #Shorts"
    if len(title) > 90:
        title = f"{keyword[:70]} #Shorts"

    yt_desc = (
        f"{hook}\n\n{proof}\n\n"
        f"관련: {', '.join(related)}\n\n"
        f"{cta}\n\n"
        f"{hashtags}\n\n#Shorts #숏츠 #리빙코트"
    )
    ig = (
        f"{hook}\n{proof}\n\n"
        f"🔗 구매링크: {store_link}\n\n"
        f"{hashtags} #릴스 #Reels #리빙코트"
    )
    tk = (
        f"{hook} {proof}\n"
        f"구매링크 {store_link}\n"
        f"{hashtags} #틱톡 #fyp #리빙코트"
    )
    return {
        "youtube_title": title,
        "youtube_description": yt_desc,
        "instagram_caption": ig[:2100],
        "tiktok_caption": tk[:2100],
        "hashtags": hashtags,
    }


def _hashtags(keyword: str, related: List[str], product: str) -> str:
    raw = [keyword] + list(related) + [product, "리빙코트", "셀프코팅", "나눔랩", "홈케어"]
    tags = []
    for r in raw:
        t = re.sub(r"[^\w가-힣]+", "", r or "")
        if not t:
            continue
        tag = "#" + t[:20]
        if tag not in tags:
            tags.append(tag)
        if len(tags) >= 12:
            break
    return " ".join(tags)


def _append_today_package(package: dict) -> None:
    day = _kst_today()
    st = _load_state()
    if st.get("date") != day:
        st = {"date": day, "packages": []}
    pkgs = list(st.get("packages") or [])
    pid = package.get("id") or ""
    replaced = False
    if pid:
        for i, old in enumerate(pkgs):
            if old.get("id") == pid:
                pkgs[i] = package
                replaced = True
                break
    if not replaced:
        pkgs.append(package)
    st["date"] = day
    st["packages"] = pkgs
    st["count"] = len(pkgs)
    for k, v in package.items():
        if k != "packages":
            st[k] = v
    _save_state(st)


def generate_daily_video(
    cluster: Dict[str, Any],
    force: bool = False,
) -> Dict[str, Any]:
    """Higgsfield 9:16 · 약 10초 궁금증 숏폼 1개. 크레딧 실패 시 콘티 패키지 폴백."""
    if not force and slots_remaining() <= 0:
        latest = already_made_today()
        _print(f"오늘 한도({daily_quota()}개) 도달 → 최신 재사용: {Path((latest or {}).get('video') or '').name}")
        return latest or {}

    store = _store_link()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    day = _kst_today()
    stamp = datetime.now().strftime("%H%M%S")
    slot = len(todays_packages()) + 1
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", (cluster["keyword"] or "living").encode("ascii", "ignore").decode() or "living")[:24] or "living"
    img_path = OUT_DIR / f"{day}_s{slot}_{slug}_{stamp}_cover.jpg"
    vid_path = OUT_DIR / f"{day}_s{slot}_{slug}_{stamp}.mp4"

    product = cluster["product_name"]
    keyword = cluster["keyword"]
    related = cluster.get("related_keywords") or []
    hook = cluster.get("curiosity_hook") or keyword
    visual = cluster.get("visual_cue") or ""
    title = f"{keyword} — {product}"
    narration = build_curiosity_narration(cluster, store)
    content = (
        f"10초 궁금증 숏폼. 질문: {hook}. "
        f"비주얼: {visual}. 제품: {product}. "
        f"나레이션: {narration}"
    )
    caps = build_captions(
        product_name=product,
        keyword=keyword,
        related=related,
        store_link=store,
        hook=hook,
    )

    cover = ""
    video = ""
    backend = "higgsfield"
    conti_folder = ""

    # --- Higgsfield 시도 ---
    try:
        os.environ["HIGGSFIELD_VIDEO"] = "1"
        os.environ["HIGGSFIELD_VIDEO_ASPECT"] = "9:16"
        os.environ["HIGGSFIELD_VIDEO_DURATION"] = os.getenv("HIGGSFIELD_VIDEO_DURATION") or "10"
        os.environ.setdefault("HIGGSFIELD_VIDEO_RESOLUTION", "720p")
        os.environ.setdefault("HIGGSFIELD_VIDEO_MODE", "fast")

        from app.higgsfield_media import (
            account_ready,
            generate_image_file,
            generate_video_file,
        )

        if account_ready():
            _print(f"[{slot}/{daily_quota()}] 리빙코트 궁금증 «{keyword}»")
            _print(f"커버 이미지 생성")
            cover = generate_image_file(
                product, keyword, str(img_path), title=title, content=content, step=0
            ) or ""
            _print(f"세로 영상 ~10초 + 나레이션 «{keyword}»")
            _print(f"멘트: {narration}")
            video = generate_video_file(
                product,
                keyword,
                str(vid_path),
                title=title,
                content=content,
                start_image=cover or "",
                narration=narration,
                store_link=store,
                force=True,
            ) or ""
            if video and Path(video).is_file():
                backend = "higgsfield"
            else:
                raise RuntimeError("Higgsfield 영상 파일 없음")
        else:
            raise RuntimeError("Higgsfield 미인증")
    except Exception as e:
        _print(f"[소셜광고] Higgsfield 실패 → 콘티 폴백: {e}")
        backend = "conti_fallback"
        try:
            from app.ad_video_studio import create_ad_video_package

            pkg = create_ad_video_package(
                keyword,
                product,
                duration_sec=10,
                aspect="9:16",
                use_ai_stills=False,
            )
            conti_folder = pkg.folder or ""
            if pkg.storyboard_path and Path(pkg.storyboard_path).is_file():
                cover = pkg.storyboard_path
            _print(f"[소셜광고] 콘티 폴백 저장: {conti_folder}")
            # 콘티 스틸 → 로컬 ffmpeg mp4 (크레딧 0이어도 숏폼 확보)
            try:
                from app.media.local_storyboard_video import make_video_from_conti

                local = make_video_from_conti(
                    conti_folder,
                    keyword=keyword,
                    product=product,
                    duration_sec=10,
                    out_path=str(vid_path),
                    extra_images=[cover] if cover else None,
                )
                if local and Path(local).is_file() and Path(local).stat().st_size > 20_000:
                    video = local
                    backend = "local_ffmpeg"
                    _print(f"[소셜광고] 로컬 ffmpeg 폴백: {Path(local).name}")
            except Exception as e3:
                _print(f"[소셜광고] 로컬 폴백 실패: {e3}")
        except Exception as e2:
            _print(f"[소셜광고] 콘티 폴백도 실패: {e2}")
            raise RuntimeError(f"숏폼 생성 실패 (Higgsfield+콘티): {e}") from e2

    package = {
        "date": day,
        "created_at": time.time(),
        "id": uuid.uuid4().hex[:10],
        "slot": slot,
        "product": product,
        "keyword": keyword,
        "curiosity_hook": hook,
        "related_keywords": related,
        "store_link": store,
        "narration": narration,
        "duration_sec": 10,
        "cover": cover or "",
        "video": video,
        "backend": backend,
        "conti_folder": conti_folder,
        **caps,
        "platforms": ["youtube", "instagram", "tiktok"],
        "uploads": {},
    }
    pkg_path = OUT_DIR / f"{day}_s{slot}_{slug}_{stamp}_package.json"
    pkg_path.write_text(json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8")
    package["package_path"] = str(pkg_path)
    _append_today_package(package)
    with HISTORY_FILE.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps(
                {
                    "date": day,
                    "keyword": keyword,
                    "video": video,
                    "backend": backend,
                    "conti_folder": conti_folder,
                    "id": package["id"],
                    "product": product,
                    "slot": slot,
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    _print(f"패키지 저장: {pkg_path.name} (오늘 {len(todays_packages())}/{daily_quota()}) backend={backend}")
    return package


def run_daily_social_ad(
    *,
    force: bool = False,
    skip_upload: bool = False,
    platforms: Optional[List[str]] = None,
    fill: bool = False,
    on_status=None,
) -> Dict[str, Any]:
    """리빙코트 궁금증 숏폼 1개(또는 fill 시 남은 슬롯) + 업로드."""
    def _st(m: str):
        _print(m)
        if on_status:
            try:
                on_status(m)
            except Exception:
                pass

    results: List[dict] = []
    target_n = slots_remaining() if fill else 1
    if force:
        target_n = max(1, target_n or 1)
    if target_n <= 0 and not force:
        latest = already_made_today()
        _st(f"오늘 이미 {daily_quota()}개 완료 — 추가 생성 없음")
        return latest or {"date": _kst_today(), "packages": todays_packages(), "skipped": True}

    for i in range(max(1, target_n)):
        if not force and slots_remaining() <= 0:
            break
        cluster = pick_keyword_cluster(seed=int(time.time()) + i * 17)
        _st(
            f"키워드 «{cluster['keyword']}» | 유사 {cluster['related_keywords']} | "
            f"제품 {cluster['product_name']}"
        )
        package = generate_daily_video(cluster, force=force and i == 0)
        if not package:
            break

        if skip_upload:
            package["uploads"] = {"skipped": True}
            _append_today_package(package)
            results.append(package)
            continue

        # 영상 없으면 업로드 금지 (콘티만 있는 폴백 버그 수정)
        vpath = (package.get("video") or "").strip()
        if not vpath or not Path(vpath).is_file() or Path(vpath).stat().st_size < 80_000:
            _st("⚠ 영상 파일 없음/너무 작음 — YouTube 업로드 스킵 (콘티만 생성됨)")
            package["uploads"] = {"skipped": True, "reason": "no_video"}
            _append_today_package(package)
            results.append(package)
            continue

        from app.social_publishers import publish_all_platforms

        store = package.get("store_link") or _store_link()
        if not store:
            _st("⚠ STORE_LINK 없음 — 캡션에 구매링크가 비어 있습니다")

        tags = [package["keyword"]] + list(package.get("related_keywords") or [])
        _st("YouTube · Instagram · TikTok 업로드 시작")
        pub = publish_all_platforms(
            vpath,
            youtube_title=package["youtube_title"],
            youtube_description=package["youtube_description"],
            instagram_caption=package["instagram_caption"],
            tiktok_caption=package["tiktok_caption"],
            tags=tags,
            platforms=platforms or ["youtube", "instagram", "tiktok"],
            on_status=_st,
        )
        package["uploads"] = pub.get("results") or {}
        package["upload_ok"] = bool(pub.get("ok"))
        # YouTube URL → 글쓰기 환류
        try:
            yt = (package["uploads"].get("youtube") or {}) if isinstance(package["uploads"], dict) else {}
            yt_url = (yt.get("url") or "").strip()
            if yt_url and "youtu" in yt_url.lower():
                from app.media.youtube_url_store import register_youtube_url

                package["youtube_url"] = register_youtube_url(
                    yt_url,
                    video_path=vpath,
                    product=package.get("product") or "",
                    keyword=package.get("keyword") or "",
                    title=package.get("youtube_title") or "",
                    source=package.get("backend") or "daily_social",
                )
                _st(f"글쓰기용 YouTube URL 등록: {package['youtube_url']}")
        except Exception as e:
            _st(f"URL 환류 스킵: {e}")
        _append_today_package(package)
        if package.get("package_path"):
            try:
                Path(package["package_path"]).write_text(
                    json.dumps(package, ensure_ascii=False, indent=2), encoding="utf-8"
                )
            except Exception:
                pass
        results.append(package)

    _st(f"일일 소셜 광고 종료 — 오늘 {len(todays_packages())}/{daily_quota()}개")
    if not results:
        return already_made_today() or {}
    out = dict(results[-1])
    out["today_packages"] = todays_packages()
    out["today_count"] = len(todays_packages())
    return out


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="리빙코트 궁금증 숏폼(약10초) 하루 최대2개 → YT/IG/TikTok")
    p.add_argument("--force", action="store_true", help="한도 무시 1개 추가 생성")
    p.add_argument("--fill", action="store_true", help="남은 슬롯까지 채움(최대 2)")
    p.add_argument("--skip-upload", action="store_true", help="생성만")
    p.add_argument(
        "--platforms",
        default="youtube,instagram,tiktok",
        help="쉼표 구분 플랫폼",
    )
    args = p.parse_args(argv)
    plats = [x.strip() for x in (args.platforms or "").split(",") if x.strip()]
    try:
        pkg = run_daily_social_ad(
            force=args.force,
            skip_upload=args.skip_upload,
            platforms=plats,
            fill=args.fill,
        )
    except Exception as e:
        _print(f"실패: {e}")
        return 1
    _print(f"영상: {pkg.get('video')}")
    _print(f"구매링크: {pkg.get('store_link')}")
    _print(f"오늘 누적: {pkg.get('today_count') or len(todays_packages())}/{daily_quota()}")
    ups = pkg.get("uploads") or {}
    for name, r in ups.items():
        if isinstance(r, dict):
            _print(
                f"  {name}: {'OK' if r.get('ok') else 'assist/fail'} "
                f"{r.get('url') or r.get('message') or r.get('error') or ''}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
