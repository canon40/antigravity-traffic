# -*- coding: utf-8 -*-
"""한글 제목·본문 검수: 단어 중간 절단 방지 + 조사 교정."""
from __future__ import annotations

import re
from typing import Tuple


def has_batchim(word: str) -> bool:
    w = (word or "").strip()
    if not w:
        return False
    ch = w[-1]
    if "가" <= ch <= "힣":
        return (ord(ch) - 0xAC00) % 28 != 0
    return False


def josa(word: str, with_batchim: str, without: str) -> str:
    return with_batchim if has_batchim(word) else without


def josa_euro(word: str) -> str:
    """으로/로 — 받침 없거나 ㄹ이면 로, 그 외 으로."""
    w = (word or "").strip()
    if not w:
        return "으로"
    ch = w[-1]
    if "가" <= ch <= "힣":
        code = ord(ch) - 0xAC00
        jong = code % 28
        if jong == 0 or jong == 8:  # 없음 or ㄹ
            return "로"
        return "으로"
    return "로"


def eul_reul(word: str) -> str:
    return josa(word, "을", "를")


def truncate_at_word(text: str, max_len: int) -> str:
    """글자 수 제한 시 단어(공백) 중간에서 자르지 않음."""
    s = re.sub(r"\s+", " ", (text or "").strip())
    if max_len <= 0 or len(s) <= max_len:
        return s
    cut = s[:max_len].rstrip()
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0].rstrip()
    parts = cut.split()
    if parts and len(parts[-1]) == 1 and len(parts) > 1:
        cut = " ".join(parts[:-1])
    return cut or s[:max_len].rstrip()


def heal_title(title: str, keyword: str = "", *, max_len: int = 48) -> str:
    """잘린 키워드 복원 + 단어 경계 길이 제한."""
    t = re.sub(r"\s+", " ", (title or "").strip())
    kw = re.sub(r"\s+", " ", (keyword or "").strip())
    if not t:
        return truncate_at_word(kw, max_len) if kw else ""

    if kw and kw not in t:
        best = ""
        for n in range(min(len(kw) - 1, len(t)), 4, -1):
            prefix = kw[:n].rstrip()
            if len(prefix) < 4:
                continue
            if t == prefix or t.startswith(prefix + " "):
                best = prefix
                break
        if best:
            rest = t[len(best) :].lstrip()
            t = f"{kw} {rest}".strip() if rest else kw

    return truncate_at_word(t, max_len)


def polish_korean_copy(text: str, *, keyword: str = "", product: str = "") -> str:
    """본문 조사 교정."""
    s = text or ""
    words = []
    if keyword:
        words.append(keyword.strip())
        words.extend(keyword.split())
    if product:
        words.append(product.strip())
        words.extend(product.split())
    seen = set()
    for word in words:
        if not word or len(word) < 2 or word in seen:
            continue
        seen.add(word)
        if has_batchim(word):
            s = re.sub(rf"{re.escape(word)}를", f"{word}을", s)
            s = re.sub(rf"{re.escape(word)}가(?![가-힣])", f"{word}이", s)
            s = re.sub(rf"{re.escape(word)}와(?![가-힣])", f"{word}과", s)
        else:
            s = re.sub(rf"{re.escape(word)}을", f"{word}를", s)
            s = re.sub(rf"{re.escape(word)}이(?![가-힣])", f"{word}가", s)
            s = re.sub(rf"{re.escape(word)}과(?![가-힣])", f"{word}와", s)
        euro = josa_euro(word)
        other = "로" if euro == "으로" else "으로"
        s = re.sub(rf"{re.escape(word)}{other}(?![가-힣])", f"{word}{euro}", s)

    for pat, repl in (
        (re.compile(r"(코팅|인덕션|세면대|싱크대|상판|수전|타일|유리막|헬멧|카울)를"), r"\1을"),
        (re.compile(r"(코팅|인덕션|세면대|싱크대|상판|수전|타일|유리막|헬멧|카울)가(?![가-힣])"), r"\1이"),
        (re.compile(r"(코팅|인덕션|세면대|싱크대|상판|수전|타일)와(?![가-힣])"), r"\1과"),
    ):
        s = pat.sub(repl, s)
    return s


def proofread_article(
    title: str,
    content: str,
    *,
    keyword: str = "",
    product: str = "",
) -> Tuple[str, str, list]:
    """발행 전 제목·본문 검수. (title, content, fixes)."""
    fixes: list = []
    t0 = (title or "").strip()
    c0 = (content or "").strip()
    t1 = heal_title(t0, keyword)
    if t1 != t0:
        fixes.append(f"title:{t0[:28]}→{t1[:28]}")
    c1 = polish_korean_copy(c0, keyword=keyword, product=product)
    if c1 != c0:
        fixes.append("body_josa")
    return t1, c1, fixes
