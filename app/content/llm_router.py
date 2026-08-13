"""멀티 에이전트 LLM 오케스트라.
Hermes / Qwen3 / Gemma4 / Ollama / Claude(Nghimmo·Anthropic) 등을 연결하고
작업(task)에 맞춰 AI가 에이전트를 고르거나 병렬 레이스한다.
"""
from __future__ import annotations

import os
import time
import json
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Dict, List, Optional, Tuple

from app.config import settings


def _print(msg: str):
    try:
        print(msg, flush=True)
    except Exception:
        pass


# 작업별 선호 에이전트 (왼쪽일수록 우선). 실제 가용 여부 확인 후 필터링.
TASK_PREFERENCES: Dict[str, List[str]] = {
    # Fable5 스택: Qwen3:8b · Hermes · DeepSeek 우선 (blog_auto 멀티에이전트 정렬)
    "blog_copy": [
        "openrouter_glm",
        "ollama:gemma2:2b",
        "ollama:qwen3:8b",
        "ollama:deepseek-r1:8b",
        "ollama:hermes-qwen-coder:latest",
        "gemini",
        "ollama:qwen3.6:latest",
        "claude_nghimmo",
        "kimi_nghimmo",
        "openai",
        "claude_anthropic",
    ],
    # SEO 요약/벤치 분석 — DeepSeek 추론 + Qwen
    "seo": [
        "ollama:qwen3:8b",
        "ollama:deepseek-r1:8b",
        "ollama:hermes-qwen-coder:latest",
        "ollama:gemma2:2b",
        "claude_nghimmo",
        "gemini",
    ],
    # 제목/태그 — 초고속 (깨진 hermes3/gemma4:e2b 제외)
    "title_tags": [
        "ollama:gemma2:2b",
        "ollama:qwen3:8b",
        "ollama:hermes-qwen-coder:latest",
        "claude_nghimmo",
        "gemini",
    ],
    # 검증/팩트체크 — DeepSeek
    "verify": [
        "ollama:deepseek-r1:8b",
        "ollama:qwen3:8b",
        "claude_nghimmo",
        "claude_anthropic",
        "gemini",
        "ollama:qwen3.6:latest",
    ],
    # 코드/셀렉터 — Hermes coder
    "code": [
        "ollama:hermes-qwen-coder:latest",
        "ollama:qwen2.5-coder:7b",
        "ollama:deepseek-coder-v2:latest",
        "ollama:qwen3:8b",
        "claude_nghimmo",
    ],
    # 무조건 빠르게 — 실동작 모델만
    "speed": [
        "ollama:gemma2:2b",
        "ollama:hermes-qwen-coder:latest",
        "ollama:deepseek-r1:1.5b",
        "ollama:qwen3:8b",
        "gemini",
    ],
    "auto": [],
}

TASK_PREFERENCES["auto"] = list(TASK_PREFERENCES["blog_copy"])


class AgentOrchestra:
    """가용 에이전트 탐색 → 작업별 선택 → (옵션) 병렬 레이스."""

    def __init__(self):
        self.active_provider = "idle"
        self.last_error = ""
        self.last_task = ""
        self.failure_counts: Dict[str, int] = {}
        self._ollama_models: Optional[List[str]] = None
        self._ollama_checked_at = 0.0
        self._claude_dead_until = 0.0
        self._ollama_dead_until = 0.0
        self._openai_skip_until = 0.0
        self._kimi_skip_until = 0.0
        self._errors: List[str] = []

    def _agent_ok(self, agent: str) -> bool:
        """레이스/폴백에서 죽은 채널 제외."""
        now = time.time()
        if agent in ("claude_nghimmo", "claude_anthropic") and now < float(self._claude_dead_until or 0):
            return False
        if agent == "openai" and now < float(self._openai_skip_until or 0):
            return False
        if agent == "kimi_nghimmo" and now < float(self._kimi_skip_until or 0):
            return False
        if self.failure_counts.get(agent, 0) >= 2 and agent != "gemini":
            return False
        return True

    def _order_cloud(self, remotes: List[str]) -> List[str]:
        """클라우드 우선순위: Gemini 고정 1순위 (401/제한 채널 배제)."""
        order = ("openrouter_glm", "gemini", "claude_nghimmo", "kimi_nghimmo", "openai", "claude_anthropic")
        alive = [a for a in remotes if self._agent_ok(a)]
        alive.sort(key=lambda a: order.index(a) if a in order else 99)
        return alive

    # ---------- discovery ----------
    def list_ollama_models(self, force: bool = False) -> List[str]:
        now = time.time()
        if not force and self._ollama_models is not None and (now - self._ollama_checked_at) < 60:
            return self._ollama_models
        host = (settings.OLLAMA_HOST or "http://localhost:11434").rstrip("/")
        # 모델 목록이 많으면 1.5s로 타임아웃 → 가용 에이전트 0명 오판 → 글쓰기 실패
        try:
            tag_timeout = float(os.getenv("OLLAMA_TAGS_TIMEOUT") or "12")
        except Exception:
            tag_timeout = 12.0
        tag_timeout = max(3.0, min(tag_timeout, 30.0))
        try:
            res = requests.get(f"{host}/api/tags", timeout=tag_timeout)
            if res.status_code != 200:
                self._ollama_models = []
            else:
                items = (res.json() or {}).get("models") or []
                self._ollama_models = [m.get("name") for m in items if m.get("name")]
        except Exception:
            self._ollama_models = []
        self._ollama_checked_at = now
        return self._ollama_models

    def available_agents(self) -> List[str]:
        agents: List[str] = []
        if (settings.NGHIMMO_API_KEY or "").strip() and not (settings.NGHIMMO_API_KEY or "").startswith("your_"):
            agents.append("claude_nghimmo")
        kimi_key = (getattr(settings, "KIMI_API_KEY", "") or settings.NGHIMMO_API_KEY or "").strip()
        if kimi_key and not kimi_key.startswith("your_"):
            agents.append("kimi_nghimmo")
        token = (
            (settings.ANTHROPIC_AUTH_TOKEN or "").strip()
            or (settings.CLAUDE_API_KEY or "").strip()
            or (settings.ANTHROPIC_API_KEY or "").strip()
        )
        if token and not token.startswith("your_"):
            agents.append("claude_anthropic")
        try:
            from app.gemini_keys import has_gemini_key

            gemini_ok = has_gemini_key()
        except Exception:
            gemini_ok = bool(settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY", "") or os.getenv("GEMINI_API_KEY_2", ""))
        if gemini_ok:
            agents.append("gemini")
        openai_key = os.getenv("OPENAI_API_KEY", "")
        if openai_key and openai_key != "your_openai_api_key_here":
            agents.append("openai")
        for name in self.list_ollama_models():
            agents.append(f"ollama:{name}")
        return agents

    def choose_agents(self, task: str = "auto", max_n: int = 4) -> List[str]:
        """AI 정책(작업 선호도)으로 쓸 에이전트 목록을 고른다."""
        task = (task or "auto").strip().lower()
        prefs = TASK_PREFERENCES.get(task) or TASK_PREFERENCES["auto"]
        available = set(self.available_agents())
        allow_heavy = getattr(settings, "AGENT_ALLOW_HEAVY", False)
        heavy_markers = ("31b", "20b", "qwen3.6", "gpt-oss")
        chosen: List[str] = []

        def _ok(a: str) -> bool:
            if allow_heavy:
                return True
            low = a.lower()
            return not any(h in low for h in heavy_markers)

        # 1) 선호 목록 중 가용한 것
        for a in prefs:
            if not _ok(a):
                continue
            if a in available and a not in chosen:
                chosen.append(a)
            if a.startswith("ollama:"):
                want = a.split(":", 1)[1]
                for av in available:
                    if not _ok(av):
                        continue
                    if av.startswith("ollama:") and want in av.split(":", 1)[1]:
                        if av not in chosen:
                            chosen.append(av)

        # 2) 부족하면 로컬 ollama 가벼운 모델 우선
        if len(chosen) < max_n:
            light_first = sorted(
                [a for a in available if a.startswith("ollama:") and _ok(a)],
                key=lambda x: (
                    0 if any(k in x for k in ("2b", "1.5b", "4b", "e2b", "8b")) else 1,
                    len(x),
                ),
            )
            for a in light_first:
                if a not in chosen:
                    chosen.append(a)
                if len(chosen) >= max_n:
                    break

        for a in ("claude_nghimmo", "claude_anthropic", "gemini", "openai", "kimi_nghimmo"):
            if a in available and a not in chosen:
                chosen.append(a)

        # 최근 연속 실패 에이전트는 뒤로
        chosen.sort(key=lambda a: self.failure_counts.get(a, 0))

        # 원격이 max_n 잘림으로 빠지지 않게 보장
        remotes = [a for a in chosen if not a.startswith("ollama:")]
        locals_ = [a for a in chosen if a.startswith("ollama:")]
        local_first = (os.getenv("LOCAL_IF_GOOD") or "").strip().lower() in (
            "1",
            "true",
            "yes",
        ) or bool(getattr(settings, "AGENT_FAST_LOCAL", True))
        if remotes and local_first:
            merged = locals_ + remotes
            return merged[: max(max_n, len(locals_) + min(2, len(remotes)))]
        if remotes:
            merged = remotes + locals_
            return merged[: max(max_n, len(remotes) + min(3, len(locals_)))]
        return chosen[:max_n]

    def _race_pool(self, agents: List[str], race_n: int) -> List[str]:
        """레이스: Qwen3:8b·DeepSeek 우선 (깨진 hermes3/gemma4:e2b 후순위)."""
        remotes = [a for a in agents if not a.startswith("ollama:")]
        locals_ = [a for a in agents if a.startswith("ollama:")]
        remotes = [a for a in remotes if self.failure_counts.get(a, 0) < 2]
        local_first = (
            "gemma2:2b",
            "qwen3:8b",
            "deepseek-r1:8b",
            "hermes-qwen",
            "qwen3.6",
        )
        demote = ("hermes3", "gemma4:e2b", "qwen3:4b")

        def _local_rank(a: str) -> int:
            for i, k in enumerate(demote):
                if k in a:
                    return 90 + i
            for i, k in enumerate(local_first):
                if k in a:
                    return i
            return 80

        locals_ = sorted(locals_, key=_local_rank)
        pool: List[str] = []
        for a in locals_[: max(2, race_n - 1)]:
            if a not in pool:
                pool.append(a)
        if remotes:
            if remotes[0] not in pool:
                pool.append(remotes[0])
        for a in locals_ + remotes + agents:
            if a not in pool:
                pool.append(a)
            if len(pool) >= race_n:
                break
        return pool[:race_n]

    def _note_err(self, msg: str):
        self.last_error = msg
        self._errors.append(msg)
        if len(self._errors) > 8:
            self._errors = self._errors[-8:]

    def clear_ollama_cooldown(self, keep_cloud_prefer: bool = False):
        """Self-Heal / 재시작 후 로컬 재시도 허용."""
        self._ollama_dead_until = 0.0
        self._ollama_models = None
        self._ollama_checked_at = 0.0
        # 실패 카운트 완화 (로컬만)
        for k in list(self.failure_counts.keys()):
            if k.startswith("ollama:"):
                self.failure_counts[k] = max(0, self.failure_counts[k] - 2)
        # .env 에 AGENT_PREFER_CLOUD=1 이면 Self-Heal이 지우지 않음
        env_pref = (os.getenv("AGENT_PREFER_CLOUD") or "").strip().lower()
        persist = env_pref in ("1", "true", "yes")
        if not keep_cloud_prefer and not persist:
            os.environ.pop("AGENT_PREFER_CLOUD", None)
        elif persist:
            os.environ["AGENT_PREFER_CLOUD"] = "1"
        _print("[AgentOrchestra] Ollama 쿨다운 해제 (Self-Heal)")

    def _prefer_cloud(self) -> bool:
        return (os.getenv("AGENT_PREFER_CLOUD") or "").strip() in ("1", "true", "True", "yes")

    def _trigger_heal(self, symptom: str, detail: str = ""):
        try:
            from app.self_heal_agent import heal_for_symptom
            heal_for_symptom(symptom, detail or self.last_error)
        except Exception:
            pass

    def _strip_think(self, text: str) -> str:
        import re

        t = (text or "").strip()
        if not t:
            return ""
        t = re.sub(r"<think>[\s\S]*?</think>", "", t, flags=re.I).strip()
        t = re.sub(r"<thinking>[\s\S]*?</thinking>", "", t, flags=re.I).strip()
        return t

    # ---------- public API ----------
    def generate_text(self, prompt: str, task: str = "auto", min_chars: int = 80) -> str:
        """작업에 맞는 에이전트로 생성. AGENT_RACE=1 이면 병렬 레이스."""
        text = self._generate_once(prompt, task=task, min_chars=min_chars)
        # offline/단문이면 Self-Heal 후 원격 우선 1회 재시도 (라이브 키가 있을 때만)
        if self.active_provider == "offline" or len((text or "").strip()) < min(min_chars, 200):
            try:
                from app.gemini_keys import live_gemini_keys

                has_live = bool(live_gemini_keys())
            except Exception:
                has_live = False
            if not has_live:
                _print("[AgentOrchestra] 원격 키 없음/쿨다운 — 클라우드 재시도 생략")
                if text and len((text or "").strip()) >= 80:
                    return text
                return text or self._offline(prompt)
            _print("[AgentOrchestra] 품질 미달 → Self-Heal 후 원격 재시도")
            self._trigger_heal("offline", self.last_error or "short_or_offline")
            os.environ["AGENT_PREFER_CLOUD"] = "1"
            self.clear_ollama_cooldown(keep_cloud_prefer=True)
            text2 = self._generate_once(prompt, task=task, min_chars=min_chars, force_cloud=True)
            if text2 and len(text2.strip()) >= min(min_chars, 80) and self.active_provider != "offline":
                return text2
            if text2 and len(text2.strip()) > len((text or "").strip()):
                return text2
        return text

    def _generate_once(
        self,
        prompt: str,
        task: str = "auto",
        min_chars: int = 80,
        force_cloud: bool = False,
    ) -> str:
        """작업에 맞는 에이전트로 생성. AGENT_RACE=1 이면 병렬 레이스."""
        self.last_task = task or "auto"
        self._errors = []
        race = getattr(settings, "AGENT_RACE", True)
        race_n = int(getattr(settings, "AGENT_RACE_COUNT", 2) or 2)
        # LOCAL_IF_GOOD: 노트북(로컬) LLM이 잘 쓰면 우선 사용. 아니면 클라우드.
        # AGENT_PREFER_CLOUD=1 이어도 blog_copy 는 로컬 1회 기회 후 품질 판정(카피 쪽).
        has_cloud = bool(
            (settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY_2") or "").strip()
            or (os.getenv("OPENAI_API_KEY") or "").strip()
            or (os.getenv("NGHIMMO_API_KEY") or "").strip()
        )
        local_if_good = (os.getenv("LOCAL_IF_GOOD") or "1").strip().lower() in ("1", "true", "yes")
        if (
            has_cloud
            and self.last_task in ("blog_copy", "auto", "seo")
            and not force_cloud
            and not local_if_good
        ):
            os.environ["AGENT_PREFER_CLOUD"] = "1"
        fast_local = getattr(settings, "AGENT_FAST_LOCAL", True) or getattr(settings, "FAST_MODE", True)
        prefer_cloud = force_cloud or self._prefer_cloud() or (time.time() < self._ollama_dead_until)
        # blog_copy + LOCAL_IF_GOOD: 클라우드 강제 해제 → 로컬 먼저
        if local_if_good and self.last_task in ("blog_copy", "auto", "seo") and not force_cloud:
            if time.time() >= self._ollama_dead_until:
                prefer_cloud = False
                fast_local = True
                _print("[AgentOrchestra] LOCAL_IF_GOOD — 노트북 LLM(Ollama) 우선, 품질 좋으면 채택")
        if prefer_cloud:
            fast_local = False
        agents = self.choose_agents(self.last_task, max_n=max(8, race_n))
        agents = sorted(agents, key=lambda a: self.failure_counts.get(a, 0))

        # Ollama가 먹통이면 로컬 스킵 → 원격/오프라인 (대기 폭주 방지)
        if time.time() < self._ollama_dead_until or prefer_cloud:
            if time.time() < self._ollama_dead_until:
                _print("[AgentOrchestra] Ollama 과부하 쿨다운 — 로컬 스킵, 원격 우선")
            elif prefer_cloud:
                _print("[AgentOrchestra] AGENT_PREFER_CLOUD — 원격(Gemini/OpenAI) 우선")
            remotes = [a for a in agents if not a.startswith("ollama:")]
            locals_ = [a for a in agents if a.startswith("ollama:")]
            # 쿨다운 중엔 원격만; prefer_cloud이면 원격 앞 + 로컬 뒤
            if time.time() < self._ollama_dead_until:
                agents = remotes
            else:
                agents = remotes + locals_

        if fast_local and not prefer_cloud and task in ("blog_copy", "auto", "speed", "seo", "title_tags"):
            locals_only = [a for a in agents if a.startswith("ollama:")]
            # blog_copy/seo: Qwen3:8b·Hermes·DeepSeek 선호 순서 유지 (tiny만 앞에 두면 품질↓)
            if task in ("blog_copy", "auto", "seo"):
                preferred = [
                    a
                    for a in locals_only
                    if any(
                        x in a
                        for x in (
                            "gemma2:2b",
                            "qwen3:8b",
                            "deepseek-r1:8b",
                            "hermes-qwen",
                            "qwen3.6",
                        )
                    )
                ]
                # 깨진/빈응답 빈번 모델은 맨 뒤
                demote = [a for a in locals_only if any(x in a for x in ("hermes3", "gemma4:e2b", "qwen3:4b"))]
                rest = [a for a in locals_only if a not in preferred and a not in demote]
                locals_only = (preferred + rest + demote)[:5]
            else:
                tiny = [
                    a
                    for a in locals_only
                    if any(x in a for x in ("gemma2:2b", "1.5b", "hermes-qwen", "8b"))
                    and "hermes3" not in a
                    and "gemma4:e2b" not in a
                ]
                mid = [a for a in locals_only if a not in tiny]
                locals_only = (tiny + mid)[:4]
            if locals_only:
                agents = locals_only + [a for a in agents if not a.startswith("ollama:")]
                _print("[AgentOrchestra] FAST_LOCAL: Qwen3:8b + DeepSeek + Hermes-coder 우선")

        if time.time() < self._claude_dead_until:
            agents = [a for a in agents if a not in ("claude_anthropic", "claude_nghimmo")]

        # 죽은 채널(401/pricing/연속실패) 제거 — race에 올리지 않음
        agents = [a for a in agents if self._agent_ok(a)]
        if not agents:
            # gemini만이라도
            g = [a for a in self.choose_agents(self.last_task, max_n=8) if a == "gemini"]
            agents = g

        if not agents:
            self.active_provider = "offline"
            self._note_err("가용 에이전트 없음 (Ollama 과부하 + 원격 키 없음/제한)")
            _print(f"[AgentOrchestra] {self.last_error} → Self-Heal 시도")
            self._trigger_heal("ollama_timeout", self.last_error)
            # heal 후 원격 재탐색
            agents = [a for a in self.choose_agents(self.last_task, max_n=8) if not a.startswith("ollama:") and self._agent_ok(a)]
            if not agents:
                _print("[AgentOrchestra] 원격도 없음 → 오프라인 폴백")
                return self._offline(prompt)

        race_cap = min(max(2, race_n), 6) if (os.getenv("FAST_AGENTS") or "1").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        ) else min(race_n, 2)
        race_agents = self._race_pool(agents, race_cap)
        # 클라우드 키가 있으면 blog_copy 레이스에 원격을 반드시 포함 (로컬만 90초 대기 금지)
        has_cloud = bool(
            (settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY_2") or "").strip()
            or (os.getenv("OPENAI_API_KEY") or "").strip()
            or (os.getenv("NGHIMMO_API_KEY") or "").strip()
        )
        if fast_local and not prefer_cloud:
            if has_cloud and self.last_task in ("blog_copy", "auto", "seo"):
                remotes = self._order_cloud(
                    [a for a in agents if a in ("gemini", "openai", "claude_nghimmo", "claude_anthropic", "kimi_nghimmo")]
                )
                # 로컬 3개 동시 레이스 → Ollama 전원 타임아웃. 로컬 1 + 원격 1만.
                locals_r = [a for a in race_agents if a.startswith("ollama:")][:1]
                if not locals_r:
                    locals_r = [a for a in agents if a.startswith("ollama:") and self._agent_ok(a)][:1]
                race_agents = (locals_r + remotes[:1])[:2] or race_agents[:1]
                _print("[AgentOrchestra] blog_copy 레이스: 로컬1 + Gemini/OpenAI1 (과부하 방지)")
            else:
                race_agents = [a for a in race_agents if a.startswith("ollama:")][:2] or race_agents[:1]
        elif prefer_cloud:
            # Gemini 우선 race — 죽은 openai/claude/kimi 제외
            remotes = self._order_cloud([a for a in agents if not a.startswith("ollama:")])
            race_agents = remotes[: max(1, min(race_n, 4))] or race_agents[:1]
            if len(race_agents) == 1 and race_agents[0] == "gemini":
                # 단독 gemini면 race 생략하고 바로 호출 (불필요 탈락 로그 방지)
                race = False
        race_agents = [a for a in race_agents if self._agent_ok(a)]
        _print(f"[AgentOrchestra] task={self.last_task} | race={race_agents} | fallback={agents[:4]}")

        if race and len(race_agents) > 1:
            text = self._race(prompt, race_agents, min_chars=min_chars)
            if text:
                return text

        local_fail = 0
        for agent in agents:
            # 로컬 우선 모드에서만 원격을 1차 루프에서 스킵 (클라우드 우선 시 스킵 금지)
            if (
                fast_local
                and not prefer_cloud
                and not agent.startswith("ollama:")
                and any(a.startswith("ollama:") for a in agents)
            ):
                continue
            # 로컬 1회만 실패해도 즉시 원격으로 (크롬 발행 전 대기 폭주 방지)
            if agent.startswith("ollama:") and local_fail >= 1:
                _print("[AgentOrchestra] Ollama 1회 실패 → 나머지 로컬 스킵, 원격 전환")
                os.environ["AGENT_PREFER_CLOUD"] = "1"
                prefer_cloud = True
                break
            text = self._call_agent(agent, prompt)
            text = self._strip_think(text)
            if text and len(text.strip()) >= min(min_chars, 40):
                self.active_provider = agent
                _print(f"[AgentOrchestra] ✅ 순차 채택 {agent} ({len(text)}자)")
                return text.strip()
            if agent.startswith("ollama:"):
                local_fail += 1
                # 타임아웃이면 쿨다운 + 즉시 원격
                if "타임아웃" in (self.last_error or "") or "timeout" in (self.last_error or "").lower():
                    os.environ["AGENT_PREFER_CLOUD"] = "1"
                    prefer_cloud = True
                    _print("[AgentOrchestra] Ollama 타임아웃 → 원격(Gemini 등) 즉시 전환")
                    break

        for agent in agents:
            if agent.startswith("ollama:"):
                continue
            if agent in ("claude_anthropic", "claude_nghimmo") and time.time() < self._claude_dead_until:
                continue
            text = self._call_agent(agent, prompt)
            text = self._strip_think(text)
            if text and len(text.strip()) >= min(min_chars, 40):
                self.active_provider = agent
                _print(f"[AgentOrchestra] ✅ 원격 채택 {agent} ({len(text)}자)")
                return text.strip()

        reasons = " | ".join(self._errors[-3:]) if self._errors else (self.last_error or "모든 에이전트 실패")
        self._note_err(reasons)
        _print(f"[AgentOrchestra] 실패: {self.last_error}")
        if local_fail:
            _print(
                f"[AgentOrchestra] 원인힌트: Ollama {local_fail}회 실패(타임아웃/과부하) "
                "+ 원격 실패/키없음 → Self-Heal 후 오프라인 템플릿"
            )
            self._trigger_heal("ollama_timeout", reasons)
        self.active_provider = "offline"
        return self._offline(prompt)

    def status(self) -> dict:
        return {
            "active": self.active_provider,
            "last_task": self.last_task,
            "last_error": self.last_error,
            "ollama": self.list_ollama_models(),
            "available": self.available_agents(),
            "race": getattr(settings, "AGENT_RACE", True),
        }

    # ---------- race ----------
    def _race(self, prompt: str, agents: List[str], min_chars: int = 80) -> str:
        winners: List[Tuple[str, str, float]] = []

        def _job(agent: str):
            t0 = time.time()
            text = self._call_agent(agent, prompt)
            return agent, text, time.time() - t0

        try:
            timeout = int(os.getenv("AGENT_RACE_TIMEOUT") or 0)
        except Exception:
            timeout = 0
        if timeout <= 0:
            timeout = int(getattr(settings, "AGENT_RACE_TIMEOUT", 18) or 18)
        fast = (os.getenv("FAST_AGENTS") or "1").strip().lower() in ("1", "true", "yes", "on")
        if fast:
            timeout = max(45, min(timeout or 90, 120))
        else:
            timeout = max(60, min(timeout, 180))
        workers = min(6 if fast else 3, max(1, len(agents)))
        try:
            ex = ThreadPoolExecutor(max_workers=workers)
        except RuntimeError as e:
            _print(f"[AgentOrchestra] race executor 불가 ({e}) → 순차 폴백")
            return ""
        try:
            futs = {ex.submit(_job, a): a for a in agents}
            for fut in as_completed(futs, timeout=timeout):
                try:
                    agent, text, elapsed = fut.result()
                except Exception as e:
                    _print(f"[AgentOrchestra] race 예외 {futs[fut]}: {e}")
                    continue
                if text and len(text.strip()) >= min(min_chars, 40):
                    text = self._strip_think(text)
                    if not text or len(text.strip()) < min(min_chars, 40):
                        _print(f"[AgentOrchestra] race 탈락 {agent} (think-only/단문, {elapsed:.1f}s)")
                        continue
                    _print(f"[AgentOrchestra] ✅ race 승자 {agent} ({elapsed:.1f}s, {len(text)}자)")
                    self.active_provider = f"{agent} (race)"
                    return text.strip()
                _print(f"[AgentOrchestra] race 탈락 {agent} ({elapsed:.1f}s)")
        except TimeoutError:
            _print(f"[AgentOrchestra] race 타임아웃 {timeout}s → 순차 폴백")
        except RuntimeError as e:
            _print(f"[AgentOrchestra] race shutdown ({e}) → 순차 폴백")
        finally:
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        return ""

    # ---------- callers ----------
    def _call_agent(self, agent: str, prompt: str) -> str:
        try:
            if agent == "claude_nghimmo":
                return self._nghimmo(prompt)
            if agent == "kimi_nghimmo":
                return self._kimi(prompt)
            if agent == "claude_anthropic":
                return self._anthropic(prompt) or self._anthropic_compat(prompt)
            if agent == "gemini":
                return self._gemini(prompt)
            if agent == "openai":
                return self._openai(prompt)
            if agent in ("openrouter_glm", "glm", "glm-5.2") or agent.startswith("openrouter:"):
                return self._openrouter_glm(prompt)
            if agent.startswith("ollama:"):
                model = agent.split(":", 1)[1]
                return self._ollama(prompt, model)
        except Exception as e:
            self.failure_counts[agent] = self.failure_counts.get(agent, 0) + 1
            self.last_error = f"{agent}: {e}"
            _print(f"[AgentOrchestra] {agent} 실패: {e}")
        return ""

    def _ollama(self, prompt: str, model: str) -> str:
        if "qwen3:4b" in (model or ""):
            return ""
        if time.time() < self._ollama_dead_until:
            return ""
        host = (settings.OLLAMA_HOST or "http://localhost:11434").rstrip("/")
        # env OLLAMA_CHAT_TIMEOUT 우선 (Self-Heal이 90으로 상향)
        try:
            timeout = int(os.getenv("OLLAMA_CHAT_TIMEOUT") or 0)
        except Exception:
            timeout = 0
        if timeout <= 0:
            # 클라우드 키가 있으면 로컬은 짧게 — 90초×여러모델 대기 폭주 방지
            has_cloud = bool(
                (settings.GEMINI_API_KEY or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY_2") or "").strip()
                or (os.getenv("OPENAI_API_KEY") or "").strip()
                or (os.getenv("NGHIMMO_API_KEY") or "").strip()
            )
            if has_cloud:
                timeout = 90
            else:
                timeout = 120 if getattr(settings, "AGENT_FAST_LOCAL", True) else 180
        timeout = max(60, min(timeout, 240))
        url = f"{host}/api/chat"
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": "당신은 한국어 블로그/SEO 전문 작성 에이전트입니다. 요청에만 답하세요. 생각 과정은 출력하지 마세요."},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.7, "num_predict": 2048},
        }
        try:
            res = requests.post(url, json=payload, timeout=timeout)
            if res.status_code == 200:
                data = res.json()
                msg = data.get("message") or {}
                text = self._strip_think((msg.get("content") or "").strip())
                if not text and msg.get("thinking"):
                    # qwen3 등이 content 비우고 thinking만 줄 때 일부 사용
                    text = self._strip_think(str(msg.get("thinking") or ""))[-2000:]
                if text:
                    return text
            res2 = requests.post(
                f"{host}/api/generate",
                json={"model": model, "prompt": prompt, "stream": False, "options": {"num_predict": 2048}},
                timeout=timeout,
            )
            if res2.status_code == 200:
                text = self._strip_think((res2.json().get("response") or "").strip())
                if text:
                    return text
            self._note_err(f"ollama:{model} HTTP {res.status_code} (빈응답/단문)")
            self.failure_counts[f"ollama:{model}"] = self.failure_counts.get(f"ollama:{model}", 0) + 1
        except requests.exceptions.Timeout:
            self.failure_counts[f"ollama:{model}"] = self.failure_counts.get(f"ollama:{model}", 0) + 2
            self._note_err(f"ollama:{model} 타임아웃 {timeout}s — 이 모델만 건너뜀")
            _print(f"[AgentOrchestra] {self.last_error}")
        except Exception as e:
            self._note_err(f"ollama:{model} {e}")
            self.failure_counts[f"ollama:{model}"] = self.failure_counts.get(f"ollama:{model}", 0) + 1
        return ""

    def _nghimmo(self, prompt: str) -> str:
        if time.time() < self._claude_dead_until:
            return ""
        api_key = (settings.NGHIMMO_API_KEY or "").strip()
        if not api_key or api_key.startswith("your_"):
            return ""
        base = (settings.NGHIMMO_BASE_URL or "https://api.nghimmo.com/v1").rstrip("/")
        model = (settings.CLAUDE_MODEL or settings.NGHIMMO_MODEL or "claude-3-5-sonnet-20241022").strip()
        try:
            res = requests.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 4096,
                },
                timeout=90,
            )
            if res.status_code == 200:
                data = res.json()
                return (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
            self._note_err(f"nghimmo HTTP {res.status_code}: {res.text[:160]}")
            self.failure_counts["claude_nghimmo"] = self.failure_counts.get("claude_nghimmo", 0) + 1
            if res.status_code in (401, 403, 503) or "pricing" in (res.text or "").lower() or "no available" in (res.text or "").lower():
                self._claude_dead_until = time.time() + 300
        except Exception as e:
            self._note_err(f"nghimmo {e}")
            self.failure_counts["claude_nghimmo"] = self.failure_counts.get("claude_nghimmo", 0) + 1
        return ""

    def _kimi(self, prompt: str) -> str:
        """Kimi K3 — nghimmo/OpenAI 호환 (Agent OS Brain)."""
        api_key = (getattr(settings, "KIMI_API_KEY", "") or settings.NGHIMMO_API_KEY or "").strip()
        if not api_key or api_key.startswith("your_"):
            return ""
        base = (getattr(settings, "KIMI_BASE_URL", "") or settings.NGHIMMO_BASE_URL or "https://api.nghimmo.com/v1").rstrip("/")
        model = (getattr(settings, "KIMI_MODEL", "") or "moonshot-v1-128k").strip()
        try:
            res = requests.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 8192,
                },
                timeout=120,
            )
            if res.status_code == 200:
                data = res.json()
                text = (((data.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                if text:
                    self.active_provider = "kimi_k3"
                return text
            self._note_err(f"kimi HTTP {res.status_code}: {res.text[:160]}")
            self.failure_counts["kimi_nghimmo"] = self.failure_counts.get("kimi_nghimmo", 0) + 1
            if res.status_code in (401, 403, 503, 404) or "pricing" in (res.text or "").lower():
                self._kimi_skip_until = time.time() + 600
                _print("[AgentOrchestra] kimi 제한 — 10분 스킵")
        except Exception as e:
            self._note_err(f"kimi {e}")
            self.failure_counts["kimi_nghimmo"] = self.failure_counts.get("kimi_nghimmo", 0) + 1
            if self.failure_counts.get("kimi_nghimmo", 0) >= 2:
                self._kimi_skip_until = time.time() + 600
        return ""

    def _anthropic(self, prompt: str) -> str:
        if time.time() < self._claude_dead_until:
            return ""
        token = (
            (settings.ANTHROPIC_AUTH_TOKEN or "").strip()
            or (settings.CLAUDE_API_KEY or "").strip()
            or (settings.ANTHROPIC_API_KEY or "").strip()
        )
        if not token or token.startswith("your_"):
            return ""
        base = (settings.ANTHROPIC_BASE_URL or "https://api.anthropic.com").rstrip("/").strip('"')
        if base.endswith("/v1"):
            url = f"{base}/messages"
        elif base.endswith("/messages"):
            url = base
        else:
            url = f"{base}/v1/messages"
        headers = {
            "content-type": "application/json",
            "anthropic-version": "2023-06-01",
            "x-api-key": token,
            "Authorization": f"Bearer {token}",
        }
        model = (settings.CLAUDE_MODEL or "claude-3-5-sonnet-20241022").strip()
        try:
            res = requests.post(
                url,
                headers=headers,
                json={"model": model, "max_tokens": 4096, "messages": [{"role": "user", "content": prompt}]},
                timeout=20,
            )
            if res.status_code == 200:
                blocks = (res.json() or {}).get("content") or []
                if blocks:
                    return (blocks[0].get("text") or "").strip()
            body = res.text[:200]
            self._note_err(f"anthropic HTTP {res.status_code}: {body}")
            self.failure_counts["claude_anthropic"] = self.failure_counts.get("claude_anthropic", 0) + 1
            if res.status_code in (401, 403, 503) or "pricing" in body.lower() or "no available" in body.lower():
                self._claude_dead_until = time.time() + 300
                _print("[AgentOrchestra] Claude 채널 제한(503/pricing) — 5분간 원격 Claude 스킵")
        except Exception as e:
            self._note_err(f"anthropic {e}")
            self.failure_counts["claude_anthropic"] = self.failure_counts.get("claude_anthropic", 0) + 1
        return ""

    def _anthropic_compat(self, prompt: str) -> str:
        token = (
            (settings.ANTHROPIC_AUTH_TOKEN or "").strip()
            or (settings.CLAUDE_API_KEY or "").strip()
            or (settings.ANTHROPIC_API_KEY or "").strip()
        )
        base = (settings.ANTHROPIC_BASE_URL or "").rstrip("/").strip('"')
        if not token or not base or "anthropic.com" in base.lower():
            return ""
        url = f"{base}/v1/chat/completions" if not base.endswith("/v1") else f"{base}/chat/completions"
        model = (settings.CLAUDE_MODEL or "claude-3-5-sonnet-20241022").strip()
        try:
            res = requests.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 4096},
                timeout=60,
            )
            if res.status_code == 200:
                return (((res.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
        except Exception as e:
            self.last_error = f"anthropic_compat {e}"
        return ""

    def _gemini(self, prompt: str) -> str:
        # Build 쿼터 락으로 글쓰기를 막지 않음 (GEMINI_QUOTA_SPLIT 기본 OFF)
        try:
            from app.gemini_keys import key_suffix, live_gemini_keys, mark_key_blocked
        except Exception:
            live_gemini_keys = lambda: [  # noqa: E731
                k for k in (
                    settings.GEMINI_API_KEY,
                    os.getenv("GOOGLE_API_KEY", ""),
                    os.getenv("GEMINI_API_KEY_2", ""),
                )
                if (k or "").strip() and not str(k).startswith("your_")
            ]
            mark_key_blocked = lambda *a, **k: None  # noqa: E731
            key_suffix = lambda k: f"...{(k or '')[-4:]}"  # noqa: E731
        keys = live_gemini_keys()
        if not keys:
            self._note_err("gemini: API 키 없음")
            return ""
        preferred = (os.getenv("GEMINI_MODEL") or os.getenv("GEMINI_TEXT_MODEL") or "").strip()
        # 404/신규차단된 flash-lite·2.0 제거 — 쿼터 있으면 flash만, 없으면 Ollama로 폴백
        models = [
            preferred,
            "gemini-2.5-flash",
            "gemini-flash-latest",
            "gemini-2.5-pro",
        ]
        seen = set()
        ordered = []
        for m in models:
            if m and m not in seen:
                seen.add(m)
                ordered.append(m)
        last_http = ""
        for ki, key in enumerate(keys):
            key_hit_quota = False
            for model in ordered:
                try:
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
                    res = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=60)
                    if res.status_code == 200:
                        cands = (res.json() or {}).get("candidates") or []
                        if cands:
                            parts = ((cands[0].get("content") or {}).get("parts") or [])
                            text = "".join((p.get("text") or "") for p in parts).strip()
                            if text and len(text) > 40:
                                if ki:
                                    _print(f"[AgentOrchestra] gemini 폴백 키 사용 {key_suffix(key)}")
                                return text
                        last_http = f"{model} empty candidates"
                    else:
                        last_http = f"{model} HTTP {res.status_code}: {res.text[:120]}"
                        self._note_err(f"gemini {last_http}")
                        if res.status_code in (401, 403, 429):
                            key_hit_quota = True
                            mark_key_blocked(key, f"HTTP {res.status_code}", 1800.0 if res.status_code == 429 else 600.0)
                            break
                        continue
                except Exception as e:
                    last_http = str(e)
                    self._note_err(f"gemini {e}")
            if key_hit_quota and ki + 1 < len(keys):
                _print(f"[AgentOrchestra] gemini 키 {key_suffix(key)} 차단 → 폴백 키 시도")
                continue
        if last_http:
            _print(f"[AgentOrchestra] gemini 실패: {last_http[:160]}")
        self.failure_counts["gemini"] = self.failure_counts.get("gemini", 0) + 1
        return ""

    def _openrouter_glm(self, prompt: str) -> str:
        try:
            from app.llm.openrouter_glm import ask_glm, configured

            if not configured():
                return ""
            return ask_glm(prompt)
        except Exception as e:
            self._note_err(f"openrouter_glm {e}")
            self.failure_counts["openrouter_glm"] = self.failure_counts.get("openrouter_glm", 0) + 1
            _print(f"[AgentOrchestra] openrouter_glm 실패: {e}")
            return ""

    def _openai(self, prompt: str) -> str:
        key = os.getenv("OPENAI_API_KEY", "")
        if not key or key == "your_openai_api_key_here":
            self._note_err("openai: API 키 없음")
            return ""
        skip_until = float(getattr(self, "_openai_skip_until", 0) or 0)
        if skip_until and time.time() < skip_until:
            return ""
        try:
            res = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.7,
                    "max_tokens": 4096,
                },
                timeout=45,
            )
            if res.status_code == 200:
                return (res.json()["choices"][0]["message"]["content"] or "").strip()
            self._note_err(f"openai HTTP {res.status_code}: {res.text[:120]}")
            _print(f"[AgentOrchestra] openai 실패: HTTP {res.status_code}")
            self.failure_counts["openai"] = self.failure_counts.get("openai", 0) + 1
            if res.status_code in (401, 403):
                self._openai_skip_until = time.time() + 3600
                self.failure_counts["openai"] = max(self.failure_counts.get("openai", 0), 9)
                _print("[AgentOrchestra] openai 키 무효(401/403) — 1시간 스킵 (Gemini/로컬로 계속)")
        except Exception as e:
            self._note_err(f"openai {e}")
            _print(f"[AgentOrchestra] openai 실패: {e}")
            self.failure_counts["openai"] = self.failure_counts.get("openai", 0) + 1
        return ""

    def _offline(self, prompt: str) -> str:
        """원격·로컬 모두 실패 시에도 글쓰기가 멈추지 않도록 최소 원고."""
        store = getattr(settings, "STORE_LINK", "") or ""
        topic = (prompt or "").replace("\n", " ").strip()[:80]
        return (
            f"{topic or '셀프 코팅'}에 대해 실제로 적용해 본 뒤 정리한 가이드입니다.\n\n"
            "결론부터 말하면, 표면을 깨끗이 닦고 얇게 바르고 충분히 경화하는 세 가지가 결과를 좌우합니다. "
            "세정·탈지 후에는 보풀 없는 천으로 남은 수분을 완전히 제거하세요. "
            "제품은 소량씩 바르고 원을 그리듯 버핑하면 얼룩이 덜 생깁니다. "
            "그늘에서 패널·구역 단위로 작업하고, 안내된 경화 시간 동안 물·세제 접촉을 피하세요.\n\n"
            "실패 포인트는 과다 도포, 직사광선 작업, 경화 전 물기입니다. "
            "초보는 작은 면적부터 연습한 뒤 전체를 진행하는 편이 안전합니다. "
            "유지관리는 중성 세제로 가볍게 닦고, 효과가 줄면 동일 제품으로 리프레시하면 됩니다.\n\n"
            f"구매·상세 스펙은 공식 스토어를 참고하세요. {store}"
        )


# 하위 호환
ClaudeOnlyRouter = AgentOrchestra
MultiLLMRouter = AgentOrchestra
llm_router = AgentOrchestra()
