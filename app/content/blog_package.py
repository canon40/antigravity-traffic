# -*- coding: utf-8 -*-
"""블로그 원고 + 섹션 맞춤 이미지 일괄 패키지 (Gemini 상세페이지식 분할 생성)."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import re
import uuid
from typing import Any, Dict, List, Optional

from app.config import settings, live_post_image_count


def extract_content_sections(
    content: str,
    max_sections: int = 4,
    product: str = "",
    keyword: str = "",
    title: str = "",
) -> List[Dict[str, str]]:
    """글 흐름(문단 순서) 기준 이미지 섹션 — 버킷 재배치 금지."""
    text = (content or "").strip()
    if not text:
        return [{"label": "intro", "text": "", "scene_en": "", "role": "end"}]
    try:
        from app.content.article_flow_images import build_flow_slots

        slots = build_flow_slots(
            text,
            count=max(1, min(3, int(max_sections or 2))),
            product=product,
            keyword=keyword,
            title=title,
        )
        out: List[Dict[str, str]] = []
        for s in slots:
            out.append(
                {
                    "label": str(s.get("label") or s.get("role") or "howto"),
                    "text": str(s.get("excerpt") or "")[:700],
                    "scene_en": str(s.get("scene_en") or ""),
                    "role": str(s.get("role") or ""),
                    "surface": str(s.get("surface") or ""),
                }
            )
        if out:
            return out[: max(1, max_sections)]
    except Exception:
        pass
    raw_paras = [p.strip() for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 30]
    if not raw_paras:
        raw_paras = [text[:400]]
    n = max(1, min(len(raw_paras), max(1, max_sections)))
    step = max(1, len(raw_paras) // n)
    sections: List[Dict[str, str]] = []
    for i in range(0, len(raw_paras), step):
        block = "\n\n".join(raw_paras[i : i + step])
        sections.append({"label": f"flow_{len(sections)}", "text": block[:600], "scene_en": "", "role": ""})
        if len(sections) >= max_sections:
            break
    return sections or [{"label": "intro", "text": text[:600], "scene_en": "", "role": "end"}]


def generate_section_images(
    product: str,
    keyword: str,
    title: str,
    content: str,
    count: Optional[int] = None,
) -> List[str]:
    """글 섹션별 Higgsfield/하이퍼리얼 이미지 생성."""
    try:
        from app.content.product_content_manager import lock_job_resources, merge_locked_images

        _lock = lock_job_resources(product, keyword)
        product = _lock["product_name"]
        keyword = _lock.get("scene_keyword") or keyword
    except Exception:
        _lock = None
        merge_locked_images = None  # type: ignore
    if count is None:
        count = live_post_image_count()
    count = max(2, min(4, count))

    sections = extract_content_sections(
        content, max_sections=count, product=product, keyword=keyword, title=title
    )
    paths: List[str] = []

    try:
        from app.higgsfield_media import account_ready, generate_image_file, prefer_higgsfield

        if prefer_higgsfield() and account_ready():
            import time

            stamp = int(time.time() * 1000)
            slug = re.sub(r"[^\w가-힣]+", "_", (keyword or product or "post"))[:20] or "post"
            img_dir = os.path.join(
                str(PROJECT_ROOT),
                "generated_images",
            )
            os.makedirs(img_dir, exist_ok=True)
            for i, sec in enumerate(sections[:count]):
                try:
                    from app.job_progress import report as _rep

                    _rep(f"이미지 {i+1}/{count}", (sec.get("label") or keyword or product)[:48])
                except Exception:
                    pass
                out = os.path.join(
                    img_dir,
                    f"hf_{stamp}_{i}_{slug}_{uuid.uuid4().hex[:6]}.jpg",
                )
                sec_body = (sec.get("scene_en") or "") + "\n" + (sec.get("text") or content)
                got = generate_image_file(
                    product,
                    keyword,
                    out,
                    title=title,
                    content=sec_body,
                    step=i,
                    section_label=sec.get("label") or f"section_{i}",
                )
                if got and got not in paths:
                    paths.append(got)
            if paths:
                if merge_locked_images:
                    try:
                        paths = merge_locked_images(
                            paths, product, max_count=count, prefer_folder=not bool(paths)
                        )
                    except Exception:
                        pass
                print(f"[블로그패키지] 흐름 이미지 {len(paths)}장 (Higgsfield) product={product}", flush=True)
                return paths
    except Exception as e:
        print(f"[블로그패키지] Higgsfield 섹션 생성 스킵: {e}", flush=True)

    from app.chrome_automation import prepare_post_images

    try:
        from app.job_progress import report as _rep

        _rep("이미지 폴백 생성", f"«{(title or keyword)[:40]}» {count}장")
    except Exception:
        pass
    paths = prepare_post_images(product, keyword, count=count, title=title, content=content) or []
    if merge_locked_images:
        try:
            paths = merge_locked_images(
                paths, product, max_count=count, prefer_folder=not bool(paths)
            )
        except Exception:
            pass
    if not paths and merge_locked_images:
        try:
            paths = merge_locked_images([], product, max_count=count, prefer_folder=True) or []
        except Exception:
            pass
    print(f"[블로그패키지] 흐름 이미지 {len(paths)}장 준비 product={product}", flush=True)
    return paths


def build_blog_package(
    product: dict,
    keyword: str,
    platform: str = "네이버 블로그",
    target_age: str = "30-40s",
    *,
    with_images: bool = True,
    image_count: Optional[int] = None,
) -> Dict[str, Any]:
    """원고 생성 → 1500자 검증 → 섹션 이미지 → Obsidian 초안 저장."""
    from app.copywriter import humanized_copywriter

    article = humanized_copywriter.generate_humanized_article(
        product, keyword, platform, target_age
    )
    title = article.get("title") or keyword
    body = (article.get("content") or "").strip()
    prod_name = product.get("name") or article.get("product_name") or "코팅제"
    try:
        from app.content.product_content_manager import canonicalize

        prod_name = canonicalize(prod_name, keyword)
    except Exception:
        pass

    images: List[str] = list(article.get("images") or [])
    if with_images and not images:
        images = generate_section_images(
            prod_name, keyword, title, body, count=image_count
        )
        article["images"] = images

    try:
        from app.obsidian_memory import record_post_memory, save_draft_output

        save_draft_output(title, body, keyword=keyword)
        if images:
            img_note = "\n".join(f"- {os.path.basename(p)}" for p in images)
            record_post_memory(
                title=title,
                content=f"{body}\n\n## 첨부 이미지\n{img_note}",
                keyword=keyword,
                product=prod_name,
                provider=article.get("provider") or "",
                platform=platform,
            )
    except Exception:
        pass

    article["char_count"] = len(body)
    article["image_count"] = len(images)
    return article


def ensure_draft_images(
    product: str,
    keyword: str,
    title: str,
    content: str,
    existing: Optional[List[str]] = None,
) -> List[str]:
    """발행 직전 — 이미지 없으면 제품폴더/스틸 우선, 부족 시만 생성 API."""
    paths = [p for p in (existing or []) if p and os.path.isfile(p)]
    if len(paths) >= 2:
        return paths
    try:
        from app.content.product_content_manager import merge_locked_images

        paths = merge_locked_images(paths, product, max_count=3, prefer_folder=True) or paths
    except Exception:
        pass
    paths = [p for p in paths if p and os.path.isfile(p)]
    if len(paths) >= 2:
        print(f"[블로그패키지] 발행직전 폴더/스틸 {len(paths)}장 부착 product={product}", flush=True)
        return paths
    # 폴더도 비면 API 시도 (크레딧 있을 때만 의미 있음)
    got = generate_section_images(product, keyword, title, content) or []
    for p in got:
        if p and os.path.isfile(p) and p not in paths:
            paths.append(p)
    if len(paths) < 2:
        try:
            from app.content.product_content_manager import merge_locked_images

            paths = merge_locked_images(paths, product, max_count=3, prefer_folder=True) or paths
        except Exception:
            pass
    return [p for p in paths if p and os.path.isfile(p)]

