# -*- coding: utf-8 -*-
"""제품 Truth Table — 광고성 원고가 사실과 어긋나지 않게 고정한다.

7:2:1 = 정보 70% / 전문 20% / 홍보 10%.
그래핀=주성분 단정 금지. 발수 기간은 '관리에 따라 다름, 기본 6개월'만 허용.
"""
from __future__ import annotations

from typing import Any, Dict, List

GOAL_DAILY_VISITORS = 1000
GOAL_NOTE = "1만은 비현실 → 일 1,000명 체류·재방문 목표"

LIVINGCOAT: Dict[str, Any] = {
    "name": "듀라코트 리빙코트",
    "slot": "living",
    "kind": "가정용 생활 코팅제",
    "surfaces": [
        "욕실", "유리", "타일", "수전", "세면대", "싱크볼", "가전",
        "거울", "식탁·테이블", "상판",
    ],
    "not_for": ["벽", "벽지", "벽면 도배면"],
    "use": (
        "가정용 코팅제. 욕실·유리·타일·수전·세면대·싱크볼·가전 등에 바른다. "
        "벽·벽지에는 바르지 않는다."
    ),
    "promo_limit": "판매 문구 10% 이하. 직접 시공 경험·실패 체크를 본문에 넣는다.",
}

PERMACOAT_CAR: Dict[str, Any] = {
    "name": "퍼마코트 자동차",
    "slot": "car",
    "kind": "차량 유리막 코팅제",
    "surfaces": ["유리", "휠", "플라스틱", "차체", "엔진룸"],
    "beading": "발수는 관리에 따라 달라진다. 기본 지속은 약 6개월.",
    "formula": "폴리실라잔을 직접 배합. 하이브리드 폴리실라잔 15% 이상.",
    "grades": {
        "퀵": "일반용",
        "티탄": "중상급",
        "레진": "전문가급",
    },
}

PERMACOAT_BIKE: Dict[str, Any] = {
    "name": "퍼마코트 바이크",
    "slot": "bike",
    "kind": "바이크 유리막 코팅제",
    "note": "자동차 퍼마코트와 동일 배합·등급(퀵/티탄/레진).",
    "beading": PERMACOAT_CAR["beading"],
    "formula": PERMACOAT_CAR["formula"],
    "grades": PERMACOAT_CAR["grades"],
}

INFLOW_LIFE_KEYWORDS: List[str] = [
    "2026 드라마 정주행 전에 알면 좋은 배경 상식",
    "영화 한 편에서 살림 습관으로 가져올 장면",
    "책 한 권 읽고 바로 쓰는 주말 루틴",
    "애니 명장면이 알려주는 정리 습관",
    "직장인 점심 깨알 상식 모음",
]

INFLOW_TRIP_KEYWORDS: List[str] = [
    "내돈내산 근교 산행 코스 하루 일정",
    "바다 드라이브 데이트 코스 실수 노트",
    "캠핑장 첫날 저녁 메뉴 실패담",
    "식도락 여행 줄 서는 집 vs 건너뛴 집",
    "비 오는 날 실내 데이트 코스 체크",
]

FORBIDDEN = (
    "안녕하세요",
    "알아보겠습니다",
    "도움이 되었으면 합니다",
    "그래핀 주성분",
    "벽지 오염 방지 리빙코트",
    "벽에 바르는 코팅",
    "벽면에 도포",
)


def product_system_blurb(slot: str) -> str:
    """LLM 시스템 프롬프트에 넣을 사실 블록."""
    if slot == "living":
        p = LIVINGCOAT
        surfaces = ", ".join(p["surfaces"])
        ban = ", ".join(p.get("not_for") or [])
        return (
            f"{p['name']}은 {p['kind']}다. 적용면: {surfaces}. "
            f"금지면: {ban}. {p['use']} 홍보는 글의 10%만. "
            "절대 '벽/벽지/벽면'에 바른다고 쓰지 말 것."
        )
    if slot == "car":
        p = PERMACOAT_CAR
        g = " / ".join(f"{k}={v}" for k, v in p["grades"].items())
        return (
            f"{p['name']}: {p['kind']}. 적용: {', '.join(p['surfaces'])}. "
            f"{p['beading']} {p['formula']} 등급: {g}."
        )
    if slot == "bike":
        p = PERMACOAT_BIKE
        return (
            f"{p['name']}: {p['kind']}. {p['note']} "
            f"{p['beading']} {p['formula']}"
        )
    return (
        "유입글: 영화·책·드라마·애니·팁·여행·맛집·내돈내산. "
        "제품명은 글 끝 한 줄 이하. 검색 의도에 맞는 경험형 본문."
    )
