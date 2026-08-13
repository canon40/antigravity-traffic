# -*- coding: utf-8 -*-
"""Self-Heal Agent — 문제 발견 시 묻지 않고 자동 진단·수정."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import re
import json
import time
import threading
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional

ROOT = PROJECT_ROOT
ENV_PATH = ROOT / ".env"
STATE_PATH = ROOT / "data" / "self_heal_state.json"
LOG_PATH = ROOT / "data" / "self_heal.log"

# 동일 증상 폭주 방지
_heal_lock = threading.Lock()
_last_heal_at: Dict[str, float] = {}
_HEAL_COOLDOWN_SEC = 25.0


def _log(msg: str):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    try:
        print(f"[SelfHeal] {msg}", flush=True)
    except Exception:
        pass
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _load_state() -> dict:
    try:
        if STATE_PATH.exists():
            return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"fixes": [], "flags": {}, "last_run": 0}


def _save_state(state: dict):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["last_run"] = time.time()
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def _read_env_raw() -> str:
    if not ENV_PATH.exists():
        return ""
    return ENV_PATH.read_text(encoding="utf-8")


def _write_env(text: str):
    ENV_PATH.write_text(text.rstrip() + "\n", encoding="utf-8")


def _env_set(key: str, value: str, raw: str | None = None) -> str:
    text = raw if raw is not None else _read_env_raw()
    lines = text.splitlines()
    key_eq = f"{key}="
    found = False
    out = []
    for line in lines:
        if line.strip().startswith(key_eq) or line.strip().startswith(f"export {key_eq}"):
            out.append(f"{key}={value}")
            found = True
        else:
            out.append(line)
    if not found:
        out.append(f"{key}={value}")
    return "\n".join(out) + "\n"


def _env_get(key: str) -> str:
    v = (os.getenv(key) or "").strip().strip('"').strip("'")
    if v:
        return v
    for line in _read_env_raw().splitlines():
        s = line.strip()
        if s.startswith(f"{key}="):
            return s.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _debounce(key: str, sec: float | None = None) -> bool:
    """True면 실행 허용, False면 스킵."""
    wait = sec if sec is not None else _HEAL_COOLDOWN_SEC
    now = time.time()
    with _heal_lock:
        last = _last_heal_at.get(key, 0.0)
        if now - last < wait:
            return False
        _last_heal_at[key] = now
        return True


def fix_env_python_junk() -> List[str]:
    """`.env`에 섞인 파이썬 코드 제거."""
    raw = _read_env_raw()
    if not raw:
        return []
    bad_markers = (
        "import ",
        "openai.OpenAI",
        "client =",
        "response =",
        "chat.completions",
        "messages=[",
        "api_key=",
        "base_url=",
        "from openai",
    )
    if not any(m in raw for m in bad_markers):
        return []
    kept = []
    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            kept.append(line)
            continue
        if any(s.startswith(m) or m in s for m in (
            "import ",
            "client =",
            "response =",
            "openai.OpenAI",
            "chat.completions",
            "messages=",
            "from openai",
        )):
            continue
        if s.startswith("api_key=") or s.startswith("base_url=") or s.startswith("model="):
            continue
        if s in (")", "},", "}]") or s.endswith("OpenAI("):
            continue
        if "=" in s and not s.startswith(" "):
            kept.append(line)
    new = "\n".join(kept).rstrip() + "\n"
    if new != raw.rstrip() + "\n" and new != raw:
        _write_env(new)
        _log(".env 파이썬 잡코드 제거")
        return ["env_python_junk_removed"]
    return []


def fix_env_defaults() -> List[str]:
    """필수 이미지/속도 기본값 자동 채움."""
    fixes = []
    raw = _read_env_raw()
    free = (_env_get("FREE_ONLY") or os.getenv("FREE_ONLY") or "0").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )
    defaults = {
        "FREE_ONLY": "1" if free else (_env_get("FREE_ONLY") or "0"),
        "IMAGE_BACKEND": "comfyui" if free else "higgsfield",
        "HIGGSFIELD_DISABLED": "1" if free else "0",
        "HIGGSFIELD_VIDEO": "0",
        "HIGGSFIELD_BLOG_VIDEO": "0",
        "HIGGSFIELD_VIDEO_DURATION": "10",
        "HIGGSFIELD_VOICEOVER": "1",
        "HIGGSFIELD_PREFERRED": "0" if free else "1",
        "COMFYUI_URL": "http://127.0.0.1:8188",
        "COMFYUI_RATIO": "9:16",
        "COMFYUI_BATCH": "16",
        "COMFYUI_LOW_RAM": "1",
        "COMFYUI_UPSCALE": "0",
        "SOCIAL_AD_DAILY": "1",
        "NANO_BANANA_MODEL": "gemini-2.5-flash-image",
        "IMAGE_ALLOW_LOCAL": "0",
        "IMAGE_ALLOW_STOCK": "0",
        "POST_IMAGE_COUNT": "2",
        "AGENT_FAST_LOCAL": "1",
        "FAST_MODE": "1",
        "AGENT_RACE": "1",
        "AGENT_RACE_COUNT": "4",
        "AGENT_RACE_TIMEOUT": "90",
        "OLLAMA_CHAT_TIMEOUT": "120",
        "FAST_AGENTS": "1",
        "LLM_PROVIDER": "auto",
        "SELF_HEAL_RUNTIME": "1",
        "BLOGGER_BROWSER_FIRST": "1",
        "BLOGGER_API_FIRST": "0",
        "CHROME_VISIBLE": "1",
        "BLOG_HEADLESS": "0",
        "CHROME_HEADLESS": "0",
        "BLOGGER_USER_INDEX": "1",
        "BLOGGER_COMMENTS_URL": "https://draft.blogger.com/u/1/blog/comments/80488746860695244",
        "BLOGGER_POSTS_URL": "https://draft.blogger.com/u/1/blog/posts/80488746860695244",
        "BLOGGER_BLOG_ID": "80488746860695244",
        "QUALITY_MIN": "80",
        "INFO_SCORE_MIN": "80",
        "INFO_SCORE_MAX": "99",
        "SEARCH_INDEX_AFTER_PUBLISH": "1",
        "TISTORY_FORCE_MANUAL_LOGIN": "0",
        "TISTORY_SELENIUM_FALLBACK": "1",
        "USE_LOGIN2_SEICHU": "1",
        "AUTO_SEICHU_AFTER_WRITE": "1",
        "GEMINI_QUOTA_SPLIT": "0",
        "GEMINI_BUILD_URL": (
            "https://aistudio.google.com/apps/6a68a68f-d57d-4115-a215-8896f7f25061"
            "?project=project-bd1b62ac-d0b0-4cb9-8db&showAssistant=true&showCode=true"
        ),
        "GEMINI_APP_URL": (
            "https://aistudio.google.com/apps/6a68a68f-d57d-4115-a215-8896f7f25061"
            "?project=project-bd1b62ac-d0b0-4cb9-8db&showAssistant=true&showCode=true"
        ),
    }
    changed = False
    for k, v in defaults.items():
        if not any(line.strip().startswith(f"{k}=") for line in raw.splitlines()):
            raw = _env_set(k, v, raw)
            fixes.append(f"env_default:{k}={v}")
            changed = True
    gem = ""
    goo = ""
    for line in raw.splitlines():
        if line.strip().startswith("GEMINI_API_KEY="):
            gem = line.split("=", 1)[1].strip().strip('"')
        if line.strip().startswith("GOOGLE_API_KEY="):
            goo = line.split("=", 1)[1].strip().strip('"')
    if (not gem or gem.startswith("your_")) and goo and not goo.startswith("your_"):
        raw = _env_set("GEMINI_API_KEY", goo, raw)
        fixes.append("env_copy:GOOGLE_API_KEY→GEMINI_API_KEY")
        changed = True
    if (not goo or goo.startswith("your_")) and gem and not gem.startswith("your_"):
        raw = _env_set("GOOGLE_API_KEY", gem, raw)
        fixes.append("env_copy:GEMINI_API_KEY→GOOGLE_API_KEY")
        changed = True
    tname = ""
    turl = ""
    for line in raw.splitlines():
        if line.strip().startswith("TISTORY_BLOG_NAME="):
            tname = line.split("=", 1)[1].strip().strip('"')
        if line.strip().startswith("TISTORY_BLOG_URL="):
            turl = line.split("=", 1)[1].strip().strip('"')
    if (not tname or tname in ("your_blog_name", "xxx")) and turl:
        try:
            from app.publish.tistory_bridge import resolve_tistory_blog_name

            inferred = resolve_tistory_blog_name("", turl)
        except Exception:
            inferred = ""
        if inferred:
            raw = _env_set("TISTORY_BLOG_NAME", inferred, raw)
            os.environ["TISTORY_BLOG_NAME"] = inferred
            fixes.append(f"env_default:TISTORY_BLOG_NAME={inferred}")
            changed = True
    # 제품별 구매링크 비어 있으면 공통 STORE_LINK로 채움
    store_main = ""
    for line in raw.splitlines():
        if line.strip().startswith("STORE_LINK=") and not line.strip().startswith("STORE_LINK_"):
            store_main = line.split("=", 1)[1].strip().strip('"')
            break
    if store_main and store_main.startswith("http") and "permacoat.shop" not in store_main.lower():
        for pk in (
            "STORE_LINK_LIVING",
            "STORE_LINK_DURACOAT",
            "STORE_LINK_CAR",
            "STORE_LINK_BIKE",
            "STORE_LINK_CLEAR",
            "STORE_LINK_RESIN",
            "STORE_LINK_PERMACOAT",
        ):
            cur = ""
            for line in raw.splitlines():
                if line.strip().startswith(f"{pk}="):
                    cur = line.split("=", 1)[1].strip().strip('"')
                    break
            if not cur or cur.startswith("your_"):
                raw = _env_set(pk, store_main, raw)
                os.environ[pk] = store_main
                fixes.append(f"env_store:{pk}←STORE_LINK")
                changed = True
        if not any(line.strip().startswith("NAVER_STORE_IN_BODY=") for line in raw.splitlines()):
            raw = _env_set("NAVER_STORE_IN_BODY", "1", raw)
            os.environ["NAVER_STORE_IN_BODY"] = "1"
            fixes.append("env_default:NAVER_STORE_IN_BODY=1")
            changed = True
        if not any(line.strip().startswith("NAVER_DEVICE_REGISTER=") for line in raw.splitlines()):
            raw = _env_set("NAVER_DEVICE_REGISTER", "1", raw)
            os.environ["NAVER_DEVICE_REGISTER"] = "1"
            fixes.append("env_default:NAVER_DEVICE_REGISTER=1")
            changed = True
    if changed:
        _write_env(raw)
        _log("환경 기본값/키 동기화 적용")
        try:
            from dotenv import load_dotenv
            load_dotenv(ENV_PATH, override=True)
        except Exception:
            pass
    # 글쓰기 방해 제거: 쿼터 분리 OFF + AI Studio 앱 URL 고정
    write_fixes = []
    raw_w = _read_env_raw()
    app_url = (
        "https://aistudio.google.com/apps/6a68a68f-d57d-4115-a215-8896f7f25061"
        "?project=project-bd1b62ac-d0b0-4cb9-8db&showAssistant=true&showCode=true"
    )
    for k, v in (
        ("GEMINI_QUOTA_SPLIT", "0"),
        ("GEMINI_BUILD_URL", app_url),
        ("GEMINI_APP_URL", app_url),
        ("QUALITY_MIN", "80"),
        ("INFO_SCORE_MIN", "80"),
        ("INFO_SCORE_MAX", "99"),
    ):
        cur = ""
        for line in raw_w.splitlines():
            if line.strip().startswith(f"{k}="):
                cur = line.split("=", 1)[1].strip()
                break
        if cur != v:
            raw_w = _env_set(k, v, raw_w)
            os.environ[k] = v
            write_fixes.append(f"env_write:{k}")
    if write_fixes:
        _write_env(raw_w)
        fixes.extend(write_fixes)
        _log("글쓰기 방해 제거(쿼터락 OFF·AI Studio 앱 URL)")
        try:
            from dotenv import load_dotenv
            load_dotenv(ENV_PATH, override=True)
        except Exception:
            pass
        try:
            from app.gemini_build import release as _rel

            _rel(force=True)
            fixes.append("gemini_lock:released")
        except Exception:
            pass
    # 너무 짧은 타임아웃은 과부하 오판 유발 → 상향
    bump_fixes = []
    raw2 = _read_env_raw()
    fast = (os.getenv("FAST_AGENTS") or "1").strip().lower() in ("1", "true", "yes", "on")
    race_floor = 12 if fast else 20
    ollama_floor = 15 if fast else 25
    for key, floor in (("AGENT_RACE_TIMEOUT", race_floor), ("OLLAMA_CHAT_TIMEOUT", ollama_floor)):
        cur = ""
        for line in raw2.splitlines():
            if line.strip().startswith(f"{key}="):
                cur = line.split("=", 1)[1].strip()
        try:
            n = int(cur) if cur else 0
        except Exception:
            n = 0
        if n and n < floor:
            raw2 = _env_set(key, str(floor), raw2)
            os.environ[key] = str(floor)
            bump_fixes.append(f"env_bump:{key}={floor}")
    if bump_fixes:
        _write_env(raw2)
        fixes.extend(bump_fixes)
        _log(f"타임아웃 상향: {', '.join(bump_fixes)}")
    return fixes


def fix_directories() -> List[str]:
    fixes = []
    for rel in (
        "generated_images",
        "ad_videos",
        "archive/posts",
        "archive/images",
        "data",
        "chrome_user_profile",
        "credentials",
        "images",
        "images/duracoat_living",
        "images/permacoat_bike",
        "images/permacoat_car",
    ):
        p = ROOT / rel
        if not p.exists():
            p.mkdir(parents=True, exist_ok=True)
            fixes.append(f"mkdir:{rel}")
    try:
        from app.content.product_content_manager import ensure_image_folders

        extra = ensure_image_folders()
        fixes.extend(f"product_img:{x}" for x in extra)
    except Exception:
        pass
    if fixes:
        _log(f"폴더 생성: {', '.join(fixes)}")
    return fixes


def apply_nano_quota_cooldown(reason: str = "429", retry_sec: float | None = None) -> List[str]:
    """Nano 429 → 파일 쿨다운 + 세션 1장. .env POST_IMAGE_COUNT는 건드리지 않음."""
    fixes: List[str] = []
    sec = float(retry_sec) if retry_sec else 1800.0
    sec = max(120.0, min(sec, 6 * 3600.0))
    until = time.time() + sec
    (ROOT / "data").mkdir(parents=True, exist_ok=True)
    flag = ROOT / "data" / "nano_quota_cooldown.json"
    restore = (_env_get("POST_IMAGE_COUNT_RESTORE") or "").strip()
    cur_env = (_env_get("POST_IMAGE_COUNT") or "2").strip() or "2"
    if not restore and cur_env not in ("0", "1"):
        restore = cur_env
    if not restore or restore in ("0", "1"):
        restore = "2"
    try:
        if flag.exists():
            prev = json.loads(flag.read_text(encoding="utf-8"))
            until = max(until, float(prev.get("until") or 0))
            if str(prev.get("restore") or "") not in ("", "0", "1"):
                restore = str(prev.get("restore"))
    except Exception:
        pass
    flag.write_text(
        json.dumps({"until": until, "reason": (reason or "")[:200], "restore": restore}, ensure_ascii=False),
        encoding="utf-8",
    )
    os.environ["POST_IMAGE_COUNT"] = restore if restore not in ("0", "1") else "2"
    os.environ["POST_IMAGE_COUNT_RESTORE"] = restore
    try:
        from app import hyperreal_images as hi

        hi._NANO_DEAD = True
        hi._NANO_DEAD_UNTIL = until
    except Exception:
        pass
    fixes.extend(["nano_cooldown", "session:POST_IMAGE_COUNT=2(min mid+end)", "openai_polli_stock_fallback"])
    _log(f"Nano Banana 429 → {int(max(0, until - time.time()))}초 쿨다운, 세션 이미지 최소 2장 유지 (env 복구값={restore})")
    return fixes


def restore_post_image_count_if_cooled() -> List[str]:
    """쿨다운이 끝났으면 POST_IMAGE_COUNT를 2(또는 RESTORE)로 되돌린다."""
    flag = ROOT / "data" / "nano_quota_cooldown.json"
    restore = (_env_get("POST_IMAGE_COUNT_RESTORE") or "2").strip() or "2"
    cooling = False
    if flag.exists():
        try:
            data = json.loads(flag.read_text(encoding="utf-8"))
            cooling = time.time() < float(data.get("until", 0) or 0)
            if str(data.get("restore") or "") not in ("", "0", "1"):
                restore = str(data.get("restore"))
        except Exception:
            cooling = False
    if cooling:
        os.environ["POST_IMAGE_COUNT"] = restore if restore not in ("0", "1") else "2"
        return []
    fixes: List[str] = []
    if flag.exists():
        try:
            flag.unlink()
            fixes.append("nano_cooldown_cleared")
        except Exception:
            pass
    if restore in ("0", "1"):
        restore = "2"
    os.environ["POST_IMAGE_COUNT"] = restore
    raw = _read_env_raw()
    cur = ""
    for line in raw.splitlines():
        if line.strip().startswith("POST_IMAGE_COUNT="):
            cur = line.split("=", 1)[1].strip()
    if cur in ("0", "1", ""):
        raw = _env_set("POST_IMAGE_COUNT", restore, raw)
        raw = _env_set("POST_IMAGE_COUNT_RESTORE", restore, raw)
        _write_env(raw)
        fixes.append(f"quota:POST_IMAGE_COUNT={restore}")
        _log(f"Nano 쿨다운 종료 → 이미지 {restore}장 복구")
    try:
        from app import hyperreal_images as hi

        hi._NANO_DEAD = False
        hi._NANO_DEAD_UNTIL = 0.0
    except Exception:
        pass
    return fixes


def fix_nano_quota_mode(state: dict) -> List[str]:
    """429 플래그가 있으면 세션만 1장. 끝나면 .env 장수 복구."""
    flag = ROOT / "data" / "nano_quota_cooldown.json"
    cooling = False
    if flag.exists():
        try:
            cooling = time.time() < float(json.loads(flag.read_text(encoding="utf-8")).get("until", 0) or 0)
        except Exception:
            cooling = False
    try:
        from app import hyperreal_images as hi

        if getattr(hi, "_nano_is_cooling", lambda: False)():
            cooling = True
    except Exception:
        pass
    if cooling:
        os.environ["POST_IMAGE_COUNT"] = "2"
        state.setdefault("flags", {})["nano_quota"] = True
        return []
    return restore_post_image_count_if_cooled()


def fix_orphaned_chrome() -> List[str]:
    """좀비 chromedriver가 많으면 정리 시도.

    블로거 글쓰기 잠금 중이면 절대 킬하지 않음 (로그인→닫힘→invalid session 루프 방지).
    """
    try:
        from app.publish.blogger_guard import blogger_chrome_is_live

        if blogger_chrome_is_live():
            _log("blogger 세션 보호 중 — chrome orphan_cleanup 스킵")
            return ["chrome:blogger_protected"]
    except Exception:
        pass
    try:
        from app.chrome_automation import kill_orphaned_chromedrivers
        kill_orphaned_chromedrivers()
        return ["chrome:orphan_cleanup"]
    except Exception:
        return []


def _clear_llm_ollama_cooldown():
    try:
        from app.llm_router import llm_router
        llm_router.clear_ollama_cooldown(keep_cloud_prefer=True)
    except Exception:
        pass


def _ollama_tags_ok(host: str) -> bool:
    import requests
    try:
        r = requests.get(f"{host}/api/tags", timeout=12)
        return r.status_code == 200
    except Exception:
        return False


def _ollama_generate_ping(host: str, model: str = "") -> bool:
    """가벼운 생성 핑 — 태그 OK여도 추론이 먹통이면 False."""
    import requests
    if not model:
        try:
            items = (requests.get(f"{host}/api/tags", timeout=12).json() or {}).get("models") or []
            names = [m.get("name") for m in items if m.get("name")]
            for prefer in ("gemma2:2b", "qwen3:4b", "qwen3:8b", "hermes3:latest"):
                for n in names:
                    if prefer in n:
                        model = n
                        break
                if model:
                    break
            if not model and names:
                model = names[0]
        except Exception:
            return False
    if not model:
        return False
    try:
        r = requests.post(
            f"{host}/api/generate",
            json={"model": model, "prompt": "ping", "stream": False, "options": {"num_predict": 8}},
            timeout=20,
        )
        return r.status_code == 200 and bool((r.json() or {}).get("response"))
    except Exception:
        return False


def restart_ollama(force: bool = False) -> List[str]:
    """Ollama 프로세스 재시작 + 라우터 쿨다운 해제 + 타임아웃 상향."""
    if not force and not _debounce("ollama_restart", 180):
        _log("Ollama 재시작 디바운스 — 스킵")
        return ["ollama:restart_debounced"]

    fixes: List[str] = []
    host = (_env_get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
    # 이미 살아 있으면 kill하지 않음 (tags 짧게 실패해도 프로세스 죽이지 말 것)
    if _ollama_tags_ok(host):
        _clear_llm_ollama_cooldown()
        _log("Ollama tags OK — 재시작 생략, 쿨다운만 해제")
        return ["ollama:alive_skip_restart", "llm:ollama_cooldown_cleared"]

    _log("Ollama 재시작 시도 (과부하/타임아웃 복구)")
    try:
        subprocess.run(["taskkill", "/F", "/IM", "ollama.exe"], capture_output=True, timeout=10)
        subprocess.run(["taskkill", "/F", "/IM", "ollama app.exe"], capture_output=True, timeout=10)
        time.sleep(1.5)
        # Windows: Ollama 앱 또는 serve
        launched = False
        for cmd in (
            [os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama.exe"), "serve"],
            ["ollama", "serve"],
        ):
            try:
                subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                launched = True
                break
            except Exception:
                continue
        if not launched:
            # 앱 바로가기
            app = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Ollama\ollama app.exe")
            if os.path.isfile(app):
                subprocess.Popen([app], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                launched = True
        time.sleep(3.5)
        if _ollama_tags_ok(host):
            fixes.append("ollama:restarted")
            _log("Ollama 재시작 성공 (tags OK)")
        else:
            fixes.append("ollama:restart_attempted_still_down")
            _log("Ollama 재시작 후에도 tags 실패 — 수동 앱 실행 필요할 수 있음")
    except Exception as e:
        _log(f"Ollama 재시작 실패: {e}")
        fixes.append("ollama:restart_error")

    # 타임아웃: FAST_AGENTS면 짧게 유지 (90s 강제 금지 — 초기 대기 폭주)
    fast = (os.getenv("FAST_AGENTS") or "1").strip().lower() in ("1", "true", "yes", "on")
    t_ollama = "20" if fast else "45"
    t_race = "18" if fast else "30"
    raw = _read_env_raw()
    raw = _env_set("OLLAMA_CHAT_TIMEOUT", t_ollama, raw)
    raw = _env_set("AGENT_RACE_TIMEOUT", t_race, raw)
    _write_env(raw)
    os.environ["OLLAMA_CHAT_TIMEOUT"] = t_ollama
    os.environ["AGENT_RACE_TIMEOUT"] = t_race
    fixes.append(f"env:OLLAMA_CHAT_TIMEOUT={t_ollama}")
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH, override=True)
        from app import config as cfg
        if hasattr(cfg, "settings"):
            cfg.settings.AGENT_RACE_TIMEOUT = int(t_race)
    except Exception:
        pass

    _clear_llm_ollama_cooldown()
    fixes.append("llm:ollama_cooldown_cleared")
    return fixes


def fix_ollama_overload(force_ping: bool = False) -> List[str]:
    """Ollama가 응답 없거나 추론이 먹통이면 재시작."""
    host = (_env_get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
    tags_ok = _ollama_tags_ok(host)
    if tags_ok and not force_ping:
        # tags만 되면 OK로 보되, 최근 타임아웃 플래그가 있으면 핑
        flag = ROOT / "data" / "ollama_overload.json"
        if flag.exists():
            try:
                data = json.loads(flag.read_text(encoding="utf-8"))
                if time.time() < float(data.get("until", 0)):
                    force_ping = True
            except Exception:
                pass
    if tags_ok and not force_ping:
        return []
    if tags_ok and force_ping:
        if _ollama_generate_ping(host):
            _clear_llm_ollama_cooldown()
            try:
                (ROOT / "data" / "ollama_overload.json").unlink(missing_ok=True)
            except Exception:
                pass
            return ["ollama:ping_ok_cooldown_cleared"]
        _log("Ollama tags OK이나 생성 핑 실패 — 과부하로 간주")
    return restart_ollama(force=True)


def mark_ollama_overload(reason: str = "timeout"):
    """라우터/로그에서 호출 — 과부하 플래그 + 즉시 치유."""
    (ROOT / "data").mkdir(parents=True, exist_ok=True)
    (ROOT / "data" / "ollama_overload.json").write_text(
        json.dumps({"until": time.time() + 120, "reason": reason[:300]}, ensure_ascii=False),
        encoding="utf-8",
    )
    if not _debounce("ollama_overload_heal", 30):
        return {"applied": ["debounced"], "ok": True}
    return heal_for_symptom("ollama_timeout", reason)


def fix_prefer_cloud_when_local_dead() -> List[str]:
    """로컬 먹통이면 원격 우선으로 일시 전환 (세션 env)."""
    fixes = []
    flag = ROOT / "data" / "ollama_overload.json"
    cooling = False
    if flag.exists():
        try:
            cooling = time.time() < float(json.loads(flag.read_text(encoding="utf-8")).get("until", 0))
        except Exception:
            cooling = False
    try:
        from app.llm_router import llm_router
        if time.time() < getattr(llm_router, "_ollama_dead_until", 0):
            cooling = True
    except Exception:
        pass
    if cooling:
        os.environ["AGENT_PREFER_CLOUD"] = "1"
        fixes.append("session:AGENT_PREFER_CLOUD=1")
        _log("로컬 과부하 → 세션 원격(Gemini/OpenAI) 우선")
    return fixes


def fix_wireframe_archive() -> List[str]:
    """보관함의 네온 와이어프레임 썸네일 제거 + 실사 폴백 활성."""
    fixes = []
    try:
        from app.draft_archive import purge_wireframe_images_from_drafts

        n = purge_wireframe_images_from_drafts()
        if n:
            fixes.append(f"archive:purged_wireframe_drafts={n}")
            _log(f"와이어프레임 이미지 {n}개 드래프트에서 제거")
    except Exception as e:
        _log(f"와이어프레임 정리 실패: {e}")
    raw = _read_env_raw()
    raw = _env_set("IMAGE_ALLOW_STOCK", "0", raw)
    _write_env(raw)
    os.environ["IMAGE_ALLOW_STOCK"] = "0"
    fixes.append("env:IMAGE_ALLOW_STOCK=0")
    return fixes


def diagnose() -> Dict[str, Any]:
    """읽기 전용 진단."""
    info = {
        "gemini": bool(_env_get("GEMINI_API_KEY") or _env_get("GOOGLE_API_KEY") or _env_get("GEMINI_API_KEY_2")),
        "openai": bool(_env_get("OPENAI_API_KEY")),
        "naver": bool(_env_get("NAVER_ID_1") and _env_get("NAVER_PW_1")),
        "image_backend": _env_get("IMAGE_BACKEND") or "auto",
        "post_image_count": _env_get("POST_IMAGE_COUNT") or "2",
        "env_has_python_junk": False,
        "self_heal_runtime": (_env_get("SELF_HEAL_RUNTIME") or "1") != "0",
    }
    raw = _read_env_raw()
    info["env_has_python_junk"] = "import " in raw or "openai.OpenAI" in raw
    host = (_env_get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
    info["ollama_tags"] = _ollama_tags_ok(host)
    try:
        from app.hyperreal_images import diagnose_image_backends

        info["image"] = diagnose_image_backends()
    except Exception:
        pass
    return info


def fix_obsidian_vault() -> List[str]:
    try:
        from app.obsidian_memory import bootstrap_vault

        items = bootstrap_vault()
        return items[:8] if items else []
    except Exception:
        return []


def run_self_heal(context: str = "startup") -> Dict[str, Any]:
    """
    자동 치유 실행. 사용자에게 묻지 않고 고칠 수 있는 것은 전부 고친다.
    """
    _log(f"=== Self-Heal 시작 ({context}) ===")
    state = _load_state()
    applied: List[str] = []

    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH, override=True)
    except Exception:
        pass

    # 정지/회로차단이 남아 있으면 글쓰기가 즉시 막힘 → 자동 해제
    try:
        from app.circuit_breaker import clear_stop, stop_requested

        if stop_requested() or context in (
            "startup",
            "gui_startup",
            "archive_publish",
            "archive_publish_blogger",
            "write_fix",
        ):
            clear_stop()
            applied.append("circuit:clear_stop")
    except Exception:
        pass

    # GUI 기동은 UI 블로킹·PC 부하를 피하려고 Ollama/chromedriver 킬을 생략
    light_gui = context in ("gui_startup", "gui_light", "gui_startup_light")
    force_ollama = (not light_gui) and (
        context.startswith("runtime_") or "ollama" in context or "offline" in context
    )
    steps = [
        fix_directories,
        fix_env_python_junk,
        fix_env_defaults,
        fix_write_env_defaults,
        fix_obsidian_vault,
        lambda: fix_nano_quota_mode(state),
    ]
    # chromedriver 전역 taskkill 은 GUI 기동 시 PC를 심하게 느리게 만듦 → 발행/쓰기 시에만
    # 블로거 글쓰기 중 orphan_cleanup 은 로그인 창을 죽여 invalid session 루프를 만든다
    skip_chrome = light_gui or context in (
        "archive_publish_blogger",
        "blogger_write",
        "blogger_protect",
    )
    try:
        from app.publish.blogger_guard import blogger_chrome_is_live

        if blogger_chrome_is_live():
            skip_chrome = True
            applied.append("chrome:blogger_protected")
    except Exception:
        pass
    if not skip_chrome:
        steps.append(fix_orphaned_chrome)
    if context in ("before_login2_write", "write_fix", "archive_publish", "one_click_review"):
        os.environ["YOUTUBE_SKIP_STUDIO"] = "1"
        os.environ.setdefault("ONE_CLICK_UPLOAD_VIDEO", "0")
        applied.append("session:YOUTUBE_SKIP_STUDIO=1")
    if not light_gui:
        steps.extend(
            [
                lambda: fix_ollama_overload(force_ping=force_ollama),
                fix_prefer_cloud_when_local_dead,
                fix_wireframe_archive,
            ]
        )
    for fn in steps:
        try:
            applied.extend(fn() or [])
        except Exception as e:
            _log(f"치유 단계 예외({getattr(fn, '__name__', fn)}): {e}")

    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_PATH, override=True)
    except Exception:
        pass

    report = {
        "context": context,
        "applied": applied,
        "diagnose": diagnose(),
        "ok": True,
    }
    state.setdefault("fixes", []).extend(
        [{"at": time.strftime("%Y-%m-%d %H:%M:%S"), "context": context, "items": applied}]
    )
    state["fixes"] = state["fixes"][-50:]
    _save_state(state)
    _log(f"=== Self-Heal 완료: {len(applied)}건 수정 ===")
    try:
        from app.pipeline_trace import record_heal

        meaningful = [x for x in applied if x and x not in ("circuit:clear_stop", "debounced")]
        noisy = context in ("startup", "gui_startup", "gui_light", "gui_startup_light", "cli")
        if meaningful and not noisy:
            record_heal(
                error=f"context={context}",
                symptom=context,
                applied=meaningful,
                why=f"자동 점검({context})",
                stage="heal",
            )
    except Exception:
        pass
    return report


def heal_for_symptom(symptom: str, detail: str = "") -> Dict[str, Any]:
    """증상별 즉시 치유."""
    symptom = (symptom or "").lower()
    applied: List[str] = []
    _log(f"증상 치유: {symptom} | {detail[:120]}")

    if symptom in ("ollama_timeout", "ollama_overload", "과부하", "timeout"):
        applied.extend(restart_ollama(force=False) or [])
        applied.extend(fix_prefer_cloud_when_local_dead() or [])
        return {"ok": True, "applied": applied, "symptom": symptom}

    if symptom in ("offline", "offline_stub", "단문", "189"):
        # 로컬 복구. Gemini 429가 겹치면 클라우드 우선 금지 → Ollama(qwen)로 글쓰기
        applied.extend(restart_ollama(force=False) or [])
        detail_l = (detail or "").lower()
        gemini_quota = any(
            k in detail_l for k in ("429", "resource_exhausted", "quota", "gemini")
        )
        if gemini_quota and _ollama_tags_ok(
            (_env_get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
        ):
            os.environ["AGENT_PREFER_CLOUD"] = "0"
            applied.append("session:AGENT_PREFER_CLOUD=0(ollama_on_gemini_429)")
            _log("offline+Gemini 429 → 로컬 Ollama 원고 우선")
        else:
            os.environ["AGENT_PREFER_CLOUD"] = "1"
            applied.append("session:AGENT_PREFER_CLOUD=1")
        applied.extend(fix_env_defaults() or [])
        return {"ok": True, "applied": applied, "symptom": symptom}

    if symptom in ("429", "nano_quota", "resource_exhausted"):
        applied.extend(apply_nano_quota_cooldown(detail or "429 quota") or [])
        # 글쓰기 LLM도 Gemini 429면 클라우드 우선 해제 → Ollama
        if _ollama_tags_ok(
            (_env_get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
        ):
            os.environ["AGENT_PREFER_CLOUD"] = "0"
            applied.append("session:AGENT_PREFER_CLOUD=0")
            _log("Gemini/Nano 429 → AGENT_PREFER_CLOUD=0 (Ollama 글쓰기)")
        try:
            from app.gemini_build import release as gemini_quota_release

            gemini_quota_release(force=True)
            applied.append("gemini_build:release")
        except Exception:
            pass
        return {"ok": True, "applied": applied, "symptom": symptom}

    if symptom in ("chrome", "chromedriver", "session"):
        applied.extend(fix_orphaned_chrome() or [])
        try:
            from app.error_fix_agent import fix_error_code

            applied.extend((fix_error_code(detail or symptom).get("applied") or []))
        except Exception:
            pass
        return {"ok": True, "applied": applied, "symptom": symptom}

    if symptom in ("error_code", "syntaxerror", "indentationerror", "traceback"):
        try:
            from app.error_fix_agent import fix_error_code

            applied.extend((fix_error_code(detail or symptom).get("applied") or []))
        except Exception as e:
            _log(f"error_fix_agent 예외: {e}")
        return {"ok": True, "applied": applied, "symptom": symptom}

    # 글쓰기/발행 계열 → 전용 즉시 치유
    if symptom in (
        "write",
        "write_error",
        "publish",
        "editor",
        "device_confirm",
        "blogger",
        "login2",
        "naver_write",
        "youtube_hijack",
        "글쓰기",
        "발행",
    ):
        return heal_write_error(detail or symptom, platform="")

    return run_self_heal(f"runtime_{symptom}")


def classify_write_error(error: str = "", platform: str = "") -> str:
    """글쓰기 실패 메시지를 증상 코드로 분류."""
    raw = error or ""
    m = raw.lower()
    plat = (platform or "").upper()
    if any(
        k in m
        for k in (
            "accounts.google",
            "studio.youtube",
            "youtube.com/signin",
            "youtube_hijack",
            "google 로그인",
        )
    ):
        return "youtube_hijack"
    if any(k in raw for k in ("기기", "등록안함", "deviceconfirm", "새로운 기기")) or "device" in m:
        return "device_confirm"
    if "blogger" in m or "새 글" in raw or plat.startswith("BLOG"):
        if any(k in raw for k in ("게시", "publish", "에디터", "진입", "새 글", "create")):
            return "blogger"
    if any(k in raw for k in ("발행 버튼", "발행 레이어", "최종 발행", "publish_btn", "게시 버튼")):
        return "publish_btn"
    if any(k in raw for k in ("에디터", "글쓰기 버튼", "goblogwrite", "스마트에디터", "진입 실패", "본문 미")):
        return "editor_entry"
    if "login2" in m or "playwright" in m:
        return "login2"
    if any(k in m for k in ("captcha", "2fa", "nid.naver")) or "로그인" in raw:
        return "login"
    if any(k in raw for k in ("회로", "연속실패", "중단", "stop_requested")):
        return "circuit"
    if "redirect=write" in m or "삭제되었거나" in raw:
        return "redirect_write"
    if "chrome" in m or "chromedriver" in m or "session not created" in m:
        return "chrome"
    return "write_generic"


def fix_write_env_defaults() -> List[str]:
    """글쓰기 안정용 .env/세션 기본값 — 묻지 않고 적용."""
    fixes: List[str] = []
    raw = _read_env_raw()
    changed = False
    defaults = {
        "NAVER_DEVICE_REGISTER": "1",
        "USE_LOGIN2_WRITER": "1",
        "SELF_HEAL_RUNTIME": "1",
        "WRITE_AUTO_HEAL": "1",
        "WRITE_AUTO_RETRY": "1",
        "GEMINI_QUOTA_SPLIT": "0",
        "BLOGGER_BROWSER_FIRST": "1",
        "CHROME_VISIBLE": "1",
        "BLOG_HEADLESS": "0",
        "CHROME_HEADLESS": "0",
        "AUTO_CONFIRM": "1",
        "FORCE_UNIQUE_PER_PLATFORM": "1",
        "LIVINGCOAT_SKIP_LOCAL_VIDEO": "1",
        "BLOG_UNIQUE_COUNT": "5",
        "SELENIUM_FALLBACK": "0",
        "ONE_CLICK_UPLOAD_VIDEO": "0",
        "YOUTUBE_SKIP_STUDIO": "1",
        "AUTO_SEICHU_AFTER_WRITE": "1",
        "POST_IMAGE_COUNT": "2",
        "POST_IMAGE_COUNT_RESTORE": "2",
    }
    for k, v in defaults.items():
        cur = _env_get(k)
        if not cur or (k == "GEMINI_QUOTA_SPLIT" and cur.strip() in ("1", "true", "True")):
            raw = _env_set(k, v, raw)
            os.environ[k] = v
            fixes.append(f"env:{k}={v}")
            changed = True
        else:
            os.environ.setdefault(k, cur)
    # Redirect=Write 사용 금지 플래그
    if (_env_get("NAVER_ALLOW_REDIRECT_WRITE") or "0").strip() not in ("0", "false", "no"):
        raw = _env_set("NAVER_ALLOW_REDIRECT_WRITE", "0", raw)
        os.environ["NAVER_ALLOW_REDIRECT_WRITE"] = "0"
        fixes.append("env:NAVER_ALLOW_REDIRECT_WRITE=0")
        changed = True
    for k in ("BLOG_HEADLESS", "CHROME_HEADLESS"):
        if (_env_get(k) or "0").strip().lower() in ("1", "true", "yes", "on"):
            raw = _env_set(k, "0", raw)
            os.environ[k] = "0"
            fixes.append(f"env:{k}=0")
            changed = True
    if (_env_get("CHROME_VISIBLE") or "1").strip().lower() in ("0", "false", "no", "off"):
        raw = _env_set("CHROME_VISIBLE", "1", raw)
        os.environ["CHROME_VISIBLE"] = "1"
        fixes.append("env:CHROME_VISIBLE=1")
        changed = True
    if (_env_get("POST_IMAGE_COUNT") or "2").strip() in ("0", "1"):
        raw = _env_set("POST_IMAGE_COUNT", "2", raw)
        os.environ["POST_IMAGE_COUNT"] = "2"
        fixes.append("env:POST_IMAGE_COUNT=2")
        changed = True
    if (_env_get("POST_IMAGE_COUNT_RESTORE") or "2").strip() in ("0", "1", ""):
        raw = _env_set("POST_IMAGE_COUNT_RESTORE", "2", raw)
        os.environ["POST_IMAGE_COUNT_RESTORE"] = "2"
        fixes.append("env:POST_IMAGE_COUNT_RESTORE=2")
        changed = True
    try:
        from app.config import canonical_blogger_posts_url, canonical_blogger_comments_url

        canon_c = canonical_blogger_comments_url()
        canon_p = canonical_blogger_posts_url()
        cur_c = (_env_get("BLOGGER_COMMENTS_URL") or "").strip()
        cur_b = (_env_get("BLOGGER_POSTS_URL") or "").strip()
        low_c = cur_c.lower()
        low_b = cur_b.lower()
        if (
            "draft.blogger.com/u/1/blog/comments/80488746860695244" not in low_c
            or "bpli=" in low_c
            or "www.blogger" in low_c
            or "?" in cur_c
        ):
            raw = _env_set("BLOGGER_COMMENTS_URL", canon_c, raw)
            os.environ["BLOGGER_COMMENTS_URL"] = canon_c
            fixes.append(f"env:BLOGGER_COMMENTS_URL={canon_c}")
            changed = True
        if (
            not re.search(r"draft\.blogger\.com/u/\d+/blog/posts/\d+", low_b)
            or "bpli=" in low_b
            or "www.blogger" in low_b
            or "?" in cur_b
        ):
            raw = _env_set("BLOGGER_POSTS_URL", canon_p, raw)
            os.environ["BLOGGER_POSTS_URL"] = canon_p
            fixes.append(f"env:BLOGGER_POSTS_URL={canon_p}")
            changed = True
        if (_env_get("BLOGGER_USER_INDEX") or "").strip() != "1":
            raw = _env_set("BLOGGER_USER_INDEX", "1", raw)
            os.environ["BLOGGER_USER_INDEX"] = "1"
            fixes.append("env:BLOGGER_USER_INDEX=1")
            changed = True
        os.environ.setdefault("BLOGGER_BROWSER_FIRST", "1")
        os.environ["BLOGGER_API_FIRST"] = os.environ.get("BLOGGER_API_FIRST") or "0"
        if (os.getenv("BLOGGER_API_FIRST") or "0").strip().lower() in ("1", "true", "yes"):
            raw = _env_set("BLOGGER_API_FIRST", "0", raw)
            os.environ["BLOGGER_API_FIRST"] = "0"
            fixes.append("env:BLOGGER_API_FIRST=0")
            changed = True
    except Exception:
        pass
    if changed:
        _write_env(raw)
        try:
            from dotenv import load_dotenv
            load_dotenv(ENV_PATH, override=True)
        except Exception:
            pass
    return fixes


def heal_write_error(error: str = "", platform: str = "") -> Dict[str, Any]:
    """글쓰기/발행 실패 시 즉시 복구. 사용자에게 묻지 않음. retry=True 면 1회 재시도 권고."""
    symptom = classify_write_error(error, platform)
    key = f"write:{symptom}:{(platform or '').upper()}"
    if not _debounce(key, 12):
        return {
            "ok": True,
            "applied": ["debounce"],
            "symptom": symptom,
            "retry": True,
            "message": "최근 동일 치유 완료 — 재시도만",
        }

    _log(f"글쓰기 즉시 치유: {symptom} | {(platform or '-')} | {(error or '')[:140]}")
    applied: List[str] = []

    # 0) 에러 코드 자동 수정 에이전트 (traceback/SyntaxError 등)
    try:
        from app.error_fix_agent import fix_error_code

        er = fix_error_code(error or "", platform=platform or "")
        for item in er.get("applied") or []:
            if item not in applied:
                applied.append(item)
    except Exception as e:
        _log(f"error_fix_agent 예외: {e}")

    # 1) 회로차단/정지 해제 — 글쓰기가 바로 막히지 않게
    try:
        from app.circuit_breaker import clear_stop, pipeline_breaker

        clear_stop()
        applied.append("circuit:clear_stop")
        try:
            br = pipeline_breaker()
            if getattr(br, "consecutive", 0) >= getattr(br, "max_consecutive", 3):
                br.consecutive = 0
                if hasattr(br, "open_reason"):
                    br.open_reason = ""
                applied.append("circuit:reset_consecutive")
        except Exception:
            pass
    except Exception:
        pass

    # 2) 글쓰기 env 기본값
    applied.extend(fix_write_env_defaults() or [])

    # 2b) 보관함 키워드↔본문/이미지 불일치 + 중간·끝 마커
    try:
        from app.content.draft_archive import heal_mismatched_drafts

        r = heal_mismatched_drafts(max_groups=0, regen_images=False)
        applied.append(
            f"archive:markers={r.get('markers', 0)} rewrite={r.get('rewritten_groups', 0)}"
        )
    except Exception as e:
        _log(f"archive heal 예외: {e}")

    # 3) Chrome 좀비/락 — 블로거 세션 보호 중이면 스킵
    plat_u = (platform or "").upper()
    try:
        from app.publish.blogger_guard import blogger_chrome_is_live

        blogger_live = blogger_chrome_is_live()
    except Exception:
        blogger_live = False
    if blogger_live or symptom == "blogger" or "BLOGGER" in plat_u:
        applied.append("chrome:blogger_protected")
        _log("글쓰기 치유: blogger 세션 보호 — orphan_cleanup 스킵")
    else:
        applied.extend(fix_orphaned_chrome() or [])

    # 4) Gemini Build 락 해제 (원고/발행 방해 제거)
    try:
        from app.gemini_build import release as gemini_quota_release

        gemini_quota_release(force=True)
        applied.append("gemini:quota_release")
    except Exception:
        pass

    # 5) 증상별 추가 조치
    if symptom == "youtube_hijack":
        os.environ["YOUTUBE_SKIP_STUDIO"] = "1"
        os.environ["ONE_CLICK_UPLOAD_VIDEO"] = "0"
        applied.append("session:YOUTUBE_SKIP_STUDIO=1")
        try:
            from app.paths import PROJECT_ROOT
            from app.chrome_automation import kill_orphaned_chromedrivers

            kill_orphaned_chromedrivers(
                user_data_dir=str(PROJECT_ROOT / "chrome_user_profile_social")
            )
            applied.append("chrome:kill_youtube_studio")
        except Exception:
            pass
    elif symptom == "device_confirm":
        os.environ["NAVER_DEVICE_REGISTER"] = "1"
        applied.append("session:NAVER_DEVICE_REGISTER=1")
    elif symptom == "redirect_write":
        os.environ["NAVER_ALLOW_REDIRECT_WRITE"] = "0"
        applied.append("session:Redirect=Write금지")
    elif symptom == "login2":
        applied.extend(fix_orphaned_chrome() or [])
        os.environ["USE_LOGIN2_WRITER"] = "1"
        applied.append("session:USE_LOGIN2_WRITER=1")
    elif symptom == "blogger":
        os.environ["BLOGGER_BROWSER_FIRST"] = "1"
        applied.append("session:BLOGGER_BROWSER_FIRST=1")
        # 살아있는 블로거 크롬은 건드리지 않음. 파일 락만 세션 없을 때 제거.
        try:
            from app.publish.blogger_guard import blogger_chrome_is_live

            if not blogger_chrome_is_live():
                blogger_profile = ROOT / "chrome_user_profile_blogger"
                if blogger_profile.exists():
                    from app.publish.chrome_automation import remove_chrome_profile_locks

                    remove_chrome_profile_locks(str(blogger_profile))
                    applied.append("blogger:profile_unlock")
            else:
                applied.append("blogger:session_kept")
        except Exception:
            pass
    elif symptom == "chrome":
        try:
            from app.publish.blogger_guard import blogger_chrome_is_live

            if blogger_chrome_is_live():
                applied.append("chrome:blogger_protected")
            else:
                applied.extend(fix_orphaned_chrome() or [])
        except Exception:
            applied.extend(fix_orphaned_chrome() or [])
    elif symptom == "login":
        applied.append("hint:manual_captcha_window")

    # 6) 공통 self-heal 패스
    try:
        r = run_self_heal("write_fix")
        for item in (r.get("applied") or []):
            if item not in applied:
                applied.append(item)
    except Exception as e:
        _log(f"write_fix run_self_heal 예외: {e}")

    try:
        from app.pipeline_trace import explain_why, record_heal

        why = explain_why(symptom, error)
    except Exception:
        why = symptom or (error or "")[:120]
        record_heal = None  # type: ignore
    report = {
        "ok": True,
        "applied": applied,
        "symptom": symptom,
        "why": why,
        "retry": True,
        "platform": platform or "",
        "message": f"글쓰기 치유 {len(applied)}건 ({symptom}) — {why}",
    }
    try:
        if record_heal:
            record_heal(error=error or "", symptom=symptom, applied=applied, why=why, stage="heal")
    except Exception:
        pass
    try:
        print(f"SELF_HEAL: {len(applied)}건 수정 (write/{symptom}) why={why}", flush=True)
    except Exception:
        pass
    state = _load_state()
    state.setdefault("fixes", []).append(
        {
            "at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "context": "heal_write_error",
            "items": applied,
            "symptom": symptom,
        }
    )
    state["fixes"] = state["fixes"][-50:]
    _save_state(state)
    return report


def note_runtime_error(error: str):
    """런타임 에러를 보고 즉시 대응. 책임자 1회 실패 = 해고 후 S급 재임명."""
    err_raw = error or ""
    err = err_raw.lower()
    state = _load_state()

    def _fire(sym: str) -> None:
        if not _debounce(f"hr_fire_{sym}", 60):
            return
        try:
            from app.org.personnel import fire_on_failure

            fire_on_failure(sym, err_raw)
        except Exception:
            pass

    if "실사 폴백" in err_raw or "loremflickr" in err:
        return
    if ("429" in err or "resource_exhausted" in err) and (
        "nano" in err or "banana" in err or "gemini" in err or "쿼터" in err_raw
    ):
        _fire("429")
        applied = apply_nano_quota_cooldown(err_raw)
        # 글쓰기까지 Gemini를 쓰면 같은 429로 멈춤 → Ollama 우선
        try:
            host = (_env_get("OLLAMA_HOST") or "http://localhost:11434").rstrip("/")
            if _ollama_tags_ok(host):
                os.environ["AGENT_PREFER_CLOUD"] = "0"
                applied = list(applied or []) + ["session:AGENT_PREFER_CLOUD=0"]
                _log("런타임 Gemini 429 → AGENT_PREFER_CLOUD=0")
        except Exception:
            pass
        if _debounce("record_heal_429", 180):
            try:
                from app.pipeline_trace import record_heal

                record_heal(
                    error=err_raw,
                    symptom="429",
                    applied=applied or ["nano_cooldown", "POST_IMAGE_COUNT=2(min mid+end)", "openai_polli_stock"],
                    why="Gemini/Nano Banana 이미지 쿼터 초과 → OpenAI/Stock 폴백",
                    stage="images",
                )
            except Exception:
                pass
        return

    if any(k in err for k in ("타임아웃", "timeout", "과부하", "ollama", "쿨다운")):
        if any(k in err for k in ("타임아웃", "timeout", "과부하", "쿨다운")):
            _fire("ollama_timeout")
            mark_ollama_overload(err_raw)
            return

    if "offline" in err or "189자" in err_raw or "제공자: offline" in err_raw:
        if _debounce("runtime_offline", 35):
            _fire("offline")
            heal_for_symptom("offline", err_raw)
        return

    # 글쓰기/발행 실패 → 즉시 치유
    write_keys = (
        "글쓰기",
        "에디터",
        "발행",
        "게시",
        "login2",
        "goblogwrite",
        "기기",
        "등록",
        "blogger",
        "새 글",
        "redirect=write",
        "삭제되었거나",
        "스마트에디터",
        "본문 미",
        "발행 레이어",
    )
    if any(k in err_raw.lower() or k in err_raw for k in write_keys) or "redirect=write" in err:
        if _debounce("runtime_write", 15):
            _fire("write")
            heal_write_error(err_raw)
        return

    if "chromedriver" in err or "session not created" in err:
        _fire("chrome")
        try:
            from app.publish.blogger_guard import blogger_chrome_is_live

            if blogger_chrome_is_live():
                _log("Chrome 세션 오류지만 blogger 보호 중 — orphan cleanup 스킵")
            else:
                fix_orphaned_chrome()
                _log("Chrome 세션 오류 → orphan cleanup")
        except Exception:
            fix_orphaned_chrome()
            _log("Chrome 세션 오류 → orphan cleanup")
        if _debounce("runtime_chrome_code", 45):
            try:
                from app.error_fix_agent import fix_error_code

                fix_error_code(err_raw)
            except Exception:
                pass
            heal_write_error(err_raw, platform="CHROME")
        return

    if any(
        k in err
        for k in (
            "traceback",
            "syntaxerror",
            "indentationerror",
            "attributeerror",
            "typeerror",
            "nameerror",
        )
    ):
        if _debounce("runtime_error_code", 25):
            _fire("error_code")
            try:
                from app.error_fix_agent import fix_error_code

                fix_error_code(err_raw)
            except Exception:
                pass
        return


# GUI 로그 감시용 패턴 → 증상
_LOG_PATTERNS = [
    (re.compile(r"타임아웃\s*\d+s|과부하 쿨다운|Ollama 과부하", re.I), "ollama_timeout"),
    (re.compile(r"제공자:\s*offline|offline\s*/\s*\d+자", re.I), "offline"),
    (re.compile(r"AgentOrchestra\]\s*실패", re.I), "offline"),
    (re.compile(r"429|resource_exhausted|쿼터 소진", re.I), "429"),
    (re.compile(r"session not created|chromedriver", re.I), "chrome"),
    (re.compile(r"Traceback \(most recent call last\)|SyntaxError|IndentationError|AttributeError", re.I), "error_code"),
    (re.compile(r"에디터 진입 실패|스마트에디터 로드 실패|글쓰기 버튼|GoBlogWrite", re.I), "editor"),
    (re.compile(r"발행 레이어 실패|발행 버튼|최종 발행|게시 버튼|게시 미확정", re.I), "publish"),
    (re.compile(r"기기 확인|새로운 기기|deviceconfirm|등록안함", re.I), "device_confirm"),
    (re.compile(r"accounts\.google|studio\.youtube|YouTube Studio|Google 로그인", re.I), "youtube_hijack"),
    (re.compile(r"login2 실패|login2 예외|Playwright 글쓰기", re.I), "login2"),
    (re.compile(r"Blogger.*실패|새 글 에디터|새 글 버튼 미검출", re.I), "blogger"),
    (re.compile(r"\[글쓰기 실패\]|posted=False|글쓰기 미완료", re.I), "write"),
]


def watch_log_line(line: str) -> Optional[Dict[str, Any]]:
    """
    GUI stdout 한 줄 감시. 에러 패턴이면 백그라운드 self-heal.
    SELF_HEAL_RUNTIME=0 이면 비활성.
    """
    if (_env_get("SELF_HEAL_RUNTIME") or "1") == "0":
        return None
    text = (line or "").strip()
    if not text or len(text) < 8:
        return None
    # SelfHeal 자신의 로그는 무시 (재귀 방지)
    if "[SelfHeal]" in text or text.startswith("SELF_HEAL:"):
        return None
    for pat, symptom in _LOG_PATTERNS:
        if pat.search(text):
            if not _debounce(f"watch:{symptom}", 28):
                return None

            def _run(sym=symptom, detail=text):
                try:
                    heal_for_symptom(sym, detail)
                except Exception as e:
                    _log(f"watch_log heal 예외: {e}")

            threading.Thread(target=_run, daemon=True, name="self-heal-watch").start()
            try:
                from app.pipeline_trace import record_heal, explain_why

                record_heal(
                    error=text[:220],
                    symptom=symptom,
                    applied=[f"watch→heal_for_symptom({symptom})"],
                    why=explain_why(symptom, text),
                    stage="heal",
                )
            except Exception:
                pass
            return {"triggered": symptom, "line": text[:160]}
    return None


if __name__ == "__main__":
    r = run_self_heal("cli")
    print(json.dumps(r, ensure_ascii=False, indent=2))
