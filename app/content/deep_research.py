"""blog_auto deep_research 5대 질문 → 코팅 블로그용 프롬프트 블록."""
from __future__ import annotations


def five_core_questions(keyword: str, product: str = "") -> list:
    kw = (keyword or "코팅").strip()
    prod = (product or "코팅제").strip()
    return [
        f"[기술 본질] {kw} / {prod} 의 핵심 원리(발수·밀착·경화)와 장단점은?",
        f"[인사이트] {kw} 키워드로 검색하는 독자가 실제로 해결하려는 문제(방법/비교/후기)는?",
        f"[트레이드오프] 샵 시공 vs 셀프, 비용·시간·유지력 병목은?",
        f"[미래가치] 앞으로 1~3년 셀프 디테일링/코팅 시장에서 이 주제의 위치는?",
        f"[실행 MVP] 초보가 오늘 바로 따라 할 준비물·순서·주의사항 체크리스트는?",
    ]


def build_research_block(keyword: str, product: str = "") -> str:
    qs = five_core_questions(keyword, product)
    lines = ["## 딥리서치형 구조 (본문에 자연스럽게 녹일 것, 질문 문구는 그대로 쓰지 말 것)"]
    for i, q in enumerate(qs, 1):
        lines.append(f"{i}. {q}")
    lines.append(
        "톤: 정보성 가이드(객관·실용), 과장 광고·구매 압박 금지. 1500~3000자. "
        "제품명은 실사용 예시로만. 단계형 체크리스트·비교표·FAQ·실패 원인을 넣고, "
        "첫 2~3줄에 검색 질문에 대한 결론+수치. 정보성 점수 80~99 목표."
    )
    return "\n".join(lines)


def enrich_blog_prompt(base_prompt: str, keyword: str, product: str = "") -> str:
    block = build_research_block(keyword, product)
    return f"{base_prompt.rstrip()}\n\n{block}\n"
