# -*- coding: utf-8 -*-
"""
듀라코트 등 고정 시나리오 광고 렌더러 (글쓰기와 완전 분리).

Meta AI 등으로 만든 scene1~4.mp4 + Edge-TTS + 이중자막 → 세로 쇼츠 MP4.
MoviePy 1.0.3 전용.

  python -m app.media.ad_maker
  python -m app.media.ad_maker --clips video_box/auto_video_project/clips
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=True)
except Exception:
    pass

DEFAULT_PROJECT = ROOT / "video_box" / "auto_video_project"
DEFAULT_SCENARIO = DEFAULT_PROJECT / "scenario_duracoat.json"
DEFAULT_CLIPS = DEFAULT_PROJECT / "clips"
DEFAULT_OUT = ROOT / "ad_videos" / "ad_maker"

WIDTH, HEIGHT = 1080, 1920
FONT_PATH = os.getenv("SHORTS_FONT") or r"C:/Windows/Fonts/malgun.ttf"

# 기본 시나리오 (듀라코트 리빙코트 15초)
DEFAULT_SCENES: List[Dict[str, Any]] = [
    {
        "file": "scene1.mp4",
        "narration": "식탁부터 유리, 타일, 거울, 싱크대, 수전까지!",
        "caption": "오염이 쉽게 생기는 집안 곳곳",
        "highlight_color": "#FFD700",
    },
    {
        "file": "scene2.mp4",
        "narration": "우리 집 모든 곳의 코팅을 하나로 끝내세요.",
        "caption": "듀라코트 리빙코트 등장",
        "highlight_color": "#FFD700",
    },
    {
        "file": "scene3.mp4",
        "narration": "오염 완벽 차단, 물방울이 르르 흘러내리는 발수 효과!",
        "caption": "강력한 발수 및 코팅 효과",
        "highlight_color": "#38BDF8",
    },
    {
        "file": "scene4.mp4",
        "narration": "집안 모든 곳을 하나로! 듀라코트 리빙코트.",
        "caption": "DuraCoat LivingCoat",
        "highlight_color": "#FFD700",
    },
]


def _log(msg: str) -> None:
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        print(msg.encode("cp949", errors="replace").decode("cp949"), flush=True)


def _setup_imagemagick() -> None:
    env = (os.getenv("IMAGEMAGICK_BINARY") or "").strip()
    for c in (
        env,
        r"C:\Program Files\ImageMagick-7.1.2-Q16-HDRI\magick.exe",
        r"C:\Program Files\ImageMagick-7.1.1-Q16-HDRI\magick.exe",
        r"C:\Program Files\ImageMagick-7.1.1-Q16\magick.exe",
    ):
        if c and Path(c).is_file():
            os.environ["IMAGEMAGICK_BINARY"] = c
            return


def load_scenes(scenario_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    path = Path(scenario_path) if scenario_path else DEFAULT_SCENARIO
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        scenes = data.get("scenes") if isinstance(data, dict) else data
        if isinstance(scenes, list) and scenes:
            return scenes
    return list(DEFAULT_SCENES)


async def generate_voice(text: str, filename: Path, voice: str = "") -> None:
    import edge_tts

    v = voice or os.getenv("AD_TTS_VOICE") or "ko-KR-SunHiNeural"
    await edge_tts.Communicate(text, v).save(str(filename))


def _import_moviepy():
    try:
        from moviepy.editor import (
            AudioFileClip,
            CompositeVideoClip,
            ImageClip,
            TextClip,
            VideoFileClip,
            concatenate_videoclips,
        )

        return {
            "AudioFileClip": AudioFileClip,
            "CompositeVideoClip": CompositeVideoClip,
            "ImageClip": ImageClip,
            "TextClip": TextClip,
            "VideoFileClip": VideoFileClip,
            "concatenate_videoclips": concatenate_videoclips,
        }
    except ImportError as e:
        _log("[X] MoviePy 1.0.3 필요: pip install 'moviepy==1.0.3'")
        raise SystemExit(2) from e


def _fit_vertical(clip, mp):
    clip = clip.resize(height=HEIGHT)
    if clip.w > WIDTH:
        clip = clip.crop(x_center=clip.w / 2, width=WIDTH, height=HEIGHT)
    elif clip.w < WIDTH:
        clip = clip.resize(width=WIDTH)
        if clip.h > HEIGHT:
            clip = clip.crop(y_center=clip.h / 2, width=WIDTH, height=HEIGHT)
    return clip


async def render_ad(
    *,
    clips_dir: Path,
    scenes: List[Dict[str, Any]],
    output: Path,
    voice: str = "",
    fps: int = 30,
) -> Optional[Path]:
    _setup_imagemagick()
    mp = _import_moviepy()
    clips_dir = Path(clips_dir)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    work = Path(tempfile.mkdtemp(prefix="ad_maker_", dir=str(output.parent)))
    final_clips = []
    _log(f"[ad_maker] clips={clips_dir}")
    _log(f"[ad_maker] scenes={len(scenes)}")

    for i, scene in enumerate(scenes):
        name = str(scene.get("file") or f"scene{i + 1}.mp4")
        video_path = clips_dir / name
        # 이미지 폴백 (Meta 전 스틸)
        img_fallback = clips_dir / name.replace(".mp4", ".jpg")
        if not img_fallback.is_file():
            img_fallback = clips_dir / name.replace(".mp4", ".png")

        if not video_path.is_file() and not img_fallback.is_file():
            _log(f"[X] 없음: {video_path.name} (jpg/png 폴백도 없음) — 건너뜀")
            continue

        narr = str(scene.get("narration") or "").strip()
        caption = str(scene.get("caption") or "").strip()
        color = str(scene.get("highlight_color") or "#FFD700")
        if not narr:
            continue

        aud_path = work / f"temp_aud_{i}.mp3"
        _log(f"[{i + 1}/{len(scenes)}] TTS: {narr[:40]}")
        try:
            await generate_voice(narr, aud_path, voice=voice)
        except Exception as e:
            _log(f"[X] TTS 실패: {e}")
            continue

        try:
            audio_clip = mp["AudioFileClip"](str(aud_path))
            duration = float(audio_clip.duration or 3.0)

            if video_path.is_file():
                video_clip = mp["VideoFileClip"](str(video_path))
                if video_clip.duration < duration:
                    video_clip = video_clip.loop(duration=duration)
                else:
                    video_clip = video_clip.subclip(0, duration)
            else:
                video_clip = mp["ImageClip"](str(img_fallback)).set_duration(duration)

            video_clip = video_clip.set_audio(audio_clip)
            video_clip = _fit_vertical(video_clip, mp)

            layers = [video_clip]
            try:
                if caption:
                    sub_txt = (
                        mp["TextClip"](
                            caption,
                            fontsize=32,
                            color=color,
                            font=FONT_PATH,
                            stroke_color="black",
                            stroke_width=2,
                        )
                        .set_duration(duration)
                        .set_position(("center", HEIGHT * 0.7))
                    )
                    layers.append(sub_txt)
                txt_clip = (
                    mp["TextClip"](
                        narr,
                        fontsize=45,
                        color="white",
                        font=FONT_PATH,
                        stroke_color="black",
                        stroke_width=2,
                        size=(WIDTH - 100, None),
                        method="caption",
                    )
                    .set_duration(duration)
                    .set_position(("center", HEIGHT * 0.8))
                )
                layers.append(txt_clip)
                scene_clip = mp["CompositeVideoClip"](layers, size=(WIDTH, HEIGHT))
            except Exception as e:
                _log(f"[!] 자막 스킵: {e}")
                scene_clip = video_clip

            scene_clip = scene_clip.fadein(0.3).fadeout(0.3)
            final_clips.append(scene_clip)
        except Exception as e:
            _log(f"[X] 장면 {i + 1}: {e}")

    if not final_clips:
        _log("[X] 생성된 장면 없음 — clips/scene1~4.mp4 를 넣어 주세요")
        return None

    _log("[ad_maker] 렌더링...")
    final_video = mp["concatenate_videoclips"](final_clips, method="compose")
    final_video.write_videofile(
        str(output),
        fps=fps,
        codec="libx264",
        audio_codec="aac",
        verbose=False,
        logger=None,
    )
    _log(f"[OK] {output}")
    return output


def ensure_project_layout() -> Path:
    DEFAULT_PROJECT.mkdir(parents=True, exist_ok=True)
    DEFAULT_CLIPS.mkdir(parents=True, exist_ok=True)
    if not DEFAULT_SCENARIO.is_file():
        payload = {
            "title": "듀라코트 리빙코트 15초 광고",
            "product": "듀라코트 리빙코트",
            "voice": "ko-KR-SunHiNeural",
            "scenes": DEFAULT_SCENES,
            "meta_ai_note": "각 scene에 META_AI.md 프롬프트로 Imagine→Animate 후 sceneN.mp4 저장",
        }
        DEFAULT_SCENARIO.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    readme = DEFAULT_PROJECT / "README.md"
    if not readme.is_file():
        readme.write_text(
            """# 광고 영상 전용 (글쓰기 분리)

1. Meta AI 등으로 `clips/scene1.mp4` ~ `scene4.mp4` 생성
2. `scenario_duracoat.json` 나레이션 확인/수정
3. 실행: `video_box\\run_ad_maker.bat` 또는 `python -m app.media.ad_maker`

결과: `ad_videos/ad_maker/DuraCoat_LivingCoat_Ad_Shorts.mp4`
""",
            encoding="utf-8",
        )
    # 안내 플레이스홀더
    guide = DEFAULT_CLIPS / "PUT_META_AI_CLIPS_HERE.txt"
    if not guide.is_file():
        guide.write_text(
            "scene1.mp4 ~ scene4.mp4 를 이 폴더에 넣으세요.\n"
            "(없어도 scenario 기반 jpg/png 폴백은 가능)\n",
            encoding="utf-8",
        )
    return DEFAULT_PROJECT


def main(argv: Optional[List[str]] = None) -> int:
    ensure_project_layout()
    parser = argparse.ArgumentParser(description="고정 시나리오 광고 렌더러 (동영상 전용)")
    parser.add_argument("--clips", default=str(DEFAULT_CLIPS), help="scene mp4 폴더")
    parser.add_argument("--scenario", default=str(DEFAULT_SCENARIO), help="시나리오 JSON")
    parser.add_argument(
        "--out",
        default=str(DEFAULT_OUT / "DuraCoat_LivingCoat_Ad_Shorts.mp4"),
        help="출력 mp4",
    )
    parser.add_argument("--voice", default="", help="edge-tts voice")
    parser.add_argument("--fps", type=int, default=30)
    args = parser.parse_args(argv)

    scenes = load_scenes(Path(args.scenario))
    out = asyncio.run(
        render_ad(
            clips_dir=Path(args.clips),
            scenes=scenes,
            output=Path(args.out),
            voice=args.voice,
            fps=args.fps,
        )
    )
    return 0 if out else 1


if __name__ == "__main__":
    raise SystemExit(main())
