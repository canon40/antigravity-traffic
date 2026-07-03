# -*- coding: utf-8 -*-
"""블로그 웹 스튜디오 — login2 Autoblog GUI(blog_main)와 동일 run_main_loop."""

from __future__ import annotations

import asyncio
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

_ROOT = Path(__file__).resolve().parent
_ACCOUNTS_PATH = _ROOT / "accounts.json"

TEXT_PROVIDER_MAP = {
    "gemini": "gemini",
    "ollama": "ollama",
    "claude": "claude",
    "auto": "auto",
    "Gemini API (유료)": "gemini",
    "Gemini API (유료·현재 기본)": "gemini",
    "로컬 Ollama (무료)": "ollama",
    "클로드 코드 (Claude Code)": "claude",
    "자동 (Ollama → Gemini)": "auto",
}

IMAGE_PROVIDER_MAP = {
    "genai": "genai",
    "auto": "auto",
    "free": "free",
    "pillow": "pillow",
    "Gen AI (Gemini 이미지)": "genai",
    "Gen AI": "genai",
    "자동 (Gen AI → Vertex → 무료)": "auto",
    "자동 (Gen AI → Vertex)": "auto",
    "로컬 무료 (Pollinations)": "free",
    "로컬 무료 (Pollinations → Pillow)": "free",
    "Pillow 플레이스홀더 (테스트용)": "pillow",
    "Pillow 플레이스홀더": "pillow",
}


def _accounts_path() -> Path:
    return _ACCOUNTS_PATH


def load_accounts() -> dict[str, Any]:
    path = _accounts_path()
    if not path.is_file():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save_accounts_patch(patch: dict[str, Any]) -> dict[str, Any]:
    data = load_accounts()
    for key, val in patch.items():
        if val is not None:
            data[key] = val
    path = _accounts_path()
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    try:
        from hub_accounts import sync_accounts_keywords_to_config

        sync_accounts_keywords_to_config()
    except Exception:
        pass
    return data


def _keywords_list(raw: Any) -> list[str]:
    if isinstance(raw, list):
        parts = [str(x).strip() for x in raw if str(x).strip()]
    else:
        import re
        parts = [k.strip() for k in re.split(r'[,/\n]+', str(raw or "")) if k.strip()]
    return list(dict.fromkeys(parts))


def _apply_llm_env(text_provider: str) -> None:
    tp = TEXT_PROVIDER_MAP.get(text_provider, text_provider or "gemini")
    if tp == "gemini":
        os.environ["BLOG_API_SPARING"] = "0"
        os.environ["BLOG_TEXT_PROVIDER"] = "gemini"
    elif tp == "ollama":
        os.environ["BLOG_TEXT_PROVIDER"] = "ollama"
    elif tp == "claude":
        os.environ["BLOG_TEXT_PROVIDER"] = "claude"
    else:
        os.environ.setdefault("BLOG_TEXT_PROVIDER", "gemini")


def build_studio_config(payload: dict[str, Any]) -> dict[str, Any]:
    from mobile_server import build_config

    accounts = load_accounts()
    merged = {**accounts, **(payload or {})}

    kws = _keywords_list(payload.get("keywords") or payload.get("keyword") or accounts.get("keywords"))
    if not kws and payload.get("keywords_text"):
        kws = _keywords_list(payload.get("keywords_text"))

    text_raw = payload.get("text_provider") or accounts.get("text_provider") or "gemini"
    image_raw = payload.get("image_provider") or accounts.get("image_provider") or "genai"
    text_provider = TEXT_PROVIDER_MAP.get(str(text_raw), str(text_raw).lower())
    image_provider = IMAGE_PROVIDER_MAP.get(str(image_raw), str(image_raw).lower())

    _apply_llm_env(text_provider)
    os.environ["BLOG_IMAGE_PROVIDER"] = image_provider

    work = dict(merged)
    work["keywords"] = ", ".join(kws)
    work["count"] = int(payload.get("count") or accounts.get("count") or 1)
    work["gap"] = int(payload.get("gap") or accounts.get("gap") or 1)
    work["enable_intent_planner"] = bool(payload.get("enable_intent_planner", accounts.get("enable_intent_planner", True)))
    work["enable_quality_guard"] = bool(payload.get("enable_quality_guard", accounts.get("enable_quality_guard", True)))

    config = build_config(work)
    try:
        from blog_content_gen import apply_product_choice

        apply_product_choice(config)
    except Exception:
        pass

    config["text_provider"] = text_provider
    config["image_provider"] = image_provider
    config["keywords"] = kws
    config["enable_intent_planner"] = work["enable_intent_planner"]
    config["enable_quality_guard"] = work["enable_quality_guard"]
    if work.get("product_url"):
        config["product_url"] = work["product_url"]
    if work.get("product_choice"):
        config["product_choice"] = work["product_choice"]

    try:
        from drawer.wiki import load_guidelines_for_task

        config["master_guidelines"] = load_guidelines_for_task(
            config.get("post_type") or "",
            user_master=merged.get("master_guidelines") or "",
        )
    except Exception:
        config["master_guidelines"] = merged.get("master_guidelines") or ""

    return config


class StudioRunner:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.running = False
        self.last_error = ""
        self.last_quality_report: dict[str, Any] = {}
        self._app: Any = None

    def is_running(self) -> bool:
        with self._lock:
            return self.running

    def get_logs(self, tail: int = 120) -> list[str]:
        app = self._app
        if app is None:
            return []
        try:
            return app.get_logs(tail)
        except Exception:
            return []


STUDIO = StudioRunner()


def _validate_config(config: dict[str, Any]) -> tuple[bool, str]:
    from blog_constants import validate_automation_subject

    return validate_automation_subject(config)


async def _run_draft(app: Any, config: dict[str, Any], keyword: str) -> dict[str, Any]:
    from draft_blog import save_draft
    import blog_content_gen as gen_mod

    gen = gen_mod
    if config.get("text_provider") == "ollama":
        await gen.ollama_warmup(app.log)

    app.log("   [1/3] 제목·개요·이미지 장면 설명...")
    title, outline, image_desc = await app.generate_outline(config, keyword, keyword)
    app.log(f"   제목: {title}")

    app.log("   [2/3] 본문 작성...")
    body, tags = await app.generate_body_from_outline(config, title, outline, keyword, keyword)
    app.log(f"   본문 길이: {len(body)}자")

    app.log("   [3/3] AI 이미지 생성...")
    paths = await app.generate_images(config, keyword, keyword, title=title, image_desc=image_desc)
    if paths:
        app.log(f"   이미지: {paths[0]}")

    md_path = save_draft(
        keyword=keyword,
        title=title,
        outline=outline,
        body=body,
        tags=tags,
        image_desc=image_desc or "",
        image_paths=paths or [],
    )
    app.log(f"✅ 초안 저장: {md_path}")
    return {"ok": True, "mode": "draft", "draft_path": str(md_path), "title": title}


def run_studio_job(
    payload: dict[str, Any],
    *,
    mode: str = "full",
    on_log: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """mode: full(자동화 시작) | draft(원고+이미지만)."""
    from mobile_server import HeadlessApp
    from blog_automation_flow import run_main_loop
    from blog_quality_guard import has_quality_report

    log = on_log or (lambda _m: None)

    with STUDIO._lock:
        if STUDIO.running:
            return {"ok": False, "error": "이미 블로그 작업이 실행 중입니다.", "busy": True}

    try:
        config = build_studio_config(payload)
    except Exception as exc:
        return {"ok": False, "error": f"설정 오류: {exc}"}

    ok, err = _validate_config(config)
    if not ok:
        return {"ok": False, "error": err}

    kws = config.get("keywords") or []
    keyword = kws[0] if kws else ""

    app = HeadlessApp()

    def _relay(msg: str, level: str = "info") -> None:
        del level
        log(msg)

    app.log = _relay  # type: ignore[method-assign]
    STUDIO._app = app

    with STUDIO._lock:
        STUDIO.running = True
        STUDIO.last_error = ""
        STUDIO.last_quality_report = {}

    try:
        if mode == "draft":
            log(f"=== 원고+이미지 생성 (발행 없음): {keyword} ===")
            result = asyncio.run(_run_draft(app, config, keyword))
            STUDIO.last_quality_report = dict(config.get("_quality_report") or {})
            if has_quality_report(STUDIO.last_quality_report):
                result["quality_report"] = STUDIO.last_quality_report
            return result

        targets = []
        if config.get("use_naver1") and config.get("naver_ids"):
            targets.append(config["naver_ids"][0])
        if config.get("use_naver2") and config.get("n2_id"):
            targets.append(config["n2_id"])
        if config.get("use_naver3") and config.get("n3_id"):
            targets.append(config["n3_id"])
        if config.get("use_tistory"):
            targets.append(f"티스토리({config.get('tistory_id') or '?'})")
        if config.get("use_google"):
            targets.append("Blogger")

        log("=== 자동화 시작 (웹 스튜디오 → login2 엔진) ===")
        log(f"   발행 대상: {', '.join(targets) or '없음'}")
        log(f"   키워드: {', '.join(kws[:5])}{'…' if len(kws) > 5 else ''}")
        log(f"   글 유형: {config.get('post_type')}")
        log(f"   텍스트: {config.get('text_provider')} | 이미지: {config.get('image_provider')}")

        asyncio.run(run_main_loop(app, config))
        STUDIO.last_quality_report = dict(config.get("_quality_report") or {})
        logs = app.get_logs()
        failed = any("❌" in x for x in logs[-25:])
        success = any(x in "".join(logs[-30:]) for x in ("완료", "성공", "발행", "SESSION_OK"))
        result = {
            "ok": not failed or success,
            "mode": "login2",
            "keyword": keyword,
            "keywords": kws,
            "error": None if (success or not failed) else "로그에 오류가 있습니다. 하단 로그를 확인하세요.",
            "logs_tail": logs[-40:],
        }
        if has_quality_report(STUDIO.last_quality_report):
            result["quality_report"] = STUDIO.last_quality_report
        return result
    except Exception as exc:
        STUDIO.last_error = str(exc)
        log(f"❌ {exc}")
        return {"ok": False, "error": str(exc), "mode": mode}
    finally:
        with STUDIO._lock:
            STUDIO.running = False


def settings_for_ui() -> dict[str, Any]:
    acc = load_accounts()
    kws = _keywords_list(acc.get("keywords"))
    from blog_constants import POST_TYPES_GUI, PRODUCT_LABELS

    return {
        "keywords": kws,
        "keywords_text": "\n".join(kws) if kws else str(acc.get("keywords") or ""),
        "post_type": acc.get("post_type") or "제품 홍보",
        "product_choice": acc.get("product_choice") or "living",
        "product_url": acc.get("product_url") or "",
        "count": int(acc.get("count") or 1),
        "gap": int(acc.get("gap") or 1),
        "use_naver1": bool(acc.get("use_naver1", True)),
        "use_naver2": bool(acc.get("use_naver2", True)),
        "use_naver3": bool(acc.get("use_naver3", True)),
        "use_tistory": bool(acc.get("use_tistory", True)),
        "use_google": bool(acc.get("use_google", False)),
        "enable_intent_planner": bool(acc.get("enable_intent_planner", True)),
        "enable_quality_guard": bool(acc.get("enable_quality_guard", True)),
        "text_provider": acc.get("text_provider") or "로컬 Ollama (무료)",
        "image_provider": acc.get("image_provider") or "Gen AI (Gemini 이미지)",
        "post_types": list(POST_TYPES_GUI),
        "product_labels": PRODUCT_LABELS,
        "has_gemini_key": bool((acc.get("gemini_key") or "").strip()),
        "has_naver": bool((acc.get("naver_id1") or "").strip()),
    }


def save_settings_from_ui(data: dict[str, Any]) -> dict[str, Any]:
    kws = _keywords_list(data.get("keywords") or data.get("keywords_text"))
    patch = {
        "keywords": ", ".join(kws),
        "post_type": (data.get("post_type") or "제품 홍보").strip(),
        "product_choice": (data.get("product_choice") or "living").strip(),
        "product_url": (data.get("product_url") or "").strip(),
        "count": int(data.get("count") or 1),
        "gap": int(data.get("gap") or 1),
        "use_naver1": bool(data.get("use_naver1", True)),
        "use_naver2": bool(data.get("use_naver2", True)),
        "use_naver3": bool(data.get("use_naver3", True)),
        "use_tistory": bool(data.get("use_tistory", True)),
        "use_google": bool(data.get("use_google", False)),
        "enable_intent_planner": bool(data.get("enable_intent_planner", True)),
        "enable_quality_guard": bool(data.get("enable_quality_guard", True)),
        "text_provider": data.get("text_provider") or "로컬 Ollama (무료)",
        "image_provider": data.get("image_provider") or "Gen AI (Gemini 이미지)",
    }
    save_accounts_patch(patch)
    return settings_for_ui()
