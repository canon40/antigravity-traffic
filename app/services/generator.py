# -*- coding: utf-8 -*-
"""login2 연동 글·이미지 생성기.

제품↔이미지 1:1 잠금(ProductContentManager) + 하이퍼리얼 이미지.
실시간 단계는 task_id / job_progress 로 웹 대시보드에 환류한다.
"""
from __future__ import annotations

import html
import os
import re
import uuid
from typing import Any, Callable, Dict, List, Optional

ReportFn = Callable[[str, int, Dict[str, Any]], None]


def public_media_url(path: str) -> str:
    """로컬 이미지 → FastAPI /media URL."""
    if not path:
        return ""
    try:
        from app.paths import PROJECT_ROOT

        ap = os.path.abspath(path)
        root = str(PROJECT_ROOT)
        gen = os.path.abspath(os.path.join(root, "generated_images"))
        imgs = os.path.abspath(os.path.join(root, "images"))
        if ap.lower().startswith(gen.lower() + os.sep) or ap.lower() == gen.lower():
            rel = os.path.relpath(ap, gen).replace("\\", "/")
            return f"/media/generated/{rel}"
        if ap.lower().startswith(imgs.lower() + os.sep) or ap.lower() == imgs.lower():
            rel = os.path.relpath(ap, imgs).replace("\\", "/")
            return f"/media/products/{rel}"
    except Exception:
        pass
    return ""


def _body_to_html(text: str, image_urls: List[str]) -> str:
    """평문 + [IMAGE] 마커 → 미리보기 HTML (중간·끝 이미지)."""
    body = (text or "").strip()
    try:
        from app.content.image_markers import inject_article_image_markers, split_by_image_markers

        if image_urls:
            body = inject_article_image_markers(body, count=max(2, len(image_urls)))
        parts = split_by_image_markers(body)
    except Exception:
        parts = [body] if body else [""]

    def _paras(chunk: str) -> str:
        blocks = [p.strip() for p in re.split(r"\n\s*\n", chunk or "") if p.strip()]
        if not blocks:
            return ""
        return "".join(f"<p>{html.escape(b).replace(chr(10), '<br/>')}</p>" for b in blocks)

    out: List[str] = []
    img_i = 0
    for i, part in enumerate(parts):
        out.append(_paras(part))
        if i < len(parts) - 1 and img_i < len(image_urls):
            src = html.escape(image_urls[img_i])
            out.append(
                f'<figure class="gen-img"><img src="{src}" alt="본문 이미지 {img_i + 1}" />'
                f"<figcaption>이미지 {img_i + 1}</figcaption></figure>"
            )
            img_i += 1
    while img_i < len(image_urls):
        src = html.escape(image_urls[img_i])
        out.append(
            f'<figure class="gen-img"><img src="{src}" alt="본문 이미지 {img_i + 1}" />'
            f"<figcaption>이미지 {img_i + 1}</figcaption></figure>"
        )
        img_i += 1
    return "\n".join(x for x in out if x)


class BlogGenerator:
    """키워드 → 제품 잠금 → 본문 → 이미지(중간·끝) → 웹 프리뷰."""

    @classmethod
    def generate_post(
        cls,
        keyword: str,
        product: str = "",
        platform: str = "BLOGGER",
        *,
        with_images: bool = True,
        save_draft: bool = True,
        report: Optional[ReportFn] = None,
    ) -> dict:
        kw = (keyword or "").strip()
        if not kw:
            raise ValueError("키워드를 입력하세요.")

        def _rep(step: str, progress: int, extra: Optional[Dict[str, Any]] = None) -> None:
            payload = {"step": step, "progress": progress, **(extra or {})}
            try:
                from app.job_progress import report as jp

                jp(step, extra.get("detail", "") if extra else "", stage=extra.get("stage", "") if extra else "", status="run")
            except Exception:
                pass
            if report:
                try:
                    report(step, progress, extra or {})
                except Exception:
                    pass
            return payload

        _rep("제품·이미지 1:1 잠금", 8, {"stage": "lock"})
        from app.content.product_content_manager import lock_job_resources, merge_locked_images

        locked = lock_job_resources(product or kw, kw)
        prod_name = locked["product_name"]
        scene_kw = locked.get("scene_keyword") or kw
        slot = locked.get("slot") or ""
        _rep(
            f"잠금: {prod_name}",
            15,
            {
                "stage": "lock",
                "detail": scene_kw,
                "product": prod_name,
                "slot": slot,
                "image_folder": locked.get("image_folder") or "",
            },
        )

        from app.copywriter import humanized_copywriter, DynamicProductKeywordManager

        inferred = DynamicProductKeywordManager.infer_product_from_text(f"{prod_name} {scene_kw}")
        prod = {
            "name": prod_name,
            "type": inferred.get("type") or locked.get("type") or "코팅제",
            "slot": inferred.get("slot") or slot,
            "platform_key": platform,
        }
        _rep("본문 작성 중", 25, {"stage": "write", "detail": scene_kw})
        article = humanized_copywriter.generate_humanized_article(
            prod, scene_kw, platform=platform, target_age="30-40s"
        )
        title = (article.get("title") or f"{scene_kw} 완전 정리 가이드").strip()
        try:
            from app.content.korean_text import heal_title, polish_korean_copy

            title = heal_title(title, scene_kw)
            body = polish_korean_copy((article.get("content") or "").strip(), keyword=scene_kw, product=prod_name)
        except Exception:
            body = (article.get("content") or "").strip()
        if not body:
            body = (article.get("content") or "").strip()
        _rep("본문 완료", 45, {"stage": "write", "detail": title[:60]})

        image_paths: List[str] = [p for p in (article.get("images") or []) if p and os.path.isfile(p)]
        if with_images and len(image_paths) < 2:
            _rep("이미지 렌더링 중", 55, {"stage": "images", "detail": prod_name})
            try:
                from app.blog_package import generate_section_images

                image_paths = generate_section_images(
                    prod_name, scene_kw, title, body, count=2
                ) or []
            except Exception as e:
                _rep(f"이미지 생성 스킵: {e}", 60, {"stage": "images"})
                image_paths = []
        try:
            image_paths = merge_locked_images(
                image_paths, prod_name, max_count=4, prefer_folder=not bool(image_paths)
            )
        except Exception:
            pass
        _rep(
            f"이미지 {len(image_paths)}장",
            80,
            {"stage": "images", "detail": f"{len(image_paths)}장 · {prod_name}"},
        )

        try:
            from app.content.image_markers import inject_article_image_markers

            if image_paths:
                body = inject_article_image_markers(body, count=max(2, len(image_paths)))
        except Exception:
            pass

        image_urls = [u for u in (public_media_url(p) for p in image_paths) if u]
        content_html = _body_to_html(body, image_urls)
        _rep("미리보기 조립", 90, {"stage": "assemble"})

        draft_id = ""
        if save_draft:
            try:
                from app.draft_archive import DraftPost, save_draft
                from app.product_links import resolve_store_link, attach_link_to_article

                link = resolve_store_link(prod_name, scene_kw)
                linked = attach_link_to_article(
                    body, product=prod_name, keyword=scene_kw, platform=platform, store_link=link
                )
                body_saved = linked.get("content") or body
                plat_u = (platform or "BLOGGER").upper()
                if plat_u.startswith("NAVER"):
                    plat_u = plat_u if plat_u in ("NAVER1", "NAVER2", "NAVER3") else "NAVER1"
                elif "TIST" in plat_u:
                    plat_u = "TISTORY"
                else:
                    plat_u = "BLOGGER"
                did = uuid.uuid4().hex[:8]
                d = DraftPost(
                    id=did,
                    group_id=uuid.uuid4().hex[:12],
                    platform=plat_u,
                    title=title,
                    content=body_saved,
                    keyword=scene_kw,
                    product=prod_name,
                    hashtags=article.get("hashtags") or "",
                    store_link=link,
                    images=list(image_paths),
                    youtube_url=article.get("youtube_url") or "",
                    provider=article.get("provider") or "",
                    char_count=len(body_saved),
                )
                save_draft(d)
                draft_id = did
            except Exception as e:
                _rep(f"보관함 저장 스킵: {e}", 92, {"stage": "assemble"})

        result = {
            "keyword": scene_kw,
            "product": prod_name,
            "slot": slot,
            "title": title,
            "content": body,
            "content_html": content_html,
            "images": image_urls,
            "image_paths": image_paths,
            "provider": article.get("provider") or "",
            "char_count": len(body),
            "draft_id": draft_id,
            "target": locked.get("target") or "",
            "features": locked.get("features") or "",
            "pain_titles": locked.get("pain_titles") or [],
            "image_folder": locked.get("image_folder") or "",
        }
        _rep("생성 완료", 100, {"stage": "done", "detail": title[:50]})
        return result


def generate_post(keyword: str, product: str = "", **kwargs) -> dict:
    return BlogGenerator.generate_post(keyword, product=product, **kwargs)
