# -*- coding: utf-8 -*-
"""Blogger Chrome 세션 보호 + 본문 인라인 이미지 HTML.

원인: Self-Heal/orphan_cleanup 이 chromedriver.exe 전체 taskkill +
`*chrome_user_profile*` 광역 매칭으로 로그인된 블로거 창까지 죽여
invalid session → 재로그인 → 또 킬 루프가 났다.
이미지/발행은 세션이 죽기 전에 도달하지 못했다.
"""
from __future__ import annotations

import base64
import io
import os
import re
import time
from typing import Iterable, List, Sequence

from app.paths import PROJECT_ROOT

_LOCK = os.path.join(str(PROJECT_ROOT), "data", "_blogger_chrome_live.lock")
_STALE_SEC = 45 * 60
BLOGGER_PROFILE_NAME = "chrome_user_profile_blogger"
SOCIAL_PROFILE_NAME = "chrome_user_profile_social"
NAVER_PROFILE_NAME = "chrome_user_profile"


def blogger_chrome_is_live() -> bool:
    try:
        if not os.path.isfile(_LOCK):
            return False
        age = time.time() - os.path.getmtime(_LOCK)
        if age > _STALE_SEC:
            try:
                os.remove(_LOCK)
            except OSError:
                pass
            return False
        return True
    except Exception:
        return False


def acquire_blogger_chrome_lock(pid: int | None = None) -> str:
    os.makedirs(os.path.dirname(_LOCK), exist_ok=True)
    with open(_LOCK, "w", encoding="utf-8") as f:
        f.write(str(pid or os.getpid()))
    return _LOCK


def release_blogger_chrome_lock() -> None:
    try:
        if os.path.isfile(_LOCK):
            os.remove(_LOCK)
    except OSError:
        pass


def chrome_cmd_matches_profile(cmd: str, profile_basename: str) -> bool:
    """Chrome --user-data-dir 가 해당 프로필인지. prefix 오탐 금지.

    `chrome_user_profile` 는 `chrome_user_profile_blogger` / `_social` 에
    부분일치하면 안 된다.
    """
    if not cmd or not profile_basename:
        return False
    norm = (cmd or "").replace("/", "\\").lower()
    token = profile_basename.strip().lower()
    # 경로 구분자 뒤 토큰, 그 다음이 _blogger/_social 같은 연장명이 아님
    return bool(
        re.search(
            rf"[\\/]{re.escape(token)}(?![a-z0-9_])",
            norm,
        )
    )


def profiles_to_kill(
    user_data_dir: str | None = None,
    protect_blogger: bool | None = None,
) -> List[str]:
    """orphan cleanup 대상 프로필 basename 목록."""
    if protect_blogger is None:
        protect_blogger = blogger_chrome_is_live()
    if user_data_dir:
        base = os.path.basename(str(user_data_dir).rstrip("\\/"))
        names = [base] if base else []
    else:
        names = [NAVER_PROFILE_NAME, BLOGGER_PROFILE_NAME, SOCIAL_PROFILE_NAME]
    if protect_blogger:
        names = [n for n in names if BLOGGER_PROFILE_NAME not in (n or "").lower()]
    return [n for n in names if n]


def should_kill_chromedriver(protect_blogger: bool | None = None) -> bool:
    if protect_blogger is None:
        protect_blogger = blogger_chrome_is_live()
    return not bool(protect_blogger)


_IMG_MARK_RE = re.compile(r"\[IMAGE\d*\]|\[이미지\d*\]", re.I)


def image_to_data_uri(path: str, max_width: int = 900, quality: int = 78) -> str:
    """Blogger compose/API 용 JPEG data URI (용량 제한 대비 리사이즈)."""
    if not path or not os.path.isfile(path):
        return ""
    try:
        from PIL import Image

        im = Image.open(path)
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        elif im.mode == "L":
            im = im.convert("RGB")
        w, h = im.size
        if w > max_width and w > 0:
            nh = max(1, int(h * (max_width / float(w))))
            im = im.resize((max_width, nh), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality, optimize=True)
        raw = buf.getvalue()
        if len(raw) > 420_000 and quality > 55:
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=55, optimize=True)
            raw = buf.getvalue()
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        try:
            with open(path, "rb") as f:
                raw = f.read()
            ext = os.path.splitext(path)[1].lstrip(".").lower() or "png"
            mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
            return f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"
        except Exception:
            return ""


def compose_blogger_body_html(body: str, image_paths: Sequence[str] | None = None) -> str:
    """[IMAGE] 마커(또는 중간·끝)에 <img> data URI 를 넣는 HTML."""
    text = (body or "").replace("\r\n", "\n").replace("\r", "\n")
    paths = [os.path.abspath(p) for p in (image_paths or []) if p and os.path.isfile(p)][:3]
    uris: List[str] = []
    for p in paths:
        uri = image_to_data_uri(p)
        if uri:
            uris.append(uri)

    def _img_tag(uri: str) -> str:
        return (
            f'<p><img src="{uri}" alt="" '
            f'style="max-width:100%;height:auto;display:block;margin:12px auto;"/></p>'
        )

    lines = text.split("\n")
    out: List[str] = []
    uri_i = 0
    used_mark = False
    for line in lines:
        if uris and _IMG_MARK_RE.search(line or ""):
            used_mark = True
            rest = _IMG_MARK_RE.sub("", line).strip()
            if rest:
                out.append(f"<p>{_esc(rest)}</p>")
            if uri_i < len(uris):
                out.append(_img_tag(uris[uri_i]))
                uri_i += 1
            continue
        if (line or "").strip():
            out.append(f"<p>{_esc(line)}</p>")
        else:
            out.append("<p><br/></p>")

    if uris and not used_mark:
        # 마커 없으면 중간·끝에 삽입
        if len(uris) == 1:
            mid = max(1, len(out) // 2)
            out.insert(mid, _img_tag(uris[0]))
        else:
            mid = max(1, len(out) // 2)
            out.insert(mid, _img_tag(uris[0]))
            out.append(_img_tag(uris[1]))
            for extra in uris[2:]:
                out.append(_img_tag(extra))
    else:
        while uri_i < len(uris):
            out.append(_img_tag(uris[uri_i]))
            uri_i += 1
    return "".join(out)


def _esc(s: str) -> str:
    return (
        (s or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def publish_label_is_match(text: str) -> bool:
    """게시 버튼 텍스트 판별 (미리보기/임시저장/예약 제외)."""
    t = re.sub(r"\s+", " ", (text or "")).strip()
    if not t:
        return False
    low = t.lower()
    if any(x in t for x in ("미리보기", "임시", "저장", "예약")) or any(
        x in low for x in ("preview", "save draft", "schedule")
    ):
        if "게시" not in t and "publish" not in low:
            return False
        if any(x in t for x in ("미리보기", "임시저장", "예약")) or "preview" in low or "schedule" in low:
            return False
    if "게시" in t or "publish" in low:
        return True
    return False


def count_img_tags(html: str) -> int:
    return len(re.findall(r"<img\b", html or "", flags=re.I))
