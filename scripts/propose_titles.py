"""상품명 개편안 검증.

상위 노출 상품명에서 뽑은 토큰을 반영한 개편안이 네이버 스마트스토어 규칙을
지키는지 확인한다. 글자수 제한(100자)과 권장 길이(50자), 그리고 같은 단어가
반복되는지를 본다. 중복 키워드는 어뷰징으로 잡혀 오히려 노출이 깎인다.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

HARD_LIMIT = 100
SOFT_LIMIT = 50

# 상위 노출 상품명에서 반복적으로 관찰된 토큰. 이게 실제 시장의 언어다.
MARKET_TOKENS = {
    "living": [
        "셀프", "나노코팅", "코팅제", "욕실", "화장실", "주방", "싱크대",
        "상판", "타일", "포세린", "대리석", "세면대", "수전", "물때",
    ],
    "car": [
        "자동차", "유리막", "코팅제", "셀프", "광택", "발수", "물왁스", "ml",
    ],
    "bike": [
        "오토바이", "바이크", "코팅제", "유리막", "셀프", "광택", "발수", "ml",
    ],
}

PROPOSALS = {
    "living": {
        "current": "최초 3중막 리빙코트 듀라코트 욕실 주방 싱크대 상판 셀프 나노코팅제 물때방지 발수코팅",
        "proposed": "듀라코트 리빙코트 셀프 나노코팅제 욕실 화장실 주방 싱크대 상판 포세린타일 물때방지",
    },
    "car": {
        "current": "퍼마코트 티탄 9H 자동차 유리막 코팅제, 도장면 경도 보호막 형성 딥글로스 광택·발수",
        "proposed": "퍼마코트 티탄 9H 자동차 유리막 코팅제 [용량]ml 셀프 도장면 광택 발수 물왁스",
    },
    "bike": {
        "current": "퍼마코트 퀵 바이크 초발수 코팅제 투어 후 세차 슬릭감 비딩 워터스팟 방지",
        "proposed": "퍼마코트 퀵 오토바이 바이크 초발수 코팅제 [용량]ml 셀프 슬릭감 비딩 워터스팟 방지",
    },
}

# 상품명에 못 넣은 토큰은 태그·상세설명으로 보낸다. 태그는 순위 영향이 작지만
# 상품명 중복 없이 검색어 커버리지를 넓히는 유일한 자리다.
TAG_OVERFLOW = {
    "living": ["대리석코팅", "세면대코팅", "수전코팅", "인조대리석", "샤워부스", "타일코팅"],
    "car": ["차량코팅", "셀프세차", "비딩", "워터스팟방지", "도장면보호", "카케어"],
    "bike": ["오토바이코팅", "바이크세차", "헬멧코팅", "머플러", "체인", "투어"],
}


def duplicates(title: str) -> list[str]:
    """같은 단어가 두 번 이상 나오는지. 네이버가 어뷰징으로 판단하는 항목이다."""
    words = re.findall(r"[가-힣A-Za-z0-9]+", title)
    seen: dict[str, int] = {}
    for word in words:
        if len(word) < 2:
            continue
        seen[word] = seen.get(word, 0) + 1
    return sorted(word for word, count in seen.items() if count > 1)


def covered(title: str, tokens: list[str]) -> tuple[list[str], list[str]]:
    folded = title.replace(" ", "").lower()
    hit = [t for t in tokens if t.lower() in folded]
    miss = [t for t in tokens if t.lower() not in folded]
    return hit, miss


def report(key: str, current: str, proposed: str) -> None:
    tokens = MARKET_TOKENS[key]
    print(f"===== {key} =====")
    for label, title in (("현재", current), ("개편", proposed)):
        hit, miss = covered(title, tokens)
        dup = duplicates(title)
        flag = "" if len(title) <= HARD_LIMIT else "  ⛔ 100자 초과"
        soft = "" if len(title) <= SOFT_LIMIT else f"  ⚠️ 권장 {SOFT_LIMIT}자 초과"
        print(f"  [{label}] {len(title)}자{flag}{soft}")
        print(f"    {title}")
        print(f"    시장 토큰 {len(hit)}/{len(tokens)} 반영")
        if miss:
            print(f"    미반영: {', '.join(miss)}")
        if dup:
            print(f"    ⚠️ 중복 단어: {', '.join(dup)}")
    print(f"  [태그로 보낼 토큰] {', '.join(TAG_OVERFLOW[key])}")
    print()


def main() -> int:
    for key, pair in PROPOSALS.items():
        report(key, pair["current"], pair["proposed"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
