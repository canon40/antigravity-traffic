# -*- coding: utf-8 -*-
"""광고 영상 스튜디오 — 키워드 → 프롬프트·콘티·러프 스토리보드 → 무료 영상툴 패키지."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import re
import json
import time
import uuid
import webbrowser
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Any, Optional

from PIL import Image, ImageDraw, ImageFont

ROOT = str(PROJECT_ROOT)
OUT_ROOT = os.path.join(ROOT, "ad_videos")


def _print(msg: str):
    try:
        print(msg, flush=True)
    except Exception:
        pass


def _font(size: int):
    for name in ("malgun.ttf", "Malgun Gothic.ttf", "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


@dataclass
class ContiShot:
    no: int
    duration_sec: float
    title: str
    narration: str
    on_screen_text: str
    visual: str
    camera: str
    image_prompt: str  # 무료 이미지/영상 툴용 (스틸 = 첫 프레임 후보)
    video_prompt: str  # 무료 영상 툴(text-to-video)용
    first_frame_prompt: str = ""  # Dreamina/Wan First&Last Frame — 시작 스틸
    last_frame_prompt: str = ""  # Dreamina/Wan First&Last Frame — 끝 스틸


@dataclass
class AdVideoPackage:
    id: str
    keyword: str
    product: str
    title: str
    duration_sec: int
    aspect: str
    style: str
    shots: List[ContiShot] = field(default_factory=list)
    free_tool_guide: str = ""
    capcut_prompt: str = ""
    invideo_prompt: str = ""
    vcat_json: Dict[str, Any] = field(default_factory=dict)
    folder: str = ""
    storyboard_path: str = ""
    shot_image_paths: List[str] = field(default_factory=list)
    created_at: float = 0.0


def _parse_json_loose(text: str) -> Optional[dict]:
    if not text:
        return None
    text = text.strip()
    # strip markdown fence
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    # brace slice
    a, b = text.find("{"), text.rfind("}")
    if a >= 0 and b > a:
        try:
            return json.loads(text[a : b + 1])
        except Exception:
            return None
    return None


def _llm_storyboard(keyword: str, product: str, duration: int, aspect: str) -> dict:
    """LLM으로 콘티 JSON 생성. 25초 초과/실패 시 템플릿."""
    prompt = f"""당신은 퍼포먼스 광고 영상 콘티 작가입니다.
키워드: {keyword}
제품/브랜드: {product or keyword}
총 길이: 약 {duration}초
비율: {aspect}

JSON만 출력. 키:
{{"title":"...","style":"...","shots":[{{"no":1,"duration_sec":3,"title":"훅","narration":"...","on_screen_text":"...","visual":"...","camera":"...","image_prompt":"English still = first frame","video_prompt":"English Seedance motion prompt","first_frame_prompt":"English start still","last_frame_prompt":"English end still after motion"}}]}}
규칙: 각 샷은 Dreamina/Wan First&Last Frame용으로 first/last 프레임이 달라야 함(시작 상태→동작 후 상태).
샷 {max(4, min(7, duration // 3))}개. 훅→문제→해결→증거→CTA. 마크다운 금지."""

    def _call():
        from app.llm_router import llm_router
        return llm_router.generate_text(prompt, task="speed", min_chars=120)

    try:
        from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutTimeout

        with ThreadPoolExecutor(max_workers=1) as ex:
            fut = ex.submit(_call)
            try:
                raw = fut.result(timeout=25)
            except FutTimeout:
                _print("[광고영상] LLM 25초 초과 → 템플릿 콘티 사용")
                return _fallback_storyboard(keyword, product, duration, aspect)
        data = _parse_json_loose(raw)
        if data and data.get("shots"):
            return data
        _print("[광고영상] LLM JSON 파싱 실패 → 템플릿 콘티 사용")
    except Exception as e:
        _print(f"[광고영상] LLM 콘티 실패 → 템플릿: {e}")
    return _fallback_storyboard(keyword, product, duration, aspect)


def _fallback_storyboard(keyword: str, product: str, duration: int, aspect: str) -> dict:
    prod = product or keyword
    shots = [
        {
            "no": 1,
            "duration_sec": 3,
            "title": "훅",
            "narration": f"아직도 {keyword} 때문에 고민하세요?",
            "on_screen_text": f"{keyword} 아직도?",
            "visual": "문제 상황 클로즈업, 답답한 비포",
            "camera": "handheld close-up 35mm",
            "image_prompt": f"photoreal before shot problem related to {keyword}, dramatic lighting, no text",
            "video_prompt": f"3s vertical clip, frustrated before scene about {keyword}, quick push-in, photoreal",
            "first_frame_prompt": f"start frame: dirty/stained surface problem about {keyword}, static, no text",
            "last_frame_prompt": f"end frame: same angle, tension emphasized, slight closer push-in, no text",
        },
        {
            "no": 2,
            "duration_sec": 4,
            "title": "문제 강조",
            "narration": "시간·비용·효과 모두 아쉬운 순간.",
            "on_screen_text": "시간·비용·효과?",
            "visual": "비교 컷, 실패 포인트 하이라이트",
            "camera": "static mid shot",
            "image_prompt": f"photoreal comparison clutter related to {keyword}, clean commercial still",
            "video_prompt": f"4s clip showing pain points of {keyword}, subtle camera drift, photoreal",
            "first_frame_prompt": f"start frame: cluttered failed DIY {keyword}, mid shot, no text",
            "last_frame_prompt": f"end frame: zoom into failed spot, frustration cue, no text",
        },
        {
            "no": 3,
            "duration_sec": 5,
            "title": "해결·제품",
            "narration": f"{prod}으로 한 번에 해결하세요.",
            "on_screen_text": prod[:18],
            "visual": f"{prod} 사용/시연 하이라이트",
            "camera": "macro to wide reveal",
            "image_prompt": f"hyperreal product hero shot of {prod}, studio softbox, water beads if coating, no text",
            "video_prompt": f"5s product demo of {prod} for {keyword}, smooth motion, hyperreal commercial",
            "first_frame_prompt": f"start frame: hands holding {prod} bottle above surface, macro, no text",
            "last_frame_prompt": f"end frame: coated glossy surface after applying {prod}, water beads, no text",
        },
        {
            "no": 4,
            "duration_sec": 4,
            "title": "증거",
            "narration": "시공 직후 차이가 바로 보입니다.",
            "on_screen_text": "전후 비교",
            "visual": "비포애프터 / 발수·광택 테스트",
            "camera": "split or quick cut",
            "image_prompt": f"before after result for {keyword}, photoreal, glossy finish, no text",
            "video_prompt": f"4s before-after transformation for {keyword}, satisfying reveal, photoreal",
            "first_frame_prompt": f"start frame: matte dirty half of surface {keyword}, no text",
            "last_frame_prompt": f"end frame: glossy coated half with water beading, satisfying reveal, no text",
        },
        {
            "no": 5,
            "duration_sec": max(3, duration - 16),
            "title": "CTA",
            "narration": "지금 공식몰에서 혜택을 확인하세요.",
            "on_screen_text": "지금 확인하기",
            "visual": "제품 + CTA 여백, 신뢰감 있는 마무리",
            "camera": "slow push to product",
            "image_prompt": f"end card style product photo {prod}, clean background, premium, no logos",
            "video_prompt": f"3s CTA ending with {prod}, gentle camera move, photoreal ad ending",
            "first_frame_prompt": f"start frame: {prod} on clean table, soft light, no logos",
            "last_frame_prompt": f"end frame: slow push-in hero of {prod}, empty caption space bottom, no logos",
        },
    ]
    return {
        "title": f"{keyword} 광고 · {prod}",
        "style": "hyperreal Korean short-form product commercial, clean energetic cuts",
        "shots": shots,
        "aspect": aspect,
    }



def _wrap_lines(draw, text: str, font, max_w: int, max_lines: int = 6) -> list:
    text = (text or "").replace("\n", " ").strip()
    if not text:
        return []
    lines = []
    cur = ""
    for ch in text:
        test = cur + ch
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = ch
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines and len("".join(lines)) < len(text):
        lines[-1] = lines[-1][:-1] + "…"
    return lines


def _draw_rough_shot(shot: ContiShot, w: int = 720, h: int = 420, still: Image.Image | None = None) -> Image.Image:
    """읽을 수 있는 콘티 패널 — 원형 플레이스홀더 대신 자막·멘트·화면을 크게 표시."""
    palettes = [
        ((22, 26, 40), (124, 92, 255)),
        ((20, 32, 44), (56, 160, 210)),
        ((18, 40, 32), (48, 180, 120)),
        ((40, 28, 20), (220, 130, 70)),
        ((32, 22, 40), (170, 90, 210)),
        ((16, 24, 36), (70, 120, 200)),
    ]
    bg, accent = palettes[(shot.no - 1) % len(palettes)]
    im = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(im)

    title_f = _font(18)
    label_f = _font(13)
    body_f = _font(15)
    big_f = _font(20)

    # 헤더
    draw.rectangle([0, 0, w, 40], fill=accent)
    head = f"SHOT {shot.no}  ·  {shot.duration_sec:.0f}s  ·  {shot.title}"
    draw.text((14, 9), head, fill=(255, 255, 255), font=title_f)

    # 좌측: 스틸(있으면) / 우측·전체: 콘티 텍스트
    left = 14
    text_x = 14
    text_w = w - 28
    if still is not None:
        try:
            thumb_h = h - 56
            thumb_w = min(int(thumb_h * 9 / 16) if still.size[1] >= still.size[0] else int(thumb_h * 16 / 9), w // 3)
            thumb_w = max(120, thumb_w)
            st = still.copy()
            st.thumbnail((thumb_w, thumb_h))
            tx = 14
            ty = 48 + (thumb_h - st.size[1]) // 2
            im.paste(st, (tx, ty))
            draw.rectangle([tx - 1, ty - 1, tx + st.size[0], ty + st.size[1]], outline=accent, width=2)
            text_x = tx + st.size[0] + 14
            text_w = w - text_x - 14
        except Exception:
            pass

    y = 52
    # 자막 (선택 판단용 핵심)
    draw.text((text_x, y), "자막", fill=accent, font=label_f)
    y += 20
    for line in _wrap_lines(draw, shot.on_screen_text or "(자막 없음)", big_f, text_w, 3):
        draw.text((text_x, y), line, fill=(245, 248, 255), font=big_f)
        y += 26
    y += 6

    draw.text((text_x, y), "나레이션", fill=accent, font=label_f)
    y += 18
    for line in _wrap_lines(draw, shot.narration or "", body_f, text_w, 4):
        draw.text((text_x, y), line, fill=(220, 226, 238), font=body_f)
        y += 20
    y += 6

    draw.text((text_x, y), "화면", fill=accent, font=label_f)
    y += 18
    for line in _wrap_lines(draw, shot.visual or "", body_f, text_w, 3):
        draw.text((text_x, y), line, fill=(190, 200, 215), font=body_f)
        y += 20
    y += 4

    cam = (shot.camera or "").strip()
    if cam and y < h - 28:
        draw.text((text_x, y), f"카메라: {cam[:60]}", fill=(150, 160, 180), font=label_f)

    return im


def _compose_storyboard_grid(images: List[Image.Image], cols: int = 2) -> Image.Image:
    if not images:
        return Image.new("RGB", (960, 540), (20, 24, 32))
    w, h = images[0].size
    rows = (len(images) + cols - 1) // cols
    gap = 14
    header = 56
    canvas = Image.new(
        "RGB",
        (cols * w + (cols + 1) * gap, rows * h + (rows + 1) * gap + header),
        (11, 14, 20),
    )
    draw = ImageDraw.Draw(canvas)
    draw.text((gap, 14), "콘티 미리보기 — 샷을 읽고 쓸 장면만 고르세요", fill=(230, 235, 245), font=_font(20))
    draw.text((gap, 36), "원형 더미가 아니라 자막·멘트·화면 설명이 들어 있습니다", fill=(140, 150, 170), font=_font(12))
    for i, im in enumerate(images):
        r, c = divmod(i, cols)
        x = gap + c * (w + gap)
        y = header + gap + r * (h + gap)
        canvas.paste(im, (x, y))
    return canvas


def _compose_conti_document(pkg_title: str, shots: List[ContiShot], keyword: str, product: str, duration: int, aspect: str) -> Image.Image:
    """한 장에 전체 콘티 대본을 크게 적어 선택/검수용."""
    w = 1000
    line_h = 22
    # 예상 높이
    est = 90
    for s in shots:
        est += 28 + line_h * (2 + max(2, (len(s.narration or "") // 40) + 1) + max(2, (len(s.visual or "") // 40) + 1))
    h = max(720, est + 40)
    im = Image.new("RGB", (w, h), (14, 16, 22))
    draw = ImageDraw.Draw(im)
    title_f = _font(22)
    head_f = _font(16)
    body_f = _font(14)
    draw.text((24, 18), f"콘티 대본 · {pkg_title}", fill=(245, 248, 255), font=title_f)
    draw.text(
        (24, 48),
        f"{keyword} · {product} · {duration}초 · {aspect} · 샷 {len(shots)}개",
        fill=(160, 170, 190),
        font=body_f,
    )
    y = 84
    accents = [(124, 92, 255), (56, 160, 210), (48, 180, 120), (220, 130, 70), (170, 90, 210)]
    for s in shots:
        accent = accents[(s.no - 1) % len(accents)]
        draw.rectangle([20, y, 28, y + 90], fill=accent)
        draw.text((40, y), f"{s.no}. {s.title}  ({s.duration_sec:.0f}s)", fill=accent, font=head_f)
        y += 26
        for label, val in (
            ("자막", s.on_screen_text),
            ("나레이션", s.narration),
            ("화면", s.visual),
            ("카메라", s.camera),
        ):
            lines = _wrap_lines(draw, f"{label}: {val or '-'}", body_f, w - 70, 5)
            for line in lines:
                draw.text((40, y), line, fill=(210, 216, 228), font=body_f)
                y += line_h
        y += 14
    return im


def _optional_ai_still(prompt: str, out_path: str) -> str:
    """키가 있으면 Nano Banana로 러프 대신 실사 스틸 1장 시도 (실패해도 무시)."""
    try:
        from app.media.hyperreal_images import _gen_nano_banana, _google_api_key

        if not _google_api_key():
            return ""
        return _gen_nano_banana(prompt + ", storyboard still frame, cinematic", out_path) or ""
    except Exception:
        return ""


def _draw_scene_icon(shot: ContiShot, size: int = 200) -> Image.Image:
    """랜덤 스톡 대신 샷 역할에 맞는 단순 아이콘 (선택 판단용)."""
    bg = (18, 22, 34)
    im = Image.new("RGB", (size, size), bg)
    d = ImageDraw.Draw(im)
    accent = (124, 92, 255)
    title = (shot.title or "").lower()
    visual = (shot.visual or "") + (shot.image_prompt or "")
    # 공통: 차 실루엣
    d.rounded_rectangle([18, 110, size - 18, size - 28], radius=18, outline=accent, width=3)
    d.ellipse([36, size - 52, 68, size - 28], outline=accent, width=3)
    d.ellipse([size - 68, size - 52, size - 36, size - 28], outline=accent, width=3)
    d.polygon([(40, 110), (70, 70), (size - 70, 70), (size - 40, 110)], outline=accent)
    # 역할별 강조
    if "훅" in title or "hook" in title or "광택" in visual or "gloss" in visual.lower():
        for i in range(5):
            x = 50 + i * 22
            d.line([x, 40, x + 8, 58], fill=(255, 220, 120), width=2)
    if "문제" in title or "얼룩" in visual or "problem" in title:
        d.line([60, 80, 90, 100], fill=(220, 80, 80), width=3)
        d.line([90, 80, 60, 100], fill=(220, 80, 80), width=3)
    if "해결" in title or "제품" in visual or "solution" in title:
        d.rectangle([size // 2 - 18, 36, size // 2 + 18, 78], outline=(48, 180, 120), width=3)
        d.text((size // 2 - 10, 48), "P", fill=(48, 180, 120), font=_font(18))
    if "증거" in title or "발수" in visual or "water" in visual.lower() or "proof" in title:
        for i in range(6):
            x = 40 + i * 20
            d.ellipse([x, 34, x + 10, 48], outline=(80, 180, 255), width=2)
            d.line([x + 5, 48, x + 5, 66], fill=(80, 180, 255), width=2)
    if "cta" in title or "구매" in visual or "cta" in (shot.title or "").lower():
        d.rectangle([48, 40, size - 48, 72], fill=accent)
        d.text((58, 46), "BUY", fill=(255, 255, 255), font=_font(16))
    return im


def _fetch_still_for_shot(prompt: str, out_path: str, prefer_ai: bool = True, shot: ContiShot | None = None) -> str:
    """미리보기 스틸 — AI 선택 시만 실사, 아니면 역할 아이콘(랜덤 스톡 금지)."""
    if prefer_ai:
        ai_path = out_path.replace(".jpg", "_ai_try.jpg") if out_path.endswith(".jpg") else out_path + ".ai"
        got = _optional_ai_still(prompt, ai_path)
        if got and os.path.isfile(got):
            try:
                import shutil

                shutil.copy2(got, out_path)
                return out_path
            except Exception:
                return got
    try:
        icon = _draw_scene_icon(shot or ContiShot(1, 3, "", "", "", prompt or "", "", prompt or "", ""), 240)
        icon.save(out_path, quality=92)
        return out_path
    except Exception as e:
        _print(f"[광고영상] 아이콘 스틸 실패: {e}")
        return ""



def _ensure_flf(shot: ContiShot) -> ContiShot:
    """First/Last Frame 비어 있으면 image/video 프롬프트로 채움."""
    if not (shot.first_frame_prompt or "").strip():
        shot.first_frame_prompt = (
            f"start frame still: {shot.image_prompt or shot.visual}, "
            f"static composition, photoreal, no text, no watermark"
        )
    if not (shot.last_frame_prompt or "").strip():
        shot.last_frame_prompt = (
            f"end frame after motion: {shot.visual or shot.image_prompt}, "
            f"camera {shot.camera or 'subtle push-in'}, photoreal, no text, no watermark"
        )
    return shot


def build_free_tool_exports(pkg: AdVideoPackage) -> None:
    """무료 영상 프로그램용 복붙 프롬프트 파일 생성.

    학습원:
    - https://youtu.be/28uiRv82QE0 (Qwen·Vidu·Google AI Studio Veo·Whisk)
    - Meta AI (meta.ai) 이미지→Animate / Vibes
    """
    folder = pkg.folder
    os.makedirs(folder, exist_ok=True)
    for s in pkg.shots:
        _ensure_flf(s)

    # CapCut / 캡컷 AI (무료 티어)
    cap_lines = [
        f"# CapCut AI / 캡컷 무료 영상용 프롬프트 — {pkg.title}",
        f"키워드: {pkg.keyword}",
        f"비율: {pkg.aspect} | 목표 길이: {pkg.duration_sec}초",
        "",
        "## 전체 원클릭 프롬프트 (CapCut Text to Video / AI 스크립트에 붙여넣기)",
        pkg.capcut_prompt,
        "",
        "## 샷별 (이미지→영상 / 텍스트→영상)",
    ]
    for s in pkg.shots:
        cap_lines += [
            f"### Shot {s.no} ({s.duration_sec}s) — {s.title}",
            f"- 자막: {s.on_screen_text}",
            f"- 나레이션: {s.narration}",
            f"- Video prompt:\n{s.video_prompt}",
            f"- Image prompt (스틸→모션):\n{s.image_prompt}",
            f"- First frame:\n{s.first_frame_prompt}",
            f"- Last frame:\n{s.last_frame_prompt}",
            "",
        ]

    free_guide = f"""# 무료 광고 영상 제작 가이드 — {pkg.title}

이 폴더는 **콘티 미리보기**와 **무료 툴에 붙여넣을 프롬프트**입니다.
실제 MP4는 아래 **무제한·무료 티어** 툴에 붙여넣어 만드세요.

## 추천 무료 툴 (우선순위)
0. **ArtBot (AI Horde)** — https://artbot.site/create · **가입 불필요** · SD 스틸/`image_prompt` → 이후 Animate
1. **Qwen AI (쿠앤)** — https://chat.qwen.ai/ · 로그인 → Video 생성 · `video_prompt` 붙여넣기
2. **Vidu AI (비듀)** — https://www.vidu.com/ · 이미지 생성 → Image to Video · `image_prompt`+`video_prompt`
3. **Google AI Studio Veo** — https://aistudio.google.com/ · Generate media → Veo · `video_prompt`
4. **Google Whisk** — https://labs.google/fx/tools/whisk · 이미지 생성 후 Animate · `image_prompt`→모션
5. **Meta AI** — https://www.meta.ai/ · 이미지 생성 → **Animate** (Vibes/Movie Gen) · `META_AI.md` 참고
6. CapCut / InVideo — 숏폼 편집·자막 합본

## 만드는 순서 (영상 학습 워크플로)
1. `storyboard_grid.jpg` · `CONTI.md` 로 샷 확정
2. **ArtBot**에 `IMAGE`/`FIRST_FRAME` 붙여넣어 스틸 생성·다운로드 (`ARTBOT.md`)
3. 프롬프트 후보가 더 필요하면 Qwen에 “영상 프롬프트 10개 추천”
4. ArtBot/Meta 스틸 → **Vidu / Whisk / Meta Animate**
5. 비율: Shorts **9:16**, 본편 **16:9**
6. CapCut에서 나레이션·자막 합본
7. 상세: `FREE_AI_VIDEO_WORKFLOW.md` · `ARTBOT.md` · `META_AI.md` · `QWEN_VIDU_VEO_WHISK.md`

## 스타일
{pkg.style}

출처 학습: youtu.be/28uiRv82QE0 + Meta AI Animate
"""

    workflow = f"""# FREE AI VIDEO WORKFLOW — {pkg.title}

학습: https://youtu.be/28uiRv82QE0 · Meta AI https://www.meta.ai/ · ArtBot https://artbot.site/create

## 0. ArtBot (무료 SD 이미지 · 가입 불필요) — artbot.site/create
1. https://artbot.site/create 접속 (등록 없음)
2. Prompt에 `IMAGE` 또는 `FIRST_FRAME` 붙여넣기
3. Negative(권장): `text, watermark, logo, blurry, low quality, deformed hands`
4. Aspect: Shorts면 Portrait / 세로에 가까운 비율, 제품샷은 Square·Landscape
5. Model: SDXL 계열 권장 · Create → Pending에서 다운로드
6. 저장한 스틸을 Vidu / Meta Animate / Whisk에 업로드

## A. Qwen AI (텍스트→영상) — chat.qwen.ai
1. Google 로그인
2. More → **Video generation**
3. 아래 VIDEO 프롬프트 붙여넣기 → Generate → Download
4. 팁: 채팅에 “영상용 영어 프롬프트 10개 추천” 요청 후 고르기

## B. Vidu AI (이미지→영상) — vidu.com
1. Text→Image 로 `IMAGE` / `FIRST_FRAME` 생성·저장 (또는 ArtBot 스틸 업로드)
2. Image→Video 에 업로드 + `VIDEO` 붙여넣기
3. 비율을 프로젝트 aspect({pkg.aspect})에 맞춤
4. Generate → Download

## C. Google AI Studio · Veo — aistudio.google.com
1. Generate media → **Veo**
2. `VIDEO` 붙여넣기 (혼잡 시 잠시 후 재시도)
3. 저장

## D. Google Whisk — labs.google/fx/tools/whisk
1. 프롬프트로 이미지 2장 생성 → 마음에 드는 장 선택
2. Animate / 영상 변환에 같은 `VIDEO` 모션 설명 입력
3. 저장

## E. Meta AI (필수 적용) — meta.ai
1. Facebook/Instagram 로그인
2. Ask Meta AI: `Imagine: ` + IMAGE 프롬프트 (또는 ArtBot 스틸 업로드 후 Animate)
3. 생성된 이미지 탭 → **Animate**
4. (선택) 모션 프롬프트 = VIDEO, 음악 추가
5. Animate 실행 → 다운로드 / Vibes 공유
6. 길이 연장: Extend Animation (가능 시)

## 샷별 복붙
"""
    for s in pkg.shots:
        workflow += f"""
### Shot {s.no} — {s.title} ({s.duration_sec}s)
- 자막: {s.on_screen_text}
- 나레이션: {s.narration}
- IMAGE / Meta Imagine:
{s.image_prompt}
- FIRST_FRAME:
{s.first_frame_prompt}
- LAST_FRAME:
{s.last_frame_prompt}
- VIDEO / Animate motion:
{s.video_prompt}
"""

    meta_md = f"""# Meta AI 동영상 — {pkg.title}

URL: https://www.meta.ai/  (앱: Meta AI · Vibes)

## 한 줄 요약
**이미지 생성 → Animate** 로 숏폼 클립 제작 (Movie Gen / Vibes). 무료.
스틸은 ArtBot(https://artbot.site/create)에서 먼저 뽑아도 됨.

## 단계
1. meta.ai 로그인 (Facebook 또는 Instagram)
2. 채팅에 입력:
```
Imagine: {pkg.shots[0].image_prompt if pkg.shots else pkg.keyword}
```
3. 결과 이미지 선택 → **Animate**
4. 모션 프롬프트(선택):
```
{pkg.shots[0].video_prompt if pkg.shots else pkg.capcut_prompt}
```
5. Animate → 완료 후 다운로드 / Instagram·Facebook 공유

## 샷별 Meta Imagine + Animate
"""
    for s in pkg.shots:
        meta_md += f"""
### Shot {s.no} {s.title}
Imagine:
{s.image_prompt}

Animate motion:
{s.video_prompt}

Narration (별도 TTS/캡컷):
{s.narration}
"""

    artbot_md = f"""# ArtBot (AI Horde) — {pkg.title}

URL: https://artbot.site/create

## 한 줄 요약
**가입 없이** Stable Diffusion 이미지를 무료 생성 (AI Horde).  
영상은 ArtBot에서 안 나오고, **스틸 → Meta/Vidu/Whisk Animate** 용도로 씀.

## 권장 설정
- Aspect: 프로젝트 `{pkg.aspect}` (Shorts면 Portrait/세로, 아니면 Square)
- Sampler: k_euler_a (기본)
- Negative: `text, watermark, logo, blurry, low quality, deformed, extra fingers`
- Model: SDXL / AlbedoBase XL 등 실사 계열
- (선택) img2img: 콘티 `shots/shot_XX_still.jpg` 업로드

## 단계
1. https://artbot.site/create 열기
2. Prompt에 아래 IMAGE 붙여넣기 → Create
3. Pending → 완료 이미지 다운로드
4. Meta AI / Vidu / Whisk에 업로드 후 Animate / Image-to-Video
5. CapCut에서 샷 합본 + 나레이션

## 샷별 Prompt
"""
    for s in pkg.shots:
        artbot_md += f"""
### Shot {s.no} — {s.title} ({s.duration_sec}s)
Prompt:
{s.image_prompt}, hyperreal product commercial still, 8k, no text, no watermark

First frame (FLF용):
{s.first_frame_prompt}

Negative:
text, watermark, logo, blurry, low quality, deformed hands, cartoon

Next: Meta Animate / Vidu I2V with VIDEO:
{s.video_prompt}
"""

    qwen_vidu = f"""# Qwen · Vidu · Veo · Whisk — {pkg.title}

## Qwen (chat.qwen.ai) — T2V
전체:
{pkg.capcut_prompt}

샷 VIDEO만:
"""
    for s in pkg.shots:
        qwen_vidu += f"\n--- shot {s.no} ---\n{s.video_prompt}\n"

    qwen_vidu += "\n## Vidu / Whisk — I2V\n이미지 프롬프트 후 VIDEO 모션:\n"
    for s in pkg.shots:
        qwen_vidu += (
            f"\n--- shot {s.no} ---\nIMAGE:\n{s.image_prompt}\n"
            f"VIDEO:\n{s.video_prompt}\n"
        )

    qwen_vidu += (
        "\n## Google AI Studio Veo\n"
        f"aspect={pkg.aspect}\n"
        f"{pkg.capcut_prompt}\n"
    )

    invideo = pkg.invideo_prompt
    with open(os.path.join(folder, "README_무료툴가이드.md"), "w", encoding="utf-8") as f:
        f.write(free_guide)
    with open(os.path.join(folder, "FREE_AI_VIDEO_WORKFLOW.md"), "w", encoding="utf-8") as f:
        f.write(workflow)
    with open(os.path.join(folder, "META_AI.md"), "w", encoding="utf-8") as f:
        f.write(meta_md)
    with open(os.path.join(folder, "ARTBOT.md"), "w", encoding="utf-8") as f:
        f.write(artbot_md)
    with open(os.path.join(folder, "QWEN_VIDU_VEO_WHISK.md"), "w", encoding="utf-8") as f:
        f.write(qwen_vidu)
    with open(os.path.join(folder, "CAPCUT_PROMPTS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(cap_lines))
    with open(os.path.join(folder, "INVIDEO_PROMPT.txt"), "w", encoding="utf-8") as f:
        f.write(invideo)
    with open(os.path.join(folder, "VCAT_SCENES.json"), "w", encoding="utf-8") as f:
        json.dump(pkg.vcat_json, f, ensure_ascii=False, indent=2)

    # 샷별 프롬프트 txt
    shots_dir = os.path.join(folder, "shot_prompts")
    os.makedirs(shots_dir, exist_ok=True)
    for s in pkg.shots:
        with open(os.path.join(shots_dir, f"shot_{s.no:02d}.txt"), "w", encoding="utf-8") as f:
            f.write(
                f"[{s.title}] {s.duration_sec}s\n"
                f"자막: {s.on_screen_text}\n"
                f"나레이션: {s.narration}\n"
                f"화면: {s.visual}\n"
                f"카메라: {s.camera}\n\n"
                f"IMAGE:\n{s.image_prompt}\n\n"
                f"FIRST_FRAME:\n{s.first_frame_prompt}\n\n"
                f"LAST_FRAME:\n{s.last_frame_prompt}\n\n"
                f"VIDEO:\n{s.video_prompt}\n\n"
                f"META_AI: Imagine → Animate using IMAGE then VIDEO\n"
            )

    # 전체 패키지 json
    serial = asdict(pkg)
    with open(os.path.join(folder, "package.json"), "w", encoding="utf-8") as f:
        json.dump(serial, f, ensure_ascii=False, indent=2)

    # CONTI.md
    conti = [f"# 콘티 — {pkg.title}", f"- 키워드: {pkg.keyword}", f"- 제품: {pkg.product}", f"- {pkg.duration_sec}초 / {pkg.aspect}", ""]
    for s in pkg.shots:
        conti += [
            f"## {s.no}. {s.title} ({s.duration_sec}s)",
            f"- 나레이션: {s.narration}",
            f"- 자막: {s.on_screen_text}",
            f"- 화면: {s.visual}",
            f"- 카메라: {s.camera}",
            "",
        ]
    with open(os.path.join(folder, "CONTI.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(conti))


def create_ad_video_package(
    keyword: str,
    product: str = "",
    duration_sec: int = 15,
    aspect: str = "9:16",
    use_ai_stills: bool = False,
) -> AdVideoPackage:
    """키워드 → 프롬프트·콘티·러프 이미지 패키지 생성."""
    keyword = (keyword or "").strip()
    if not keyword:
        raise ValueError("키워드를 입력하세요.")
    product = (product or keyword).strip()
    duration_sec = max(10, min(60, int(duration_sec or 15)))

    _print(f"[광고영상] 콘티 생성 중… keyword={keyword}")
    data = _llm_storyboard(keyword, product, duration_sec, aspect)
    title = data.get("title") or f"{keyword} 광고"
    style = data.get("style") or "hyperreal short-form commercial"
    raw_shots = data.get("shots") or []

    shots: List[ContiShot] = []
    for i, s in enumerate(raw_shots):
        shot = ContiShot(
            no=int(s.get("no") or i + 1),
            duration_sec=float(s.get("duration_sec") or 3),
            title=str(s.get("title") or f"샷{i+1}"),
            narration=str(s.get("narration") or ""),
            on_screen_text=str(s.get("on_screen_text") or ""),
            visual=str(s.get("visual") or ""),
            camera=str(s.get("camera") or ""),
            image_prompt=str(s.get("image_prompt") or ""),
            video_prompt=str(s.get("video_prompt") or ""),
            first_frame_prompt=str(s.get("first_frame_prompt") or ""),
            last_frame_prompt=str(s.get("last_frame_prompt") or ""),
        )
        shots.append(_ensure_flf(shot))
    if not shots:
        raise RuntimeError("콘티 샷이 비었습니다.")

    pid = uuid.uuid4().hex[:10]
    stamp = time.strftime("%Y%m%d_%H%M%S")
    slug = re.sub(r"[^\w가-힣]+", "_", keyword, flags=re.UNICODE)[:24].strip("_") or "ad"
    folder = os.path.join(OUT_ROOT, f"{stamp}_{pid}_{slug}")
    shots_img_dir = os.path.join(folder, "shots")
    os.makedirs(shots_img_dir, exist_ok=True)

    # 콘티 패널 + 미리보기 스틸 (기본: 스톡/AI — 빈 원형 금지)
    panels: List[Image.Image] = []
    shot_paths: List[str] = []
    still_imgs: List[Optional[Image.Image]] = []
    for s in shots:
        still_im = None
        still_path = os.path.join(shots_img_dir, f"shot_{s.no:02d}_still.jpg")
        got = _fetch_still_for_shot(
            s.image_prompt or s.visual or keyword,
            still_path,
            prefer_ai=bool(use_ai_stills),
            shot=s,
        )
        if got and os.path.isfile(got):
            try:
                still_im = Image.open(got).convert("RGB")
                shot_paths.append(got)
                _print(f"[광고영상] 스틸 shot {s.no}: {os.path.basename(got)}")
            except Exception:
                still_im = None
        still_imgs.append(still_im)

        # 선택용 큰 콘티 카드 (가로 — 텍스트가 잘 읽힘)
        panel = _draw_rough_shot(s, 920, 340, still=still_im)
        path = os.path.join(shots_img_dir, f"shot_{s.no:02d}_rough.jpg")
        panel.save(path, quality=92)
        shot_paths.append(path)
        panels.append(panel)

        # 세로 9:16 포스터용 (폴더 확인용)
        if aspect == "9:16":
            poster = _draw_rough_shot(s, 480, 720, still=still_im)
            poster.save(os.path.join(shots_img_dir, f"shot_{s.no:02d}_poster.jpg"), quality=90)

    grid = _compose_storyboard_grid(panels, cols=1 if len(panels) <= 2 else 2)
    grid_path = os.path.join(folder, "storyboard_grid.jpg")
    grid.save(grid_path, quality=92)

    conti_doc = _compose_conti_document(title, shots, keyword, product, duration_sec, aspect)
    conti_doc_path = os.path.join(folder, "CONTI_BOARD.jpg")
    conti_doc.save(conti_doc_path, quality=92)

    # 무료툴 통합 프롬프트
    narr_all = " / ".join(s.narration for s in shots)
    capcut = (
        f"Create a {duration_sec}s vertical {aspect} Korean product ad about '{keyword}' featuring '{product}'. "
        f"Style: {style}. Structure: " + " → ".join(f"{s.title}({s.duration_sec}s)" for s in shots) + ". "
        f"Narration flow: {narr_all}. "
        f"Add bold Korean captions. Energetic cuts, photoreal product demo, strong CTA at end."
    )
    invideo = capcut + " Export ready for TikTok/Reels/Shorts."
    vcat = {
        "title": title,
        "aspect_ratio": aspect,
        "free_tools": [
            "artbot_horde",
            "qwen_ai",
            "vidu",
            "google_ai_studio_veo",
            "whisk",
            "meta_ai_animate",
            "capcut",
        ],
        "scenes": [
            {
                "scene": s.no,
                "duration": s.duration_sec,
                "text": s.narration,
                "caption": s.on_screen_text,
                "visual": s.visual,
                "image_prompt": s.image_prompt,
                "video_prompt": s.video_prompt,
                "first_frame_prompt": s.first_frame_prompt,
                "last_frame_prompt": s.last_frame_prompt,
                "meta_ai": "Imagine → Animate",
            }
            for s in shots
        ],
    }

    pkg = AdVideoPackage(
        id=pid,
        keyword=keyword,
        product=product,
        title=title,
        duration_sec=duration_sec,
        aspect=aspect,
        style=style,
        shots=shots,
        free_tool_guide="",
        capcut_prompt=capcut,
        invideo_prompt=invideo,
        vcat_json=vcat,
        folder=folder,
        storyboard_path=grid_path,
        shot_image_paths=shot_paths,
        created_at=time.time(),
    )
    build_free_tool_exports(pkg)
    _print(f"[광고영상] 패키지 저장: {folder}")
    return pkg


def list_ad_packages(limit: int = 20) -> List[str]:
    if not os.path.isdir(OUT_ROOT):
        return []
    dirs = [
        os.path.join(OUT_ROOT, d)
        for d in os.listdir(OUT_ROOT)
        if os.path.isdir(os.path.join(OUT_ROOT, d))
    ]
    dirs.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    return dirs[:limit]


def open_package_folder(folder: str):
    if folder and os.path.isdir(folder):
        webbrowser.open(folder)
