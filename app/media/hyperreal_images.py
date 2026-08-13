"""하이퍼리얼리스틱 이미지 생성 — Higgsfield 우선, Nano Banana/Vertex 폴백."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import io
import re
import time
import hashlib
import base64
import uuid
import json
import requests
from typing import List, Optional, Callable

from app.content_memory import is_duplicate_image, remember_image

_NANO_COOLDOWN_PATH = os.path.join(str(PROJECT_ROOT), "data", "nano_quota_cooldown.json")

_NANO_COOLDOWN_PATH = os.path.join(str(PROJECT_ROOT), "data", "nano_quota_cooldown.json")

try:
    from PIL import Image
except ImportError:
    Image = None

try:
    from app.config import settings
except Exception:
    settings = None  # type: ignore


def _print(msg: str):
    try:
        print(msg, flush=True)
    except Exception:
        pass


def _google_api_keys() -> list:
    try:
        from app.gemini_keys import live_gemini_keys

        return live_gemini_keys()
    except Exception:
        out = []
        for k in (
            os.getenv("GEMINI_API_KEY", ""),
            os.getenv("GOOGLE_API_KEY", ""),
            os.getenv("GOOGLE_GENAI_API_KEY", ""),
            os.getenv("GEMINI_API_KEY_2", ""),
            getattr(settings, "GEMINI_API_KEY", "") if settings else "",
            getattr(settings, "GEMINI_API_KEY_2", "") if settings else "",
        ):
            key = (k or "").strip()
            if key and not key.startswith("your_") and key not in out:
                out.append(key)
        return out


def _google_api_key() -> str:
    keys = _google_api_keys()
    return keys[0] if keys else ""


def _image_backend() -> str:
    if (os.getenv("FREE_ONLY") or "").strip().lower() in ("1", "true", "yes", "on"):
        raw = (os.getenv("IMAGE_BACKEND") or "comfyui").strip().lower()
        if raw in ("", "auto", "higgsfield", "hf", "higgs"):
            return "comfyui"
        return raw
    raw = (os.getenv("IMAGE_BACKEND") or getattr(settings, "IMAGE_BACKEND", "") or "auto").strip().lower()
    return raw or "auto"


_SCENE_STOP = {
    "이번", "그리고", "하지만", "그래서", "입니다", "있어요", "하는", "있는", "대한", "위해",
    "관련", "내용", "정리", "소개", "오늘", "바로", "정말", "아주", "조금", "많이", "다시",
    "또한", "또는", "통해", "경우", "때문", "이것", "저것", "여기", "우리", "제가", "제가",
}


def _content_keywords(title: str, content: str, keyword: str) -> list[str]:
    blob = f"{title or ''} {content or ''} {keyword or ''}"
    tokens = re.findall(r"[가-힣A-Za-z0-9]{2,}", blob)
    out: list[str] = []
    for t in tokens:
        if t in _SCENE_STOP or t.lower() in {"the", "and", "for", "with"}:
            continue
        if t not in out:
            out.append(t)
        if len(out) >= 10:
            break
    return out


_COATING_NEG = (
    "no food, no dishes, no plates, no plated meal, no restaurant, no people eating, "
    "no grocery, no fruit bowl as main subject, no cartoon, no text, no watermark"
)


def _hyperreal_prompt(product: str, keyword: str, step: int, nonce: str, title: str = "", content: str = "") -> str:
    """글 제목·본문 키워드에 맞춘 하이퍼리얼 장면. step0=시공(중간), step1=완성(끝)."""
    try:
        step = int(step or 0)
    except Exception:
        step = 0
    apply_end = step % 2 == 0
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
        locked_scene = hyperreal_scene_lock(product, keyword, title, content)
    except Exception:
        slot = ""
        locked_scene = ""
    blob = f"{keyword or ''} {title or ''} {content or ''}"
    base = ""
    try:
        from app.content.article_flow_images import infer_visual

        vis = infer_visual(
            excerpt=f"{title or ''} {content or ''}",
            product=product,
            keyword=keyword,
            role="end" if not apply_end else "mid",
            slot=slot,
        )
        if vis.get("scene_en"):
            base = str(vis["scene_en"])
    except Exception:
        pass
    if not base and locked_scene and slot in ("car", "bike", "living"):
        base = (
            f"applying coating: {locked_scene}"
            if apply_end
            else f"AFTER coating result: {locked_scene}"
        )
    elif not base and any(x in blob for x in ("헬멧", "바이크", "오토바이", "motorcycle", "스쿠터", "카울")) and slot != "car" and slot != "living":
        base = (
            "hands applying clear ceramic coating on motorcycle fairing or helmet visor with applicator pad, outdoor daylight, no people faces"
            if apply_end
            else "glossy motorcycle fairing or helmet visor AFTER hydrophobic coating, water beading, photoreal close-up, no people"
        )
    elif not base and any(x in blob for x in ("인덕션", "쿡탑", "가스레인지", "cooktop")):
        base = (
            "applying nano coating on induction cooktop with microfiber, empty kitchen counter, coating bottle visible, no food"
            if apply_end
            else "fingerprint-free induction cooktop AFTER coating, empty glossy surface, apartment daylight, no food no dishes"
        )
    elif not base and any(x in blob for x in ("소파", "패브릭", "가죽소파", "sofa")):
        base = (
            "applying fabric/leather protectant spray on sofa armrest, living room daylight, coating bottle, no people faces"
            if apply_end
            else "clean leather or fabric sofa AFTER coating, stain-resistant look, living room, no people"
        )
    elif not base and any(x in blob for x in ("식탁", "원목", "테이블", "dining", "상판", "세라믹")):
        base = (
            "close-up of EMPTY wooden or ceramic TABLETOP (no food, no plates) being ceramic-coated with applicator pad and coating bottle, hyperreal product photo"
            if apply_end
            else "finished ceramic-coated EMPTY tabletop, fingerprint-free wood or ceramic gloss, coating bottle in corner, no food no dishes"
        )
    elif not base and any(x in blob for x in ("싱크", "욕실", "세면대", "물때", "bathroom", "수전")):
        base = (
            "applying nano coating on bathroom chrome faucet or sink, microfiber, coating bottle, no people"
            if apply_end
            else "chrome faucet with nano coating, crystal water droplets, empty sink, no people"
        )
    elif not base and any(x in blob for x in ("도장", "클리어", "신차", "유리막", "세차", "범퍼", "자동차", "퍼마코트", "후드")):
        base = (
            "detailing applicator spreading ceramic coating on car hood or bumper in garage, coating bottle, no people faces"
            if apply_end
            else "close-up of freshly ceramic-coated black car panel with sharp water beads, 85mm, no people"
        )
    elif not base:
        base = (
            f"applying {product or 'coating'} onto the exact surface described by '{keyword}', applicator pad, coating bottle, empty surface, no food"
            if apply_end
            else f"AFTER coating result of '{keyword}', glossy protected surface, product bottle nearby, no food no people"
        )
    kw = (keyword or product or "coating product").strip()[:80]
    prod = (product or "premium coating").strip()[:60]
    keys = _content_keywords(title, content, keyword)
    if slot == "car":
        keys = [k for k in keys if not any(x in k for x in ("소파", "싱크", "인덕션", "식탁", "욕실", "리빙", "듀라", "바이크", "헬멧"))]
    elif slot == "bike":
        keys = [k for k in keys if not any(x in k for x in ("소파", "싱크", "인덕션", "식탁", "욕실", "리빙", "듀라", "자동차", "세차"))]
    elif slot == "living":
        keys = [k for k in keys if not any(x in k for x in ("바이크", "헬멧", "오토바이", "자동차", "세차", "도장", "퍼마"))]
    hint = ", ".join(keys[:8])
    title_bit = (title or "").strip()[:80]
    excerpt = re.sub(r"\s+", " ", (content or "").strip())[:220]
    if slot == "car":
        excerpt = re.sub(r"(소파|싱크|인덕션|식탁|욕실|리빙코트|듀라코트|바이크|헬멧)", " ", excerpt)
    elif slot == "bike":
        excerpt = re.sub(r"(소파|싱크|인덕션|식탁|욕실|리빙코트|듀라코트|자동차코팅)", " ", excerpt)
    elif slot == "living":
        excerpt = re.sub(r"(바이크|오토바이|헬멧|자동차 유리막|퍼마코트 자동차)", " ", excerpt)
    return (
        f"Hyperrealistic product photography, real camera photo, not CGI, not illustration. "
        f"Subject: {prod}. Topic: {kw}. Article title: {title_bit}. "
        f"Must visually match this article topic (coating/application), NOT unrelated stock. Keywords: {hint or kw}. "
        f"Section excerpt: {excerpt}. Scene: {base}. "
        f"8K UHD, natural texture, accurate reflections, {_COATING_NEG}, "
        f"unique composition id {nonce[:8]}."
    )


def _save_unique_jpeg(data: bytes, out_path: str) -> str:
    if not data or len(data) < 1000:
        return ""
    if is_duplicate_image(data=data):
        _print("[이미지] 동일 바이너리 중복 감지 → 폐기")
        return ""
    parent = os.path.dirname(os.path.abspath(out_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    if Image is not None:
        try:
            im = Image.open(io.BytesIO(data)).convert("RGB")
            px = im.load()
            r, g, b = px[0, 0]
            px[0, 0] = (min(255, r + 1), g, b)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=94, optimize=True)
            data2 = buf.getvalue()
            if is_duplicate_image(data=data2):
                px[1, 0] = (r, min(255, g + 1), b)
                buf = io.BytesIO()
                im.save(buf, format="JPEG", quality=93, optimize=True)
                data2 = buf.getvalue()
            data = data2
        except Exception:
            pass
    if is_duplicate_image(data=data):
        return ""
    with open(out_path, "wb") as f:
        f.write(data)
    remember_image(path=out_path, data=data)
    return os.path.abspath(out_path)


def _extract_inline_image_bytes(payload: dict) -> bytes:
    """Gemini generateContent / Vertex 응답에서 이미지 바이트 추출."""
    # candidates[].content.parts[].inlineData
    for cand in payload.get("candidates") or []:
        content = cand.get("content") or {}
        for part in content.get("parts") or []:
            inline = part.get("inlineData") or part.get("inline_data") or {}
            b64 = inline.get("data")
            mime = (inline.get("mimeType") or inline.get("mime_type") or "").lower()
            if b64 and (not mime or "image" in mime or mime.endswith("png") or mime.endswith("jpeg") or mime.endswith("jpg") or mime.endswith("webp")):
                try:
                    return base64.b64decode(b64)
                except Exception:
                    continue
    # Vertex Imagen predict predictions[].bytesBase64Encoded
    for pred in payload.get("predictions") or []:
        b64 = pred.get("bytesBase64Encoded") or pred.get("bytesBase64Encoded".lower())
        if not b64:
            b64 = pred.get("image") or pred.get("bytes")
        if isinstance(b64, str) and len(b64) > 100:
            try:
                return base64.b64decode(b64)
            except Exception:
                continue
    return b""


# ---------- Nano Banana (Gemini native image) via Google GenAI ----------
def _nano_banana_models() -> List[str]:
    preferred = (os.getenv("NANO_BANANA_MODEL") or os.getenv("GEMINI_IMAGE_MODEL") or "").strip()
    models = []
    if preferred:
        models.append(preferred)
    models.extend(
        [
            "gemini-2.5-flash-image",
            "gemini-3.1-flash-image-preview",
            "gemini-3.1-flash-image",
            "gemini-2.5-flash-image-preview",
            "gemini-3-pro-image-preview",
        ]
    )
    # unique preserve order
    seen = set()
    out = []
    for m in models:
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


def _gen_nano_banana_sdk(prompt: str, out_path: str) -> str:
    """google-genai SDK (권장). 주 키 429면 GEMINI_API_KEY_2 폴백."""
    if _nano_is_cooling():
        return ""
    keys = _google_api_keys()
    if not keys:
        return ""
    try:
        from google import genai
        from google.genai import types
    except Exception as e:
        _print(f"[이미지] google-genai 미설치 → REST 폴백 ({e})")
        return ""

    try:
        from app.gemini_keys import key_suffix, mark_key_blocked
    except Exception:
        key_suffix = lambda k: f"...{(k or '')[-4:]}"  # noqa: E731
        mark_key_blocked = lambda *a, **kw: None  # noqa: E731

    for ki, api_key in enumerate(keys):
        try:
            client = genai.Client(api_key=api_key)
        except Exception as e:
            _print(f"[이미지] GenAI Client 실패: {e}")
            continue
        if ki:
            _print(f"[이미지] Nano Banana 폴백 키 {key_suffix(api_key)}")

        for model in _nano_banana_models():
            try:
                _print(f"[이미지] Nano Banana SDK 시도: {model}")
                configs = []
                try:
                    configs.append(
                        types.GenerateContentConfig(
                            response_modalities=["IMAGE"],
                        )
                    )
                except Exception:
                    pass
                try:
                    configs.append(
                        types.GenerateContentConfig(
                            response_modalities=["TEXT", "IMAGE"],
                        )
                    )
                except Exception:
                    pass
                if not configs:
                    configs = [None]

                for cfg in configs:
                    kwargs = {"model": model, "contents": prompt}
                    if cfg is not None:
                        kwargs["config"] = cfg
                    response = client.models.generate_content(**kwargs)
                    cands = getattr(response, "candidates", None) or []
                    for cand in cands:
                        content = getattr(cand, "content", None)
                        parts = getattr(content, "parts", None) or []
                        for part in parts:
                            inline = getattr(part, "inline_data", None) or getattr(part, "inlineData", None)
                            if inline is None and isinstance(part, dict):
                                inline = part.get("inline_data") or part.get("inlineData")
                            data = None
                            if inline is not None:
                                data = getattr(inline, "data", None)
                                if data is None and isinstance(inline, dict):
                                    data = inline.get("data")
                            if data:
                                raw = data if isinstance(data, (bytes, bytearray)) else base64.b64decode(data)
                                path = _save_unique_jpeg(bytes(raw), out_path)
                                if path:
                                    return path
            except Exception as e:
                msg = str(e)
                _print(f"[이미지] Nano Banana/{model} SDK 실패: {msg[:180]}")
                if "429" in msg or "RESOURCE_EXHAUSTED" in msg or "quota" in msg.lower():
                    import re as _re
                    m = _re.search(r"retry in ([0-9.]+)s", msg, _re.I)
                    mark_key_blocked(api_key, "429 RESOURCE_EXHAUSTED", float(m.group(1)) if m else 1800.0)
                    if ki + 1 < len(keys):
                        _print(f"[이미지] 키 {key_suffix(api_key)} 쿼터 소진 → 폴백 키")
                        break
                    _mark_nano_quota(float(m.group(1)) if m else 60.0)
                    return ""
                continue
    return ""


def _gen_nano_banana_rest(prompt: str, out_path: str) -> str:
    """Gemini REST generateContent (Nano Banana). 주 키 429면 폴백 키."""
    keys = _google_api_keys()
    if not keys:
        _print("[이미지] GEMINI_API_KEY / GOOGLE_API_KEY / GEMINI_API_KEY_2 없음 — Nano Banana 스킵")
        return ""

    try:
        from app.gemini_keys import key_suffix, mark_key_blocked
    except Exception:
        key_suffix = lambda k: f"...{(k or '')[-4:]}"  # noqa: E731
        mark_key_blocked = lambda *a, **kw: None  # noqa: E731

    for ki, api_key in enumerate(keys):
        if ki:
            _print(f"[이미지] Nano Banana REST 폴백 키 {key_suffix(api_key)}")
        for model in _nano_banana_models():
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
            bodies = [
                {
                    "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
                },
                {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"responseModalities": ["IMAGE"]},
                },
            ]
            quota_hit = False
            for body in bodies:
                try:
                    _print(f"[이미지] Nano Banana REST 시도: {model}")
                    res = requests.post(url, json=body, timeout=120)
                    if res.status_code == 429:
                        mark_key_blocked(api_key, "429 RESOURCE_EXHAUSTED", 1800.0)
                        quota_hit = True
                        break
                    if res.status_code in (401, 403):
                        mark_key_blocked(api_key, f"HTTP {res.status_code}", 600.0)
                        quota_hit = True
                        break
                    if res.status_code != 200:
                        _print(f"[이미지] Nano Banana/{model} HTTP {res.status_code}: {res.text[:160]}")
                        continue
                    raw = _extract_inline_image_bytes(res.json())
                    if raw:
                        path = _save_unique_jpeg(raw, out_path)
                        if path:
                            return path
                except Exception as e:
                    _print(f"[이미지] Nano Banana REST 예외: {e}")
            if quota_hit:
                if ki + 1 < len(keys):
                    _print(f"[이미지] 키 {key_suffix(api_key)} 쿼터 소진 → 폴백 키")
                    break
                _mark_nano_quota(60.0)
                return ""
    return ""


def _mark_nano_quota(retry_sec: float = 60.0):
    global _NANO_DEAD, _NANO_DEAD_UNTIL
    sec = max(30.0, float(retry_sec or 60.0))
    # retryDelay 없으면 일일/플랜 쿼터로 보고 30분 스킵 (90초 루프 방지)
    if sec < 120:
        sec = 1800.0
    until = time.time() + sec
    restore = (os.getenv("POST_IMAGE_COUNT_RESTORE") or os.getenv("POST_IMAGE_COUNT") or "2").strip() or "2"
    if restore in ("0", "1"):
        restore = "2"
    try:
        os.makedirs(os.path.dirname(_NANO_COOLDOWN_PATH), exist_ok=True)
        if os.path.isfile(_NANO_COOLDOWN_PATH):
            prev = json.loads(open(_NANO_COOLDOWN_PATH, encoding="utf-8").read())
            until = max(until, float(prev.get("until") or 0))
            if str(prev.get("restore") or "") not in ("", "0", "1"):
                restore = str(prev.get("restore"))
    except Exception:
        pass
    _NANO_DEAD = True
    _NANO_DEAD_UNTIL = until
    os.environ["POST_IMAGE_COUNT"] = restore if restore not in ("0", "1") else "2"
    os.environ["POST_IMAGE_COUNT_RESTORE"] = restore
    try:
        open(_NANO_COOLDOWN_PATH, "w", encoding="utf-8").write(
            json.dumps(
                {"until": until, "reason": "429 RESOURCE_EXHAUSTED", "restore": restore},
                ensure_ascii=False,
            )
        )
    except Exception:
        pass
    _print(f"[이미지] Nano Banana 쿼터 소진(429) — {int(until - time.time())}초간 생략 → OpenAI/Stock")
    try:
        from app.self_heal_agent import note_runtime_error
        note_runtime_error("429 RESOURCE_EXHAUSTED nano banana quota")
    except Exception:
        pass


def _nano_is_cooling() -> bool:
    global _NANO_DEAD, _NANO_DEAD_UNTIL
    # 폴백 키가 살아 있으면 전역 쿨다운을 건너뛴다
    if _google_api_keys():
        return False
    now = time.time()
    until = float(_NANO_DEAD_UNTIL or 0)
    restore = (os.getenv("POST_IMAGE_COUNT_RESTORE") or "2").strip() or "2"
    try:
        if os.path.isfile(_NANO_COOLDOWN_PATH):
            data = json.loads(open(_NANO_COOLDOWN_PATH, encoding="utf-8").read())
            until = max(until, float(data.get("until") or 0))
            if str(data.get("restore") or "") not in ("", "0", "1"):
                restore = str(data.get("restore"))
    except Exception:
        pass
    if until and now < until:
        _NANO_DEAD = True
        _NANO_DEAD_UNTIL = until
        os.environ["POST_IMAGE_COUNT"] = restore if restore not in ("0", "1") else "2"
        os.environ["POST_IMAGE_COUNT_RESTORE"] = restore
        return True
    if _NANO_DEAD or until:
        _NANO_DEAD = False
        _NANO_DEAD_UNTIL = 0.0
        try:
            if os.path.isfile(_NANO_COOLDOWN_PATH):
                os.remove(_NANO_COOLDOWN_PATH)
        except Exception:
            pass
        if restore in ("0", "1"):
            restore = "2"
        os.environ["POST_IMAGE_COUNT"] = restore
    return False


def _gen_nano_banana(prompt: str, out_path: str) -> str:
    if _nano_is_cooling():
        return ""
    path = _gen_nano_banana_sdk(prompt, out_path)
    if path:
        _print(f"[이미지] Nano Banana(GenAI) 완료: {os.path.basename(path)}")
        return path
    if _NANO_DEAD:
        return ""
    path = _gen_nano_banana_rest(prompt, out_path)
    if path:
        _print(f"[이미지] Nano Banana(REST) 완료: {os.path.basename(path)}")
        return path
    return ""


# ---------- Vertex AI (Imagen / Gemini on Vertex) ----------
def _vertex_access_token() -> str:
    """ADC / 서비스계정으로 Vertex 액세스 토큰."""
    # 명시 토큰
    tok = (os.getenv("VERTEX_ACCESS_TOKEN") or "").strip()
    if tok:
        return tok
    try:
        import google.auth
        from google.auth.transport.requests import Request

        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if not creds.valid:
            creds.refresh(Request())
        return creds.token or ""
    except Exception as e:
        _print(f"[이미지] Vertex ADC 토큰 실패: {e}")
        return ""


def _gen_vertex_imagen(prompt: str, out_path: str) -> str:
    project = (os.getenv("VERTEX_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT") or "").strip()
    location = (os.getenv("VERTEX_LOCATION") or "us-central1").strip()
    if not project:
        return ""

    token = _vertex_access_token()
    if not token:
        _print("[이미지] Vertex 토큰 없음 — Imagen 스킵 (VERTEX_PROJECT_ID + ADC 필요)")
        return ""

    model = (os.getenv("VERTEX_IMAGE_MODEL") or "imagen-3.0-generate-002").strip()
    # Imagen predict
    url = (
        f"https://{location}-aiplatform.googleapis.com/v1/projects/{project}"
        f"/locations/{location}/publishers/google/models/{model}:predict"
    )
    body = {
        "instances": [{"prompt": prompt}],
        "parameters": {
            "sampleCount": 1,
            "aspectRatio": os.getenv("VERTEX_ASPECT_RATIO", "16:9"),
            "addWatermark": False,
        },
    }
    try:
        _print(f"[이미지] Vertex Imagen 시도: {model}")
        res = requests.post(
            url,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=body,
            timeout=180,
        )
        if res.status_code != 200:
            _print(f"[이미지] Vertex Imagen HTTP {res.status_code}: {res.text[:180]}")
            return ""
        raw = _extract_inline_image_bytes(res.json())
        if raw:
            path = _save_unique_jpeg(raw, out_path)
            if path:
                _print(f"[이미지] Vertex Imagen 완료: {os.path.basename(path)}")
                return path
    except Exception as e:
        _print(f"[이미지] Vertex Imagen 실패: {e}")
    return ""


def _gen_vertex_gemini_image(prompt: str, out_path: str) -> str:
    """Vertex 상의 Gemini(Nano Banana) generateContent."""
    project = (os.getenv("VERTEX_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT") or "").strip()
    location = (os.getenv("VERTEX_LOCATION") or "us-central1").strip()
    if not project:
        return ""
    token = _vertex_access_token()
    if not token:
        return ""

    models = [
        (os.getenv("VERTEX_GEMINI_IMAGE_MODEL") or "").strip(),
        "gemini-2.5-flash-image",
        "gemini-2.0-flash-preview-image-generation",
    ]
    for model in models:
        if not model:
            continue
        url = (
            f"https://{location}-aiplatform.googleapis.com/v1/projects/{project}"
            f"/locations/{location}/publishers/google/models/{model}:generateContent"
        )
        body = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        }
        try:
            _print(f"[이미지] Vertex Gemini 이미지 시도: {model}")
            res = requests.post(
                url,
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                json=body,
                timeout=180,
            )
            if res.status_code != 200:
                _print(f"[이미지] Vertex Gemini/{model} HTTP {res.status_code}: {res.text[:160]}")
                continue
            raw = _extract_inline_image_bytes(res.json())
            if raw:
                path = _save_unique_jpeg(raw, out_path)
                if path:
                    _print(f"[이미지] Vertex Gemini 완료: {os.path.basename(path)}")
                    return path
        except Exception as e:
            _print(f"[이미지] Vertex Gemini 실패: {e}")
    return ""


def _gen_vertex(prompt: str, out_path: str) -> str:
    return _gen_vertex_imagen(prompt, out_path) or _gen_vertex_gemini_image(prompt, out_path)


# ---------- legacy fallbacks ----------
def _gen_openai(prompt: str, out_path: str) -> str:
    global _OPENAI_DEAD
    if _OPENAI_DEAD:
        return ""
    api_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    if not api_key or api_key.startswith("your_"):
        return ""
    base = (os.getenv("OPENAI_BASE_URL") or os.getenv("OPENAI_COMPAT_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
    url = f"{base}/images/generations"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    models = [
        os.getenv("IMAGE_MODEL", "").strip() or "dall-e-3",
        "dall-e-3",
    ]
    seen = set()
    for model in models:
        if not model or model in seen:
            continue
        seen.add(model)
        payload = {"model": model, "prompt": prompt[:3800], "n": 1, "size": "1024x1024"}
        if model.startswith("dall-e"):
            payload["response_format"] = "b64_json"
            payload["quality"] = "hd"
        try:
            res = requests.post(url, headers=headers, json=payload, timeout=45)
            if res.status_code in (401, 403):
                _print(f"[이미지] OpenAI 인증 실패({res.status_code}) — 이후 스킵")
                _OPENAI_DEAD = True
                return ""
            if res.status_code != 200:
                _print(f"[이미지] OpenAI/{model} HTTP {res.status_code}")
                continue
            items = (res.json().get("data") or [])
            if not items:
                continue
            item = items[0]
            if item.get("b64_json"):
                return _save_unique_jpeg(base64.b64decode(item["b64_json"]), out_path)
            if item.get("url"):
                img = requests.get(item["url"], timeout=40)
                if img.status_code == 200:
                    return _save_unique_jpeg(img.content, out_path)
        except Exception as e:
            _print(f"[이미지] OpenAI/{model} 실패: {e}")
    return ""


def _pollinations_key() -> str:
    for k in (
        os.getenv("POLLINATIONS_API_KEY", ""),
        os.getenv("POLLINATIONS_KEY", ""),
    ):
        key = (k or "").strip()
        if key and not key.startswith("your_"):
            return key
    return ""


def _gen_pollinations_flux(prompt: str, out_path: str) -> str:
    """Pollinations Flux — 2026부터 API 키 필수(enter.pollinations.ai)."""
    global _POLLI_DEAD
    if _POLLI_DEAD:
        return ""
    key = _pollinations_key()
    seed = (int(time.time() * 1000) + uuid.uuid4().int % 100000) % 999999999
    from urllib.parse import quote

    q = quote(prompt[:700])
    headers = {"User-Agent": "AutoBlogPRO/2.6"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    urls = []
    if key:
        urls.append(f"https://gen.pollinations.ai/image/{q}?width=1280&height=720&model=flux&seed={seed}&nologo=true&key={key}")
        urls.append(f"https://image.pollinations.ai/prompt/{q}?width=1280&height=720&model=flux&seed={seed}&nologo=true&key={key}")
    else:
        _print("[이미지] Pollinations 키 없음 — 무료 엔드포인트는 프롬프트를 무시하므로 사용 안 함")
        _POLLI_DEAD = True
        return ""

    for url in urls:
        try:
            res = requests.get(url, timeout=45, headers=headers)
            if res.status_code in (401, 403):
                _print("[이미지] Pollinations 인증 필요 — POLLINATIONS_API_KEY 를 .env 에 넣으세요 (enter.pollinations.ai)")
                _POLLI_DEAD = True
                return ""
            if res.status_code >= 500:
                _print("[이미지] Pollinations 5xx — 이후 스킵")
                _POLLI_DEAD = True
                return ""
            if res.status_code == 200 and res.content and len(res.content) > 120000:
                ctype = (res.headers.get("content-type") or "").lower()
                if "image" in ctype or res.content[:3] == b"\xff\xd8\xff":
                    path = _save_unique_jpeg(res.content, out_path)
                    if path:
                        _print(f"[이미지] Pollinations Flux 완료: {os.path.basename(path)}")
                        return path
        except Exception as e:
            _print(f"[이미지] pollinations 실패: {e}")
            _POLLI_DEAD = True
            return ""
    if not key:
        _print("[이미지] Pollinations 키 없음 → 실사 폴백/결제 Gemini 필요")
        _POLLI_DEAD = True
    return ""


def _stock_tags(prompt: str) -> str:
    low = (prompt or "").lower()
    if any(k in low for k in ("bike", "motor", "오토바이", "바이크", "헬멧", "스쿠터", "카울")):
        return "motorcycle,fairing,glossy,coating"
    if any(k in low for k in ("sofa", "소파", "leather", "가죽소파")):
        return "leather,sofa,closeup,interior"
    if any(k in low for k in ("bath", "욕실", "shower", "물때", "선반", "수전")):
        return "bathroom,chrome,faucet,clean"
    if any(k in low for k in ("식탁", "원목", "테이블", "tabletop", "dining", "상판", "세라믹")):
        return "wood,tabletop,varnish,polish"
    if any(k in low for k in ("sink", "싱크", "인덕션", "cooktop", "주방", "kitchen")):
        return "countertop,marble,empty,clean"
    if any(k in low for k in ("리빙", "가구", "가전", "듀라코트", "duracoat", "livingcoat", "가정용")):
        return "countertop,spray,bottle,home"
    if any(k in low for k in ("trim", "plastic", "플라스틱")):
        return "car,interior,detail"
    return "car,ceramic,coating,water"


def _allow_stock_fallback() -> bool:
    """loremflickr 랜덤 스톡은 기본 OFF. 고양이·음식 사진이 코팅 글에 붙는 사고 방지."""
    raw = (os.getenv("IMAGE_ALLOW_STOCK") or "0").strip().lower()
    return raw in ("1", "true", "yes", "on")


def _copy_product_folder_image(prompt: str, out_path: str) -> str:
    """제품 전용 폴더 실사만 복사. 동일 바이너리는 세션에서 1회만."""
    try:
        from app.content.product_content_manager import get_manager
        import shutil
        import hashlib

        mgr = get_manager()
        # 영문 프롬프트가 아니라 현재 제품 컨텍스트 우선
        ctx = getattr(_copy_product_folder_image, "_product_ctx", "") or ""
        name = mgr.canonicalize(ctx or prompt[:120], prompt)
        srcs = [p for p in (mgr.list_folder_images(name) or []) if os.path.isfile(p)]
        if not srcs:
            # 폴더 비면 풀 폴백
            srcs = mgr._fallback_pool_images(name, need=3)  # type: ignore[attr-defined]
        if not srcs:
            return ""
        used = getattr(_copy_product_folder_image, "_used_hashes", set())
        pick = None
        for src in srcs:
            try:
                h = hashlib.md5(open(src, "rb").read()).hexdigest()
            except Exception:
                continue
            if h in used:
                continue
            pick = (src, h)
            break
        if not pick:
            _print("[이미지] 제품폴더 실사 전부 이미 사용됨 — 스킵(중복 방지)")
            return ""
        src, h = pick
        os.makedirs(os.path.dirname(os.path.abspath(out_path)) or ".", exist_ok=True)
        dst = out_path if out_path.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) else out_path + ".jpg"
        shutil.copy2(src, dst)
        used.add(h)
        _copy_product_folder_image._used_hashes = used  # type: ignore[attr-defined]
        _print(f"[이미지] 제품폴더 실사 사용(1회): {os.path.basename(src)}")
        return os.path.abspath(dst)
    except Exception as e:
        _print(f"[이미지] 제품폴더 복사 실패: {e}")
        return ""


def _gen_stock_photo(prompt: str, out_path: str) -> str:
    """랜덤 Flickr 스톡 금지. 제품 폴더 사진만 최후 폴백."""
    _print("[이미지] loremflickr 랜덤 스톡 차단 — Higgsfield/Gemini/제품폴더만")
    return _copy_product_folder_image(prompt, out_path)


def is_wireframe_image(path: str) -> bool:
    """구버전 PIL 네온 와이어프레임 여부."""
    if not path or not os.path.isfile(path):
        return False
    name = os.path.basename(path).lower()
    if name.startswith("created_") or "wireframe" in name or "local_create" in name:
        return True
    try:
        size = os.path.getsize(path)
        # 구버전 PIL 장면은 보통 70~110KB, 텍스트 바 있음
        if Image is None:
            return False
        im = Image.open(path).convert("RGB")
        w, h = im.size
        if w < 200 or h < 200:
            return False
        # 하단 텍스트바 영역이 거의 단색 + 전체 채도 낮고 네온 라인 위주면 와이어프레임
        crop = im.crop((int(w * 0.05), int(h * 0.82), int(w * 0.95), int(h * 0.95)))
        colors = crop.getcolors(maxcolors=50000) or []
        if not colors:
            return False
        # 지배 색이 매우 어두우면 LOCAL CREATE 바 패턴
        colors.sort(key=lambda x: x[0], reverse=True)
        dominant = colors[0][1]
        if dominant[0] < 40 and dominant[1] < 45 and dominant[2] < 55 and size < 130_000:
            # 중앙 영역 샘플: 배경이 거의 단색 다크면 와이어프레임 가능성
            mid = im.resize((32, 32))
            pix = list(mid.getdata())
            dark = sum(1 for r, g, b in pix if r < 50 and g < 60 and b < 80)
            if dark >= 20:
                return True
    except Exception:
        return False
    return False


def filter_out_wireframes(paths: List[str]) -> List[str]:
    out = []
    for p in paths or []:
        if is_wireframe_image(p):
            _print(f"[이미지] 와이어프레임 제외: {os.path.basename(p)}")
            continue
        out.append(p)
    return out


def _gen_a1111(prompt: str, out_path: str) -> str:
    for base in ("http://127.0.0.1:7860", "http://127.0.0.1:7861"):
        try:
            # 빠른 포트 확인
            try:
                requests.get(base, timeout=0.6)
            except Exception:
                continue
            payload = {
                "prompt": prompt + ", photorealistic, 8k, real photo",
                "negative_prompt": "cartoon, anime, illustration, text, watermark, logo, blurry, cgi",
                "steps": 28,
                "width": 1024,
                "height": 768,
                "cfg_scale": 6.5,
                "seed": -1,
            }
            res = requests.post(f"{base}/sdapi/v1/txt2img", json=payload, timeout=180)
            if res.status_code == 200:
                images = (res.json() or {}).get("images") or []
                if images:
                    raw = base64.b64decode(images[0].split(",", 1)[-1])
                    return _save_unique_jpeg(raw, out_path)
        except Exception:
            continue
    return ""


def _gen_local_diffusers(prompt: str, out_path: str) -> str:
    try:
        import torch
        from diffusers import AutoPipelineForText2Image
    except Exception as e:
        _print(f"[이미지] diffusers 미설치: {e}")
        return ""

    global _PIPE
    try:
        _PIPE
    except NameError:
        _PIPE = None

    try:
        if _PIPE is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"
            dtype = torch.float16 if device == "cuda" else torch.float32
            _print(f"[이미지] 로컬 SD-Turbo 로딩 ({device}) — 최종 폴백")
            _PIPE = AutoPipelineForText2Image.from_pretrained(
                "stabilityai/sd-turbo",
                torch_dtype=dtype,
                variant="fp16" if device == "cuda" else None,
            )
            _PIPE = _PIPE.to(device)
            if device == "cpu":
                try:
                    _PIPE.enable_attention_slicing()
                except Exception:
                    pass
            globals()["_PIPE"] = _PIPE

        pipe = globals().get("_PIPE") or _PIPE
        device = "cuda" if torch.cuda.is_available() else "cpu"
        seed = int(hashlib.sha256((prompt + str(time.time())).encode()).hexdigest()[:8], 16) % (2**31 - 1)
        gen = torch.Generator(device=device).manual_seed(seed)
        result = pipe(
            prompt=(prompt[:200] + ", photorealistic, real photo, 8k"),
            num_inference_steps=4 if device == "cuda" else 2,
            guidance_scale=0.0,
            generator=gen,
            width=512,
            height=512,
        )
        buf = io.BytesIO()
        result.images[0].convert("RGB").save(buf, format="JPEG", quality=95)
        return _save_unique_jpeg(buf.getvalue(), out_path)
    except Exception as e:
        _print(f"[이미지] 로컬 diffusers 실패: {e}")
        return ""


# 실패 캐시 — 같은 세션에서 죽은 API 재시도로 시간 낭비 금지
_OPENAI_DEAD = False
_POLLI_DEAD = False
_NANO_DEAD = False
_NANO_DEAD_UNTIL = 0.0
_OR_IMAGE_DEAD = False
_OR_IMAGE_DEAD_UNTIL = 0.0
try:
    if os.path.isfile(_NANO_COOLDOWN_PATH):
        _cd = json.loads(open(_NANO_COOLDOWN_PATH, encoding="utf-8").read())
        _until = float(_cd.get("until") or 0)
        if _until > time.time():
            _NANO_DEAD = True
            _NANO_DEAD_UNTIL = _until
except Exception:
    pass


def _allow_local_fallback() -> bool:
    raw = (os.getenv("IMAGE_ALLOW_LOCAL") or "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    # 기본: 하이퍼리얼이 아니면 로컬 SD(이상한 이미지) 금지
    return False


def _gen_openrouter_image(prompt: str, out_path: str) -> str:
    """OpenRouter Image API (/images) — chat modalities 경로 402/404 대비."""
    global _OR_IMAGE_DEAD, _OR_IMAGE_DEAD_UNTIL
    if _OR_IMAGE_DEAD and time.time() < float(_OR_IMAGE_DEAD_UNTIL or 0):
        return ""
    try:
        from app.llm.openrouter_glm import _key, _base
    except Exception:
        return ""
    try:
        key = _key()
    except Exception:
        key = ""
    if not key:
        return ""
    models = [
        (os.getenv("OPENROUTER_IMAGE_MODEL") or "").strip(),
        "google/gemini-3.1-flash-image",
        "google/gemini-3.1-flash-lite-image",
        "qwen/qwen-image-3",
        "sourceful/riverflow-v2.5-fast",
    ]
    seen = set()
    ordered = [m for m in models if m and not (m in seen or seen.add(m))]
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://local.autoblog",
        "X-Title": "AUTO BLOG",
    }
    coating = (
        (prompt or "")
        + " Photoreal product photography of ceramic/nano coating on the described surface. "
        "No people, no food, no animals, no statues, no watermark, no text overlay."
    )[:2200]
    base = _base().rstrip("/")
    saw_402 = False
    for model in ordered:
        try:
            _print(f"[이미지] OpenRouter /images 시도: {model}")
            res = requests.post(
                f"{base}/images",
                headers=headers,
                json={
                    "model": model,
                    "prompt": coating,
                },
                timeout=120,
            )
            if res.status_code in (401, 403, 402):
                _print(f"[이미지] OpenRouter /images HTTP {res.status_code}: {(res.text or '')[:120]}")
                if res.status_code == 402:
                    saw_402 = True
                continue
            if res.status_code >= 400:
                _print(f"[이미지] OpenRouter /images HTTP {res.status_code}: {(res.text or '')[:160]}")
                continue
            data = res.json() or {}
            raw = b""
            items = data.get("data") or data.get("images") or []
            if isinstance(items, dict):
                items = [items]
            for it in items:
                if not isinstance(it, dict):
                    continue
                b64 = it.get("b64_json") or it.get("b64") or ""
                url = ((it.get("image_url") or {}) if isinstance(it.get("image_url"), dict) else {}).get("url") or it.get("url") or ""
                if b64:
                    try:
                        raw = base64.b64decode(b64)
                    except Exception:
                        raw = b""
                elif isinstance(url, str) and url.startswith("data:image") and "," in url:
                    raw = base64.b64decode(url.split(",", 1)[1])
                elif isinstance(url, str) and url.startswith("http"):
                    dl = requests.get(url, timeout=45)
                    if dl.status_code == 200:
                        raw = dl.content
                if raw and len(raw) > 20000:
                    break
            if raw and len(raw) > 20000:
                path = _save_unique_jpeg(raw, out_path)
                if path:
                    _print(f"[이미지] OpenRouter 완료: {os.path.basename(path)}")
                    return path
        except Exception as e:
            _print(f"[이미지] OpenRouter /images 예외: {e}")
    if saw_402:
        _OR_IMAGE_DEAD = True
        _OR_IMAGE_DEAD_UNTIL = time.time() + 3600
        _print("[이미지] OpenRouter 이미지 크레딧 없음 — 1시간 스킵, 제품폴더 실사 사용")
    return ""


def _gen_higgsfield(prompt: str, out_path: str) -> str:
    """Higgsfield CLI 이미지 (prompt는 키워드 힌트로만 쓰고 제품/키워드는 경로·컨텍스트에서 보강)."""
    try:
        from app.higgsfield_media import generate_image_file, prefer_higgsfield, account_ready

        if not prefer_higgsfield() and _image_backend() not in ("higgsfield", "hf", "higgs"):
            return ""
        if not account_ready():
            return ""
        # prompt 안에 Topic: 이 있으면 keyword로 활용
        kw = ""
        m = re.search(r"Topic:\s*([^.]{1,80})", prompt or "")
        if m:
            kw = m.group(1).strip()
        prod = ""
        m2 = re.search(r"Subject context:\s*([^.]{1,60})", prompt or "")
        if m2:
            prod = m2.group(1).strip()
        return generate_image_file(prod or "coating product", kw or prompt[:60], out_path, step=0)
    except Exception as e:
        _print(f"[이미지] Higgsfield 예외: {e}")
        return ""


def _backend_chain() -> List[Callable[[str, str], str]]:
    """IMAGE_BACKEND 에 따른 생성기 순서."""
    mode = _image_backend()
    hf = _gen_higgsfield
    nano = _gen_nano_banana
    vertex = _gen_vertex
    openai = _gen_openai
    a1111 = _gen_a1111
    polli = _gen_pollinations_flux
    local = _gen_local_diffusers
    folder = _copy_product_folder_image

    local_ok = _allow_local_fallback()
    free = (os.getenv("FREE_ONLY") or "").strip().lower() in ("1", "true", "yes", "on")
    or_img = _gen_openrouter_image
    # 무료 모드: OpenRouter/유료 경로 제외 — Gemini 무료 쿼터 + 폴더/로컬만
    if free:
        extras = [folder] + ([local] if local_ok else [])
        if mode in ("comfyui", "comfy", "folder"):
            return [folder, nano] + ([local] if local_ok else [])
        if mode in ("nano_banana", "nanobanana", "gemini", "genai", "google", "api"):
            return [nano, folder]
        return [nano, folder] + ([local] if local_ok else [])

    extras = [or_img, a1111, polli] + ([local] if local_ok else []) + [folder]

    if mode in ("comfyui", "comfy", "folder"):
        return [folder, nano, or_img] + extras
    if mode in ("higgsfield", "hf", "higgs"):
        return [hf, nano, or_img, vertex, openai] + extras
    if mode in ("nano_banana", "nanobanana", "gemini", "genai", "google"):
        return [nano, vertex, openai] + extras
    if mode in ("vertex", "imagen"):
        return [vertex, nano, openai] + extras
    if mode == "openai":
        return [openai, nano, vertex] + extras
    if mode == "local":
        return [a1111, local, nano, vertex, openai, polli, folder]
    if mode == "api":
        return [nano, vertex, openai, polli, folder]
    if mode in ("stock", "photo"):
        return [folder, nano, polli]
    # auto: Higgsfield(인증 시) → Nano Banana → …
    try:
        from app.higgsfield_media import prefer_higgsfield

        if prefer_higgsfield():
            return [hf, nano, vertex, openai] + extras
    except Exception:
        pass
    return [nano, vertex, openai] + extras


def generate_hyperreal_image(
    product_name: str,
    keyword: str,
    output_path: str,
    step: int = 0,
    title: str = "",
    content: str = "",
) -> str:
    """하이퍼리얼 이미지 1장 — Higgsfield 우선, 이후 Nano/Vertex."""
    # Higgsfield 직접 경로 (글 제목·본문 반영)
    try:
        from app.higgsfield_media import prefer_higgsfield, account_ready, generate_image_file

        if prefer_higgsfield() and account_ready():
            _print(f"[이미지] Higgsfield 생성 #{step + 1} | {keyword[:40]}")
            got = generate_image_file(
                product_name, keyword, output_path, title=title, content=content, step=step
            )
            if got:
                return got
            _print("[이미지] Higgsfield 실패 → 폴백 백엔드")
    except Exception as e:
        _print(f"[이미지] Higgsfield 스킵: {e}")

    nonce = uuid.uuid4().hex[:12]
    prompt = _hyperreal_prompt(product_name, keyword, step, nonce, title=title, content=content)
    _print(f"[이미지] 하이퍼리얼 생성 #{step + 1} backend={_image_backend()} | {keyword[:40]}")
    try:
        _copy_product_folder_image._product_ctx = product_name  # type: ignore[attr-defined]
    except Exception:
        pass

    has_google = bool(_google_api_key())
    has_vertex = bool(os.getenv("VERTEX_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT"))
    has_openai = bool((os.getenv("OPENAI_API_KEY") or "").strip()) and not (os.getenv("OPENAI_API_KEY") or "").startswith("your_")
    has_hf = False
    try:
        from app.higgsfield_media import account_ready

        has_hf = account_ready()
    except Exception:
        pass
    has_or = False
    try:
        from app.llm.openrouter_glm import configured as _or_ok

        has_or = bool(_or_ok())
    except Exception:
        has_or = bool((os.getenv("OPENROUTER_API_KEY") or "").startswith("sk-or-"))
    if not has_google and not has_vertex and not has_hf and not has_or:
        _print("[이미지] ⚠ GEMINI/OpenRouter/Higgsfield 없음")
        if not has_openai and not _allow_local_fallback() and not _pollinations_key():
            folder = _copy_product_folder_image(prompt, output_path)
            if folder:
                return folder
            _print("[이미지] 생성 불가 — 랜덤 스톡은 쓰지 않음")
            return ""

    chain = _backend_chain()
    if _nano_is_cooling():
        _print("[이미지] Nano Banana 쿨다운 — OpenRouter → OpenAI → 제품폴더")
        chain = [_gen_openrouter_image, _gen_openai, _copy_product_folder_image]
    # 이미 죽은 백엔드만 남은 경우 1회만 시도 (12회 재시도 폭주 방지)
    alive = []
    for gen in chain:
        name = getattr(gen, "__name__", str(gen))
        if name == "_gen_higgsfield":
            continue  # 위에서 이미 시도
        if name == "_gen_nano_banana" and (not has_google or _nano_is_cooling()):
            continue
        if name == "_gen_vertex" and not has_vertex:
            continue
        if name == "_gen_openai" and (_OPENAI_DEAD or not has_openai):
            continue
        if name == "_gen_pollinations_flux" and _POLLI_DEAD:
            continue
        if name == "_gen_openrouter_image" and _OR_IMAGE_DEAD and time.time() < float(_OR_IMAGE_DEAD_UNTIL or 0):
            continue
        alive.append(gen)
    if not alive:
        _print("[이미지] 활성 백엔드 없음 — 제품폴더/스틸 폴백")
        folder = _copy_product_folder_image(prompt, output_path)
        return folder or ""

    for attempt in range(1 if (len(alive) == 1 and getattr(alive[0], "__name__", "") == "_gen_stock_photo") else 2):
        p = prompt if attempt == 0 else (prompt + f" alternate framing v{attempt} {uuid.uuid4().hex[:4]}")
        for gen in alive:
            try:
                path = gen(p, output_path)
            except Exception as e:
                _print(f"[이미지] {getattr(gen, '__name__', gen)} 예외: {e}")
                path = ""
            if path:
                return path
        time.sleep(0.2)
    _print("[이미지] 모든 하이퍼리얼 백엔드 실패 → 제품폴더 폴백")
    return _copy_product_folder_image(prompt, output_path) or ""


def diagnose_image_backends() -> dict:
    """GUI/셀프힐용 이미지 백엔드 상태."""
    google = bool(_google_api_key())
    polli = bool(_pollinations_key())
    openai = bool((os.getenv("OPENAI_API_KEY") or "").strip()) and not (os.getenv("OPENAI_API_KEY") or "").startswith("your_")
    vertex = bool(os.getenv("VERTEX_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT"))
    hf = {}
    try:
        from app.higgsfield_media import diagnose as hf_diag

        hf = hf_diag()
    except Exception as e:
        hf = {"error": str(e)}
    return {
        "higgsfield": hf,
        "gemini_key": google,
        "nano_cooling": _nano_is_cooling(),
        "pollinations_key": polli,
        "openai_key": openai,
        "openai_dead": _OPENAI_DEAD,
        "vertex": vertex,
        "stock_fallback": _allow_stock_fallback(),
        "hint": (
            "Higgsfield 우선 (IMAGE_BACKEND=higgsfield|auto)"
            if hf.get("ready")
            else (
                "Gemini 이미지 무료 할당 limit=0 → AI Studio 결제 필요"
                if google
                else "Higgsfield 미인증 또는 GEMINI_API_KEY 없음"
            )
        ),
    }


def prepare_hyperreal_images(
    product_name: str,
    keyword: str = "",
    count: int = 3,
    title: str = "",
    content: str = "",
) -> List[str]:
    """필수 하이퍼리얼/실사 이미지 N장 — 와이어프레임 금지. 글 제목·본문 반영."""
    try:
        count = max(2, int(count or 2))
    except Exception:
        count = 2
    try:
        from app.content.product_content_manager import lock_job_resources

        _plock = lock_job_resources(product_name, keyword)
        product_name = _plock["product_name"]
        keyword = _plock.get("scene_keyword") or keyword
    except Exception:
        _plock = None
    # 본문이 있으면 글 흐름 생성 우선. 폴더 히어로는 생성 실패 시에만.
    hero_first: List[str] = []
    has_article = len((content or "").strip()) >= 180
    try:
        from app.content.livingcoat_brand import is_livingcoat, hero_image_path

        scene = f"{keyword} {title} {(content or '')[:240]}"
        scene_specific = any(
            x in scene
            for x in (
                "소파",
                "욕실",
                "싱크",
                "인덕션",
                "식탁",
                "상판",
                "원목",
                "테이블",
                "세라믹",
                "물때",
                "헬멧",
                "카울",
                "발수",
                "범퍼",
                "후드",
                "시공",
                "도포",
            )
        )
        if not has_article and not scene_specific and is_livingcoat(product_name, "", ""):
            hp = hero_image_path()
            if hp:
                hero_first.append(hp)
                _print(f"[이미지] LivingCoat 히어로 실사 우선: {hp}")
        if not has_article and _plock:
            for p in list(_plock.get("image_paths") or [])[:1]:
                if p and p not in hero_first and os.path.isfile(p):
                    hero_first.append(p)
                    _print(f"[이미지] 제품폴더 고정: {p}")
    except Exception:
        pass

    # Higgsfield 일괄 (글 맞춤)
    try:
        from app.higgsfield_media import prefer_higgsfield, account_ready, prepare_blog_media

        if prefer_higgsfield() and account_ready():
            media = prepare_blog_media(
                product_name,
                keyword,
                title=title,
                content=content,
                image_count=count,
                with_video=False,  # 영상은 draft_archive에서 1회
            )
            paths = filter_out_wireframes(list(media.get("images") or []))
            if paths:
                if hero_first and not has_article:
                    merged = list(hero_first)
                    for p in paths:
                        if p not in merged:
                            merged.append(p)
                    return merged[: max(count, len(hero_first))]
                return paths[: max(count, 1)]
            _print("[이미지] Higgsfield 일괄 실패 → 단장 폴백")
    except Exception as e:
        _print(f"[이미지] Higgsfield prepare 스킵: {e}")

    out_dir = os.path.join(str(PROJECT_ROOT), "generated_images")
    os.makedirs(out_dir, exist_ok=True)
    stamp = int(time.time() * 1000)
    paths: List[str] = list(hero_first)
    has_hf = False
    has_or = False
    try:
        from app.higgsfield_media import account_ready

        has_hf = account_ready()
    except Exception:
        pass
    try:
        from app.llm.openrouter_glm import configured as _or_ok

        has_or = bool(_or_ok())
    except Exception:
        has_or = bool((os.getenv("OPENROUTER_API_KEY") or "").startswith("sk-or-"))
    # OpenRouter가 살아 있으면 dead_fast로 생성 스킵하지 않음
    dead_fast = (
        not has_hf
        and not has_or
        and _nano_is_cooling()
        and _OPENAI_DEAD
        and _POLLI_DEAD
        and not bool(os.getenv("VERTEX_PROJECT_ID"))
    )
    need_more = max(0, (1 if dead_fast else max(1, count)) - len(paths))
    # 히어로가 있어도 OpenRouter/HF로 장면 2장을 채운다 (동일 파일 복제 금지)
    if hero_first and need_more > 1 and not has_or and not has_hf:
        need_more = 1
    if dead_fast and not paths:
        _print("[이미지] AI 백엔드 전부 쿨다운/사망 → 실사 폴백 1장만 시도 (재시도 폭주 방지)")
    if hero_first and dead_fast and not has_or:
        need_more = 0
        _print("[이미지] LivingCoat 히어로만으로 충분 (AI 쿨다운)")

    def _path_md5(p: str) -> str:
        try:
            import hashlib

            return hashlib.md5(open(p, "rb").read()).hexdigest()
        except Exception:
            return p

    seen_hash = {_path_md5(p) for p in paths if p}
    sections: list = []
    try:
        from app.blog_package import extract_content_sections

        sections = extract_content_sections(
            content or title or keyword,
            max_sections=max(1, need_more or count),
            product=product_name,
            keyword=keyword,
            title=title,
        )
    except Exception:
        sections = []
    for i in range(need_more):
        sec = sections[i] if i < len(sections) else {}
        try:
            from app.job_progress import report as _rep

            _rep(f"이미지 {i+1}/{max(1, need_more)}", (sec.get("label") or title or keyword)[:48])
        except Exception:
            pass
        sec_title = f"{title or keyword} [{sec.get('label') or i+1}]".strip()
        scene_en = (sec.get("scene_en") or "").strip()
        sec_text = " ".join(
            x for x in (scene_en, sec.get("text") or content or title or keyword) if x
        )[:900]
        local = os.path.join(out_dir, f"hyper_{stamp}_{i}_{uuid.uuid4().hex[:6]}.jpg")
        unique_kw = f"{keyword} | scene-{i+1} | id:{uuid.uuid4().hex[:8]}"
        got = generate_hyperreal_image(
            product_name, unique_kw, local, step=i, title=sec_title, content=sec_text
        )
        if got and not is_wireframe_image(got):
            h = _path_md5(got)
            if h not in seen_hash:
                paths.append(got)
                seen_hash.add(h)
            else:
                _print(f"[이미지] 중복 해시 폐기: {os.path.basename(got)}")
                got = ""
        if (not got) and not dead_fast:
            local2 = os.path.join(out_dir, f"hyper_{stamp}_{i}_r_{uuid.uuid4().hex[:6]}.jpg")
            got2 = generate_hyperreal_image(
                product_name,
                f"{keyword} alternate angle {i} unique {uuid.uuid4().hex[:6]}",
                local2,
                step=i + 3,
                title=f"{title or keyword} alt{i}",
                content=(sec_text or content or "") + f" Different framing variation {i}.",
            )
            if got2 and not is_wireframe_image(got2):
                h2 = _path_md5(got2)
                if h2 not in seen_hash:
                    paths.append(got2)
                    seen_hash.add(h2)
                else:
                    _print(f"[이미지] 재시도도 중복 해시 폐기: {os.path.basename(got2)}")
        if dead_fast and not paths:
            break
    paths = filter_out_wireframes(paths)
    # 동일 파일 해시 제거
    uniq = []
    seen2 = set()
    for p in paths:
        h = _path_md5(p)
        if h in seen2:
            continue
        seen2.add(h)
        uniq.append(p)
    paths = uniq
    if not paths and hero_first:
        paths = list(hero_first)[:1]
    try:
        from app.content.product_content_manager import merge_locked_images

        # 생성분이 있으면 폴더 히어로로 장수를 채우지 않음(중복 복사 방지)
        paths = merge_locked_images(
            paths, product_name, max_count=max(2, int(count or 2)), prefer_folder=not bool(paths)
        )
    except Exception:
        pass
    # merge 후에도 해시 중복 제거
    uniq = []
    seen2 = set()
    for p in paths:
        if not p or not os.path.isfile(p):
            continue
        h = _path_md5(p)
        if h in seen2:
            continue
        seen2.add(h)
        uniq.append(p)
    paths = uniq
    if len(paths) < count:
        _print(f"[이미지] 경고: 요청 {count}장 중 고유 {len(paths)}장만 확보")
        if len(paths) < 1:
            extra = _copy_product_folder_image(
                f"{product_name} {keyword}", os.path.join(out_dir, f"folder_{stamp}.jpg")
            )
            if extra and _path_md5(extra) not in seen2:
                paths.append(extra)
    return paths
