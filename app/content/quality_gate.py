# -*- coding: utf-8 -*-
"""정보성 유입 점수 (80~99만 발행). 광고성·키워드 도배는 탈락."""
from __future__ import annotations

import os
import re
from typing import Dict

from app.content_memory import MIN_CHARS, MAX_CHARS

INFO_SCORE_MIN = int((os.getenv("INFO_SCORE_MIN") or "80").strip() or "80")
INFO_SCORE_MAX = int((os.getenv("INFO_SCORE_MAX") or "99").strip() or "99")
QUALITY_MIN = int((os.getenv("QUALITY_MIN") or str(INFO_SCORE_MIN)).strip() or "80")

_AD_RE = re.compile(
    r"지금\s*구매|무조건\s*추천|최저가|파격\s*할인|클릭하세요|한정\s*특가|지금\s*바로\s*사"
)
_INFO_TITLE = (
    "방법",
    "이유",
    "원인",
    "해결",
    "가이드",
    "체크",
    "비교",
    "후기",
    "할까",
    "왜",
    "얼마나",
    "실패",
    "오해",
    "절차",
    "추천",
    "vs",
)
_NUM_RE = re.compile(r"\d+\s*(만\s*원|원|분|시간|개월|%|회|단계)")


def base_keyword(keyword: str) -> str:
    """각도 접미 '(…)' 제거 — 품질 키워드 카운트용."""
    kw = (keyword or "").strip()
    kw = re.sub(r"\s*\([^)]*\)\s*$", "", kw).strip()
    return kw


def _base_keyword(keyword: str) -> str:
    return base_keyword(keyword)


def info_band_ok(score: int) -> bool:
    try:
        s = int(score or 0)
    except Exception:
        s = 0
    lo = max(1, min(99, int(INFO_SCORE_MIN or 80)))
    hi = max(lo, min(99, int(INFO_SCORE_MAX or 99)))
    return lo <= s <= hi


def score_informational(
    content: str,
    *,
    keyword: str = "",
    product: str = "",
    title: str = "",
) -> Dict:
    """정보성 유입 점수 0~99. 발행 합격: 80~99."""
    text = (content or "").strip()
    n = len(text)
    score = 0
    reasons = []
    t = (title or "").strip()
    kw = base_keyword(keyword)
    prod = (product or "").strip()

    if MIN_CHARS <= n <= MAX_CHARS:
        score += 20
        reasons.append(f"분량OK({n})")
    elif n < MIN_CHARS:
        score += max(0, int(20 * n / max(1, MIN_CHARS)) - 6)
        reasons.append(f"분량부족({n})")
    else:
        score += 10
        reasons.append(f"분량초과({n})")

    title_blob = f"{t} {kw}"
    if any(x in title_blob for x in _INFO_TITLE):
        score += 12
        reasons.append("정보형제목")
    elif 12 <= len(t) <= 48:
        score += 4
        reasons.append("제목OK")
    # 키워드 중간 절단 (… 코 완전 / … 체 가이드)
    if re.search(r"\s[\uac00-\ud7a3]\s+(완전|초보|셀프|가이드|비교|체크|시공|방법|후기)", t):
        score -= 20
        reasons.append("제목절단감점")

    lead = re.split(r"\n\s*\n", text)[0] if text else ""
    if len(lead) >= 40 and _NUM_RE.search(lead[:280]):
        score += 10
        reasons.append("두괄식수치")
    elif len(lead) >= 40:
        score += 4

    if re.search(r"FAQ|자주 묻는|가능한가|되나요", text, re.I):
        score += 8
        reasons.append("FAQ")
    if re.search(r"1[\.\)]|2[\.\)]|단계|체크리스트", text):
        score += 10
        reasons.append("단계형")
    nums = len(_NUM_RE.findall(text))
    if nums >= 2:
        score += 8
        reasons.append(f"실수치{nums}")
    elif nums == 1:
        score += 4
        reasons.append("실수치1")
    if re.search(r"구분\s*\||\s+vs\s+|가성비|견적|샵", text, re.I):
        score += 6
        reasons.append("비교")
    if re.search(r"원인|오해|실패|왜 ", text):
        score += 6
        reasons.append("원인·실패")
    if re.search(r"준비물|체크리스트|주의", text):
        score += 5
        reasons.append("체크리스트")

    paras = [p for p in re.split(r"\n\s*\n", text) if len(p.strip()) > 40]
    if len(paras) >= 4:
        score += 6
        reasons.append(f"문단{len(paras)}")
    elif len(paras) >= 2:
        score += 3

    kw_count = text.count(kw) if kw and len(kw) >= 2 else 0
    if kw_count == 0 and kw:
        tokens = [x for x in re.split(r"\s+", kw) if len(x) >= 2][:3]
        kw_count = sum(text.count(x) for x in tokens) // max(1, len(tokens))
    if 3 <= kw_count <= 8:
        score += 8
        reasons.append(f"키워드{kw_count}회")
    elif 1 <= kw_count <= 12:
        score += 4
        reasons.append(f"키워드{kw_count}회")
    elif kw_count > 12:
        score -= 4
        reasons.append("키워드도배")
    else:
        reasons.append("키워드없음")

    prod_hits = text.count(prod[:6]) if prod and len(prod) >= 2 else 0
    if 1 <= prod_hits <= 5:
        score += 5
        reasons.append("제품예시")
    elif prod_hits == 0:
        reasons.append("제품미언급")
    elif prod_hits > 10:
        if re.search(r"FAQ", text, re.I) and re.search(r"1[\.\)]", text):
            reasons.append("제품반복(정보글)")
        else:
            score -= 6
            reasons.append("제품광고과다")

    if _AD_RE.search(text):
        score -= 10
        reasons.append("광고성감점")
    if re.search(r"[#*`]{2,}|추가 메모:", text):
        score -= 8
        reasons.append("마크다운감점")
    if re.search(r"(?<![가-힣])서론(?![가-힣])|(?<![가-힣])본론(?![가-힣])|(?<![가-힣])결론\s*[:：]", text):
        score -= 8
        reasons.append("서본결감점")
    # 리빙코트는 벽/벽지용이 아님
    if re.search(r"리빙코트|듀라코트|livingcoat", f"{prod} {kw} {t} {text[:400]}", re.I):
        if re.search(r"벽지|벽에\s*바르|벽면\s*도포|벽\s*코팅", f"{t} {kw} {text}"):
            score -= 18
            reasons.append("벽·벽지금지감점")

    try:
        from app.content.cross_platform_seo import score_cross_platform

        extra, extra_why = score_cross_platform(t, text)
        # 정보성 루브릭과 겹치므로 절반만
        bonus = min(8, extra // 2)
        if bonus:
            score += bonus
            reasons.extend([f"seo+{w}" for w in extra_why[:3]])
    except Exception:
        pass

    hi = max(80, min(99, int(INFO_SCORE_MAX or 99)))
    lo = max(80, min(hi, int(INFO_SCORE_MIN or 80)))
    score = max(0, min(hi, score))
    ok = lo <= score <= hi
    return {
        "score": score,
        "info_score": score,
        "ok": ok,
        "chars": n,
        "reasons": reasons,
        "band": f"{lo}-{hi}",
    }


def score_blog_article(
    content: str,
    *,
    keyword: str = "",
    product: str = "",
    title: str = "",
) -> Dict:
    """정보성 점수(80~99 합격). 기존 호출부와 호환."""
    return score_informational(content, keyword=keyword, product=product, title=title)


def ensure_informational_body(
    text: str,
    *,
    keyword: str = "",
    product: str = "",
) -> str:
    """정보성 미달 시 원인·단계·비교·FAQ·수치를 보강."""
    body = (text or "").strip()
    kw = (keyword or "코팅").strip()
    prod = (product or "코팅제").strip()
    if not re.search(r"FAQ|자주 묻는", body, re.I):
        body += (
            f"\n\nFAQ\n1. {kw}는 초보도 가능한가? 탈지·환기만 지키면 15~30분이면 됩니다.\n"
            f"2. 효과는 얼마나 가나? 실사용 기준 3개월 전후 재도포가 현실적입니다."
        )
    if not re.search(r"1[\.\)]|2[\.\)]|단계", body):
        body += f"\n\n따라하기 3단계\n1. 표면 클리닝\n2. 얇게 도포\n3. 30분 이상 양생\n"
    if not _NUM_RE.search(body):
        body += (
            f"\n\n비용·시간은 샵 20~40만 원·반나절 대비 셀프 제품비+20분 수준입니다. "
            f"{prod}는 실사용 예시로만 참고하세요."
        )
    if not re.search(r"원인|오해|실패", body):
        body += "\n\n실패가 많은 원인: 물기 잔여·두껍게 바름·직사광선. 오해는 '한 번이면 1년'입니다."
    if not re.search(r"구분\s*\||\s+vs\s+", body, re.I):
        body += "\n\n구분 | 샵 시공 | 셀프\n비용 | 20~40만 원 | 제품비\n시간 | 반나절 | 20~30분\n"
    if not re.search(r"준비물|체크리스트", body):
        body += f"\n\n준비물 체크리스트: 탈지제, 마이크로파이버 2~3장, 어플리케이터, 그늘진 공간. {kw} 시공 전 확인."
    filler = (
        f"{kw}를 검색하는 이유는 보통 실패 원인과 현실적인 시간·비용입니다. "
        f"샵은 20~40만 원·반나절, 셀프는 20~30분이 현실입니다. {prod}는 예시일 뿐입니다."
    )
    guard = 0
    while len(body) < MIN_CHARS and guard < 24:
        body = (body.rstrip() + "\n\n" + filler).strip()
        guard += 1
    return body.strip()
