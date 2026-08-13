# -*- coding: utf-8 -*-
"""영업·마케팅 회의 결과 (총괄 GUI+Orchestra 승인).

하루 판매 목표 5건. 방문자 1,000 × 전환 0.5% = 5.
노골 스팸 금지. 본문 홍보 10% + 스토어/첫댓글/쇼츠로 닫는다.
"""
from __future__ import annotations

from typing import Any, Dict, List

DAILY_SALES_TARGET = 5
VISITOR_GOAL = 1000
CLOSE_RATE = 0.005  # 0.5%

# 팀장 아래 영업 라인 (콘텐츠 부장1 · 성장 부장2 와 병렬)
SALES_ORG: List[Dict[str, str]] = [
    {"rank": "부장3 영업", "agent": "SalesFloor / playbook", "role": "하루 5건 할당·채널 결정"},
    {"rank": "과장 마케팅", "agent": "comment_funnel + shorts", "role": "첫댓글·쇼츠 CTA 7:2:1 준수"},
    {"rank": "대리 스토어", "agent": "product_links / 스마트스토어", "role": "리빙·차·바이크 링크"},
    {"rank": "대리 퍼널", "agent": "login2 첫댓글", "role": "네이버 본문 URL + 고정댓글"},
    {"rank": "사원 리빙", "agent": "듀라코트 리빙코트", "role": "욕실·유리·타일·수전·세면대·싱크볼·가전"},
    {"rank": "사원 퀵", "agent": "퍼마코트 퀵", "role": "초보 운전자 일반용"},
    {"rank": "사원 티탄", "agent": "퍼마코트 티탄", "role": "중상급 도장·휠"},
    {"rank": "사원 레진", "agent": "퍼마코트 레진", "role": "전문가·바이크 고광택"},
    {"rank": "사원 바이크", "agent": "퍼마코트 바이크", "role": "차와 동일 배합 안내"},
]

# 회의 결론: 어디에 · 누구에게
ICP: List[Dict[str, str]] = [
    {
        "who": "아이 있는 집 30–40대",
        "pain": "욕실·수전·세면대 물때",
        "product": "듀라코트 리빙코트",
        "where": "네이버 블로그 검색 + 스마트스토어",
    },
    {
        "who": "욕실·주방 셀프케어",
        "pain": "타일·유리·싱크볼·가전 지문·물때",
        "product": "듀라코트 리빙코트",
        "where": "티스토리 후기 + 스토어",
    },
    {
        "who": "초보 운전자",
        "pain": "새차 발수·셀프 코팅 실패",
        "product": "퍼마코트 퀵",
        "where": "네이버 + 유튜브 쇼츠",
    },
    {
        "who": "중고차·광택 관심층",
        "pain": "휠·플라스틱·차체 한 번에",
        "product": "퍼마코트 티탄",
        "where": "네이버 비교글 + 스토어",
    },
    {
        "who": "바이크 오너",
        "pain": "카울·휠 물때, 샵 비용",
        "product": "퍼마코트 바이크(퀵/티탄/레진)",
        "where": "바이크 유입글 끝 한 줄 + 스토어",
    },
]

# 하루 5슬롯 — 손가락 빨지 않기 위한 최소 할당
DAILY_SLOTS: List[Dict[str, str]] = [
    {"id": "s1", "product": "듀라코트 리빙코트", "grade": "", "platform": "NAVER1", "persona": "욕실·수전 물때"},
    {"id": "s2", "product": "듀라코트 리빙코트", "grade": "", "platform": "TISTORY", "persona": "타일·유리·싱크볼"},
    {"id": "s3", "product": "퍼마코트 자동차", "grade": "퀵", "platform": "NAVER2", "persona": "초보 운전자"},
    {"id": "s4", "product": "퍼마코트 자동차", "grade": "티탄", "platform": "NAVER3", "persona": "중고차 광택"},
    {"id": "s5", "product": "퍼마코트 바이크", "grade": "레진", "platform": "NAVER1", "persona": "라이더"},
]

HUDDLE = (
    "부장3: 하루 5건이 생존선이다. 유입 1,000이면 전환 0.5%로 맞춘다. "
    "과장: 본문은 해결 70%, 전문 20%, 구매 10%. 스팸 링크 도배는 계정 죽는다. "
    "대리 스토어: 리빙은 리빙 링크, 차는 차 링크, 바이크는 바이크 링크. "
    "대리 퍼널: 네이버는 본문+첫댓글, 티스토리는 본문 URL. 서이추 댓글에는 스토어 URL 금지. "
    "팀장: 승인. 회로차단 OPEN이면 영업도 멈춘다."
)


def expected_closes(visitors: int = VISITOR_GOAL) -> int:
    return int(round(max(0, int(visitors or 0)) * CLOSE_RATE))


def huddle_minutes() -> Dict[str, Any]:
    return {
        "commander": "AutoBlog GUI + AgentOrchestra",
        "daily_sales_target": DAILY_SALES_TARGET,
        "visitor_goal": VISITOR_GOAL,
        "expected_closes": expected_closes(),
        "org": SALES_ORG,
        "icp": ICP,
        "slots": DAILY_SLOTS,
        "decision": HUDDLE,
        "channels": ["네이버 스마트스토어", "블로그 첫댓글", "유튜브 쇼츠", "티스토리 CTA"],
        "forbidden": ["서이추 댓글에 스토어 URL", "그래핀 주성분", "발수 평생 보장"],
    }
