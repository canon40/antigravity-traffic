# -*- coding: utf-8 -*-
"""네이버·구글·티스토리(블로거) 공통 검색 의도형 SEO 계약.

질문 해결 제목 / 두괄식 서론 / 구조화 본문 / 실사용 수치.
의도 3종: guide(문제해결) · compare(비교추천) · howto(절차).
"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Sequence, Tuple

INTENTS = ("guide", "compare", "howto")

_INTENT_KO = {
    "guide": "문제 해결 / 기초 가이드",
    "compare": "비교 및 추천",
    "howto": "절차 / 신청·시공 방법",
}

_TITLE_HINTS = ("방법", "비교", "후기", "가이드", "추천", "해결", "vs", "TOP", "체크리스트", "절차")


def pick_intent(keyword: str = "", seed: int = 0, product: str = "") -> str:
    blob = f"{keyword or ''} {product or ''}".lower()
    if any(x in blob for x in ("vs", "비교", "가성비", "추천", "top", "라인업")):
        return "compare"
    if any(x in blob for x in ("방법", "절차", "신청", "시공", "단계", "체크리스트", "합격")):
        return "howto"
    if any(x in blob for x in ("해결", "문제", "실패", "가이드", "초보", "기초")):
        return "guide"
    return INTENTS[abs(int(seed or 0)) % len(INTENTS)]


def intent_title_candidates(keyword: str, product: str = "", intent: str = "") -> List[str]:
    from app.content.korean_text import truncate_at_word

    kw = (keyword or product or "셀프 코팅").strip()
    short = truncate_at_word(kw, 22) if len(kw) > 22 else kw
    prod = (product or "").strip()
    it = intent or pick_intent(kw, 0, prod)
    if it == "compare":
        other = "샵 시공" if "샵" not in short else "셀프"
        return [
            f"{short} vs {other} 가성비 비교",
            f"{short} 용도별 추천 TOP 3",
            f"{short} 스펙·가격 완벽 비교",
            f"{prod} {short} 후기 비교" if prod else f"{short} 실사용 비교",
        ]
    if it == "howto":
        return [
            f"2026 {short} 시공 방법",
            f"{short} 한 번에 따라하는 절차",
            f"{short} 초보 체크리스트",
            f"{short} 실패 없이 하는 법",
        ]
    return [
        f"{short} 문제 발생 시 해결 방법",
        f"{short} 초보자가 꼭 알아야 할 가이드",
        f"{short} 실패 줄이는 방법",
        f"{short} 실사용 후기 정리",
    ]


def plan_sections_for(intent: str) -> List[str]:
    it = intent if intent in INTENTS else "guide"
    if it == "compare":
        return ["한줄 결론", "샵 vs 셀프 비교", "용도별 추천 TOP3", "실사용 수치 FAQ"]
    if it == "howto":
        return ["2026 기준 절차 요약", "준비물 체크", "따라하기 단계", "주의사항 FAQ"]
    return ["검색 결론 요약", "실패 포인트 3가지", "초보 시공 단계", "실사용 FAQ"]


def recommended_topics(product: str, keyword: str = "") -> List[Dict[str, str]]:
    prod = (product or "코팅제").strip()
    kw = (keyword or prod).strip()
    return [
        {
            "intent": "guide",
            "topic": f"{kw} 사용 중 문제 발생 시 해결 방법",
            "why": "네이버 지식iN 대체 + 구글 상위 노출",
        },
        {
            "intent": "guide",
            "topic": f"{prod} 초보자가 꼭 알아야 할 기초 가이드",
            "why": "검색 의도 명확, AI 브리핑 수집에 유리",
        },
        {
            "intent": "compare",
            "topic": f"{prod} vs 샵 시공 스펙·가성비 비교",
            "why": "구매 의도 검색 → CTR 높음",
        },
        {
            "intent": "compare",
            "topic": f"{kw} 용도별 추천 라인업 TOP 3",
            "why": "비교형 쿼리 클릭률",
        },
        {
            "intent": "howto",
            "topic": f"2026년 기준 {kw} 셀프 시공 절차",
            "why": "검색량 유지되는 실용 정보",
        },
        {
            "intent": "howto",
            "topic": f"{kw} 한 번에 성공하는 팁",
            "why": "절차형 쿼리 + 티스토리/구글 동시 수집",
        },
    ]


def cross_platform_seo_prompt(keyword: str, product: str = "", intent: str = "", platform: str = "") -> str:
    it = intent or pick_intent(keyword, 0, product)
    titles = "\n".join(f"- {t}" for t in intent_title_candidates(keyword, product, it)[:4])
    topics = "\n".join(f"- [{r['intent']}] {r['topic']}" for r in recommended_topics(product, keyword)[:4])
    plat = (platform or "").upper()
    plat_note = ""
    if "NAVER" in plat or "네이버" in (platform or ""):
        plat_note = "네이버: C-Rank·D.I.A.+·AI 브리핑용 두괄식·FAQ·경험 수치 강화."
    elif "TIST" in plat or "티스" in (platform or ""):
        plat_note = "티스토리: 구글+네이버 동시 수집용. 소제목·번호·비교표를 더 또렷하게."
    elif "BLOG" in plat or "구글" in (platform or "") or "블로거" in (platform or ""):
        plat_note = "구글/블로거: 첫 2~3줄 결론 + 표/목록이 Featured Snippet·AI Overview에 잘 뽑힘."
    else:
        plat_note = "네이버·구글·티스토리 공통: 검색 의도를 글 앞에서 바로 해결."
    return f"""
[크로스플랫폼 SEO — 네이버+구글+티스토리]
의도: {it} ({_INTENT_KO[it]})
{plat_note}

필수 4조건
1) 질문 해결형 제목: 검색창에 그대로 넣을 말 포함 (방법/비교/후기/가이드/추천).
   추천 제목:
{titles}
2) 선명한 서론: 첫 2~3줄에 전체 결론(한 줄 답) + 핵심 수치. 구글·네이버 AI 요약 수집용.
3) 구조화 본문: 소제목(일반 문장), 1. 2. 3. 번호, 요약 비교표(구분|항목A|항목B).
4) 직접 경험+구체 수치: 시간(분), 비용(만원), 용량(ml), 기간(주/개월). 복붙 느낌 금지.

추천 주제 각도:
{topics}

금지: '서론/본론/결론' 단어, 마크다운 #**, 스펙 나열만 하는 제목.
""".strip()


_LEAD_HINT = re.compile(
    r"결론|한줄|핵심은|바로|방법|비교하면|추천은|먼저|요약|답은|핵심 한",
    re.I,
)


def has_search_title(title: str) -> bool:
    t = title or ""
    return any(h.lower() in t.lower() if h.isascii() else h in t for h in _TITLE_HINTS)


def lead_ok(content: str) -> bool:
    lines = [ln.strip() for ln in (content or "").splitlines() if ln.strip()][:4]
    head = " ".join(lines[:3])
    return bool(head) and bool(_LEAD_HINT.search(head)) and len(head) >= 40


def has_numbered_steps(content: str) -> bool:
    return bool(re.search(r"(?:^|\n)\s*1[\.\)]\s+\S[\s\S]{0,400}(?:^|\n)\s*2[\.\)]\s+", content or "", re.M))


def has_compare_block(content: str) -> bool:
    text = content or ""
    if text.count("|") >= 4 and re.search(r"샵|셀프|비용|시간", text):
        return True
    if re.search(r"(?i)\s+vs\s+", text) and re.search(r"샵|셀프|가성비|비용", text):
        return True
    return False


def _lead_block(keyword: str, product: str, intent: str) -> str:
    kw = (keyword or "셀프 코팅").strip()
    prod = (product or "코팅제").strip()
    if intent == "compare":
        return (
            f"{kw}, 한줄로 말하면 샵 시공 대비 셀프({prod})가 비용 약 1/10·시간은 20분대입니다.\n"
            f"아래 비교표와 실사용 수치만 보면 바로 고를 수 있습니다.\n"
            f"초보도 실패 없이 따라 할 핵심만 정리했습니다."
        )
    if intent == "howto":
        return (
            f"2026년 기준 {kw} 절차는 준비→시공→경화 3단계입니다.\n"
            f"{prod} 기준 준비 5분·시공 10~20분이면 초보도 한 번에 끝냅니다.\n"
            f"아래에서 체크리스트 순서대로만 따라 하세요."
        )
    return (
        f"{kw} 문제, 결론부터 말하면 {prod}로 표면만 깨끗이 한 뒤 얇게 한 번 바르면 됩니다.\n"
        f"샵 견적(수십만) 대신 집에서 20분·3만원대로 막는 방법이 핵심입니다.\n"
        f"실패 포인트와 초보 가이드를 바로 이어서 정리합니다."
    )


def _compare_table(product: str) -> str:
    prod = (product or "셀프 코팅제").strip()
    return (
        "\n\n한눈에 비교\n"
        "구분 | 샵 시공 | 셀프 코팅\n"
        "비용 | 30만원~100만원 | 3만원대(100ml)\n"
        f"시간 | 반나절 예약 | {prod} 20분 내외\n"
        "유지 | 6~12개월 | 물걸레 관리로 수개월\n"
        "초보 | 업체 의존 | 3단계만 따라하면 됨\n"
    )


def _howto_steps(keyword: str, product: str) -> str:
    kw = (keyword or "코팅").strip()
    prod = (product or "코팅제").strip()
    return (
        f"\n\n{kw} 따라하기 3단계\n"
        f"1. 표면 준비: 중성세제로 기름·먼지 제거 후 완전 건조 (5분)\n"
        f"2. {prod} 소량만 어플리케이터에 덜어 겹치지 않게 얇게 도포 (10분)\n"
        f"3. 경화: 최소 30분 손대지 않기. 당일 물기는 피하기\n"
    )


def apply_structure_guards(
    content: str,
    keyword: str = "",
    product: str = "",
    intent: str = "",
) -> str:
    """발행 전 두괄식·비교표·단계가 없으면 보강 (마크다운 기호 없이)."""
    text = (content or "").strip()
    it = intent or pick_intent(keyword, 0, product)
    if not lead_ok(text):
        text = _lead_block(keyword, product, it) + "\n\n" + text
    if it == "compare" and not has_compare_block(text):
        text = text.rstrip() + _compare_table(product)
    if it == "howto" and not has_numbered_steps(text):
        text = text.rstrip() + _howto_steps(keyword, product)
    if it == "guide" and not has_numbered_steps(text):
        text = text.rstrip() + _howto_steps(keyword, product)
    if not has_compare_block(text) and it != "howto":
        text = text.rstrip() + _compare_table(product)
    return text.strip()


def score_cross_platform(title: str, content: str) -> Tuple[int, List[str]]:
    """추가 SEO 점수 0~20 + reasons."""
    pts = 0
    why: List[str] = []
    if has_search_title(title):
        pts += 8
        why.append("질문형제목")
    if lead_ok(content):
        pts += 6
        why.append("두괄서서론")
    if has_numbered_steps(content):
        pts += 3
        why.append("번호구조")
    if has_compare_block(content):
        pts += 3
        why.append("비교표")
    return pts, why


def tistory_base_url(blog_name: str = "") -> str:
    explicit = (os.getenv("TISTORY_BLOG_URL") or "").strip().rstrip("/")
    if explicit.startswith("http"):
        return explicit
    name = (blog_name or os.getenv("TISTORY_BLOG_NAME") or "").strip()
    name = name.replace("https://", "").replace("http://", "").split("/")[0]
    if name.endswith(".tistory.com"):
        return f"https://{name}"
    if name:
        return f"https://{name}.tistory.com"
    return ""
