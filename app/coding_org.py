# -*- coding: utf-8 -*-
"""코딩 조직도 오케스트레이터 — 팀장→부장→과장→대리→사원 순 역할 분담.

각 직급은 선호 LLM에 매핑되고, 산출물을 다음 직급에 넘긴다.
최종 코드 초안은 대리, 테스트/정리·보완은 사원, 검수·승인만 팀장이 한다.
인사권은 총괄(팀장=GUI+AgentOrchestra)만 갖는다. 공석은 묻지 않고 임명한다.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, asdict, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.paths import PROJECT_ROOT

OUT_DIR = PROJECT_ROOT / "data" / "coding_org"

# 직급 → 역할·선호 에이전트 (AUTO BLOG llm_router 이름)
RANKS: List[Dict[str, Any]] = [
    {
        "rank": "팀장",
        "level": 1,
        "role": "총괄·요구정의·최종승인",
        "agents": ["ollama:hermes3:latest", "claude_nghimmo", "gemini"],
        "task": "verify",
        "deliverable": "brief",
        # gemma 약체 제외 — 총괄 어벤져스
    },
    {
        "rank": "부장",
        "level": 2,
        "role": "아키텍처·리스크·인터페이스 설계",
        "agents": ["ollama:deepseek-r1:8b", "claude_nghimmo", "gemini"],
        "task": "verify",
        "deliverable": "architecture",
    },
    {
        "rank": "과장",
        "level": 3,
        "role": "모듈 분해·티켓·구현 지시",
        "agents": ["ollama:hermes-qwen-coder:latest", "ollama:qwen2.5-coder:7b", "claude_nghimmo"],
        "task": "code",
        "deliverable": "tickets",
    },
    {
        "rank": "대리",
        "level": 4,
        "role": "핵심 기능 코드 구현",
        "agents": ["ollama:hermes-qwen-coder:latest", "ollama:qwen3:8b", "gemini", "openai"],
        "task": "code",
        "deliverable": "code",
    },
    {
        "rank": "사원",
        "level": 5,
        "role": "테스트·문서·자잘한 수정·정리",
        "agents": ["ollama:qwen3:8b", "ollama:hermes3:latest", "ollama:qwen3:4b"],
        "task": "code",
        "deliverable": "polish",
    },
]


@dataclass
class RankResult:
    rank: str
    role: str
    provider: str
    content: str
    seconds: float
    ok: bool = True
    error: str = ""


@dataclass
class OrgRun:
    goal: str
    started_at: float = field(default_factory=time.time)
    results: List[RankResult] = field(default_factory=list)
    final_code: str = ""
    approved: bool = False
    path: str = ""


def _prompt_for(rank: dict, goal: str, upstream: str) -> str:
    r = rank["rank"]
    role = rank["role"]
    deliverable = rank["deliverable"]
    base = (
        f"당신은 소프트웨어 팀의 [{r}] 입니다. 역할: {role}.\n"
        f"프로젝트 목표:\n{goal.strip()}\n\n"
    )
    if upstream:
        base += f"상위 직급 산출물(참고·준수):\n---\n{upstream[:6000]}\n---\n\n"

    if deliverable == "brief":
        base += (
            "다음을 한국어로 간결히 작성하세요.\n"
            "1) 목표 한 줄\n2) 성공 기준(Acceptance) 3~5개\n"
            "3) 범위/비범위\n4) 부장에게 내릴 지시 3줄\n"
            "코드 블록 금지. 마크다운 제목만."
        )
    elif deliverable == "architecture":
        base += (
            "아키텍처 설계서를 한국어로 작성하세요.\n"
            "1) 모듈/파일 구조\n2) 데이터 흐름\n3) 리스크와 대응\n"
            "4) 과장에게 줄 모듈 단위 작업 목록\n코드는 의사코드 수준만."
        )
    elif deliverable == "tickets":
        base += (
            "과장으로서 대리에게 줄 구현 티켓을 한국어로 작성하세요.\n"
            "각 티켓: 제목 / 파일 경로 / 입력·출력 / 완료조건.\n"
            "티켓 3~7개. 실제 코드는 쓰지 마세요."
        )
    elif deliverable == "code":
        base += (
            "대리로서 티켓을 구현하세요. 한국어 주석 최소, 동작하는 코드 중심.\n"
            "가능하면 단일 파일 또는 명확한 파일 경로 헤더로 구분.\n"
            "```언어 코드블록으로만 코드를 출력하세요."
        )
    else:  # polish
        base += (
            "사원으로서 위 코드를 점검·보완하세요.\n"
            "1) 버그/누락 수정\n2) 간단한 테스트 또는 사용법\n"
            "3) README 짧은 사용법\n최종 코드를 코드블록으로 다시 제시."
        )
    return base


def _call_rank(rank: dict, prompt: str) -> RankResult:
    from app.llm_router import llm_router

    t0 = time.time()
    # 선호 에이전트 순서대로 시도 (라우터가 내부 선택하므로 task만 힌트)
    text = ""
    err = ""
    try:
        # LOCAL_IF_GOOD 와 충돌 시에도 코드는 coder 계열 우선
        os.environ.setdefault("LOCAL_IF_GOOD", "1")
        text = llm_router.generate_text(
            prompt,
            task=rank.get("task") or "code",
            min_chars=120,
        )
        provider = getattr(llm_router, "active_provider", "") or "unknown"
    except Exception as e:
        err = str(e)
        provider = "error"
        text = ""
    ok = bool(text and len(text.strip()) >= 80)
    return RankResult(
        rank=rank["rank"],
        role=rank["role"],
        provider=provider,
        content=(text or "").strip(),
        seconds=round(time.time() - t0, 1),
        ok=ok,
        error=err,
    )


def run_coding_org(goal: str, *, stop_on_fail: bool = False) -> OrgRun:
    """팀장→…→사원 순으로 코드 만들기 수행."""
    goal = (goal or "").strip()
    if not goal:
        raise ValueError("목표가 비어 있습니다.")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    run = OrgRun(goal=goal)
    upstream = ""

    print("=" * 60, flush=True)
    print("🏢 코딩 조직 가동: 팀장 → 부장 → 과장 → 대리 → 사원", flush=True)
    print(f"목표: {goal[:120]}", flush=True)
    print("=" * 60, flush=True)
    try:
        from app.org.personnel import ensure_staff

        hr = ensure_staff("coding_org")
        hired = hr.get("hired") or []
        if hired:
            print(f"[총괄·인사] {len(hired)}명 임명", flush=True)
    except Exception:
        pass

    for rank in RANKS:
        print(f"\n▶ [{rank['rank']}] {rank['role']} …", flush=True)
        prompt = _prompt_for(rank, goal, upstream)
        result = _call_rank(rank, prompt)
        run.results.append(result)
        status = "OK" if result.ok else "FAIL"
        print(
            f"  [{status}] provider={result.provider} {result.seconds}s "
            f"{len(result.content)}자",
            flush=True,
        )
        if not result.ok:
            if stop_on_fail:
                print(f"  중단: {result.error or '단문/실패'}", flush=True)
                break
            # 실패해도 상위 산출물로 다음 직급 진행
            continue
        upstream = result.content
        if rank["deliverable"] in ("code", "polish") and result.content:
            run.final_code = result.content

    # 팀장 최종 승인 요약
    if run.final_code:
        try:
            from app.llm_router import llm_router

            approve_prompt = (
                "당신은 팀장입니다. 아래 최종 산출물이 목표에 충분한지 판정하세요.\n"
                "첫 줄에 반드시 APPROVE 또는 REJECT 중 하나만 쓰고, 이어서 이유 3줄.\n"
                f"목표: {goal}\n\n산출물:\n{run.final_code[:5000]}"
            )
            verdict = (llm_router.generate_text(approve_prompt, task="verify", min_chars=40) or "").strip()
            first = (verdict.splitlines()[0] if verdict else "").upper()
            run.approved = first.startswith("APPROVE") and "REJECT" not in first
            run.results.append(
                RankResult(
                    rank="팀장(최종검수)",
                    role="승인/반려",
                    provider=getattr(llm_router, "active_provider", "") or "",
                    content=verdict,
                    seconds=0,
                    ok=True,
                )
            )
            print(f"\n🏁 팀장 최종: {'APPROVE 승인' if run.approved else 'REJECT/확인필요'}", flush=True)
        except Exception as e:
            print(f"[팀장 검수 스킵] {e}", flush=True)

    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = OUT_DIR / f"run_{stamp}.json"
    payload = {
        "goal": run.goal,
        "started_at": run.started_at,
        "approved": run.approved,
        "final_code": run.final_code,
        "results": [asdict(r) for r in run.results],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # 사람이 읽기 쉬운 md
    md = OUT_DIR / f"run_{stamp}.md"
    lines = [f"# 코딩 조직 실행 — {stamp}", "", f"**목표:** {run.goal}", ""]
    for r in run.results:
        lines += [
            f"## {r.rank} ({r.role})",
            f"- provider: `{r.provider}` · {r.seconds}s · {'OK' if r.ok else 'FAIL'}",
            "",
            r.content or "(empty)",
            "",
        ]
    md.write_text("\n".join(lines), encoding="utf-8")
    run.path = str(md)
    print(f"\n저장: {md}", flush=True)
    return run


def print_roster() -> None:
    print("코딩 조직 로스터")
    for r in RANKS:
        print(f"  {r['level']}. {r['rank']:4} | {r['role']}")
        print(f"       agents: {', '.join(r['agents'][:3])}")


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="팀장→사원 코딩 조직")
    p.add_argument("goal", nargs="*", help="만들 기능/프로그램 설명")
    p.add_argument("--roster", action="store_true", help="조직도만 출력")
    p.add_argument("--fast", action="store_true", help="전 에이전트 레이스(팀장+대리만, 빠름)")
    p.add_argument("--stop-on-fail", action="store_true")
    args = p.parse_args(argv)
    if args.roster:
        print_roster()
        return 0
    goal = " ".join(args.goal).strip()
    if not goal:
        goal = input("목표(만들 코드/기능): ").strip()
    if not goal:
        print("목표가 필요합니다.")
        return 1
    if args.fast:
        from app.fast_agent_hub import fast_build_program, probe_agents

        probe_agents()
        out = fast_build_program(goal)
        print(f"FAST {'OK' if out.get('ok') else 'FAIL'} {out.get('seconds')}s → {out.get('path')}")
        return 0 if out.get("ok") else 1
    run_coding_org(goal, stop_on_fail=args.stop_on_fail)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
