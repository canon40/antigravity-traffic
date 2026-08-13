# -*- coding: utf-8 -*-
"""Colab 무료 SD 영상 브릿지 — 로컬 GPU면 즉시 생성, 없으면 잡 JSON + Colab 안내.

환경:
  COLAB_SD_VIDEO=1     파이프라인에서 사용 (기본 1)
  COLAB_SD_FRAMES=10
  COLAB_SD_STEPS=20
  COLAB_SD_LOCAL=1     로컬 CUDA+diffusers 있으면 즉시 실행
완성 파일은 SHORTS_VIDEO_DIR (D:\\쇼츠영상) 에 둔다.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Dict, Optional

from app.paths import PROJECT_ROOT, shorts_video_dir

ROOT = Path(PROJECT_ROOT)
JOB_DIR = ROOT / "data" / "colab_sd_jobs"
COLAB_SCRIPT = ROOT / "colab" / "generate_video.py"


def _print(msg: str) -> None:
    try:
        print(f"[ColabSD] {msg}", flush=True)
    except Exception:
        pass


def enabled() -> bool:
    return (os.getenv("COLAB_SD_VIDEO") or "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )


def _local_ready() -> bool:
    if (os.getenv("COLAB_SD_LOCAL") or "1").strip().lower() in ("0", "false", "no", "off"):
        return False
    try:
        import torch
        import diffusers  # noqa: F401

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def write_job(
    product: str,
    keyword: str = "",
    *,
    narration: str = "",
    num_frames: int = 10,
) -> Dict[str, Any]:
    """Colab에 붙여 넣을 잡 + 프롬프트 저장."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("colab_generate_video", COLAB_SCRIPT)
    if spec is None or spec.loader is None:
        raise FileNotFoundError(f"missing {COLAB_SCRIPT}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    prompt = mod.build_coating_prompt(product, keyword, narration[:120])

    JOB_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (keyword or product or "job")[:40])
    out_name = f"colab_sd_{safe}_{stamp}.mp4"
    job = {
        "created": stamp,
        "product": product,
        "keyword": keyword,
        "prompt": prompt,
        "num_frames": int(os.getenv("COLAB_SD_FRAMES") or num_frames or 10),
        "steps": int(os.getenv("COLAB_SD_STEPS") or "20"),
        "output_name": out_name,
        "dest_folder": str(shorts_video_dir()),
        "free_tier_only": True,
        "install": '!pip install -q torch diffusers transformers accelerate "imageio[ffmpeg]" safetensors',
        "run_snippet": (
            f"from generate_video import generate_video_frames\n"
            f"generate_video_frames(\n"
            f"    prompt={prompt!r},\n"
            f"    num_frames={int(os.getenv('COLAB_SD_FRAMES') or num_frames or 10)},\n"
            f"    output_video_path={out_name!r},\n"
            f")\n"
            f"# 다운로드 후 → {shorts_video_dir()} 에 복사"
        ),
        "script": str(COLAB_SCRIPT),
        "notebook": str(ROOT / "colab" / "AUTO_BLOG_free_colab_video.ipynb"),
    }
    path = JOB_DIR / f"job_{stamp}_{safe}.json"
    path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    job["job_path"] = str(path)
    _print(f"Colab 잡 저장: {path.name}")
    _print(f"완성 mp4 → {shorts_video_dir()} 로 복사하면 글쓰기에 자동 사용")
    return job


def run_local_sd(
    product: str,
    keyword: str = "",
    *,
    narration: str = "",
    num_frames: int = 10,
) -> str:
    """로컬 CUDA에서 SD 연사→MP4 → 쇼츠 폴더."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("colab_generate_video", COLAB_SCRIPT)
    if spec is None or spec.loader is None:
        return ""
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    prompt = mod.build_coating_prompt(product, keyword, narration[:120])
    dest_dir = shorts_video_dir()
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (keyword or product or "short")[:40])
    out_path = dest_dir / f"colab_sd_{safe}_{stamp}.mp4"
    frames = int(os.getenv("COLAB_SD_FRAMES") or num_frames or 10)
    steps = int(os.getenv("COLAB_SD_STEPS") or "20")
    _print(f"로컬 GPU SD 생성 → {out_path.name}")
    result = mod.generate_video_frames(
        prompt,
        num_frames=frames,
        output_video_path=str(out_path),
        steps=steps,
    )
    return result if result and Path(result).is_file() else ""


def make_video(
    product: str,
    keyword: str = "",
    *,
    narration: str = "",
    num_frames: int = 10,
    on_status=None,
) -> Dict[str, Any]:
    """파이프라인용 진입점. 로컬 GPU 우선, 없으면 Colab 잡만 남김."""

    def _st(m: str) -> None:
        _print(m)
        if on_status:
            try:
                on_status(m)
            except Exception:
                pass

    if not enabled():
        return {"ok": False, "skipped": True, "error": "COLAB_SD_VIDEO=0"}

    out: Dict[str, Any] = {"ok": False, "backend": "colab_sd_free", "video": "", "job": None}

    if _local_ready():
        try:
            _st("Colab-SD(로컬 CUDA) 연사 생성…")
            video = run_local_sd(product, keyword, narration=narration, num_frames=num_frames)
            if video and Path(video).stat().st_size > 20_000:
                out["ok"] = True
                out["video"] = video
                out["mode"] = "local_cuda"
                _st(f"Colab-SD 로컬 완료: {Path(video).name}")
                return out
        except Exception as e:
            _st(f"로컬 SD 실패 → Colab 잡으로 전환: {e}")

    job = write_job(product, keyword, narration=narration, num_frames=num_frames)
    out["job"] = job
    out["mode"] = "colab_job"
    out["message"] = (
        "무료 Colab에서 colab/generate_video.py 실행 후 "
        f"mp4를 {shorts_video_dir()} 에 넣으세요."
    )
    _st(out["message"])
    return out


def ingest_downloaded(mp4_path: str | Path) -> str:
    """Colab에서 받은 mp4를 쇼츠 폴더로 복사."""
    src = Path(mp4_path)
    if not src.is_file():
        return ""
    dest = shorts_video_dir() / src.name
    if src.resolve() != dest.resolve():
        shutil.copy2(str(src), str(dest))
    return str(dest)


if __name__ == "__main__":
    import argparse
    import json

    p = argparse.ArgumentParser(description="무료 Colab SD 잡/로컬 생성")
    p.add_argument("--product", default="듀라코트 리빙코트")
    p.add_argument("--keyword", default="욕실 타일 수전 세면대 물때")
    p.add_argument("--run-local", action="store_true", help="로컬 CUDA면 즉시 생성")
    args = p.parse_args()
    if args.run_local and _local_ready():
        path = run_local_sd(args.product, args.keyword)
        print(json.dumps({"ok": bool(path), "video": path}, ensure_ascii=False, indent=2))
    else:
        job = write_job(args.product, args.keyword)
        print(json.dumps(job, ensure_ascii=False, indent=2))
