# -*- coding: utf-8 -*-
"""본문 중간·끝 이미지 마커.

login2(네이버/티스토리)는 [IMAGE] 기준으로 교차 삽입한다.
마커가 없으면 글 하단에만 붙는다.
"""
from __future__ import annotations

import re
from typing import List

MARKER_RE = re.compile(r"\[IMAGE\d*\]|\[이미지\d*\]", re.I)


def count_image_markers(text: str) -> int:
    return len(MARKER_RE.findall(text or ""))


def split_by_image_markers(text: str) -> List[str]:
    """마커 기준 본문 구간. 마커가 없으면 원문 1개."""
    raw = (text or "").strip()
    if not raw:
        return [""]
    if not MARKER_RE.search(raw):
        return [raw]
    return [p.strip() for p in MARKER_RE.split(raw)]


def _split_markdown_sections(text: str) -> List[str]:
    sections: List[str] = []
    current: List[str] = []
    for line in (text or "").splitlines():
        if re.match(r"^##\s+", line.strip()):
            if current:
                sections.append("\n".join(current).strip())
            current = [line]
        else:
            current.append(line)
    if current:
        block = "\n".join(current).strip()
        if block:
            sections.append(block)
    return sections


def inject_article_image_markers(body: str, count: int = 2) -> str:
    """본문 흐름(중간 시공/비교 문단 + 끝)에 [IMAGE] 배치. 기존 마커는 지우고 다시 넣음."""
    try:
        from app.content.article_flow_images import inject_flow_markers

        return inject_flow_markers(body or "", count=count)
    except Exception:
        pass
    text = MARKER_RE.sub("", body or "").strip()
    if not text:
        return (body or "").strip()
    try:
        count = int(count or 0)
    except Exception:
        count = 2
    count = max(0, min(count, 3))
    if count <= 0:
        return text
    if count == 1:
        return text.rstrip() + "\n\n[IMAGE]\n"

    sections = _split_markdown_sections(text)
    if len(sections) >= 3 and count >= 3:
        a, b = 0, max(1, (len(sections) - 1) // 2)
        out: List[str] = []
        for i, sec in enumerate(sections):
            out.append(sec.rstrip())
            if i == a:
                out.append("\n[IMAGE]\n")
            elif i == b:
                out.append("\n[IMAGE]\n")
            elif i == len(sections) - 1:
                out.append("\n[IMAGE]\n")
        return "\n\n".join(out).strip()
    if len(sections) >= 2:
        mid_i = (len(sections) - 1) // 2
        out = []
        for i, sec in enumerate(sections):
            out.append(sec.rstrip())
            if i == mid_i:
                out.append("\n[IMAGE]\n")
            elif i == len(sections) - 1:
                out.append("\n[IMAGE]\n")
        return "\n\n".join(out).strip()

    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paras) >= 2:
        mid_i = max(1, len(paras) // 2)
        out = paras[:mid_i] + ["[IMAGE]"] + paras[mid_i:]
        if count >= 2:
            out.append("[IMAGE]")
        return "\n\n".join(out).strip()
    extra = "\n\n[IMAGE]\n" if count == 1 else "\n\n[IMAGE]\n\n[IMAGE]\n"
    return text.rstrip() + extra


def interleave_markdown_images(body: str, images: List[str]) -> str:
    """마커 자리에 마크다운 이미지. 남는 장은 맨 끝."""
    paths = [p for p in (images or []) if p]
    text = (body or "").strip()
    if not paths:
        return MARKER_RE.sub("", text).strip()
    parts = split_by_image_markers(text)
    if len(parts) <= 1:
        chunks = [text] + [f"![]({p})" for p in paths]
        return "\n\n".join(c for c in chunks if c).strip()
    out: List[str] = []
    img_i = 0
    for i, part in enumerate(parts):
        if (part or "").strip():
            out.append(part.strip())
        if i < len(parts) - 1 and img_i < len(paths):
            out.append(f"![]({paths[img_i]})")
            img_i += 1
    while img_i < len(paths):
        out.append(f"![]({paths[img_i]})")
        img_i += 1
    return "\n\n".join(out).strip()
