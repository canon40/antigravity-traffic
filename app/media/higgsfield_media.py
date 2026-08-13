# -*- coding: utf-8 -*-
"""Higgsfield CLI — 블로그 글 맞춤 이미지/영상 생성.

IMAGE_BACKEND=higgsfield|auto 일 때 하이퍼리얼 파이프라인 최우선.
HIGGSFIELD_VIDEO=1 (기본) 이면 Seedance로 숏폼도 생성.
"""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import json
import os
import re
import shutil
import subprocess
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

import requests

try:
    from app.config import settings
except Exception:
    settings = None  # type: ignore

ROOT = str(PROJECT_ROOT)
IMG_DIR = os.path.join(ROOT, "generated_images")
try:
    from app.paths import shorts_video_dir

    VID_DIR = str(shorts_video_dir())
except Exception:
    VID_DIR = os.path.join(ROOT, "generated_videos")

_HIGGS_OK: Optional[bool] = None
_HIGGS_DEAD_UNTIL = 0.0
_HIGGS_COOL_PATH = os.path.join(ROOT, "data", "higgs_credit_cooldown.json")


def _load_hf_cool() -> float:
    global _HIGGS_DEAD_UNTIL
    try:
        if os.path.isfile(_HIGGS_COOL_PATH):
            data = json.loads(open(_HIGGS_COOL_PATH, encoding="utf-8").read())
            until = float(data.get("until") or 0)
            if until > time.time():
                _HIGGS_DEAD_UNTIL = max(_HIGGS_DEAD_UNTIL, until)
    except Exception:
        pass
    return float(_HIGGS_DEAD_UNTIL or 0)


def _mark_hf_cool(sec: float, reason: str) -> None:
    global _HIGGS_DEAD_UNTIL
    until = time.time() + max(60.0, float(sec or 600))
    _HIGGS_DEAD_UNTIL = max(_HIGGS_DEAD_UNTIL, until)
    try:
        os.makedirs(os.path.dirname(_HIGGS_COOL_PATH), exist_ok=True)
        open(_HIGGS_COOL_PATH, "w", encoding="utf-8").write(
            json.dumps({"until": _HIGGS_DEAD_UNTIL, "reason": (reason or "")[:180]}, ensure_ascii=False)
        )
    except Exception:
        pass


def _print(msg: str) -> None:
    try:
        print(f"[Higgsfield] {msg}", flush=True)
    except Exception:
        pass


def _env(name: str, default: str = "") -> str:
    v = (os.getenv(name) or "").strip()
    if v:
        return v
    if settings is not None:
        return str(getattr(settings, name, default) or default).strip()
    return default


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "y", "on")


def higgsfield_bin() -> str:
    return shutil.which("higgsfield") or "higgsfield"


def cli_available() -> bool:
    global _HIGGS_OK
    if _HIGGS_OK is not None:
        return _HIGGS_OK
    try:
        r = subprocess.run(
            [higgsfield_bin(), "--version"],
            capture_output=True,
            text=True,
            timeout=20,
            encoding="utf-8",
            errors="replace",
        )
        _HIGGS_OK = r.returncode == 0
    except Exception:
        _HIGGS_OK = False
    return bool(_HIGGS_OK)


def account_ready() -> bool:
    """인증·크레딧 확인 (캐시 없음 — 세션마다 가볍게)."""
    if time.time() < _load_hf_cool():
        return False
    if not cli_available():
        return False
    try:
        r = subprocess.run(
            [higgsfield_bin(), "account", "status"],
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            errors="replace",
        )
        out = (r.stdout or "") + (r.stderr or "")
        if r.returncode != 0:
            low = out.lower()
            if "session expired" in low or "not authenticated" in low or "login" in low:
                _print("미인증 — higgsfield auth login 필요")
            return False
        return "credit" in out.lower() or "@" in out
    except Exception as e:
        _print(f"account status 실패: {e}")
        return False


def prefer_higgsfield() -> bool:
    if (_env("FREE_ONLY", "0") or "0").lower() in ("1", "true", "yes", "on"):
        return False
    if (_env("HIGGSFIELD_DISABLED", "0") or "0").lower() in ("1", "true", "yes", "on"):
        return False
    mode = (_env("IMAGE_BACKEND", "auto") or "auto").lower()
    if mode in ("higgsfield", "hf", "higgs"):
        return True
    if mode in ("comfyui", "comfy", "folder", "gemini", "nano_banana", "api"):
        return False
    if mode == "auto":
        return _env_bool("HIGGSFIELD_PREFERRED", True) and cli_available()
    return False


def video_enabled() -> bool:
    """블로그 글마다 영상 생성 여부. 기본 OFF — 일 1개는 daily_social_ad 사용."""
    return _env_bool("HIGGSFIELD_VIDEO", False) or _env_bool("HIGGSFIELD_BLOG_VIDEO", False)


def image_model() -> str:
    return _env("HIGGSFIELD_IMAGE_MODEL", "gpt_image_2") or "gpt_image_2"


def video_model() -> str:
    return _env("HIGGSFIELD_VIDEO_MODEL", "seedance_2_0") or "seedance_2_0"


def _clip(text: str, n: int) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    return t[:n]


def blog_image_prompt(
    product: str,
    keyword: str,
    title: str = "",
    content: str = "",
    step: int = 0,
    section_label: str = "",
) -> str:
    """글 주제·본문·섹션에 맞춘 하이퍼리얼 제품/라이프스타일 이미지 프롬프트."""
    section_scenes = {
        "intro": "hero lifestyle establishing shot, product benefit visible at a glance, bright natural light",
        "comparison": "split visual mood: professional shop vs clean DIY home result, editorial comparison",
        "howto": "step-by-step application scene, hands applying coating on surface, instructional product photo",
        "review": "3-month real-use lifestyle, satisfied clean surface, authentic apartment interior",
        "faq": "friendly Q&A mood, product on counter with soft daylight, trust-building catalog shot",
        "summary": "final hero product shot with glossy protected surface, commercial wrap-up composition",
    }
    scenes = [
        "close-up photoreal product lifestyle shot, natural window light, shallow depth of field, 85mm",
        "wide editorial lifestyle scene showing the benefit in daily use, soft daylight, DSLR photo",
        "macro detail of coated glossy surface with water beading, ultra sharp, no people",
        "before-after mood: clean protected surface after coating, bright apartment interior",
        "hands-free product hero on clean marble, commercial catalog photo, softbox",
        "outdoor real-world application context matching the topic, golden hour, hyperrealistic",
    ]
    label = (section_label or "").strip().lower()
    scene = section_scenes.get(label) or scenes[step % len(scenes)]
    try:
        from app.content.product_content_manager import (
            canonicalize,
            hyperreal_scene_lock,
            scene_keyword,
            slot_of,
        )

        product = canonicalize(product, keyword)
        keyword = scene_keyword(product, keyword)
        slot = slot_of(product, "")
        locked = ""
        try:
            from app.content.article_flow_images import infer_visual

            vis = infer_visual(
                excerpt=f"{title or ''} {content or ''}",
                product=product,
                keyword=keyword,
                role="end" if (label in ("summary", "review") or step % 2 == 1) else "mid",
                slot=slot,
            )
            if vis.get("scene_en"):
                scene = str(vis["scene_en"])
                locked = scene  # 흐름 장면이 키워드 폴백에 덮이지 않게
            else:
                locked = hyperreal_scene_lock(product, keyword, title, content)
                if locked:
                    scene = locked
        except Exception:
            locked = hyperreal_scene_lock(product, keyword, title, content)
            if locked:
                scene = locked
    except Exception:
        slot = ""
        locked = ""
    blob = f"{keyword or ''} {title or ''} {content or ''}"
    if locked:
        pass
    elif slot == "living" and any(x in blob for x in ("식탁", "원목", "상판", "테이블", "dining")):
        scene = (
            "EMPTY wooden or ceramic TABLETOP being ceramic-coated with applicator pad and coating bottle, no food no plates"
            if (step % 2 == 0)
            else "finished ceramic-coated EMPTY tabletop gloss, fingerprint-free, coating bottle in corner, no food no dishes"
        )
    elif slot in ("", "bike") and any(x in blob for x in ("바이크", "헬멧", "오토바이", "카울")):
        scene = "motorcycle fairing or helmet visor ceramic coating application, glossy clear coat, no people faces"
    elif slot in ("", "car") and any(x in blob for x in ("자동차", "퍼마", "도장", "세차", "유리막", "범퍼")):
        scene = "car hood ceramic coating applicator in garage, water beading on paint, no people faces"
    kw = _clip(keyword or product, 80)
    prod = _clip(product or "premium coating product", 60)
    ttl = _clip(title, 90)
    body = _clip(content, 220)
    nonce = uuid.uuid4().hex[:8]
    return (
        f"Hyperrealistic commercial photograph for a Korean blog post. "
        f"Product: {prod}. Topic/keyword: {kw}. "
        f"Post title: {ttl}. Section: {label or f'step_{step}'}. Content cues: {body}. "
        f"Scene: {scene}. "
        f"Must match the article topic (coating/application surface), NOT food/restaurant stock. "
        f"Real camera photo, 8K UHD, accurate materials, "
        f"no food, no dishes, no plates, no text, no watermark, no logo overlay, no cartoon, no CGI look. Unique id {nonce}."
    )


def blog_video_prompt(
    product: str,
    keyword: str,
    title: str = "",
    content: str = "",
    narration: str = "",
) -> str:
    kw = _clip(keyword or product, 80)
    prod = _clip(product or "premium coating", 60)
    ttl = _clip(title, 90)
    body = _clip(content, 180)
    vo = _clip(narration or "", 280)
    if not vo:
        vo = (
            f"아직도 {kw} 때문에 고민하세요? {prod}로 한 번에 끝내세요. "
            f"구매 링크는 설명란을 확인하세요!"
        )
    return (
        f"Vertical short-form commercial video (~10 seconds) with CLEAR SPOKEN KOREAN VOICEOVER. "
        f"Subject: {prod}. Topic: {kw}. Title: {ttl}. Story cues: {body}. "
        f"REQUIRED AUDIO: a natural Korean female narrator speaks these exact lines aloud "
        f"(no English, no mute, no music-only): 「{vo}」. "
        f"Lip-sync not required if no face; voice must be loud and intelligible throughout. "
        f"Visuals: smooth camera push-in, water beading / gloss reveal matching the topic, "
        f"natural light, photoreal, no on-screen text, no logo, commercial quality."
    )


def build_korean_narration(product: str, keyword: str, store_link: str = "") -> str:
    """숏폼 ~10초용 한국어 멘트 (궁금증 훅)."""
    kw = _clip(keyword or product, 40)
    prod = _clip(product or "코팅제", 30)
    cta = "설명란 구매 링크에서 바로 확인하세요!" if store_link else "지금 바로 확인해 보세요!"
    # 질문형 → 해법 → CTA
    if "?" in kw or "까" in kw or "나요" in kw or "되나" in kw:
        return f"{kw} {prod}로 해결해 보세요. {cta}"
    return (
        f"{kw}, 궁금하셨죠? {prod}로 달라진 결과를 10초로 확인하세요. {cta}"
    )


def generate_voiceover_file(
    narration: str,
    out_path: str,
) -> str:
    """Seed Audio로 한국어 나레이션 WAV 생성."""
    if not account_ready():
        return ""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    script = _clip(narration, 320)
    prompt = (
        "Clear Korean female commercial voiceover only. Natural conversational Korean speech, "
        "warm confident tone, no background music, no SFX, no English. "
        f"Speak exactly: 「{script}」"
    )
    model = _env("HIGGSFIELD_AUDIO_MODEL", "seed_audio") or "seed_audio"
    extra = ["--format", "wav", "--sample_rate", "44100"]
    urls, _ = _run_generate(model, prompt, extra_args=extra, wait_timeout="8m")
    if not urls:
        return ""
    pick = urls[0]
    for u in urls:
        if any(x in u.lower() for x in (".wav", ".mp3", ".ogg", "audio")):
            pick = u
            break
    if not out_path.lower().endswith((".wav", ".mp3", ".ogg")):
        out_path = out_path + ".wav"
    path = _download(pick, out_path)
    if path:
        _print(f"나레이션 저장: {os.path.basename(path)}")
    return path


def _extract_urls(obj: Any) -> List[str]:
    found: List[str] = []

    def walk(x: Any) -> None:
        if isinstance(x, str):
            if x.startswith("http") and any(
                ext in x.lower()
                for ext in (
                    ".png",
                    ".jpg",
                    ".jpeg",
                    ".webp",
                    ".mp4",
                    ".webm",
                    ".mov",
                    ".wav",
                    ".mp3",
                    "/media",
                    "cdn",
                    "higgsfield",
                    "cloudfront",
                    "storage",
                )
            ):
                found.append(x)
            elif x.startswith("http") and (
                "result" in x.lower() or "download" in x.lower() or "asset" in x.lower()
            ):
                found.append(x)
        elif isinstance(x, dict):
            for key in (
                "result_url",
                "min_result_url",
                "thumbnail_url",
                "url",
                "uri",
                "download_url",
                "media_url",
            ):
                v = x.get(key)
                if isinstance(v, str) and v.startswith("http"):
                    found.append(v)
            for _k, v in x.items():
                walk(v)
        elif isinstance(x, list):
            for i in x:
                walk(i)

    walk(obj)
    seen = set()
    out = []
    for u in found:
        if u not in seen:
            seen.add(u)
            out.append(u)
    out.sort(
        key=lambda u: (
            0 if ".mp4" in u.lower() else (1 if any(x in u.lower() for x in (".wav", ".mp3")) else 2),
            u,
        )
    )
    return out


def _parse_cli_json(stdout: str) -> Any:
    text = (stdout or "").strip()
    if not text:
        return None
    # BOM / 잡문자 제거
    if text.startswith("\ufeff"):
        text = text.lstrip("\ufeff")
    for i, ch in enumerate(text):
        if ch in "[{":
            chunk = text[i:]
            # 끝의 비 JSON 잡음 제거 시도
            for end in range(len(chunk), 0, -1):
                try:
                    return json.loads(chunk[:end])
                except Exception:
                    continue
            break
    try:
        return json.loads(text)
    except Exception:
        return None


def _download(url: str, out_path: str) -> str:
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    r = requests.get(url, timeout=180, stream=True, headers={"User-Agent": "AutoBlog/Higgsfield"})
    r.raise_for_status()
    with open(out_path, "wb") as f:
        for chunk in r.iter_content(65536):
            if chunk:
                f.write(chunk)
    if not os.path.isfile(out_path) or os.path.getsize(out_path) < 2000:
        try:
            os.remove(out_path)
        except Exception:
            pass
        return ""
    return os.path.abspath(out_path)


def _run_generate(
    model: str,
    prompt: str,
    extra_args: Optional[List[str]] = None,
    wait_timeout: str = "15m",
) -> Tuple[List[str], str]:
    """반환: (urls, raw_stdout)."""
    global _HIGGS_DEAD_UNTIL
    cmd = [
        higgsfield_bin(),
        "generate",
        "create",
        model,
        "--prompt",
        prompt,
        "--wait",
        "--wait-timeout",
        wait_timeout,
        "--wait-interval",
        "5s",
        "--json",
    ]
    if extra_args:
        cmd.extend(extra_args)
    _print(f"생성 중 model={model} …")
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    try:
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60 * 22,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
    except subprocess.TimeoutExpired:
        _print("타임아웃")
        return [], ""
    except Exception as e:
        _print(f"CLI 예외: {e}")
        return [], ""

    out = (r.stdout or "") + "\n" + (r.stderr or "")
    if r.returncode != 0:
        low = out.lower()
        if "credit" in low and ("insufficient" in low or "not enough" in low):
            _mark_hf_cool(3600, "not_enough_credits")
            _print("크레딧 부족 — 1시간 쿨다운 (랜덤 스톡으로 대체하지 않음)")
        elif "session expired" in low or "not authenticated" in low:
            _mark_hf_cool(600, "session")
            _print("세션 만료 — 재로그인 필요")
        else:
            _print(f"실패 rc={r.returncode}: {_clip(out, 240)}")
        return [], out

    data = _parse_cli_json(r.stdout or "")
    urls = _extract_urls(data) if data is not None else []
    if not urls:
        for line in (r.stdout or "").splitlines():
            m = re.search(r"https?://\S+", line)
            if m:
                urls.append(m.group(0).rstrip("),\"'"))
    if not urls and r.stderr:
        data2 = _parse_cli_json(r.stderr)
        urls = _extract_urls(data2) if data2 is not None else []
    return urls, out


def generate_image_file(
    product: str,
    keyword: str,
    out_path: str,
    title: str = "",
    content: str = "",
    step: int = 0,
    section_label: str = "",
) -> str:
    if not account_ready():
        return ""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
    prompt = blog_image_prompt(
        product, keyword, title=title, content=content, step=step, section_label=section_label
    )
    aspect = _env("HIGGSFIELD_IMAGE_ASPECT", "4:3") or "4:3"
    resolution = _env("HIGGSFIELD_IMAGE_RESOLUTION", "2k") or "2k"
    quality = _env("HIGGSFIELD_IMAGE_QUALITY", "high") or "high"
    extra = [
        "--aspect_ratio",
        aspect,
        "--resolution",
        resolution,
        "--quality",
        quality,
    ]
    urls, _ = _run_generate(image_model(), prompt, extra_args=extra, wait_timeout="10m")
    if not urls:
        return ""
    # prefer image-like URL
    pick = urls[0]
    for u in urls:
        if any(x in u.lower() for x in (".png", ".jpg", ".jpeg", ".webp", "image")):
            pick = u
            break
    # ensure jpg extension for blog upload
    if not out_path.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        out_path = out_path + ".jpg"
    path = _download(pick, out_path)
    if path:
        _print(f"이미지 저장: {os.path.basename(path)}")
    return path


def generate_video_file(
    product: str,
    keyword: str,
    out_path: str,
    title: str = "",
    content: str = "",
    start_image: str = "",
    narration: str = "",
    store_link: str = "",
    force: bool = False,
) -> str:
    """영상 + 한국어 나레이션. force=True 이면 HIGGSFIELD_VIDEO=0 이어도 생성(일일 소셜광고)."""
    if not force and not video_enabled():
        return ""
    if not account_ready():
        return ""
    os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)

    vo = (narration or "").strip() or build_korean_narration(product, keyword, store_link)
    prompt = blog_video_prompt(product, keyword, title=title, content=content, narration=vo)

    # 1) Seed Audio 나레이션
    audio_path = ""
    if _env_bool("HIGGSFIELD_VOICEOVER", True):
        audio_out = os.path.splitext(out_path)[0] + "_vo.wav"
        _print("한국어 나레이션(Seed Audio) 생성…")
        audio_path = generate_voiceover_file(vo, audio_out) or ""

    # Seedance: ~10초 목표. 실패 시 12초 → 오디오없이 VO프롬프트만 재시도
    try:
        duration = int(_env("HIGGSFIELD_VIDEO_DURATION", "10") or "10")
    except Exception:
        duration = 10
    if duration < 8:
        duration = 10
    duration = min(15, max(8, duration))
    resolution = _env("HIGGSFIELD_VIDEO_RESOLUTION", "720p") or "720p"
    aspect = _env("HIGGSFIELD_VIDEO_ASPECT", "9:16") or "9:16"
    mode = _env("HIGGSFIELD_VIDEO_MODE", "fast") or "fast"

    attempts = []
    # 1) 요청 duration + 나레이션 오디오
    attempts.append({"duration": duration, "audio": True, "gen_audio": True})
    # 2) 12초 + 나레이션 (10초 실패 대비, 비슷하게 길게)
    if duration != 12:
        attempts.append({"duration": 12, "audio": True, "gen_audio": True})
    # 3) 오디오 파일 없이 generate_audio만 (프롬프트에 한국어 대사)
    attempts.append({"duration": duration, "audio": False, "gen_audio": True})
    if duration != 12:
        attempts.append({"duration": 12, "audio": False, "gen_audio": True})

    urls: List[str] = []
    for i, att in enumerate(attempts):
        extra = [
            "--duration",
            str(att["duration"]),
            "--resolution",
            resolution,
            "--aspect_ratio",
            aspect,
            "--mode",
            mode,
            "--generate_audio",
            "true" if att["gen_audio"] else "false",
        ]
        if start_image and os.path.isfile(start_image):
            extra.extend(["--start-image", os.path.abspath(start_image)])
        use_audio = att["audio"] and audio_path and os.path.isfile(audio_path)
        if use_audio:
            extra.extend(["--audio", os.path.abspath(audio_path)])
            _print(f"시도 {i+1}: {att['duration']}초 + 나레이션 WAV")
        else:
            _print(f"시도 {i+1}: {att['duration']}초 + 내장 보이스(프롬프트)")
        urls, _ = _run_generate(video_model(), prompt, extra_args=extra, wait_timeout="20m")
        if urls:
            break
        _print(f"시도 {i+1} 실패 → 다음 폴백")

    if not urls:
        return ""
    pick = urls[0]
    for u in urls:
        if any(x in u.lower() for x in (".mp4", ".webm", ".mov", "video")):
            pick = u
            break
    if not out_path.lower().endswith((".mp4", ".webm", ".mov")):
        out_path = out_path + ".mp4"
    path = _download(pick, out_path)
    if path:
        _print(f"영상 저장(나레이션 포함): {os.path.basename(path)}")
        try:
            from app.media.comfyui_bridge import maybe_upscale

            up = maybe_upscale(path)
            if up and up != path:
                path = up
                _print(f"RTX 업스케일: {os.path.basename(path)}")
        except Exception as e:
            _print(f"RTX 업스케일 스킵: {e}")
    return path


def prepare_blog_media(
    product: str,
    keyword: str = "",
    title: str = "",
    content: str = "",
    image_count: int = 2,
    with_video: Optional[bool] = None,
) -> Dict[str, Any]:
    """글 맞춤 이미지(+옵션 영상) 일괄 생성."""
    os.makedirs(IMG_DIR, exist_ok=True)
    os.makedirs(VID_DIR, exist_ok=True)
    stamp = int(time.time() * 1000)
    slug = re.sub(r"[^\w가-힣]+", "_", (keyword or product or "post"))[:24] or "post"
    images: List[str] = []
    want = max(1, min(4, int(image_count or 2)))
    try:
        from app.blog_package import extract_content_sections

        sections = extract_content_sections(
            content, max_sections=want, product=product, keyword=keyword, title=title
        )
    except Exception:
        sections = [{"label": f"step_{i}", "text": content} for i in range(want)]

    for i in range(want):
        out = os.path.join(IMG_DIR, f"hf_{stamp}_{i}_{slug}_{uuid.uuid4().hex[:6]}.jpg")
        sec = sections[i] if i < len(sections) else {"label": f"step_{i}", "text": content}
        sec_body = "\n".join(
            x for x in ((sec.get("scene_en") or "").strip(), (sec.get("text") or content or "").strip()) if x
        )
        got = generate_image_file(
            product,
            keyword,
            out,
            title=title,
            content=sec_body or content,
            step=i,
            section_label=str(sec.get("label") or f"step_{i}"),
        )
        if got:
            images.append(got)

    video = ""
    do_vid = video_enabled() if with_video is None else bool(with_video)
    if do_vid and images:
        vout = os.path.join(VID_DIR, f"hf_{stamp}_{slug}_{uuid.uuid4().hex[:6]}.mp4")
        video = generate_video_file(
            product,
            keyword,
            vout,
            title=title,
            content=content,
            start_image=images[0],
        ) or ""

    return {"images": images, "video": video, "provider": "higgsfield"}


def diagnose() -> dict:
    ready = False
    status = ""
    try:
        if cli_available():
            r = subprocess.run(
                [higgsfield_bin(), "account", "status"],
                capture_output=True,
                text=True,
                timeout=25,
                encoding="utf-8",
                errors="replace",
            )
            status = ((r.stdout or "") + (r.stderr or "")).strip()[:200]
            ready = r.returncode == 0
    except Exception as e:
        status = str(e)
    return {
        "cli": cli_available(),
        "ready": ready,
        "preferred": prefer_higgsfield(),
        "video": video_enabled(),
        "image_model": image_model(),
        "video_model": video_model(),
        "status": status,
    }
