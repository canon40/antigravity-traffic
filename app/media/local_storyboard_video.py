# -*- coding: utf-8 -*-
"""콘티 스틸 → ffmpeg 세로 숏폼 (Higgsfield 크레딧 없을 때 로컬 폴백)."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import List, Optional, Sequence

from app.paths import PROJECT_ROOT, shorts_video_dir

ROOT = Path(PROJECT_ROOT)


def _out_dir() -> Path:
    d = shorts_video_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d


# 하위호환: 모듈 import 시점에 쇼츠 폴더
OUT_DIR = _out_dir()


def _print(msg: str) -> None:
    try:
        print(f"[로컬영상] {msg}", flush=True)
    except Exception:
        pass


def _ffmpeg() -> str:
    return shutil.which("ffmpeg") or "ffmpeg"


def collect_shot_images(conti_folder: str | Path) -> List[str]:
    """콘티 폴더에서 세로 스틸/포스터/러프 이미지 수집."""
    folder = Path(conti_folder or "")
    if not folder.is_dir():
        return []
    shots = folder / "shots"
    found: List[str] = []
    patterns = (
        "shot_*_still.jpg",
        "shot_*_poster.jpg",
        "shot_*_rough.jpg",
        "shot_*.jpg",
        "shot_*.png",
    )
    search_dirs = [shots] if shots.is_dir() else [folder]
    for d in search_dirs:
        for pat in patterns:
            for p in sorted(d.glob(pat)):
                if p.is_file() and p.stat().st_size > 2000:
                    s = str(p.resolve())
                    if s not in found:
                        found.append(s)
            if found:
                break
        if found:
            break
    # CONTI 보드라도 없으면 사용
    if not found:
        for name in ("CONTI_BOARD.jpg", "storyboard_grid.jpg"):
            p = folder / name
            if p.is_file() and p.stat().st_size > 2000:
                found.append(str(p.resolve()))
    return found[:8]


def render_storyboard_mp4(
    image_paths: Sequence[str],
    out_path: str,
    *,
    duration_sec: float = 12.0,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
) -> str:
    """이미지 여러 장을 이어 붙인 9:16 mp4 생성."""
    imgs = [p for p in image_paths if p and os.path.isfile(p)]
    if not imgs:
        return ""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    n = len(imgs)
    per = max(1.5, float(duration_sec) / n)

    with tempfile.TemporaryDirectory(prefix="story_vid_") as tmp:
        tmp_p = Path(tmp)
        # 각 프레임을 동일 해상도로 맞춘 뒤 concat
        scaled: List[Path] = []
        for i, src in enumerate(imgs):
            dest = tmp_p / f"f_{i:02d}.jpg"
            cmd = [
                _ffmpeg(),
                "-y",
                "-i",
                src,
                "-vf",
                f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,setsar=1",
                "-q:v",
                "3",
                str(dest),
            ]
            r = subprocess.run(
                cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
            )
            if r.returncode != 0 or not dest.is_file():
                _print(f"스케일 실패 shot{i}: {(r.stderr or '')[-200:]}")
                continue
            scaled.append(dest)
        if not scaled:
            return ""

        list_file = tmp_p / "list.txt"
        lines = []
        for p in scaled:
            # ffmpeg concat demuxer — 경로 escape
            esc = str(p).replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{esc}'")
            lines.append(f"duration {per:.3f}")
        # 마지막 프레임 한 번 더 (concat 규칙)
        last = str(scaled[-1]).replace("\\", "/").replace("'", "'\\''")
        lines.append(f"file '{last}'")
        list_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

        cmd2 = [
            _ffmpeg(),
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-vf",
            f"fps={fps},format=yuv420p",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-t",
            str(max(3.0, duration_sec)),
            str(out),
        ]
        r2 = subprocess.run(
            cmd2, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180
        )
        if r2.returncode != 0:
            _print(f"인코딩 실패: {(r2.stderr or '')[-400:]}")
            return ""
    if out.is_file() and out.stat().st_size > 20_000:
        _print(f"완료 {out.name} ({out.stat().st_size // 1024}KB, {n}샷)")
        return str(out.resolve())
    return ""


def make_video_from_conti(
    conti_folder: str = "",
    *,
    keyword: str = "",
    product: str = "",
    duration_sec: float = 12.0,
    out_path: str = "",
    extra_images: Optional[Sequence[str]] = None,
) -> str:
    """콘티 폴더(또는 추가 이미지)로 로컬 숏폼 mp4 생성."""
    imgs = collect_shot_images(conti_folder)
    for p in extra_images or []:
        if p and os.path.isfile(p) and p not in imgs:
            imgs.append(p)
    if not imgs:
        _print("콘티 이미지 없음 — 로컬 영상 스킵")
        return ""
    if not out_path:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^\w가-힣]+", "_", (keyword or product or "ad")[:24]).strip("_") or "ad"
        out_path = str(OUT_DIR / f"local_{time.strftime('%Y%m%d_%H%M%S')}_{slug}.mp4")
    _print(f"콘티 {len(imgs)}장 → ffmpeg 숏폼 ({duration_sec:.0f}초)")
    return render_storyboard_mp4(imgs, out_path, duration_sec=duration_sec)
