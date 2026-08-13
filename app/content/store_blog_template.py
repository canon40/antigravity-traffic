# -*- coding: utf-8 -*-
"""매장/로컬 유입형 블로그 구조 (Gemini Gems 시연 영상 패턴).

구성: 키워드 제목 → 한 줄 요약 → GIF 자리 → 문제/질문 → 해결(표/사진) → 톡톡·플레이스·스토어 CTA
GIF: https://makegif.3927space.com/ (네이버 20MB 이하)
"""
from __future__ import annotations

import os
import webbrowser
from typing import Any

MAKEGIF_URL = (os.getenv("MAKEGIF_URL") or "https://makegif.3927space.com/").strip()
FLOVA_URL = (os.getenv("FLOVA_URL") or "https://www.flova.ai/ko-KR/?refCode=HKD6222U").strip()


def store_blog_skeleton(
    keyword: str,
    *,
    store_name: str = "",
    place_url: str = "",
    talktalk_url: str = "",
    store_url: str = "",
    story: str = "",
) -> dict[str, Any]:
    """에디터에 붙일 섹션 골격 + 프롬프트 블록."""
    name = store_name or (os.getenv("STORE_NAME") or "매장").strip()
    place = place_url or (os.getenv("NAVER_PLACE_URL") or "").strip()
    talk = talktalk_url or (os.getenv("NAVER_TALK_URL") or "").strip()
    store = store_url or (os.getenv("STORE_LINK") or "").strip()
    kw = (keyword or "").strip() or "지역 키워드"

    sections = [
        f"# {kw} | {name} 방문 후기·팁",
        "",
        f"> 한 줄 요약: {kw} 고민이라면 {name}에서 바로 확인할 포인트만 정리했습니다.",
        "",
        "<!-- [GIF 자리] 매장 분위기/시연 움짤 - MakeGIF로 20MB 이하 변환 후 삽입 -->",
        f"<!-- MakeGIF: {MAKEGIF_URL} -->",
        "",
        "## 이런 고민 있으셨나요?",
        f"- {kw} 때문에 시간이 오래 걸리거나 비용이 걱정되시나요?",
        "- 검색만 하다 정작 방문은 미루고 계시진 않나요?",
        "",
        "## 이렇게 해결했습니다",
        story.strip() or "(사장님/직원/고객 실제 스토리 2~3문장)",
        "",
        "| 구분 | 전 | 후 |",
        "| --- | --- | --- |",
        "| 체감 | 막막함 | 절차·시간 감 잡힘 |",
        "| 다음 액션 | 검색만 | 문의·예약·방문 |",
        "",
        "<!-- [사진 자리] 매장/시연/전후 비교 실사 -->",
        "",
        "## 지금 바로 문의·방문",
    ]
    if talk:
        sections.append(f"- 네이버 톡톡: {talk}")
    if place:
        sections.append(f"- 네이버 플레이스/지도: {place}")
    if store:
        sections.append(f"- 스토어/구매: {store}")
    sections += [
        "",
        f"#{kw.replace(' ', '')} #{name.replace(' ', '')} #방문후기 #로컬추천",
    ]

    gem_prompt = f"""당신은 오프라인 매장(식당·카페·학원·시공 등) 네이버 블로그 전문 카피라이터입니다.
타겟 키워드: {kw}
매장명: {name}
실제 스토리 메모: {story or "(없음 - 자연스러운 가상 사례로 구체화하되 허위 인증 문구 금지)"}

반드시 아래 순서로 한국어 원고를 작성하세요.
1) 키워드 포함 제목
2) 한 줄 핵심 요약
3) [GIF 넣을 위치] 표시
4) 문제 제기 + 독자 질문 2~3개
5) 해결책(실제 사진/표 넣을 위치 표시 포함)
6) 하단 CTA: 네이버 톡톡 / 플레이스 / 스토어 링크 자리
모바일 가독성: 짧은 문단, 여백(빈 줄) 확보.
과장·허위 후기·의료·효능 단정 금지.
"""

    return {
        "keyword": kw,
        "store_name": name,
        "markdown": "\n".join(sections),
        "gem_prompt": gem_prompt,
        "makegif_url": MAKEGIF_URL,
        "flova_url": FLOVA_URL,
        "place_url": place,
        "talktalk_url": talk,
        "store_url": store,
    }


def open_makegif() -> str:
    webbrowser.open(MAKEGIF_URL)
    return MAKEGIF_URL


def open_flova() -> str:
    webbrowser.open(FLOVA_URL)
    return FLOVA_URL


if __name__ == "__main__":
    import argparse
    import json

    ap = argparse.ArgumentParser()
    ap.add_argument("keyword", nargs="?", default="유리막코팅 방문")
    ap.add_argument("--makegif", action="store_true")
    ap.add_argument("--flova", action="store_true")
    args = ap.parse_args()
    if args.makegif:
        print(open_makegif())
    elif args.flova:
        print(open_flova())
    else:
        print(json.dumps(store_blog_skeleton(args.keyword), ensure_ascii=False, indent=2))
