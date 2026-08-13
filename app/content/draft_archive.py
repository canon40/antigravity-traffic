"""미리 생성된 원고 아카이브 (마크다운 + 이미지)."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import re
import json
import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import List, Optional


ROOT = str(PROJECT_ROOT)
ARCHIVE_DIR = os.path.join(ROOT, "archive", "posts")
MANIFEST = os.path.join(ROOT, "archive", "manifest.json")


# 고유 5글(제품3+유입2) × 5플랫폼 = 최대 25카드
# 모든 플랫폼에 서로 다른 원고·이미지 (같은 키워드라도 본문 공유 금지)
SHARED_PLATFORMS = ["NAVER1", "NAVER2", "NAVER3", "TISTORY", "BLOGGER"]
DEFAULT_UNIQUE_COUNT = max(1, min(25, int(os.getenv("BLOG_UNIQUE_COUNT", "5") or "5")))
POSTS_PER_PLATFORM = DEFAULT_UNIQUE_COUNT
# 제품글도 플랫폼별 개별 원고 (중복 업로드 방지)
FORCE_UNIQUE_PER_PLATFORM = (os.getenv("FORCE_UNIQUE_PER_PLATFORM") or "1").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)


def is_traffic_slot(product: dict | None = None, slot: str = "") -> bool:
    """소비자 모으기·검색 유입용 슬롯 여부."""
    s = (slot or (product or {}).get("slot") or "").strip().lower()
    if s.startswith("traffic"):
        return True
    typ = str((product or {}).get("type") or "")
    return "유입" in typ or "궁금증" in typ


# 보관함·발행 순서: 같은 고유글끼리 네이버1→2→3→티스토리→블로거
_PLATFORM_RANK = {
    "NAVER1": 0,
    "NAVER2": 1,
    "NAVER3": 2,
    "NAVER": 0,
    "TISTORY": 3,
    "BLOGGER": 4,
}


@dataclass
class DraftPost:
    id: str
    title: str
    content: str
    hashtags: str = ""
    keyword: str = ""
    product: str = ""
    platform: str = "NAVER1"  # NAVER1 / NAVER2 / NAVER3 / TISTORY / BLOGGER
    images: List[str] = field(default_factory=list)
    video: str = ""  # Higgsfield 등 생성 숏폼 경로
    youtube_url: str = ""  # 업로드된 YouTube URL (글쓰기 자동 부착)
    filename: str = ""
    char_count: int = 0
    store_link: str = ""
    comment_funnel: str = ""
    created_at: float = 0.0
    provider: str = ""
    group_id: str = ""  # 동일 원고·이미지 공유 그룹 (플랫폼만 다름)

    def to_markdown(self) -> str:
        imgs = "\n".join(f"- {p}" for p in self.images)
        return (
            f"---\n"
            f"id: {self.id}\n"
            f"group_id: {self.group_id}\n"
            f"title: {self.title}\n"
            f"platform: {self.platform}\n"
            f"keyword: {self.keyword}\n"
            f"product: {self.product}\n"
            f"hashtags: {self.hashtags}\n"
            f"store_link: {self.store_link}\n"
            f"youtube_url: {self.youtube_url}\n"
            f"comment_funnel: {self.comment_funnel.replace(chr(10), ' / ')}\n"
            f"provider: {self.provider}\n"
            f"char_count: {self.char_count}\n"
            f"video: {self.video}\n"
            f"images:\n{imgs}\n"
            f"---\n\n"
            f"{self.content.strip()}\n"
        )

    def clipboard_package(self) -> str:
        return (
            f"{self.title}\n\n"
            f"{self.content.strip()}\n\n"
            f"{self.hashtags}\n"
        ).strip()


def ensure_archive_dirs():
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    os.makedirs(os.path.join(ROOT, "archive", "images"), exist_ok=True)


def _slug(text: str, n: int = 24) -> str:
    s = re.sub(r"[^\w가-힣]+", "_", (text or "").strip())
    return (s[:n] or "draft").strip("_")


def save_draft(draft: DraftPost) -> str:
    ensure_archive_dirs()
    invalidate_drafts_cache()
    if not draft.id:
        draft.id = uuid.uuid4().hex[:10]
    if not draft.created_at:
        draft.created_at = time.time()
    draft.char_count = len(draft.content or "")
    plat = (draft.platform or "POST").lower().replace(" ", "")
    name = f"{plat}_{draft.id}_{_slug(draft.keyword or draft.title)}.md"
    path = os.path.join(ARCHIVE_DIR, name)
    draft.filename = name
    with open(path, "w", encoding="utf-8") as f:
        f.write(draft.to_markdown())
    _upsert_manifest(draft, path)
    return path


def _upsert_manifest(draft: DraftPost, path: str):
    ensure_archive_dirs()
    data = {"items": []}
    if os.path.exists(MANIFEST):
        try:
            with open(MANIFEST, "r", encoding="utf-8") as f:
                data = json.load(f) or {"items": []}
        except Exception:
            data = {"items": []}
    items = [x for x in data.get("items", []) if x.get("id") != draft.id]
    row = asdict(draft)
    row["path"] = path
    items.insert(0, row)
    data["items"] = items[:200]
    with open(MANIFEST, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def parse_markdown(path: str) -> Optional[DraftPost]:
    try:
        raw = open(path, "r", encoding="utf-8").read()
    except Exception:
        return None
    meta = {}
    body = raw
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) >= 3:
            header, body = parts[1], parts[2]
            images = []
            in_images = False
            for line in header.splitlines():
                line = line.rstrip()
                if line.strip().startswith("images:"):
                    in_images = True
                    continue
                if in_images:
                    if line.strip().startswith("- "):
                        images.append(line.strip()[2:].strip())
                        continue
                    if ":" in line and not line.strip().startswith("-"):
                        in_images = False
                if not in_images and ":" in line:
                    k, _, v = line.partition(":")
                    meta[k.strip()] = v.strip()
            meta["images"] = images
    return DraftPost(
        id=meta.get("id") or os.path.splitext(os.path.basename(path))[0],
        title=meta.get("title") or "(제목 없음)",
        content=body.strip(),
        hashtags=meta.get("hashtags") or "",
        keyword=meta.get("keyword") or "",
        product=meta.get("product") or "",
        platform=meta.get("platform") or "NAVER1",
        images=meta.get("images") or [],
        video=meta.get("video") or "",
        youtube_url=meta.get("youtube_url") or "",
        filename=os.path.basename(path),
        char_count=int(meta.get("char_count") or len(body.strip()) or 0),
        store_link=meta.get("store_link") or "",
        comment_funnel=meta.get("comment_funnel") or "",
        provider=meta.get("provider") or "",
        group_id=meta.get("group_id") or "",
        created_at=os.path.getmtime(path),
    )


def list_drafts() -> List[DraftPost]:
    ensure_archive_dirs()
    # 짧은 TTL 캐시 — GUI 페이지 전환마다 전체 md 재파싱 방지
    global _DRAFTS_CACHE, _DRAFTS_CACHE_AT
    now = time.time()
    if _DRAFTS_CACHE is not None and (now - _DRAFTS_CACHE_AT) < 3.0:
        return list(_DRAFTS_CACHE)
    drafts = []
    for name in os.listdir(ARCHIVE_DIR):
        if not name.endswith(".md"):
            continue
        d = parse_markdown(os.path.join(ARCHIVE_DIR, name))
        if d:
            drafts.append(d)
    # 파일명 알파벳 역순이면 tistory_* 만 앞에 몰림 → 최신 created_at
    drafts.sort(key=lambda d: float(getattr(d, "created_at", 0) or 0), reverse=True)
    _DRAFTS_CACHE = drafts
    _DRAFTS_CACHE_AT = now
    return list(drafts)


_DRAFTS_CACHE: Optional[List[DraftPost]] = None
_DRAFTS_CACHE_AT: float = 0.0


def invalidate_drafts_cache():
    global _DRAFTS_CACHE, _DRAFTS_CACHE_AT
    _DRAFTS_CACHE = None
    _DRAFTS_CACHE_AT = 0.0


def delete_draft(draft_id: str) -> bool:
    for d in list_drafts():
        if d.id == draft_id and d.filename:
            path = os.path.join(ARCHIVE_DIR, d.filename)
            try:
                os.remove(path)
            except Exception:
                return False
            if os.path.exists(MANIFEST):
                try:
                    data = json.load(open(MANIFEST, encoding="utf-8"))
                    data["items"] = [x for x in data.get("items", []) if x.get("id") != draft_id]
                    json.dump(data, open(MANIFEST, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                except Exception:
                    pass
            invalidate_drafts_cache()
            return True
    return False


def delete_draft_group(group_id: str) -> int:
    """동일 원고 그룹(플랫폼 복제본 포함) 전부 삭제."""
    gid = (group_id or "").strip()
    if not gid:
        return 0
    n = 0
    for d in list(list_drafts()):
        if (d.group_id or d.id) == gid:
            if delete_draft(d.id):
                n += 1
    invalidate_drafts_cache()
    return n


def list_unique_representatives(drafts: Optional[List[DraftPost]] = None) -> List[DraftPost]:
    """고유 원고 1장만 (플랫폼 복제 숨김). 표시용 NAVER1 우선."""
    drafts = list(drafts if drafts is not None else list_drafts())
    by_g: dict = {}
    for d in drafts:
        gid = d.group_id or d.id
        by_g.setdefault(gid, []).append(d)
    out: List[DraftPost] = []
    for gid, members in by_g.items():
        members.sort(key=lambda x: (_plat_rank(x.platform), x.platform or "", x.created_at or 0))
        # NAVER1 우선, 없으면 첫 멤버
        pick = None
        for m in members:
            if (m.platform or "").upper() in ("NAVER1", "NAVER"):
                pick = m
                break
        out.append(pick or members[0])
    out.sort(key=lambda d: -(d.created_at or 0))
    return out


def drafts_in_group(group_id: str, drafts: Optional[List[DraftPost]] = None) -> List[DraftPost]:
    gid = (group_id or "").strip()
    drafts = drafts if drafts is not None else list_drafts()
    members = [d for d in drafts if (d.group_id or d.id) == gid]
    members.sort(key=lambda x: (_plat_rank(x.platform), x.platform or ""))
    return members


def purge_all_drafts() -> int:
    """포스트 보관함 전체 삭제 (파일 + manifest)."""
    ensure_archive_dirs()
    n = 0
    if os.path.isdir(ARCHIVE_DIR):
        for name in list(os.listdir(ARCHIVE_DIR)):
            path = os.path.join(ARCHIVE_DIR, name)
            if os.path.isfile(path) and name.lower().endswith(".md"):
                try:
                    os.remove(path)
                    n += 1
                except Exception:
                    pass
    try:
        with open(MANIFEST, "w", encoding="utf-8") as f:
            json.dump({"items": [], "updated": time.time()}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    invalidate_drafts_cache()
    return n


def rebuild_unique_pool(count: int = 10, clear_first: bool = True) -> List[DraftPost]:
    """보관함을 비우고 서로 다른 원고·이미지로 다시 채움."""
    if clear_first:
        deleted = purge_all_drafts()
        print(f"[아카이브] 기존 카드 {deleted}건 삭제 후 재생성", flush=True)
    # 생성 시 제목 숫자 강제 유발하는 과밀 이력 완화
    try:
        from app.content import content_memory as cm

        data = cm._load()
        cleaned = []
        for t in data.get("titles") or []:
            if re.search(r"\d{3,}", t or ""):
                continue
            cleaned.append(t)
        data["titles"] = cleaned[-200:]
        cm._save(data)
    except Exception:
        pass
    return generate_draft_batch(
        count=max(1, int(count)),
        platforms=SHARED_PLATFORMS,
        share_across_platforms=True,
    )


def refill_unique_groups(count: int = 1) -> List[DraftPost]:
    """발행·삭제 후 고유 원고 count종 보충."""
    return generate_draft_batch(
        count=max(1, int(count)),
        platforms=SHARED_PLATFORMS,
        share_across_platforms=True,
    )


def generate_draft_batch(
    count: int = DEFAULT_UNIQUE_COUNT,
    platforms: Optional[List[str]] = None,
    share_across_platforms: bool = True,
) -> List[DraftPost]:
    """서로 다른 원고 N개 생성 (기본: 제품3 + 유입2).

    FORCE_UNIQUE_PER_PLATFORM=1(기본): 같은 키워드라도 플랫폼마다 다른 본문·이미지.
    share_across_platforms=True 이고 FORCE=0 일 때만 제품글 본문 공유.
    """
    from app.copywriter import humanized_copywriter, DynamicProductKeywordManager, HumanizedCopywriter
    from app.chrome_automation import prepare_post_images
    from app.config import settings, live_post_image_count
    from app.product_links import attach_link_to_article, resolve_store_link

    ensure_archive_dirs()
    platforms = list(platforms or SHARED_PLATFORMS)

    used = set()
    try:
        from app.content_memory import used_keywords as load_used
        used |= load_used()
    except Exception:
        pass

    unique_n = max(1, int(count or DEFAULT_UNIQUE_COUNT))
    out: List[DraftPost] = []
    unique_all = FORCE_UNIQUE_PER_PLATFORM
    print(
        f"[아카이브] 고유 주제 {unique_n}개 생성 "
        f"(제품3+유입2 · 플랫폼별={'개별원고' if unique_all else '제품공유/유입개별'}) → {platforms}",
        flush=True,
    )

    from app.circuit_breaker import draft_breaker, stop_requested, log_stop, request_stop, clear_stop

    clear_stop()
    dbr = draft_breaker()
    dbr.consecutive = 0
    dbr.opened = False

    plat_label = {
        "NAVER1": "네이버 블로그",
        "NAVER2": "네이버 블로그",
        "NAVER3": "네이버 블로그",
        "TISTORY": "티스토리",
        "BLOGGER": "구글 블로거",
    }

    def _quality_ok(article: dict) -> tuple[bool, str, int]:
        provider = (article.get("provider") or "").lower()
        body = (article.get("content") or "").strip()
        qscore = int(article.get("info_score") or article.get("quality_score") or 0)
        # 보관함 합격선: 1500자 + 정보성 80~99
        min_q = int(os.getenv("INFO_SCORE_MIN") or os.getenv("DRAFT_MIN_QUALITY") or "80")
        max_q = int(os.getenv("INFO_SCORE_MAX") or "99")
        if len(body) >= 1500 and min_q <= qscore <= max_q:
            if provider in ("offline", "offline_stub"):
                article["provider"] = "seo_funnel"
                provider = "seo_funnel"
            return True, provider or "ok", qscore
        try:
            body2 = humanized_copywriter.ensure_article_length(
                body or "",
                article.get("_prod_name") or "",
                article.get("_kw") or "",
                "셀프 시공 실사용",
                abs(hash(article.get("_kw") or "")) % 997,
            )
            from app.quality_gate import score_blog_article

            q2 = score_blog_article(
                body2,
                keyword=article.get("_kw") or "",
                product=article.get("_prod_name") or "",
                title=article.get("title") or article.get("_kw") or "",
            )
            s2 = int(q2.get("score") or 0)
            if len(body2) >= 1500 and min_q <= s2 <= max_q:
                article["content"] = body2
                article["provider"] = "seo_funnel"
                article["quality_score"] = s2
                article["info_score"] = s2
                return True, "seo_funnel", s2
        except Exception as e:
            return False, f"보강실패:{e}", qscore
        return False, f"부실 provider={provider} {len(body)}자 q={qscore}", qscore

    def _write_card(
        *,
        article: dict,
        prod: dict,
        kw: str,
        plat_gui: str,
        group_id: str,
        images: list,
        video_path: str,
    ) -> DraftPost:
        title = article.get("title") or kw
        body = article.get("content") or ""
        base_link = article.get("store_link") or resolve_store_link(
            prod["name"], kw, fallback=settings.STORE_LINK or ""
        )
        yt = (article.get("youtube_url") or "").strip()
        if not yt:
            try:
                from app.media.youtube_url_store import get_latest_youtube_url
                from app.product_links import resolve_youtube_shorts

                yt = get_latest_youtube_url(prod["name"], kw) or resolve_youtube_shorts(prod["name"], kw)
            except Exception:
                pass
        linked = attach_link_to_article(
            body,
            product=prod["name"],
            keyword=kw,
            platform=plat_gui,
            store_link=base_link,
            youtube_url=yt,
        )
        content = linked["content"]
        try:
            from app.content.image_markers import inject_article_image_markers

            nimg = max(2, len(images or []) or 2)
            content = inject_article_image_markers(content, count=2 if nimg >= 2 else 1)
        except Exception:
            pass
        draft = DraftPost(
            id=uuid.uuid4().hex[:8],
            group_id=group_id,
            title=title,
            content=content,
            hashtags=article.get("hashtags") or "",
            keyword=kw,
            product=prod["name"],
            platform=plat_gui,
            images=list(images),
            video=video_path,
            youtube_url=linked.get("youtube_url") or yt or "",
            store_link=linked.get("store_link") or base_link,
            comment_funnel=linked.get("comment_funnel") or "",
            provider=article.get("provider") or "",
        )
        save_draft(draft)
        return draft

    for i in range(unique_n):
        if stop_requested():
            log_stop("원고 생성 중단 (정지/회로차단)")
            break
        item = DynamicProductKeywordManager.get_daily_batch_slot(i, exclude=used)
        used.add(item["keyword"])
        prod = item["product"]
        kw = item["keyword"]
        traffic = is_traffic_slot(prod)
        # 기본: 모든 슬롯을 플랫폼별 개별 원고 (같은 키워드라도 다른 글)
        per_platform = unique_all or (traffic and share_across_platforms)
        mode = "유입·개별" if traffic else ("제품·개별" if per_platform else "제품·공유")
        print(f"[아카이브] [{i+1}/{unique_n}] {mode} | {prod.get('slot','')} | {prod['name']} | {kw}", flush=True)

        if per_platform:
            # 플랫폼마다 다른 원고·각도·이미지 (중복 업로드 금지)
            for pidx, plat_gui in enumerate(platforms):
                if stop_requested():
                    break
                persona = HumanizedCopywriter.PERSONA_ROTATION[
                    (i + pidx + abs(hash(plat_gui + kw))) % len(HumanizedCopywriter.PERSONA_ROTATION)
                ]
                article = humanized_copywriter.generate_humanized_article(
                    {
                        "name": prod["name"],
                        "type": prod.get("type") or ("검색 유입 가이드" if traffic else "코팅제"),
                        "slot": prod.get("slot") or ("traffic" if traffic else "product"),
                        "platform_key": plat_gui,
                    },
                    kw,
                    plat_label.get(plat_gui, "네이버 블로그"),
                    persona,
                )
                article["_prod_name"] = prod["name"]
                article["_kw"] = kw
                ok, provider, qscore = _quality_ok(article)
                if not ok:
                    print(f"[아카이브] {plat_gui} 부실: {provider}", flush=True)
                    if dbr.record_fail(str(provider)):
                        log_stop(dbr.open_reason)
                        request_stop(dbr.open_reason)
                        break
                    continue
                dbr.record_ok()
                images = prepare_post_images(
                    prod["name"],
                    f"{kw} {plat_gui} {persona}",
                    count=live_post_image_count(),
                    title=article.get("title") or kw,
                    content=article.get("content") or "",
                )
                v_extra = ""
                try:
                    from app.content.livingcoat_brand import ensure_livingcoat_videos_for_post

                    v_extra, _ = ensure_livingcoat_videos_for_post(
                        prod.get("name") or "",
                        str(prod.get("slot") or ""),
                        kw,
                    )
                except Exception:
                    pass
                gid = uuid.uuid4().hex[:10]
                draft = _write_card(
                    article=article,
                    prod=prod,
                    kw=kw,
                    plat_gui=plat_gui,
                    group_id=gid,
                    images=images,
                    video_path=v_extra,
                )
                out.append(draft)
                print(
                    f"[아카이브] {plat_gui} 개별저장 «{(draft.title or '')[:28]}» "
                    f"({len(draft.content)}자 q={qscore})",
                    flush=True,
                )
            continue

        if traffic and share_across_platforms:
            # (레거시) 유입만 개별 — FORCE_UNIQUE_PER_PLATFORM=0 일 때
            for pidx, plat_gui in enumerate(platforms):
                if stop_requested():
                    break
                persona = HumanizedCopywriter.PERSONA_ROTATION[
                    (i + pidx) % len(HumanizedCopywriter.PERSONA_ROTATION)
                ]
                article = humanized_copywriter.generate_humanized_article(
                    {
                        "name": prod["name"],
                        "type": prod.get("type") or "검색 유입 가이드",
                        "slot": prod.get("slot") or "traffic",
                    },
                    kw,
                    plat_label.get(plat_gui, "네이버 블로그"),
                    persona,
                )
                article["_prod_name"] = prod["name"]
                article["_kw"] = kw
                ok, provider, qscore = _quality_ok(article)
                if not ok:
                    print(f"[아카이브] 유입 {plat_gui} 부실: {provider}", flush=True)
                    if dbr.record_fail(str(provider)):
                        log_stop(dbr.open_reason)
                        request_stop(dbr.open_reason)
                        break
                    continue
                dbr.record_ok()
                images = prepare_post_images(
                    prod["name"],
                    f"{kw} {plat_gui}",
                    count=live_post_image_count(),
                    title=article.get("title") or kw,
                    content=article.get("content") or "",
                )
                v_traffic = ""
                try:
                    from app.content.livingcoat_brand import ensure_livingcoat_videos_for_post

                    v_traffic, _ = ensure_livingcoat_videos_for_post(
                        prod.get("name") or "",
                        str(prod.get("slot") or ""),
                        kw,
                    )
                except Exception:
                    pass
                gid = uuid.uuid4().hex[:10]
                draft = _write_card(
                    article=article,
                    prod=prod,
                    kw=kw,
                    plat_gui=plat_gui,
                    group_id=gid,
                    images=images,
                    video_path=v_traffic,
                )
                out.append(draft)
                print(
                    f"[아카이브] 유입 {plat_gui} 개별저장 «{(draft.title or '')[:28]}» "
                    f"({len(draft.content)}자 q={qscore})",
                    flush=True,
                )
            continue

        # 제품글: 한 번 쓰고 전 플랫폼 동일 본문 공유
        group_id = uuid.uuid4().hex[:10]
        article = humanized_copywriter.generate_humanized_article(
            {"name": prod["name"], "type": prod.get("type") or prod.get("category") or "코팅제"},
            kw,
            "네이버 블로그",
            HumanizedCopywriter.PERSONA_ROTATION[i % len(HumanizedCopywriter.PERSONA_ROTATION)],
        )
        article["_prod_name"] = prod["name"]
        article["_kw"] = kw
        ok, provider, qscore = _quality_ok(article)
        if not ok:
            msg = f"LLM 부실 {provider} «{kw}»"
            print(f"[아카이브] {msg}", flush=True)
            if dbr.record_fail(msg):
                log_stop(dbr.open_reason)
                request_stop(dbr.open_reason)
                print(
                    "[아카이브] ⛔ 원고 품질 연속 실패 — 생성 중단. "
                    "Ollama 재시작 또는 Gemini/OpenAI 키를 확인하세요.",
                    flush=True,
                )
                break
            continue

        dbr.record_ok()
        title = article.get("title") or kw
        body = article.get("content") or ""
        images = prepare_post_images(
            prod["name"],
            kw,
            count=live_post_image_count(),
            title=title,
            content=body,
        )

        video_path = ""
        try:
            from app.content.livingcoat_brand import ensure_livingcoat_videos_for_post

            primary, _all_v = ensure_livingcoat_videos_for_post(
                prod.get("name") or "",
                str(prod.get("slot") or ""),
                kw,
            )
            if primary:
                video_path = primary
                print(
                    f"[아카이브] LivingCoat 브랜드 영상 첨부: {os.path.basename(video_path)}"
                    + (f" (+{_all_v and len(_all_v)-1 or 0}개 추가)" if _all_v and len(_all_v) > 1 else ""),
                    flush=True,
                )
        except Exception:
            pass
        if not video_path:
            try:
                from app.daily_social_ad import already_made_today

                existing = already_made_today()
                if existing and existing.get("video") and os.path.isfile(existing["video"]):
                    video_path = existing["video"]
                    print(
                        f"[아카이브] 당일 소셜광고 영상 재사용: {os.path.basename(video_path)}",
                        flush=True,
                    )
                else:
                    from app.higgsfield_media import video_enabled, generate_video_file, account_ready

                    if (
                        (os.getenv("HIGGSFIELD_BLOG_VIDEO") or "0").strip() in ("1", "true", "yes")
                        and video_enabled()
                        and account_ready()
                        and images
                    ):
                        from app.paths import shorts_video_dir

                        _sdir = str(shorts_video_dir())
                        os.makedirs(_sdir, exist_ok=True)
                        vout = os.path.join(
                            _sdir,
                            f"hf_{group_id}_{uuid.uuid4().hex[:6]}.mp4",
                        )
                        video_path = generate_video_file(
                            prod["name"],
                            kw,
                            vout,
                            title=title,
                            content=body,
                            start_image=images[0],
                        ) or ""
                        if video_path:
                            print(f"[아카이브] Higgsfield 영상 준비: {os.path.basename(video_path)}", flush=True)
            except Exception as e:
                print(f"[아카이브] 영상 생성 스킵: {e}", flush=True)

        targets = platforms if share_across_platforms else [platforms[i % len(platforms)]]
        print(
            f"[아카이브] 제품글 공유 «{kw}» → {len(targets)}플랫폼 "
            f"(이미지 {len(images)}장"
            + (f", 영상 1" if video_path else "")
            + ")",
            flush=True,
        )
        for plat_gui in targets:
            draft = _write_card(
                article=article,
                prod=prod,
                kw=kw,
                plat_gui=plat_gui,
                group_id=group_id,
                images=images,
                video_path=video_path,
            )
            out.append(draft)

    unique_groups = len({d.group_id for d in out if d.group_id})
    try:
        DynamicProductKeywordManager.advance_slot_cursor(unique_n)
    except Exception:
        pass
    print(
        f"[아카이브] 완료: 그룹 {unique_groups} · 카드 {len(out)}장 "
        f"(제품=공유 / 유입=개별)"
        + (" · ⚠ 조기중단됨" if dbr.opened else ""),
        flush=True,
    )
    return out


def list_unique_groups(drafts: Optional[List[DraftPost]] = None) -> List[str]:
    drafts = drafts if drafts is not None else list_drafts()
    seen = []
    for d in drafts:
        gid = d.group_id or d.id
        if gid not in seen:
            seen.append(gid)
    return seen


def _plat_rank(platform: str) -> int:
    p = (platform or "").upper()
    if "TIST" in p:
        return 1
    if "BLOG" in p:
        return 2
    if "NAVER" in p or p.startswith("N"):
        return 0
    return _PLATFORM_RANK.get(p, 9)


def list_drafts_balanced(drafts: Optional[List[DraftPost]] = None) -> List[DraftPost]:
    """고유글 단위로 네이버→티스토리→블로거 순 정렬 (보관함 3열 = 한 행에 3플랫폼)."""
    drafts = list(drafts if drafts is not None else list_drafts())
    groups = list_unique_groups(drafts)
    by_g: dict = {}
    for d in drafts:
        gid = d.group_id or d.id
        by_g.setdefault(gid, []).append(d)
    out: List[DraftPost] = []
    for gid in groups:
        members = by_g.get(gid) or []
        members.sort(key=lambda x: (_plat_rank(x.platform), x.platform or "", x.id))
        out.extend(members)
    return out


def latest_publish_batch(
    max_unique: Optional[int] = None,
    drafts: Optional[List[DraftPost]] = None,
) -> List[DraftPost]:
    """최신 고유글 N종 × SHARED_PLATFORMS(네이버1·2·3·티스토리·블로거) 일괄 발행용."""
    max_unique = int(max_unique or DEFAULT_UNIQUE_COUNT)
    want = {(p or "").upper() for p in SHARED_PLATFORMS}
    balanced = list_drafts_balanced(drafts)
    # 최신 그룹 우선 (list_drafts 가 파일 mtime 역순 → group 등장 순이 대체로 최신)
    groups = list_unique_groups(balanced)[:max_unique]
    gset = set(groups)
    picked = [
        d
        for d in balanced
        if (d.group_id or d.id) in gset and (d.platform or "").upper() in want
    ]
    # 그룹 내 플랫폼 누락 시에도 순서 유지
    return list_drafts_balanced(picked)


def purge_wireframe_images_from_drafts() -> int:
    """아카이브에서 PIL 와이어프레임 경로 제거."""
    from app.hyperreal_images import is_wireframe_image, filter_out_wireframes

    changed = 0
    for d in list_drafts():
        before = list(d.images or [])
        after = filter_out_wireframes(before)
        # 존재하지 않는 경로도 제거
        after = [p for p in after if p and os.path.isfile(p)]
        if after != before:
            d.images = after
            save_draft(d)
            changed += 1
    return changed


def regenerate_draft_images(draft_id: str, count: int = None) -> List[str]:
    """특정 드래프트 이미지를 Higgsfield/하이퍼리얼로 재생성 (+영상 옵션)."""
    from app.chrome_automation import prepare_post_images
    from app.config import live_post_image_count

    if count is None:
        count = live_post_image_count()
    try:
        count = max(2, int(count or 2))
    except Exception:
        count = 2
    for d in list_drafts():
        if d.id != draft_id:
            continue
        paths = prepare_post_images(
            d.product or "코팅제",
            d.keyword or d.title,
            count=count,
            title=d.title or "",
            content=d.content or "",
        )
        d.images = paths
        try:
            from app.content.image_markers import inject_article_image_markers

            d.content = inject_article_image_markers(d.content or "", count=2 if len(paths) >= 2 else max(1, len(paths)))
        except Exception:
            pass
        try:
            from app.higgsfield_media import video_enabled, generate_video_file, account_ready

            if video_enabled() and account_ready() and paths:
                from app.paths import shorts_video_dir

                _sdir = str(shorts_video_dir())
                os.makedirs(_sdir, exist_ok=True)
                vout = os.path.join(
                    _sdir,
                    f"hf_{d.group_id or d.id}_{uuid.uuid4().hex[:6]}.mp4",
                )
                d.video = generate_video_file(
                    d.product or "코팅제",
                    d.keyword or d.title,
                    vout,
                    title=d.title or "",
                    content=d.content or "",
                    start_image=paths[0],
                ) or d.video
        except Exception:
            pass
        save_draft(d)
        return paths
    return []


def regenerate_all_draft_images(count: int = None) -> int:
    """보관함 전체 이미지 재생성."""
    n = 0
    for d in list_drafts():
        got = regenerate_draft_images(d.id, count=count)
        if got:
            n += 1
    return n


_LIVING_BODY_MARKERS = (
    "싱크대 상판",
    "인덕션 인근",
    "수세미 횟수",
    "입주 청소가 끝난",
    "주방 전체에",
    "도마·냄비 받침",
)
_CAR_META = ("자동차", "퍼마코트", "도장", "세차", "광택", "신차", "잔스크래치", "운전자", "유리막", "검은색 차")
_BIKE_META = ("바이크", "오토바이", "헬멧", "스쿠터", "카울", "투어")
_LIVING_META = ("리빙", "듀라", "소파", "싱크", "인덕션", "식탁", "욕실", "가전", "물때")


def draft_copy_mismatches_keyword(d: DraftPost) -> bool:
    """차·바이크 키워드인데 본문이 주방/리빙 템플릿이면 True."""
    meta = f"{d.keyword or ''} {d.title or ''} {d.product or ''}"
    body = d.content or ""
    living_body = any(m in body for m in _LIVING_BODY_MARKERS)
    living_meta = any(h in meta for h in _LIVING_META)
    is_car = any(h in meta for h in _CAR_META) and not living_meta
    is_bike = any(h in meta for h in _BIKE_META) and not living_meta
    return bool((is_car or is_bike) and living_body)


def heal_mismatched_drafts(*, max_groups: int = 12, regen_images: bool = True) -> dict:
    """보관함: 키워드↔본문 불일치 원고 교체 + [IMAGE] 중간·끝 + 이미지 재생성."""
    from app.copywriter import HumanizedCopywriter
    from app.content.image_markers import inject_article_image_markers, count_image_markers

    drafts = list_drafts()
    groups: dict = {}
    for d in drafts:
        gid = d.group_id or d.id
        groups.setdefault(gid, []).append(d)

    marker_n = 0
    rewrite_n = 0
    regen_n = 0
    seen_regen = 0
    for gid, cards in groups.items():
        primary = cards[0]
        if draft_copy_mismatches_keyword(primary):
            try:
                body = HumanizedCopywriter._unique_fallback_article(
                    primary.product or "코팅제",
                    primary.keyword or primary.title or "",
                    "셀프 시공 실사용",
                    abs(hash(primary.keyword or primary.id or "x")) % 997,
                )
                body = inject_article_image_markers(body, count=2)
                for d in cards:
                    d.content = body
                    save_draft(d)
                rewrite_n += 1
            except Exception:
                pass
        for d in cards:
            try:
                if count_image_markers(d.content or "") < 2:
                    d.content = inject_article_image_markers(d.content or "", count=2)
                    save_draft(d)
                    marker_n += 1
            except Exception:
                pass
        if regen_images and seen_regen < max_groups:
            try:
                paths = regenerate_draft_images(primary.id, count=2)
                if paths:
                    regen_n += 1
                    seen_regen += 1
                    for d in cards:
                        if d.id == primary.id:
                            continue
                        d.images = list(paths)
                        try:
                            if count_image_markers(d.content or "") < 2:
                                d.content = inject_article_image_markers(d.content or "", count=2)
                        except Exception:
                            pass
                        save_draft(d)
            except Exception:
                pass
    return {
        "rewritten_groups": rewrite_n,
        "markers": marker_n,
        "regen_groups": regen_n,
        "groups": len(groups),
        "drafts": len(drafts),
    }
