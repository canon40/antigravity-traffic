# -*- coding: utf-8 -*-
"""5대 무료 에이전트 조직 — 상태·보고·FREE_ONLY 강제.

유료(GamsGo/Higgsfield 크레딧/OpenRouter 유료) 없이
로컬 Ollama·ComfyUI·Playwright + Google 무료 쿼터만 사용.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
DATA = ROOT / "data" / "free_org"
LEADS = ROOT / "data" / "leads"


AGENTS = (
    {
        "id": "controller",
        "name": "총괄 컨트롤러",
        "stack": "Claude Code + Self-Heal (+ n8n 선택)",
        "modules": ["app.self_heal_agent", "app.error_fix_agent"],
    },
    {
        "id": "collect",
        "name": "수집/정제",
        "stack": "Playwright + Ollama Gemma/Qwen",
        "modules": ["crawler_pipeline"],
    },
    {
        "id": "content",
        "name": "콘텐츠/기획",
        "stack": "Google AI Studio Gemini 무료 쿼터",
        "modules": ["app.copywriter", "app.pipeline.one_click_pipeline"],
    },
    {
        "id": "visual",
        "name": "비주얼/영상",
        "stack": "ComfyUI + Colab T4 + 제품폴더",
        "modules": ["app.comfyui_bridge", "app.media.colab_sd_video", "app.media.hyperreal_images"],
    },
    {
        "id": "outreach",
        "name": "B2B 영업",
        "stack": "Anti-gravity + n8n IMAP/SMTP",
        "modules": ["apps/run_antigravity_publish.bat"],
    },
    {
        "id": "engage",
        "name": "소통/댓글",
        "stack": "Hermes + Playwright 서이추",
        "modules": ["app.social.seichu"],
    },
)


def enforce_free_only() -> List[str]:
    """런타임에 유료 백엔드 차단."""
    fixes: List[str] = []
    os.environ["FREE_ONLY"] = "1"
    fixes.append("FREE_ONLY=1")
    # Higgsfield / 유료 이미지 차단
    os.environ["HIGGSFIELD_DISABLED"] = "1"
    os.environ["IMAGE_ALLOW_STOCK"] = "0"
    backend = (os.getenv("IMAGE_BACKEND") or "").strip().lower()
    if backend in ("", "auto", "higgsfield", "hf", "higgs"):
        os.environ["IMAGE_BACKEND"] = "comfyui"
        fixes.append("IMAGE_BACKEND=comfyui")
    return fixes


def is_free_only() -> bool:
    return (os.getenv("FREE_ONLY") or "0").strip().lower() in ("1", "true", "yes", "on")


def _ollama_ok() -> Dict[str, Any]:
    try:
        import urllib.request

        host = (os.getenv("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        with urllib.request.urlopen(f"{host}/api/tags", timeout=3) as r:
            data = json.loads(r.read().decode("utf-8", errors="ignore") or "{}")
        names = [m.get("name") for m in (data.get("models") or []) if m.get("name")]
        return {"ok": True, "models": names[:12]}
    except Exception as e:
        return {"ok": False, "error": str(e)[:120]}


def _gemini_ok() -> bool:
    try:
        from app.gemini_keys import has_gemini_key

        return has_gemini_key()
    except Exception:
        k = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY_2") or "").strip()
        return bool(k) and not k.startswith("your_")


def _comfy_ok() -> Dict[str, Any]:
    try:
        import urllib.request

        url = (os.getenv("COMFYUI_URL") or "http://127.0.0.1:8188").rstrip("/")
        with urllib.request.urlopen(f"{url}/system_stats", timeout=2) as r:
            return {"ok": r.status == 200, "url": url}
    except Exception as e:
        return {"ok": False, "error": str(e)[:80], "hint": "video_box/run_comfyui_rtx.bat"}


def status() -> Dict[str, Any]:
    enforce_free_only()
    ollama = _ollama_ok()
    return {
        "free_only": True,
        "paid_blocked": ["gamsgo", "higgsfield_credits", "openrouter_paid"],
        "gemini": _gemini_ok(),
        "ollama": ollama,
        "comfyui": _comfy_ok(),
        "image_backend": os.getenv("IMAGE_BACKEND"),
        "agents": AGENTS,
        "leads_file": str(LEADS / "leads.jsonl"),
        "updated": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def daily_report() -> Dict[str, Any]:
    DATA.mkdir(parents=True, exist_ok=True)
    leads_n = 0
    lf = LEADS / "leads.jsonl"
    if lf.is_file():
        leads_n = sum(1 for _ in lf.open(encoding="utf-8", errors="ignore") if _.strip())
    matrix = {}
    try:
        mp = ROOT / "data" / "pipeline_matrix.json"
        if mp.is_file():
            matrix = json.loads(mp.read_text(encoding="utf-8"))
    except Exception:
        matrix = {}
    rep = {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "leads": leads_n,
        "matrix_done": matrix.get("done_count") or matrix.get("summary"),
        "status": status(),
    }
    out = DATA / f"report_{time.strftime('%Y%m%d')}.json"
    out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    return rep


def main(argv: List[str] | None = None) -> int:
    import sys

    args = list(argv or sys.argv[1:])
    cmd = (args[0] if args else "status").lower()
    if cmd == "report":
        print(json.dumps(daily_report(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "enforce":
        print(json.dumps({"fixes": enforce_free_only()}, ensure_ascii=False, indent=2))
        return 0
    print(json.dumps(status(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
