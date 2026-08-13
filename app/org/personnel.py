# -*- coding: utf-8 -*-
"""총괄 인사권 — 어벤져스(S급)만 배치. 어설픈 인력·폴백은 실무 투입 금지.

인사권자: AutoBlog GUI + AgentOrchestra (총괄/팀장)
규칙:
- 사용자에게 묻지 않고 공석 임명
- 약한 엔진(Pollinations·gemma2:2b 단독 등)은 즉시 S급으로 교체
- 모든 파일·프로그램 작업도 동일 기준 (코딩조직 계층 + Self-Heal)
n8n·외부 툴은 채용/배치 권한이 없다.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from app.paths import PROJECT_ROOT

COMMANDER = "AutoBlog GUI + AgentOrchestra"
HR_AUTHORITY = "총괄"
MAX_STAFF = 48
TEAM_CODENAME = "Avengers"
MIN_TIER = "S"  # 실무 최소 등급
PEAK_CONDITION = "peak"  # peak | warm | rest

OUT_DIR = PROJECT_ROOT / "data" / "org"
ROSTER_PATH = OUT_DIR / "roster.json"
HR_LOG_PATH = OUT_DIR / "hr_log.jsonl"

# 실무 투입 금지 — 작업·파일 생성 망치는 약체
WEAK_AGENT_MARKERS: tuple[str, ...] = (
    "pollinations",
    "gemma2:2b",
    "gemma2:2",
    "stock-only",
    "placeholder",
    "todo llm",
)

# 시드 어벤져스 (팀장1 · 부장3 · 과장4 · 대리5 · 사원5 + 핵심 보좌)
SEED_ROSTER: List[Dict[str, str]] = [
    {
        "id": "chief",
        "rank": "팀장",
        "title": "총괄",
        "agent": "GUI + AgentOrchestra · Fable",
        "role": "목표·승인·회로차단·인사권 · 어벤져스 컨디션",
        "tier": "S",
        "codename": "Nick Fury",
    },
    {
        "id": "bu_content",
        "rank": "부장1",
        "title": "콘텐츠",
        "agent": "qwen3:8b · copywriter · korean_text",
        "role": "Truth Table · 7:2:1 · 교정(heal_title/proofread)",
        "tier": "S",
        "codename": "Vision",
    },
    {
        "id": "bu_growth",
        "rank": "부장2",
        "title": "성장",
        "agent": "login2 Playwright · seichu",
        "role": "발행 N1→N2→N3→티스토리 · 서이추",
        "tier": "S",
        "codename": "Captain America",
    },
    {
        "id": "bu_sales",
        "rank": "부장3",
        "title": "영업",
        "agent": "SalesFloor · product_links",
        "role": "하루 5건 · 스토어·첫댓글·쇼츠",
        "tier": "S",
        "codename": "Iron Man",
    },
    {
        "id": "bu_code",
        "rank": "부장",
        "title": "코딩조직",
        "agent": "coding_org · deepseek-r1:8b",
        "role": "팀장→부장→과장→대리→사원 순 · 파일 생성 게이트",
        "tier": "S",
        "codename": "Doctor Strange",
    },
    {
        "id": "kw_seo",
        "rank": "과장",
        "title": "SEO",
        "agent": "deep_research · intent · cross_platform_seo",
        "role": "검색의도·제목·네이버 SEO 심화",
        "tier": "S",
        "codename": "Shuri",
    },
    {
        "id": "kw_image",
        "rank": "과장",
        "title": "이미지",
        "agent": "ComfyUI · hyperreal_images (FREE_ONLY)",
        "role": "실사 T2I · 폴더 폴백 · 유료 SaaS 금지 시 로컬",
        "tier": "S",
        "codename": "Wanda",
    },
    {
        "id": "kw_quality",
        "rank": "과장",
        "title": "품질",
        "agent": "quality_guard + Self-Heal",
        "role": "1500자·금지어·실패 자동복구 · 묻지 않음",
        "tier": "S",
        "codename": "Vision Shield",
    },
    {
        "id": "kw_video",
        "rank": "과장",
        "title": "숏폼영상",
        "agent": "one_click video · Pixverse MCP · motion_video",
        "role": "콘티→샷→영상 · Ad Maker 프롬프트 환류",
        "tier": "S",
        "codename": "Quicksilver",
    },
    {
        "id": "da_n1",
        "rank": "대리",
        "title": "NAVER1",
        "agent": "login2 Playwright",
        "role": "네이버1 글쓰기",
        "tier": "S",
        "codename": "Falcon",
    },
    {
        "id": "da_n2",
        "rank": "대리",
        "title": "NAVER2",
        "agent": "login2 Playwright",
        "role": "네이버2 글쓰기",
        "tier": "S",
        "codename": "Winter Soldier",
    },
    {
        "id": "da_n3",
        "rank": "대리",
        "title": "NAVER3",
        "agent": "login2 Playwright",
        "role": "네이버3 글쓰기",
        "tier": "S",
        "codename": "Hawkeye",
    },
    {
        "id": "da_tistory",
        "rank": "대리",
        "title": "티스토리",
        "agent": "tistory session + sitemap ping",
        "role": "티스토리 글쓰기·색인",
        "tier": "S",
        "codename": "Ant-Man",
    },
    {
        "id": "da_coder",
        "rank": "대리",
        "title": "핵심코딩",
        "agent": "hermes-qwen-coder · qwen3:8b",
        "role": "핵심 기능 구현 · 모듈 계약 준수",
        "tier": "S",
        "codename": "Spider-Man",
    },
    {
        "id": "sa_qwen",
        "rank": "사원",
        "title": "원고엔진",
        "agent": "qwen3:8b",
        "role": "한국어 본문 1순위 (약체 폴백 단독 투입 금지)",
        "tier": "S",
        "codename": "Ms. Marvel",
    },
    {
        "id": "sa_hermes",
        "rank": "사원",
        "title": "Hermes",
        "agent": "hermes3 · hermes-qwen-coder",
        "role": "로컬 작성·코딩·검수 보좌",
        "tier": "S",
        "codename": "Star-Lord",
    },
    {
        "id": "sa_deepseek",
        "rank": "사원",
        "title": "DeepSeek",
        "agent": "deepseek-r1:8b",
        "role": "추론·검증·아키텍처 리스크",
        "tier": "S",
        "codename": "Bruce Banner",
    },
    {
        "id": "sa_pw",
        "rank": "사원",
        "title": "Playwright",
        "agent": "login2",
        "role": "브라우저 글쓰기·셀프힐 재시도",
        "tier": "S",
        "codename": "War Machine",
    },
    {
        "id": "sa_heart",
        "rank": "사원",
        "title": "공감",
        "agent": "seichu heart",
        "role": "서이추 하트",
        "tier": "S",
        "codename": "Mantis",
    },
    {
        "id": "sa_reply",
        "rank": "사원",
        "title": "답글",
        "agent": "seichu reply · hermes3",
        "role": "맥락 답글",
        "tier": "S",
        "codename": "Nebula",
    },
]

# 조건부 충원 풀 (항상 S급)
TALENT_POOL: List[Dict[str, str]] = [
    {
        "id": "kw_research",
        "rank": "과장",
        "title": "리서치",
        "agent": "NotebookLM + 클리퍼 :8791",
        "role": "유튜브·웹본문 수집 → 원고 주입",
        "need": "notebooklm",
        "tier": "S",
        "codename": "Jarvis Intel",
    },
    {
        "id": "sa_clipper",
        "rank": "사원",
        "title": "웹클리퍼",
        "agent": "ainolja_nlm_clipper",
        "role": "Alt+클릭 유튜브·페이지 텍스트",
        "need": "notebooklm",
        "tier": "S",
        "codename": "Cloak",
    },
    {
        "id": "sa_glm",
        "rank": "사원",
        "title": "GLM 카피",
        "agent": "openrouter glm-5.2",
        "role": "원격 한국어 원고·콘티 (키 있을 때만)",
        "need": "glm",
        "tier": "S",
        "codename": "Vision Remote",
    },
    {
        "id": "kw_comfy",
        "rank": "과장",
        "title": "ComfyUI",
        "agent": "comfyui_bridge :8188",
        "role": "Dev Mode T2I · 실사",
        "need": "comfy",
        "tier": "S",
        "codename": "Wanda Forge",
    },
    {
        "id": "sa_youtube",
        "rank": "사원",
        "title": "YouTube 환류",
        "agent": "youtube_url_store",
        "role": "쇼츠 URL → 다음 글 자동 부착",
        "need": "youtube",
        "tier": "S",
        "codename": "Echo",
    },
    {
        "id": "da_blogger",
        "rank": "대리",
        "title": "Blogger",
        "agent": "blogger draft",
        "role": "구글 블로거 카드 발행",
        "need": "blogger",
        "tier": "S",
        "codename": "Moon Knight",
    },
    {
        "id": "sa_closer",
        "rank": "사원",
        "title": "클로저",
        "agent": "sales.quota",
        "role": "하루 5건 미달 시 슬롯 밀어넣기",
        "need": "sales_gap",
        "tier": "S",
        "codename": "Rocket",
    },
    {
        "id": "sa_night",
        "rank": "사원",
        "title": "야간당직",
        "agent": "one_click_pipeline",
        "role": "심야 25카드·회로차단 감시",
        "need": "overnight",
        "tier": "S",
        "codename": "Night Nurse",
    },
    {
        "id": "sa_fable",
        "rank": "사원",
        "title": "Fable 보좌",
        "agent": "fable.ps1",
        "role": "팀장 설계·검수 보좌 · 토큰 절약",
        "need": "fable",
        "tier": "S",
        "codename": "FRIDAY",
    },
    {
        "id": "kw_motion",
        "rank": "과장",
        "title": "모션영상",
        "agent": "motion_video_bridge · Remotion",
        "role": "TTS→STT→Remotion 쇼츠",
        "need": "motion",
        "tier": "S",
        "codename": "Vision Motion",
    },
    {
        "id": "kw_pixverse",
        "rank": "과장",
        "title": "Pixverse MCP",
        "agent": "uvx pixverse-mcp · Claude Desktop",
        "role": "Ad Maker 프롬프트 → 숏폼 영상",
        "need": "pixverse",
        "tier": "S",
        "codename": "Quicksilver MCP",
    },
]


def _now() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _print(msg: str) -> None:
    try:
        print(msg, flush=True)
    except Exception:
        pass


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def _seed_by_id() -> Dict[str, Dict[str, str]]:
    return {r["id"]: dict(r) for r in SEED_ROSTER}


def _is_weak_agent(agent: str) -> bool:
    a = (agent or "").strip().lower()
    return any(m in a for m in WEAK_AGENT_MARKERS)


def _normalize_row(row: Dict[str, Any], *, reason: str = "") -> Dict[str, Any]:
    seed = _seed_by_id().get(str(row.get("id") or ""), {})
    agent = str(row.get("agent") or seed.get("agent") or "").strip()
    if _is_weak_agent(agent) and seed.get("agent"):
        agent = seed["agent"]
        reason = reason or "약체→S급 교체"
    tier = str(row.get("tier") or seed.get("tier") or "S").upper()
    if tier != "S" and seed:
        tier = "S"
    return {
        "id": str(row.get("id") or seed.get("id") or "").strip(),
        "rank": str(row.get("rank") or seed.get("rank") or "").strip(),
        "title": str(row.get("title") or seed.get("title") or "").strip(),
        "agent": agent,
        "role": str(row.get("role") or seed.get("role") or "").strip(),
        "tier": tier or "S",
        "codename": str(row.get("codename") or seed.get("codename") or "").strip(),
        "condition": PEAK_CONDITION,
        "appointed_by": str(row.get("appointed_by") or HR_AUTHORITY),
        "appointed_at": str(row.get("appointed_at") or _now()),
        "reason": (reason or str(row.get("reason") or ""))[:200],
    }


def _load() -> Dict[str, Any]:
    if ROSTER_PATH.is_file():
        try:
            data = json.loads(ROSTER_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("staff"), list):
                return data
        except Exception:
            pass
    return {
        "commander": COMMANDER,
        "hr_authority": HR_AUTHORITY,
        "team": TEAM_CODENAME,
        "ask_user": False,
        "policy": "avengers_s_only",
        "staff": [_normalize_row(dict(r), reason="시드") for r in SEED_ROSTER],
        "updated": "",
    }


def _save(data: Dict[str, Any]) -> None:
    data["commander"] = COMMANDER
    data["hr_authority"] = HR_AUTHORITY
    data["team"] = TEAM_CODENAME
    data["ask_user"] = False
    data["policy"] = "avengers_s_only"
    data["min_tier"] = MIN_TIER
    data["updated"] = _now()
    _atomic_write(ROSTER_PATH, data)


def _append_log(event: Dict[str, Any]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    line = json.dumps(event, ensure_ascii=False)
    with HR_LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def roster() -> List[Dict[str, Any]]:
    staff = _load().get("staff") or []
    return [dict(x) for x in staff if isinstance(x, dict)]


def _ids() -> Set[str]:
    return {str(s.get("id") or "") for s in roster()}


def hire(
    staff_id: str,
    rank: str,
    title: str,
    agent: str,
    role: str,
    *,
    reason: str = "",
    appointed_by: str = HR_AUTHORITY,
    tier: str = "S",
    codename: str = "",
) -> Dict[str, Any]:
    """총괄 임명. 사용자에게 묻지 않는다. 약체는 거부하고 S급만 받는다."""
    sid = (staff_id or "").strip()
    if not sid:
        return {"ok": False, "error": "id 없음"}
    if _is_weak_agent(agent):
        seed = _seed_by_id().get(sid)
        if seed:
            agent = seed["agent"]
            reason = (reason or "") + " | 약체거부→시드S급"
        else:
            return {"ok": False, "error": f"약체 에이전트 거부: {agent}"}
    data = _load()
    staff = [s for s in (data.get("staff") or []) if isinstance(s, dict)]
    if len(staff) >= MAX_STAFF and sid not in {str(s.get("id") or "") for s in staff}:
        return {"ok": False, "error": f"정원 {MAX_STAFF} 초과"}
    existing = next((s for s in staff if str(s.get("id") or "") == sid), None)
    row = _normalize_row(
        {
            "id": sid,
            "rank": rank,
            "title": title,
            "agent": agent,
            "role": role,
            "tier": tier or "S",
            "codename": codename,
            "appointed_by": appointed_by,
            "appointed_at": _now(),
            "reason": reason,
        },
        reason=reason,
    )
    if existing:
        existing.update(row)
        action = "재배치"
    else:
        staff.append(row)
        action = "임명"
    data["staff"] = staff
    _save(data)
    event = {"at": _now(), "action": action, "by": appointed_by, **row}
    _append_log(event)
    _print(
        f"[총괄·인사·{TEAM_CODENAME}] {action} {row['rank']} {row['title']} "
        f"[{row.get('codename') or '-'}] ← {row['agent']} ({reason or '공석 충원'})"
    )
    return {"ok": True, "action": action, "staff": row}


# 실패 증상 → 책임자 (1회 뻑 = 해고 후 S급 재임명)
FAILURE_CULPRIT: Dict[str, str] = {
    "editor": "sa_pw",
    "publish": "sa_pw",
    "write": "sa_pw",
    "chrome": "sa_pw",
    "ollama": "sa_qwen",
    "ollama_timeout": "sa_qwen",
    "offline": "sa_qwen",
    "image": "kw_image",
    "429": "kw_image",
    "motion": "kw_video",
    "video": "kw_video",
    "seo": "kw_seo",
    "code": "da_coder",
    "error_code": "da_coder",
    "sales": "bu_sales",
}


def fire(staff_id: str, *, reason: str = "실무 실패 1회") -> Dict[str, Any]:
    """총괄 해고. 묻지 않음. 시드면 즉시 S급 재임명."""
    sid = (staff_id or "").strip()
    if not sid or sid == "chief":
        return {"ok": False, "error": "총괄은 해고 불가"}
    data = _load()
    staff = [s for s in (data.get("staff") or []) if isinstance(s, dict)]
    victim = next((s for s in staff if str(s.get("id") or "") == sid), None)
    if not victim:
        return {"ok": False, "error": "명단 없음", "id": sid}
    staff = [s for s in staff if str(s.get("id") or "") != sid]
    data["staff"] = staff
    _save(data)
    event = {
        "at": _now(),
        "action": "해고",
        "by": HR_AUTHORITY,
        "id": sid,
        "rank": victim.get("rank"),
        "title": victim.get("title"),
        "agent": victim.get("agent"),
        "reason": (reason or "")[:200],
    }
    _append_log(event)
    _print(
        f"[총괄·인사·{TEAM_CODENAME}] 해고 {victim.get('rank')} {victim.get('title')} "
        f"← {victim.get('agent')} ({reason})"
    )
    # 시드 자리는 공석 금지 — 즉시 재임명
    seed = _seed_by_id().get(sid)
    rehired = None
    if seed:
        res = hire(
            sid,
            seed["rank"],
            seed["title"],
            seed["agent"],
            seed["role"],
            reason=f"해고 후 S급 재임명: {reason}",
            tier=seed.get("tier", "S"),
            codename=seed.get("codename", ""),
        )
        rehired = res.get("staff")
    else:
        # 재능풀에서 동일 id 있으면 재임명
        cand = next((c for c in TALENT_POOL if c["id"] == sid), None)
        if cand:
            res = hire(
                sid,
                cand["rank"],
                cand["title"],
                cand["agent"],
                cand["role"],
                reason=f"해고 후 S급 재임명: {reason}",
                tier=cand.get("tier", "S"),
                codename=cand.get("codename", ""),
            )
            rehired = res.get("staff")
    return {"ok": True, "fired": victim, "rehired": rehired}


def fire_on_failure(symptom: str = "", error: str = "") -> Dict[str, Any]:
    """뻑 나면 해고. Self-Heal과 함께 호출."""
    key = (symptom or "").strip().lower()
    err = (error or "").lower()
    sid = FAILURE_CULPRIT.get(key)
    if not sid:
        if any(k in err for k in ("글쓰기", "에디터", "발행", "login2", "playwright")):
            sid = "sa_pw"
        elif any(k in err for k in ("ollama", "timeout", "offline", "qwen")):
            sid = "sa_qwen"
        elif any(k in err for k in ("image", "comfy", "429", "nano")):
            sid = "kw_image"
        elif any(k in err for k in ("traceback", "syntaxerror", "attributeerror")):
            sid = "da_coder"
        else:
            sid = "kw_quality"  # 품질 과장이 최종 책임
    reason = f"실패1회[{key or 'runtime'}] {(error or '')[:120]}"
    return fire(sid, reason=reason)


def detect_gaps() -> List[Dict[str, str]]:
    """지금 필요한데 명단에 없는 자리."""
    have = _ids()
    needs: List[str] = []

    ext = PROJECT_ROOT / "extensions" / "ainolja_nlm_clipper" / "manifest.json"
    nlm_mod = PROJECT_ROOT / "app" / "research" / "notebooklm.py"
    if ext.is_file() or nlm_mod.is_file():
        needs.append("notebooklm")

    key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    if key.startswith("sk-or-") and len(key) > 20:
        needs.append("glm")
    else:
        envp = PROJECT_ROOT / ".env"
        if envp.is_file():
            try:
                txt = envp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                txt = ""
            if "OPENROUTER_API_KEY" in txt and "sk-or-" in txt:
                needs.append("glm")

    comfy_mod = PROJECT_ROOT / "app" / "media" / "comfyui_bridge.py"
    if comfy_mod.is_file():
        needs.append("comfy")

    yt = PROJECT_ROOT / "app" / "media" / "youtube_url_store.py"
    if yt.is_file():
        needs.append("youtube")

    needs.append("blogger")

    try:
        from app.sales.quota import remaining

        if int(remaining() or 0) > 0:
            needs.append("sales_gap")
    except Exception:
        needs.append("sales_gap")

    auto = (os.getenv("AUTO_START_ONE_CLICK") or "").strip().lower()
    hour = int(time.strftime("%H"))
    if auto in ("1", "true", "yes", "on") or hour < 7 or hour >= 22:
        needs.append("overnight")

    fable = Path.home() / ".claude" / "fable"
    if fable.exists():
        needs.append("fable")

    motion = PROJECT_ROOT / "app" / "motion_video_bridge.py"
    if motion.is_file():
        needs.append("motion")

    pix = PROJECT_ROOT / "scripts" / "install_pixverse_mcp.ps1"
    if pix.is_file() or (os.getenv("PIXVERSE_API_KEY") or "").strip():
        needs.append("pixverse")

    need_set = set(needs)
    out: List[Dict[str, str]] = []
    for cand in TALENT_POOL:
        if cand["id"] in have:
            continue
        if cand.get("need") in need_set:
            out.append(dict(cand))
    return out


def maintain_peak_condition(context: str = "") -> Dict[str, Any]:
    """약체 교체 · 시드 S급 동기화 · 전 인원 peak 컨디션."""
    data = _load()
    staff_in = [s for s in (data.get("staff") or []) if isinstance(s, dict)]
    by_id = {str(s.get("id") or ""): s for s in staff_in}
    upgraded: List[str] = []
    for seed in SEED_ROSTER:
        sid = seed["id"]
        cur = by_id.get(sid)
        needs = (
            not cur
            or _is_weak_agent(str(cur.get("agent") or ""))
            or str(cur.get("tier") or "").upper() != "S"
            or str(cur.get("agent") or "") != seed["agent"]
            or str(cur.get("condition") or "") != PEAK_CONDITION
            or not str(cur.get("codename") or "")
        )
        if needs:
            hire(
                sid,
                seed["rank"],
                seed["title"],
                seed["agent"],
                seed["role"],
                reason=f"{context or 'peak'}: 어벤져스 동기화",
                tier=seed.get("tier", "S"),
                codename=seed.get("codename", ""),
            )
            upgraded.append(sid)
            by_id[sid] = seed

    data = _load()
    kept: List[Dict[str, Any]] = []
    benched: List[str] = []
    for s in data.get("staff") or []:
        if not isinstance(s, dict):
            continue
        if _is_weak_agent(str(s.get("agent") or "")):
            benched.append(str(s.get("id") or ""))
            _append_log(
                {
                    "at": _now(),
                    "action": "벤치아웃",
                    "by": HR_AUTHORITY,
                    "id": s.get("id"),
                    "agent": s.get("agent"),
                    "reason": "약체·어설픈 직언 방지",
                }
            )
            continue
        kept.append(_normalize_row(s, reason=str(s.get("reason") or "peak")))
    data["staff"] = kept
    _save(data)
    return {
        "ok": True,
        "upgraded": upgraded,
        "benched": benched,
        "headcount": len(kept),
        "team": TEAM_CODENAME,
        "condition": PEAK_CONDITION,
    }


def ensure_staff(context: str = "") -> Dict[str, Any]:
    """공석 임명 + 어벤져스 peak 유지. 묻지 않는다."""
    peak = maintain_peak_condition(context or "ensure")
    have = _ids()
    hired: List[Dict[str, Any]] = []
    for cand in detect_gaps():
        if cand["id"] in have:
            continue
        res = hire(
            cand["id"],
            cand["rank"],
            cand["title"],
            cand["agent"],
            cand["role"],
            reason=f"{context or '공석'}: {cand.get('need') or 'need'}",
            tier=cand.get("tier", "S"),
            codename=cand.get("codename", ""),
        )
        if res.get("ok"):
            hired.append(res.get("staff") or cand)
            have.add(cand["id"])
    staff = roster()
    return {
        "ok": True,
        "commander": COMMANDER,
        "hr_authority": HR_AUTHORITY,
        "team": TEAM_CODENAME,
        "ask_user": False,
        "policy": "avengers_s_only",
        "context": context,
        "peak": peak,
        "seeded": len(peak.get("upgraded") or []),
        "hired": hired,
        "headcount": len(staff),
        "staff": staff,
    }


def hr_log(limit: int = 20) -> List[Dict[str, Any]]:
    if not HR_LOG_PATH.is_file():
        return []
    try:
        lines = HR_LOG_PATH.read_text(encoding="utf-8").splitlines()
    except Exception:
        return []
    rows: List[Dict[str, Any]] = []
    for line in lines[-max(1, int(limit)) :]:
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def headcount_summary(staff: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """몇 명이 실무 중인지 한눈에."""
    rows = staff if staff is not None else roster()
    by_rank: Dict[str, int] = {}
    peak = 0
    s_tier = 0
    for s in rows:
        r = str(s.get("rank") or "?")
        by_rank[r] = by_rank.get(r, 0) + 1
        if str(s.get("condition") or "") == PEAK_CONDITION:
            peak += 1
        if str(s.get("tier") or "").upper() == "S":
            s_tier += 1
    # 표시용 묶음: 팀장 / 부장 / 과장 / 대리 / 사원
    buckets = {"팀장": 0, "부장": 0, "과장": 0, "대리": 0, "사원": 0, "기타": 0}
    for r, n in by_rank.items():
        if r.startswith("팀장"):
            buckets["팀장"] += n
        elif r.startswith("부장"):
            buckets["부장"] += n
        elif r.startswith("과장"):
            buckets["과장"] += n
        elif r.startswith("대리"):
            buckets["대리"] += n
        elif r.startswith("사원"):
            buckets["사원"] += n
        else:
            buckets["기타"] += n
    total = len(rows)
    return {
        "total": total,
        "working": peak,  # peak = 실무 투입
        "s_tier": s_tier,
        "by_rank": by_rank,
        "buckets": buckets,
        "line": (
            f"실무 {peak}/{total}명 (S급 {s_tier}) · "
            f"팀장 {buckets['팀장']} · 부장 {buckets['부장']} · "
            f"과장 {buckets['과장']} · 대리 {buckets['대리']} · 사원 {buckets['사원']}"
        ),
    }


def org_chart_text() -> str:
    summary = headcount_summary()
    lines = [
        f"인사권: {HR_AUTHORITY} ({COMMANDER})",
        f"팀: {TEAM_CODENAME} · 정책: S급만 · 컨디션: {PEAK_CONDITION}",
        f"★ {summary['line']}",
        "사용자 승인 없이 공석 임명 · 약체 벤치아웃",
        "파일·프로그램 작업도 코딩조직 계층 + Self-Heal 동일 적용",
        "",
    ]
    order = {"팀장": 0, "부장1": 1, "부장2": 2, "부장3": 3, "부장": 4, "과장": 5, "대리": 6, "사원": 7}
    staff = sorted(
        roster(),
        key=lambda s: (order.get(str(s.get("rank") or ""), 9), str(s.get("title") or "")),
    )
    for s in staff:
        cn = s.get("codename") or "-"
        cond = s.get("condition") or PEAK_CONDITION
        lines.append(
            f"- [{s.get('tier') or 'S'}/{cond}] {s.get('rank')} {s.get('title')} "
            f"({cn}) · {s.get('agent')} — {s.get('role')}"
        )
    return "\n".join(lines)


def snapshot() -> Dict[str, Any]:
    data = _load()
    staff = roster()
    summary = headcount_summary(staff)
    return {
        "commander": COMMANDER,
        "hr_authority": HR_AUTHORITY,
        "team": TEAM_CODENAME,
        "ask_user": False,
        "policy": "avengers_s_only",
        "min_tier": MIN_TIER,
        "headcount": summary["total"],
        "working": summary["working"],
        "summary": summary,
        "updated": data.get("updated") or "",
        "staff": staff,
        "recent": hr_log(8),
        "gaps": detect_gaps(),
        "weak_banned": list(WEAK_AGENT_MARKERS),
    }


if __name__ == "__main__":
    import sys

    cmd = (sys.argv[1] if len(sys.argv) > 1 else "ensure").strip().lower()
    if cmd in ("ensure", "hire", "scan", "peak", "avengers"):
        out = ensure_staff(sys.argv[2] if len(sys.argv) > 2 else "cli")
        try:
            print(org_chart_text())
            print(
                f"\n임명 {len(out.get('hired') or [])}명 · 인원 {out.get('headcount')} · "
                f"팀 {TEAM_CODENAME}"
            )
        except UnicodeEncodeError:
            print(json.dumps(out, ensure_ascii=True, indent=2))
    else:
        print(json.dumps(snapshot(), ensure_ascii=False, indent=2))
