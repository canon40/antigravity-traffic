# -*- coding: utf-8 -*-
"""원클릭 블로그 자동화 파이프라인.

[글쓰기 버튼]
  → 1) 기획·콘티 (아웃라인, 이미지 프롬프트, 동영상 콘티)
  → 2) 본문 / 이미지 / 비디오 병렬 (asyncio.gather)
  → 3) Self-Heal 검수
  → 4) 발행 + Supabase/로컬 저장

동기 레거시 모듈은 asyncio.to_thread 로 감싸 병렬화한다.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
import traceback
import uuid
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
OUT_DIR = ROOT / "data" / "one_click_pipeline"
logger = logging.getLogger("one_click_pipeline")


# ─────────────────────────────────────────────────────────
# 1. Self-Healing 데코레이터
# ─────────────────────────────────────────────────────────
def self_healing(max_retries: int = 2):
    """에러 시 self_heal_agent 호출 + 재시도."""

    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            retries = 0
            last_err: Optional[BaseException] = None
            while retries <= max_retries:
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_err = e
                    retries += 1
                    logger.error("[%s] 오류 (%s/%s): %s", func.__name__, retries, max_retries, e)
                    try:
                        print(f"[원클릭·치유] {func.__name__}: {e}", flush=True)
                    except Exception:
                        pass
                    try:
                        from app.self_heal_agent import note_runtime_error, heal_write_error, run_self_heal
                        from app.pipeline_trace import mark_error, record_heal
                        from app.job_progress import report as _rep

                        stage_map = {
                            "plan_and_storyboard_agent": "plan",
                            "write_content_agent": "write",
                            "generate_images_agent": "images",
                            "generate_video_agent": "video",
                            "review_and_heal_agent": "heal",
                            "publish_and_store_agent": "publish",
                        }
                        sid = stage_map.get(func.__name__, "heal")
                        mark_error(sid, str(e))
                        _rep(
                            f"에러→Self-Heal ({retries}/{max_retries})",
                            str(e)[:80],
                            agent="SelfHealAgent",
                            mode="직렬",
                            stage="heal",
                            framework="@self_healing",
                        )
                        tb = traceback.format_exc()
                        note_runtime_error(f"{func.__name__}: {e}\n{tb}")
                        try:
                            from app.error_fix_agent import fix_error_code

                            cf = fix_error_code(f"{func.__name__}: {e}", tb=tb)
                            if cf.get("applied"):
                                print(f"[원클릭·ErrorFix] {', '.join(cf['applied'])}", flush=True)
                        except Exception:
                            pass
                        if retries == 1:
                            run_self_heal(f"one_click_{func.__name__}")
                        h = heal_write_error(f"{e}\n{tb}", platform=str(kwargs.get("platform") or "AUTO"))
                        record_heal(
                            error=str(e),
                            symptom=(h or {}).get("symptom") or func.__name__,
                            applied=(h or {}).get("applied") or [],
                            why=(h or {}).get("why") or "",
                            stage=sid,
                        )
                    except Exception:
                        pass
                    if retries > max_retries:
                        raise
                    await asyncio.sleep(min(2.0 * retries, 5.0))
            if last_err:
                raise last_err
            return None

        return wrapper

    return decorator


def _sync(fn, *args, **kwargs):
    return fn(*args, **kwargs)


def _is_process_crash(err: BaseException) -> bool:
    msg = str(err or "").lower()
    return (
        "shutdown" in msg
        or "unboundlocal" in msg
        or "not associated with a value" in msg
        or isinstance(err, RuntimeError)
        and "interpreter" in msg
    )


# ─────────────────────────────────────────────────────────
# 2. 에이전트 (실모듈 연동)
# ─────────────────────────────────────────────────────────
class BlogAutomationPipeline:
    """원클릭: 기획 → 병렬(본문·이미지·영상) → 치유 → 발행."""

    def __init__(self, *, publish: bool = True, upload_video: bool = True):
        self.publish = publish
        self.upload_video = upload_video

    @self_healing()
    async def plan_and_storyboard_agent(
        self,
        topic: str,
        product: str = "",
        product_meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """글 아웃라인 + 섹션별 이미지 프롬프트 + 동영상 콘티 JSON."""
        try:
            from app.content.product_content_manager import lock_job_resources

            _pl = lock_job_resources(
                product or (product_meta or {}).get("name") or "", topic
            )
            product = _pl["product_name"]
            if not (topic or "").strip() or topic == product:
                topic = _pl.get("scene_keyword") or topic
            meta = {**dict(product_meta or {}), **_pl, "name": product, "slot": _pl.get("slot") or ""}
        except Exception:
            prod_name = (product or "").strip() or (topic or "").strip() or "듀라코트 리빙코트"
            product = prod_name
            meta = dict(product_meta or {})

        def _plan() -> Dict[str, Any]:
            # 콘티 패키지에서 샷·나레이션 확보 (내용 맞춤)
            shots = []
            seo_intent = "guide"
            try:
                from app.content.cross_platform_seo import intent_title_candidates, pick_intent, plan_sections_for

                seo_intent = pick_intent(topic, abs(hash(f"{topic}|{product}")) % 997, product)
                title = intent_title_candidates(topic, product, seo_intent)[0]
            except Exception:
                title = f"{topic} 셀프 시공 가이드"
            script = ""
            try:
                from app.ad_video_studio import create_ad_video_package
                from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout

                # 기획이 콘티 패키지에 묶이면 글쓰기 전체가 멈춤 → 45초 하드 타임아웃
                _ex = ThreadPoolExecutor(max_workers=1)
                try:
                    _fut = _ex.submit(
                        create_ad_video_package,
                        topic,
                        product,
                        15,
                        "9:16",
                        False,
                    )
                    try:
                        pkg = _fut.result(timeout=45)
                    except FutTimeout:
                        print("[원클릭] 콘티 패키지 45초 초과 → 경량 폴백", flush=True)
                        raise TimeoutError("conti_package_timeout")
                finally:
                    try:
                        _ex.shutdown(wait=False, cancel_futures=True)
                    except TypeError:
                        _ex.shutdown(wait=False)
                pkg_title = (getattr(pkg, "title", "") or "").strip()
                try:
                    from app.content.cross_platform_seo import has_search_title

                    if pkg_title and has_search_title(pkg_title):
                        title = pkg_title
                    elif not title:
                        title = pkg_title
                except Exception:
                    title = pkg_title or title
                for s in getattr(pkg, "shots", []) or []:
                    shots.append(
                        {
                            "no": getattr(s, "no", 0),
                            "title": getattr(s, "title", ""),
                            "narration": getattr(s, "narration", ""),
                            "on_screen_text": getattr(s, "on_screen_text", ""),
                            "visual": getattr(s, "visual", ""),
                            "image_prompt": getattr(s, "image_prompt", ""),
                            "video_prompt": getattr(s, "video_prompt", ""),
                            "first_frame_prompt": getattr(s, "first_frame_prompt", ""),
                            "last_frame_prompt": getattr(s, "last_frame_prompt", ""),
                            "subtitle_pos": "bottom",
                        }
                    )
                    if getattr(s, "narration", ""):
                        script += (getattr(s, "narration", "") or "") + " "
                conti_folder = getattr(pkg, "folder", "") or ""
            except Exception as e:
                print(f"[원클릭] 콘티 경량 폴백: {e}", flush=True)
                conti_folder = ""
                sections_kw = ["배경", "핵심 시공", "유지관리"]
                for i, sk in enumerate(sections_kw, 1):
                    shots.append(
                        {
                            "no": i,
                            "title": sk,
                            "narration": f"{topic} {sk} 핵심만 정리합니다.",
                            "on_screen_text": sk,
                            "visual": f"{product} {sk}",
                            "image_prompt": (
                                f"Hyperrealistic photo, {product}, {topic}, section:{sk}, "
                                f"unique angle {i}, natural light, 8k, no text"
                            ),
                            "video_prompt": f"15s vertical short, {topic}, {sk}, motion graphic",
                            "subtitle_pos": "bottom",
                        }
                    )
                script = " ".join(s["narration"] for s in shots)

            # 섹션별 고유 이미지 프롬프트 (주제+섹션+unique id, 글 흐름 장면)
            image_prompts: List[str] = []
            for si, s in enumerate(shots[:3]):
                sec_title = (s.get("title") or s.get("visual") or "").strip()
                base = (s.get("image_prompt") or "").strip()
                try:
                    from app.content.article_flow_images import infer_visual

                    vis = infer_visual(
                        excerpt=f"{topic} {sec_title}",
                        product=product,
                        keyword=topic,
                        role="end" if si else "mid",
                    )
                    if vis.get("scene_en"):
                        base = (
                            f"[{topic}] + [{sec_title or vis.get('surface')}] + {vis['scene_en']} "
                            f"unique id {uuid.uuid4().hex[:8]}"
                        )
                except Exception:
                    pass
                if not base:
                    base = (
                        f"[{topic}] + [{sec_title or 'coating'}] + Hyperrealistic {product} "
                        f"unique id {uuid.uuid4().hex[:8]}, 8k, no watermark, no food."
                    )
                elif "unique" not in base.lower():
                    base = f"{base} | section:{sec_title} | id:{uuid.uuid4().hex[:6]}"
                image_prompts.append(base)

            if len(image_prompts) < 2:
                image_prompts.append(
                    f"Close-up hyperreal detail of {product} after coating, water beads, id:{uuid.uuid4().hex[:6]}"
                )

            try:
                from app.content.cross_platform_seo import plan_sections_for

                intent_sections = plan_sections_for(seo_intent)
            except Exception:
                intent_sections = ["검색 결론 요약", "실패 포인트", "초보 시공 단계", "실사용 FAQ"]
            shot_titles = [s.get("title") or "" for s in shots[:4] if s.get("title")]
            sections = intent_sections if not shot_titles else (intent_sections[:2] + shot_titles[:2])

            return {
                "title": title,
                "topic": topic,
                "product": meta.get("name") or product,
                "seo_intent": seo_intent,
                "product_type": meta.get("type") or "",
                "product_slot": meta.get("slot") or "",
                "product_meta": meta,
                "sections": sections,
                "image_prompts": image_prompts,
                "video_storyboard": {
                    "concept": f"{topic}의 15초 요약 숏폼",
                    "script": (script or f"{topic} 핵심 포인트").strip()[:500],
                    "scene_prompt": (shots[0].get("video_prompt") if shots else f"Dynamic short of {topic}"),
                    "shots": shots,
                    "subtitle_pos": "bottom",
                },
                "conti_folder": conti_folder,
                "schema": "one_click_plan_v1",
            }

        return await asyncio.to_thread(_plan)

    @self_healing()
    async def write_content_agent(self, plan: Dict[str, Any], platform: str = "네이버 블로그") -> Dict[str, Any]:
        """SEO 본문 작성."""

        def _write() -> Dict[str, Any]:
            try:
                from app.job_progress import report as _rep

                _rep(
                    "본문 작성 중",
                    f"{platform} «{(plan.get('topic') or '')[:36]}»",
                    agent="Gemini/Qwen/Hermes",
                    mode="직렬",
                    stage="write",
                    framework="HumanizedCopywriter",
                )
            except Exception:
                pass
            from app.copywriter import humanized_copywriter, HumanizedCopywriter

            meta = plan.get("product_meta") or {}
            try:
                from app.content.product_content_manager import lock_job_resources

                _wl = lock_job_resources(
                    meta.get("name") or plan.get("product") or "",
                    plan.get("topic") or "",
                )
                meta = {**meta, **_wl, "name": _wl["product_name"]}
            except Exception:
                pass
            prod = {
                "name": meta.get("name") or plan.get("product") or plan.get("topic"),
                "type": meta.get("type") or plan.get("product_type") or "코팅제",
                "slot": meta.get("slot") or plan.get("product_slot") or "",
                "platform_key": platform,
            }
            personas = HumanizedCopywriter.PERSONA_ROTATION
            target = personas[abs(hash(f"{platform}|{plan.get('topic')}|{prod.get('slot')}")) % len(personas)]
            article = humanized_copywriter.generate_humanized_article(
                prod,
                plan.get("topic") or "",
                platform=platform,
                target_age=target,
            )
            return {
                "title": article.get("title") or plan.get("title") or "",
                "content": article.get("content") or "",
                "hashtags": article.get("hashtags") or "",
                "store_link": article.get("store_link") or "",
                "provider": article.get("provider") or "",
                "youtube_url": article.get("youtube_url") or "",
                "images": list(article.get("images") or []),
                "unique_angle": article.get("unique_angle") or "",
                "seo_intent": article.get("seo_intent") or plan.get("seo_intent") or "",
            }

        return await asyncio.to_thread(_write)

    @self_healing()
    async def generate_images_agent(
        self, prompts: List[str], product: str, keyword: str, title: str = "", content: str = ""
    ) -> List[str]:
        """맥락 이미지 생성 (하이퍼리얼)."""

        def _imgs() -> List[str]:
            try:
                from app.job_progress import report as _rep

                _rep(
                    "이미지 생성 중",
                    f"«{(title or keyword)[:40]}»",
                    agent="NanoBanana/Higgsfield",
                    mode="병렬",
                    stage="images",
                    framework="hyperreal_images",
                )
            except Exception:
                pass
            from app.blog_package import generate_section_images

            prod_name = product
            scene_kw = keyword
            merge_locked_images = None  # type: ignore
            try:
                from app.content.product_content_manager import lock_job_resources, merge_locked_images as _merge

                _il = lock_job_resources(product, keyword)
                prod_name = _il.get("product_name") or product
                scene_kw = _il.get("scene_keyword") or keyword
                merge_locked_images = _merge
            except Exception:
                merge_locked_images = None
            ctx = content or "\n".join(prompts[:3])
            n = max(2, min(3, len(prompts) or 2))
            paths = generate_section_images(
                prod_name, scene_kw, title or scene_kw, ctx, count=n
            ) or []
            if merge_locked_images:
                try:
                    # API 실패(429 등) 시 제품폴더·스틸로 반드시 채움
                    paths = merge_locked_images(
                        paths, prod_name, max_count=n, prefer_folder=not bool(paths)
                    )
                except Exception:
                    pass
            if not paths:
                try:
                    from app.content.product_content_manager import get_manager

                    paths = get_manager().merge_locked_images(
                        [], prod_name, max_count=n, prefer_folder=True
                    )
                except Exception:
                    pass
            return [p for p in paths if p and os.path.isfile(p)]

        return await asyncio.to_thread(_imgs)

    @self_healing()
    async def generate_video_agent(self, storyboard: Dict[str, Any], product: str, keyword: str) -> Dict[str, Any]:
        """콘티/대본 기반 동영상 + (옵션) YouTube 업로드."""

        def _vid() -> Dict[str, Any]:
            try:
                from app.job_progress import report as _rep

                _rep(
                    "영상 생성 중",
                    f"«{keyword[:40]}»",
                    agent="ffmpeg/YouTube",
                    mode="병렬",
                    stage="video",
                    framework="conti_youtube",
                )
            except Exception:
                pass
            try:
                from app.media.conti_youtube_pipeline import run_conti_to_youtube

                res = run_conti_to_youtube(
                    keyword,
                    product,
                    duration_sec=15,
                    aspect="9:16",
                    use_ai_stills=True,
                    upload=self.upload_video,
                    try_motion=True,
                    studio_browser=False,
                )
                return {
                    "video": res.get("video") or "",
                    "youtube_url": res.get("youtube_url") or "",
                    "conti_folder": res.get("conti_folder") or "",
                    "ok": bool(res.get("ok") or res.get("video")),
                    "backend": res.get("backend") or "",
                    "error": res.get("error") or "",
                }
            except Exception as e:
                return {"video": "", "youtube_url": "", "ok": False, "error": str(e)}

        return await asyncio.to_thread(_vid)

    @self_healing()
    async def review_and_heal_agent(self, bundle: Dict[str, Any]) -> Dict[str, Any]:
        """검수 + Self-Heal."""

        def _review() -> Dict[str, Any]:
            applied: List[str] = []
            try:
                from app.self_heal_agent import run_self_heal

                report = run_self_heal("one_click_review")
                applied = list(report.get("applied") or [])
            except Exception as e:
                applied.append(f"heal_skip:{e}")

            content = (bundle.get("content") or "").strip()
            images = bundle.get("images") or []
            issues = []
            # 제목·조사 검수 (kw[:18] 절단·코팅를 등)
            try:
                from app.content.korean_text import proofread_article

                t_new, c_new, pr_fixes = proofread_article(
                    bundle.get("title") or "",
                    content,
                    keyword=bundle.get("keyword") or bundle.get("topic") or "",
                    product=bundle.get("product") or "",
                )
                if pr_fixes:
                    bundle["title"] = t_new
                    content = c_new
                    bundle["content"] = content
                    if bundle.get("final_post"):
                        body = content
                        if not body.lstrip().startswith("#"):
                            body = f"# {t_new}\n{body}"
                        bundle["final_post"] = body
                    applied.extend(pr_fixes)
            except Exception as e:
                applied.append(f"proofread_skip:{e}")
            if len(content) < 800:
                issues.append("본문_단문")
            if not images:
                issues.append("이미지_없음")
            try:
                from app.quality_gate import (
                    score_blog_article,
                    info_band_ok,
                    ensure_informational_body,
                    INFO_SCORE_MIN,
                    INFO_SCORE_MAX,
                )

                q = score_blog_article(
                    content,
                    keyword=bundle.get("keyword") or bundle.get("topic") or "",
                    product=bundle.get("product") or "",
                    title=bundle.get("title") or "",
                )
                bundle["info_score"] = int(q.get("score") or 0)
                bundle["quality_score"] = bundle["info_score"]
                if not info_band_ok(q.get("score")):
                    issues.append("정보성_미달")
                    content = ensure_informational_body(
                        content,
                        keyword=bundle.get("keyword") or bundle.get("topic") or "",
                        product=bundle.get("product") or "",
                    )
                    bundle["content"] = content
                    q2 = score_blog_article(
                        content,
                        keyword=bundle.get("keyword") or "",
                        product=bundle.get("product") or "",
                        title=bundle.get("title") or "",
                    )
                    bundle["info_score"] = int(q2.get("score") or 0)
                    bundle["quality_score"] = bundle["info_score"]
                    applied.append(
                        f"info_score_boost:{q.get('score')}→{q2.get('score')} ({INFO_SCORE_MIN}-{INFO_SCORE_MAX})"
                    )
            except Exception as e:
                applied.append(f"info_score_skip:{e}")
            # 본문 보강
            if "본문_단문" in issues:
                try:
                    from app.copywriter import humanized_copywriter

                    prod = bundle.get("product") or "코팅제"
                    kw = bundle.get("keyword") or bundle.get("topic") or ""
                    content = humanized_copywriter.ensure_article_length(
                        content, prod, kw, "원클릭 보강", abs(hash(kw)) % 997
                    )
                    bundle["content"] = content
                    applied.append("content_length_boost")
                except Exception as e:
                    applied.append(f"boost_fail:{e}")
            # 이미지 재시도 — API 쿼터 실패 시 제품폴더/스틸 강제 부착
            if "이미지_없음" in issues:
                try:
                    from app.content.product_content_manager import merge_locked_images

                    prod = bundle.get("product") or ""
                    folder_imgs = merge_locked_images([], prod, max_count=3, prefer_folder=True) or []
                    if folder_imgs:
                        bundle["images"] = [p for p in folder_imgs if p and os.path.isfile(p)]
                        applied.append(f"images_folder_fallback:{len(bundle['images'])}")
                except Exception as e:
                    applied.append(f"images_folder_fail:{e}")
                if not (bundle.get("images") or []):
                    try:
                        from app.chrome_automation import prepare_post_images

                        imgs = prepare_post_images(
                            bundle.get("product") or "",
                            bundle.get("keyword") or "",
                            count=2,
                            title=bundle.get("title") or "",
                            content=bundle.get("content") or "",
                        ) or []
                        bundle["images"] = [p for p in imgs if p and os.path.isfile(p)]
                        if bundle["images"]:
                            applied.append("images_retry_ok")
                        else:
                            applied.append("images_retry_empty")
                    except Exception as e:
                        applied.append(f"images_retry_fail:{e}")
                if bundle.get("images"):
                    if "이미지_없음" in issues:
                        issues.remove("이미지_없음")

            # YouTube URL 환류
            if not bundle.get("youtube_url"):
                try:
                    from app.media.youtube_url_store import get_latest_youtube_url

                    yt = get_latest_youtube_url(bundle.get("product") or "", bundle.get("keyword") or "")
                    if yt:
                        bundle["youtube_url"] = yt
                        applied.append("youtube_url_attach")
                except Exception:
                    pass

            bundle["heal_applied"] = applied
            bundle["issues"] = issues
            return bundle

        return await asyncio.to_thread(_review)

    @self_healing()
    async def publish_and_store_agent(
        self, bundle: Dict[str, Any], platform: str = "BLOGGER"
    ) -> Dict[str, Any]:
        """보관함 저장 + (옵션) 발행 + Supabase."""

        def _pub() -> Dict[str, Any]:
            try:
                from app.job_progress import report as _rep

                _rep(
                    "발행·저장",
                    f"{platform} «{(bundle.get('title') or bundle.get('topic') or '')[:36]}»",
                    agent="login2/Chrome",
                    mode="직렬",
                    stage="publish",
                    framework="chrome_automation",
                )
            except Exception:
                pass
            from app.draft_archive import DraftPost, save_draft
            from app.product_links import attach_link_to_article, resolve_store_link

            title = bundle.get("title") or bundle.get("topic") or "원클릭 포스팅"
            body = bundle.get("content") or ""
            prod = bundle.get("product") or ""
            kw = bundle.get("keyword") or bundle.get("topic") or ""
            # 발행 직전 이미지 0장이면 폴더/스틸로 채움
            imgs_oc = [p for p in (bundle.get("images") or []) if p and os.path.isfile(p)]
            if len(imgs_oc) < 2:
                try:
                    from app.content.product_content_manager import merge_locked_images

                    imgs_oc = merge_locked_images(imgs_oc, prod, max_count=3, prefer_folder=True) or imgs_oc
                    bundle["images"] = imgs_oc
                except Exception:
                    pass
            yt = bundle.get("youtube_url") or ""
            link = bundle.get("store_link") or resolve_store_link(prod, kw)
            linked = attach_link_to_article(
                body, product=prod, keyword=kw, platform=platform, store_link=link, youtube_url=yt
            )
            body = linked.get("content") or body
            yt = linked.get("youtube_url") or yt
            if not (linked.get("comment_funnel") or "").strip():
                try:
                    from app.product_links import comment_funnel_text

                    linked["comment_funnel"] = comment_funnel_text(prod, kw, link, yt)
                except Exception:
                    pass
            imgs_oc = [p for p in (bundle.get("images") or []) if p]
            if imgs_oc:
                try:
                    from app.content.image_markers import inject_article_image_markers

                    body = inject_article_image_markers(body, count=max(2, len(imgs_oc)))
                    bundle["content"] = body
                except Exception:
                    pass
            if not (bundle.get("final_post") or "").strip():
                bundle["final_post"] = assemble_final_post(
                    title=title,
                    content=body,
                    images=list(bundle.get("images") or []),
                    youtube_url=yt,
                    video_path=bundle.get("video") or "",
                    hashtags=bundle.get("hashtags") or "",
                )

            draft = DraftPost(
                id=uuid.uuid4().hex[:8],
                group_id=uuid.uuid4().hex[:10],
                title=title,
                content=body,
                hashtags=bundle.get("hashtags") or "",
                keyword=kw,
                product=prod,
                platform=platform.upper() if platform else "BLOGGER",
                images=list(bundle.get("images") or []),
                video=bundle.get("video") or "",
                youtube_url=yt,
                store_link=linked.get("store_link") or link,
                comment_funnel=linked.get("comment_funnel") or "",
                provider=bundle.get("provider") or "one_click",
                created_at=time.time(),
            )
            try:
                from app.content_memory import is_duplicate_publish

                if is_duplicate_publish(title=title, content=body, platform=platform):
                    print(f"[발행] 중복 글 스킵: {title[:48]}", flush=True)
                    return {
                        "draft_id": draft.id,
                        "draft_path": "",
                        "posted": False,
                        "skipped": "duplicate",
                    }
            except Exception:
                pass

            path = save_draft(draft)
            result: Dict[str, Any] = {
                "draft_id": draft.id,
                "draft_path": str(path),
                "posted": False,
                "publish": None,
            }

            # Supabase / 로컬
            try:
                from app.database import db_manager

                db_manager.save_blog_post(
                    {
                        "title": title,
                        "keyword": kw,
                        "product": prod,
                        "platform": draft.platform,
                        "youtube_url": yt,
                        "images": draft.images,
                        "content": body,
                        "provider": "one_click",
                        "status": "saved",
                    }
                )
                result["supabase"] = True
            except Exception as e:
                result["supabase"] = False
                result["supabase_err"] = str(e)

            if self.publish:
                try:
                    from app.chrome_automation import chrome_automation_engine

                    pub = chrome_automation_engine.publish_archive_draft(draft, keep_open=True)
                    result["publish"] = pub
                    result["posted"] = bool(pub and pub.get("posted"))
                except Exception as e:
                    result["publish_error"] = str(e)
                    try:
                        from app.self_heal_agent import heal_write_error

                        heal_write_error(str(e), platform=draft.platform)
                    except Exception:
                        pass

            return result

        return await asyncio.to_thread(_pub)

    # ─────────────────────────────────────────────────────
    # 3. 원클릭 메인
    # ─────────────────────────────────────────────────────
    async def run_one_click_pipeline(
        self,
        topic: str,
        product: str = "",
        platform: str = "BLOGGER",
        *,
        skip_video: bool = False,
        preset_youtube_url: str = "",
        preset_video: str = "",
        product_meta: Optional[Dict[str, Any]] = None,
        do_seichu: bool = True,
    ) -> Dict[str, Any]:
        topic = (topic or "").strip() or "리빙코트 셀프코팅"
        product = (product or "").strip() or ""
        try:
            from app.content.product_content_manager import lock_job_resources

            _job = lock_job_resources(product or (product_meta or {}).get("name") or "", topic)
            product = _job["product_name"]
            keep_slot = str((product_meta or {}).get("slot") or "")
            if keep_slot.startswith("traffic"):
                product_meta = {**dict(product_meta or {}), **_job, "name": product, "slot": keep_slot}
            else:
                if not (topic or "").strip() or topic == product:
                    topic = _job.get("scene_keyword") or topic
                product_meta = {**dict(product_meta or {}), **_job, "name": product, "slot": keep_slot or _job.get("slot") or ""}
        except Exception:
            if not product:
                product = "듀라코트 리빙코트"
        try:
            from app.job_progress import report
        except Exception:
            def report(step, detail=""):
                print(f"[작업] {step} {detail}".strip(), flush=True)
        print(f"🚀 원클릭 파이프라인 시작: «{topic}» → {platform}", flush=True)
        t0 = time.time()
        try:
            from app.org.personnel import ensure_staff

            hr = ensure_staff("one_click")
            hired = hr.get("hired") or []
            if hired:
                names = ", ".join(f"{x.get('rank')} {x.get('title')}" for x in hired[:8])
                print(f"[총괄·인사] {len(hired)}명 임명 — {names}", flush=True)
        except Exception:
            pass

        try:
            from app.pipeline_trace import reset as _trace_reset, mark_done as _trace_done

            _trace_reset("원클릭 시작")
        except Exception:
            def _trace_done(_s=""):
                pass
        # [1] 기획·콘티 (직렬)
        report(
            "1/4 기획·콘티",
            f"«{topic}» → {platform}",
            agent="Qwen/콘티",
            mode="직렬",
            stage="plan",
            framework="one_click_plan_v1",
        )
        plan = await self.plan_and_storyboard_agent(topic, product, product_meta=product_meta)
        try:
            _trace_done("plan")
        except Exception:
            pass
        print("✅ 1단계: 기획·콘티 완료", flush=True)

        # [2] 본문 먼저 → 이미지·영상은 본문 맥락으로 병렬
        report(
            "2/4 본문 작성",
            f"«{topic}»",
            agent="Gemini/Qwen/Hermes",
            mode="직렬",
            stage="write",
            framework="HumanizedCopywriter",
        )
        article = await self.write_content_agent(plan, platform=platform)
        body_preview = (article.get("content") or "")[:1800]
        title_hint = article.get("title") or plan.get("title") or topic
        section_imgs = list(article.get("images") or [])
        locked_product = plan.get("product") or product
        locked_kw = plan.get("topic") or topic

        async def _reuse_images():
            paths = [p for p in section_imgs if p and os.path.isfile(p)]
            try:
                from app.content.product_content_manager import merge_locked_images

                return merge_locked_images(paths, locked_product, max_count=max(2, len(paths) or 2))
            except Exception:
                return paths

        if len(section_imgs) >= 2:
            images_task = _reuse_images()
        else:
            images_task = self.generate_images_agent(
                plan.get("image_prompts") or [],
                product=locked_product,
                keyword=locked_kw,
                title=title_hint,
                content=body_preview or " | ".join(plan.get("sections") or []),
            )
        provider = (article or {}).get("provider") or "Gemini/Qwen/Hermes"
        try:
            _trace_done("write")
        except Exception:
            pass
        report(
            "2/4 이미지·영상 병렬",
            f"본문맞춤 · 작성agent={provider}",
            agent="NanoBanana+ffmpeg",
            mode="병렬",
            stage="images",
            framework="hyperreal_images|conti_youtube",
        )
        if skip_video:
            async def _reuse_video():
                return {
                    "video": preset_video or "",
                    "youtube_url": preset_youtube_url or "",
                    "ok": True,
                    "backend": "reuse",
                }

            video_task = _reuse_video()
        else:
            video_task = self.generate_video_agent(
                plan.get("video_storyboard") or {},
                product=product,
                keyword=topic,
            )
        images, video_info = await asyncio.gather(images_task, video_task, return_exceptions=False)
        if section_imgs:
            merged = []
            for p in list(section_imgs) + list(images or []):
                if p and os.path.isfile(p) and p not in merged:
                    merged.append(p)
            images = merged[:3]
        print("✅ 2단계: 본문→이미지·영상 완료", flush=True)

        yt_url = (
            (video_info or {}).get("youtube_url")
            or preset_youtube_url
            or (article or {}).get("youtube_url")
            or ""
        )
        video_path = (video_info or {}).get("video") or preset_video or ""
        content = (article or {}).get("content") or ""
        title = (article or {}).get("title") or plan.get("title") or topic

        # 명세 3단계: 최종 블로그 글 조립 (영상 URL + 이미지 경로)
        final_post = assemble_final_post(
            title=title,
            content=content,
            images=images or [],
            youtube_url=yt_url,
            video_path=video_path,
            hashtags=(article or {}).get("hashtags") or "",
        )

        bundle: Dict[str, Any] = {
            "topic": topic,
            "keyword": topic,
            "product": product,
            "title": title,
            "content": content,
            "final_post": final_post,
            "hashtags": (article or {}).get("hashtags") or "",
            "store_link": (article or {}).get("store_link") or "",
            "provider": (article or {}).get("provider") or "one_click",
            "images": images or [],
            "video": video_path,
            "youtube_url": yt_url,
            "plan": plan,
            "video_info": video_info,
        }

        try:
            _trace_done("images")
            _trace_done("video")
        except Exception:
            pass
        # [3] 검수·자가치유
        report(
            "3/4 Self-Heal",
            "원고·이미지 검수",
            agent="SelfHealAgent",
            mode="직렬",
            stage="heal",
            framework="@self_healing",
        )
        bundle = await self.review_and_heal_agent(bundle)
        print(f"✅ 3단계: Self-Heal {len(bundle.get('heal_applied') or [])}건", flush=True)
        try:
            _trace_done("heal")
        except Exception:
            pass

        # [4] 발행·저장
        pub_agent = "login2/Chrome" if "NAVER" in str(platform).upper() or "네이버" in str(platform) else (
            "Blogger/Chrome" if "BLOG" in str(platform).upper() else "Tistory/Chrome"
        )
        report(
            "4/4 발행",
            f"{platform} «{(title or topic)[:36]}»",
            agent=pub_agent,
            mode="직렬",
            stage="publish",
            framework="chrome_automation",
        )
        pub = await self.publish_and_store_agent(bundle, platform=platform)
        print(
            f"🎉 원클릭 완료 ({time.time()-t0:.1f}s) posted={pub.get('posted')} draft={pub.get('draft_id')}",
            flush=True,
        )
        social = {}
        if do_seichu:
            try:
                from app.social.seichu import run_auto_seichu_after_write

                social = run_auto_seichu_after_write(
                    {
                        "keyword": topic,
                        "product": product,
                        "title": title,
                        "snippet": (content or "")[:220],
                    }
                )
                print(f"[원클릭·서이추] {social}", flush=True)
            except Exception as e:
                print(f"[원클릭·서이추] 스킵: {e}", flush=True)
                social = {"error": str(e)}

        OUT_DIR.mkdir(parents=True, exist_ok=True)
        out_path = OUT_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}.json"
        dump = {
            "bundle": {k: v for k, v in bundle.items() if k != "plan"},
            "plan_title": plan.get("title"),
            "publish": pub,
            "social": social,
            "elapsed_sec": round(time.time() - t0, 2),
        }
        try:
            out_path.write_text(json.dumps(dump, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

        img_ok = bool(
            any(p and os.path.isfile(p) for p in (bundle.get("images") or []))
        )
        posted = bool((pub or {}).get("posted"))
        return {
            "ok": bool(posted),
            "draft_ok": True,
            "images_ok": img_ok,
            "bundle": bundle,
            "final_post": bundle.get("final_post") or "",
            "publish": pub,
            "social": social,
            "package_path": str(out_path),
            "elapsed_sec": dump["elapsed_sec"],
            "error": (
                ""
                if posted
                else (
                    str((pub or {}).get("message") or "")
                    or ("" if img_ok else "이미지 0장")
                    or "발행 실패"
                )
            ),
        }

    async def run_batch_one_click(
        self,
        unique_count: int = 5,
        platforms: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """제품3+유입2 고유 글.
        기본 발행 순서 = 세로(플랫폼 고정): NAVER1에 5주제 → NAVER2 … 
        BATCH_WRITE_ORDER=horizontal 이면 예전처럼 주제 고정(가로).
        ONE_CLICK_FANOUT_PLATFORMS=1 이면 5플랫폼 모두 발행.
        """
        from app.copywriter import DynamicProductKeywordManager

        platforms = platforms or ["NAVER1", "NAVER2", "NAVER3", "TISTORY", "BLOGGER"]
        fanout = (os.getenv("ONE_CLICK_FANOUT_PLATFORMS") or "1").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        results = []
        used = set()
        n = max(1, min(25, int(unique_count or 5)))
        try:
            from app.pipeline.daily_matrix import reset_crash_cards

            reset_crash_cards()
        except Exception:
            pass
        batch = DynamicProductKeywordManager.product3_traffic2_batch(exclude=used, count=n)
        # slot → item 매핑 (세로 순회용)
        items_by_topic: Dict[str, Dict[str, Any]] = {}
        topic_order: List[str] = []
        for i, item in enumerate(batch):
            used.add(item["keyword"])
            try:
                used.add(DynamicProductKeywordManager._keyword_stem(item["keyword"]))
            except Exception:
                pass
            prod = dict(item["product"] or {})
            kw = item["keyword"]
            try:
                from app.content.product_content_manager import lock_job_resources

                _bl = lock_job_resources(prod.get("name") or "", kw)
                prod = {
                    **prod,
                    **_bl,
                    "name": _bl["product_name"],
                    "slot": item.get("slot") or _bl.get("slot") or prod.get("slot"),
                }
                if not str(item.get("slot") or "").startswith("traffic"):
                    kw = _bl.get("scene_keyword") or kw
            except Exception:
                pass
            slot_name = str(item.get("slot") or prod.get("slot") or "")
            try:
                from app.pipeline.daily_matrix import topic_id_for_slot

                topic_id = topic_id_for_slot(slot_name)
            except Exception:
                topic_id = "living"
            items_by_topic[topic_id] = {
                "index": i,
                "item": item,
                "prod": prod,
                "kw": kw,
                "slot_name": slot_name,
                "is_inflow": slot_name.startswith("traffic"),
                "inflow_kws": list(prod.get("keywords") or [kw]),
                "topic_id": topic_id,
            }
            if topic_id not in topic_order:
                topic_order.append(topic_id)

        try:
            from app.pipeline.daily_matrix import (
                card_id as _cid,
                update_card,
                mark_platform_ok,
                mark_platform_fail,
                iter_write_pairs,
                write_order_mode,
            )
        except Exception:
            def update_card(*_a, **_k):
                return {}

            def mark_platform_ok(*_a, **_k):
                return None

            def mark_platform_fail(*_a, **_k):
                return None

            def _cid(a, b):
                return f"{a}:{b}"

            def iter_write_pairs(*_a, **_k):
                return []

            def write_order_mode():
                return "vertical"

        target_plats = platforms if fanout else platforms[:1]
        order_mode = write_order_mode()
        # 세션 배치는 항상 플랫폼 단위(세로). 가로 모드여도 플랫폼별 묶음 발행이 이득.
        print(
            f"[원클릭·배치] 발행순서=세로·플랫폼세션 "
            f"(네이버1 5편→네이버2… / 티스토리 로그인 1회) "
            f"플랫폼 {len(target_plats)} × 주제 {len(topic_order)}",
            flush=True,
        )

        shared_by_topic: Dict[str, Dict[str, str]] = {}
        inflow_plat_idx: Dict[str, int] = {}

        def _naver_creds(plat: str) -> tuple:
            slot = "1"
            if plat.endswith("2"):
                slot = "2"
            elif plat.endswith("3"):
                slot = "3"
            try:
                from app.config import settings

                nid = os.getenv(f"NAVER_ID_{slot}", "") or getattr(settings, "NAVER_BLOG_ID", "") or ""
                npw = os.getenv(f"NAVER_PW_{slot}", "") or getattr(settings, "NAVER_BLOG_PW", "") or ""
            except Exception:
                nid = os.getenv(f"NAVER_ID_{slot}", "") or os.getenv("NAVER_ID_1", "")
                npw = os.getenv(f"NAVER_PW_{slot}", "") or os.getenv("NAVER_PW_1", "")
            return str(nid or ""), str(npw or "")

        for plat in target_plats:
            print(f"\n{'='*56}\n[플랫폼 세션] {plat} 접속 → {len(topic_order)}편 연속 작성\n{'='*56}", flush=True)
            column_ready: List[Dict[str, Any]] = []

            for topic_id in topic_order:
                meta = items_by_topic.get(topic_id)
                if not meta:
                    continue
                prod = meta["prod"]
                is_inflow = meta["is_inflow"]
                inflow_kws = meta["inflow_kws"]
                if is_inflow:
                    pidx = inflow_plat_idx.get(topic_id, 0)
                    inflow_plat_idx[topic_id] = pidx + 1
                    plat_kw = inflow_kws[pidx % len(inflow_kws)]
                else:
                    plat_kw = meta["kw"]

                shared = shared_by_topic.get(topic_id) or {}
                shared_yt = shared.get("youtube_url") or ""
                shared_video = shared.get("video") or ""
                skip_video = (not is_inflow) and bool(shared_video or shared_yt)

                try:
                    update_card(
                        _cid(topic_id, plat),
                        status="RUNNING",
                        title=plat_kw,
                        agent="AgentOrchestra",
                    )
                    print(f"[원클릭·배치] 원고생성 «{plat_kw}» → {plat}", flush=True)
                    try:
                        from app.job_progress import report as _rep

                        _rep(
                            f"{plat} 세션",
                            f"«{plat_kw}»",
                            agent="Pipeline",
                            mode="세로세션",
                            stage="plan",
                            framework="one_click_batch",
                        )
                    except Exception:
                        pass
                    # 발행은 세션 배치에서 — 여기선 원고·이미지·영상만
                    pipe = BlogAutomationPipeline(publish=False, upload_video=self.upload_video)
                    r = await pipe.run_one_click_pipeline(
                        topic=plat_kw,
                        product=prod.get("name") or "",
                        platform=plat,
                        skip_video=skip_video,
                        preset_youtube_url=shared_yt,
                        preset_video=shared_video,
                        product_meta=prod,
                        do_seichu=False,
                    )
                    b = r.get("bundle") or {}
                    if not is_inflow and topic_id not in shared_by_topic:
                        shared_by_topic[topic_id] = {
                            "youtube_url": b.get("youtube_url") or "",
                            "video": b.get("video") or "",
                        }
                    funnel = b.get("comment_funnel") or ""
                    if not funnel:
                        try:
                            from app.product_links import comment_funnel_text, resolve_store_link

                            funnel = comment_funnel_text(
                                prod.get("name") or "",
                                plat_kw,
                                resolve_store_link(prod.get("name") or "", plat_kw),
                                b.get("youtube_url") or "",
                            )
                        except Exception:
                            funnel = ""
                    column_ready.append(
                        {
                            "topic_id": topic_id,
                            "meta": meta,
                            "plat_kw": plat_kw,
                            "gen": r,
                            "post": {
                                "title": b.get("title") or plat_kw,
                                "body": b.get("content") or "",
                                "content": b.get("content") or "",
                                "tags": b.get("hashtags") or "",
                                "hashtags": b.get("hashtags") or "",
                                "images": list(b.get("images") or []),
                                "video": b.get("video") or "",
                                "youtube_url": b.get("youtube_url") or "",
                                "youtube_urls": [b.get("youtube_url")] if b.get("youtube_url") else [],
                                "comment_funnel": funnel,
                            },
                        }
                    )
                except Exception as e:
                    print(f"[원클릭·배치] 원고실패 {plat}/{plat_kw}: {e}", flush=True)
                    crash = _is_process_crash(e)
                    try:
                        update_card(
                            _cid(topic_id, plat),
                            status="PENDING" if crash else "FAILED",
                            title=plat_kw,
                            error=str(e)[:200],
                        )
                        if not crash:
                            mark_platform_fail(plat)
                    except Exception:
                        pass
                    results.append(
                        {
                            "slot": meta["index"],
                            "platform": plat,
                            "error": str(e),
                            "keyword": plat_kw,
                            "order": "vertical_session",
                        }
                    )

            if not column_ready:
                continue

            if not self.publish:
                print(f"[플랫폼 세션] {plat} publish=False — 발행 생략, 원고만 {len(column_ready)}편", flush=True)
                for c in column_ready:
                    b = (c["gen"].get("bundle") or {})
                    update_card(
                        _cid(c["topic_id"], plat),
                        status="DONE",
                        title=(b.get("title") or c["plat_kw"])[:80],
                        chars=len(b.get("content") or ""),
                        seo=90,
                        agent="draft_only",
                        error="",
                    )
                    results.append(
                        {
                            "slot": c["meta"]["index"],
                            "platform": plat,
                            "result": c["gen"],
                            "keyword": c["plat_kw"],
                            "product": c["meta"]["prod"].get("name"),
                            "order": "vertical_session",
                            "posted": False,
                            "draft_only": True,
                        }
                    )
                continue

            # ── 플랫폼 1세션 연속 발행 ─────────────────────
            print(f"[플랫폼 세션] {plat} 발행 시작 ({len(column_ready)}편)", flush=True)
            pub_list: List[Dict[str, Any]] = []
            try:
                if plat == "TISTORY":
                    from app.publish.tistory_bridge import publish_tistory_batch

                    pub_list = await asyncio.to_thread(
                        publish_tistory_batch, [c["post"] for c in column_ready]
                    )
                elif plat.startswith("NAVER"):
                    from app.publish.login2_bridge import publish_naver_batch

                    nid, npw = _naver_creds(plat)
                    if not nid:
                        pub_list = [
                            {
                                "posted": False,
                                "message": "NAVER ID 없음 — GUI 설정/.env에 NAVER_ID_1~3 저장",
                            }
                            for _ in column_ready
                        ]
                    else:
                        pub_list = await asyncio.to_thread(
                            publish_naver_batch, nid, npw, [c["post"] for c in column_ready]
                        )
                else:
                    # 블로거 등: 같은 플랫폼에서 연속 (세션은 chrome keep_open)
                    from app.chrome_automation import chrome_automation_engine
                    from app.draft_archive import DraftPost, save_draft

                    for c in column_ready:
                        post = c["post"]
                        draft = DraftPost(
                            id=uuid.uuid4().hex[:8],
                            group_id=uuid.uuid4().hex[:10],
                            title=post.get("title") or "",
                            content=post.get("body") or "",
                            hashtags=post.get("hashtags") or "",
                            keyword=c["plat_kw"],
                            product=(c["meta"]["prod"].get("name") or ""),
                            platform=plat,
                            images=list(post.get("images") or []),
                            video=post.get("video") or "",
                            youtube_url=post.get("youtube_url") or "",
                            comment_funnel=post.get("comment_funnel") or "",
                            provider="one_click_batch",
                            created_at=time.time(),
                        )
                        try:
                            save_draft(draft)
                        except Exception:
                            pass
                        try:
                            pub = chrome_automation_engine.publish_archive_draft(draft, keep_open=True)
                            pub_list.append(
                                {
                                    "posted": bool(pub and pub.get("posted")),
                                    "message": (pub or {}).get("message") or "",
                                    "title": draft.title,
                                }
                            )
                        except Exception as e:
                            pub_list.append({"posted": False, "message": str(e)[:200], "title": draft.title})
            except Exception as e:
                print(f"[플랫폼 세션] {plat} 발행 예외: {e}", flush=True)
                pub_list = [{"posted": False, "message": str(e)[:200]} for _ in column_ready]

            while len(pub_list) < len(column_ready):
                pub_list.append({"posted": False, "message": "발행 결과 없음"})

            for c, pub in zip(column_ready, pub_list):
                topic_id = c["topic_id"]
                meta = c["meta"]
                plat_kw = c["plat_kw"]
                b = (c["gen"].get("bundle") or {})
                posted = bool(pub.get("posted"))
                title = (pub.get("title") or b.get("title") or plat_kw)[:80]
                chars = len(b.get("content") or "")
                err_msg = "" if posted else str(pub.get("message") or "발행 실패")[:200]
                update_card(
                    _cid(topic_id, plat),
                    status="DONE" if posted else "FAILED",
                    title=title,
                    chars=chars,
                    seo=92 if posted else 78,
                    agent="session_batch",
                    error=err_msg,
                )
                if posted:
                    mark_platform_ok(plat, posted=True)
                    if not meta["is_inflow"]:
                        try:
                            from app.sales.quota import record_close

                            record_close(meta["prod"].get("name") or "", plat, note=plat_kw)
                        except Exception:
                            pass
                else:
                    mark_platform_fail(plat)
                # gen result에 publish 정보 합침
                gen = dict(c["gen"] or {})
                gen["publish"] = pub
                gen["ok"] = posted or bool(gen.get("ok"))
                results.append(
                    {
                        "slot": meta["index"],
                        "platform": plat,
                        "result": gen,
                        "keyword": plat_kw,
                        "product": meta["prod"].get("name"),
                        "order": "vertical_session",
                        "posted": posted,
                    }
                )

            print(
                f"[플랫폼 세션] {plat} 종료 "
                f"성공 {sum(1 for p in pub_list if p.get('posted'))}/{len(pub_list)}",
                flush=True,
            )

        try:
            DynamicProductKeywordManager.advance_slot_cursor(n)
        except Exception:
            pass
        ok = sum(1 for r in results if r.get("posted") or r.get("result", {}).get("ok"))
        social = {}
        try:
            from app.social.seichu import run_auto_seichu_after_write

            last = next(
                (x for x in reversed(results) if x.get("posted") or x.get("result", {}).get("ok")),
                None,
            ) or (results[-1] if results else {})
            b = (last.get("result") or {}).get("bundle") or {}
            social = run_auto_seichu_after_write(
                {
                    "keyword": last.get("keyword") or b.get("keyword") or "",
                    "product": last.get("product") or b.get("product") or "",
                    "title": b.get("title") or "",
                    "snippet": (b.get("content") or "")[:220],
                }
            )
        except Exception as e:
            print(f"[원클릭·서이추] 스킵: {e}", flush=True)
            social = {"error": str(e)}
        return {
            "ok": ok > 0,
            "success": ok,
            "total": len(results),
            "results": results,
            "social": social,
            "write_order": "vertical_session",
        }


def assemble_final_post(
    *,
    title: str,
    content: str,
    images: List[str],
    youtube_url: str = "",
    video_path: str = "",
    hashtags: str = "",
) -> str:
    """본문 + 관련 영상 + 관련 이미지를 하나의 마크다운 글로 조립 (이미지는 중간·끝)."""
    parts: List[str] = []
    body = (content or "").strip()
    imgs = [p for p in (images or []) if p]
    if imgs:
        try:
            from app.content.image_markers import inject_article_image_markers, interleave_markdown_images

            body = inject_article_image_markers(body, count=max(2, len(imgs)))
            body = interleave_markdown_images(body, imgs)
        except Exception:
            pass
    if title and title not in body[:120]:
        parts.append(f"# {title}\n")
    parts.append(body)
    if youtube_url or video_path:
        parts.append("\n\n### 관련 영상\n")
        if youtube_url:
            parts.append(f"{youtube_url}\n")
        elif video_path:
            parts.append(f"{video_path}\n")
    if hashtags and hashtags not in body:
        parts.append(f"\n{hashtags}\n")
    return "".join(parts).strip() + "\n"


def run_one_click_sync(
    topic: str,
    product: str = "",
    platform: str = "BLOGGER",
    *,
    publish: bool = True,
    upload_video: bool = True,
) -> Dict[str, Any]:
    """GUI 스레드에서 호출하는 동기 래퍼."""
    pipe = BlogAutomationPipeline(publish=publish, upload_video=upload_video)
    return asyncio.run(pipe.run_one_click_pipeline(topic, product, platform))


def run_one_click_batch_sync(
    unique_count: int = 5,
    *,
    publish: bool = True,
    upload_video: bool = True,
) -> Dict[str, Any]:
    pipe = BlogAutomationPipeline(publish=publish, upload_video=upload_video)
    return asyncio.run(pipe.run_batch_one_click(unique_count=unique_count))


if __name__ == "__main__":
    import sys

    topic = " ".join(sys.argv[1:]) or "리빙코트 셀프코팅"
    logging.basicConfig(level=logging.INFO)
    out = run_one_click_sync(topic, publish=False, upload_video=False)
    print(json.dumps({k: out.get(k) for k in ("ok", "elapsed_sec", "package_path")}, ensure_ascii=False, indent=2))
    fp = (out.get("final_post") or "")[:800]
    if fp:
        print("\n--- 최종 결과물 ---\n")
        print(fp)
