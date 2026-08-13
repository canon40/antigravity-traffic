# -*- coding: utf-8 -*-
"""블로그 + 동영상 병렬 오케스트레이션 (프로세스 분리).

같은 GUI 스레드에서 동시 실행은 _guard_busy 로 막히므로
영상은 별도 프로세스, 블로그는 GUI/발행 프로세스로 분리한다.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "blog_video_parallel.json"


def _py() -> str:
    return sys.executable or "python"


def _flags() -> int:
    if os.name == "nt":
        return getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
    return 0


def start_video_shorts(skip_upload: bool = True) -> dict:
    """숏폼 생성만 (소셜 업로드 없음) — 네이버 login2와 브라우저 충돌 최소화."""
    code = (
        "from app.daily_social_ad import run_daily_social_ad; "
        "import json; "
        f"r=run_daily_social_ad(force=False, skip_upload={skip_upload!r}, fill=True); "
        "print(json.dumps(r if isinstance(r, dict) else {'ok': bool(r)}, "
        "ensure_ascii=False, indent=2, default=str))"
    )
    log = ROOT / "data" / "_parallel_video_shorts.log"
    with open(log, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(
            [_py(), "-u", "-c", code],
            cwd=str(ROOT),
            stdout=lf,
            stderr=subprocess.STDOUT,
            creationflags=_flags() if False else 0,  # 로그 파일로 — 콘솔은 bat에서
        )
    return {"pid": proc.pid, "log": str(log), "kind": "shorts_generate_only"}


def start_video_conti(
    keyword: str = "셀프 유리막 코팅 발수",
    product: str = "퍼마코트 자동차 전문 유리막 코팅제",
    duration: int = 15,
    aspect: str = "9:16",
) -> dict:
    code = (
        "from app.ad_video_studio import create_ad_video_package; "
        f"pkg=create_ad_video_package({keyword!r}, {product!r}, {duration}, {aspect!r}, use_ai_stills=False); "
        "print(pkg.folder)"
    )
    log = ROOT / "data" / "_parallel_video_conti.log"
    with open(log, "w", encoding="utf-8") as lf:
        proc = subprocess.Popen(
            [_py(), "-u", "-c", code],
            cwd=str(ROOT),
            stdout=lf,
            stderr=subprocess.STDOUT,
        )
    return {"pid": proc.pid, "log": str(log), "kind": "conti"}


def start_video_box_gui() -> dict:
    bat = ROOT / "run_video_box.bat"
    if not bat.is_file():
        bat = ROOT / "video_box" / "run.bat"
    proc = subprocess.Popen(
        ["cmd", "/c", str(bat)],
        cwd=str(ROOT),
        creationflags=_flags(),
    )
    return {"pid": proc.pid, "kind": "video_box_gui", "bat": str(bat)}


def ensure_blog_gui() -> dict:
    """메인 블로그 GUI — 이미 떠 있으면 pid만 보고, 없으면 실행."""
    try:
        import psutil  # type: ignore

        for p in psutil.process_iter(["pid", "cmdline"]):
            cmd = " ".join(p.info.get("cmdline") or [])
            if "autoblog_gui.py" in cmd:
                return {"pid": p.info["pid"], "kind": "blog_gui", "already": True}
    except Exception:
        pass
    # fallback: wmic-less — always start; duplicate GUIs are common but ok for user
    proc = subprocess.Popen(
        [_py(), "-u", "apps/autoblog_gui.py"],
        cwd=str(ROOT),
        creationflags=_flags(),
    )
    return {"pid": proc.pid, "kind": "blog_gui", "already": False}


def snapshot() -> dict:
    posts = ROOT / "archive" / "posts"
    ads = ROOT / "ad_videos"
    social = ROOT / "data" / "social_ads"
    return {
        "posts": len(list(posts.glob("*"))) if posts.is_dir() else 0,
        "ad_video_pkgs": len([p for p in ads.iterdir() if p.is_dir()]) if ads.is_dir() else 0,
        "social_ads_dir": social.is_dir(),
        "at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }


def launch_parallel(
    *,
    conti: bool = True,
    shorts: bool = True,
    video_box: bool = True,
    blog_gui: bool = True,
) -> dict:
    """블로그 GUI + 동영상(콘티/숏폼/박스) 병렬 기동."""
    os.environ.setdefault("HIGGSFIELD_BLOG_VIDEO", "0")  # 발행 중 끼워넣기 금지
    os.environ.setdefault("SELENIUM_FALLBACK", "0")
    jobs: list[dict] = []
    if blog_gui:
        jobs.append(ensure_blog_gui())
    if video_box:
        jobs.append(start_video_box_gui())
    if conti:
        jobs.append(start_video_conti())
    if shorts:
        jobs.append(start_video_shorts(skip_upload=True))
    result = {
        "ok": True,
        "mode": "parallel_blog_video",
        "jobs": jobs,
        "snapshot": snapshot(),
        "hint_ko": (
            "블로그 GUI에서 「일일 배치 발행」또는 보관함 「글쓰기 시작」. "
            "동영상은 별도 프로세스(콘티/숏폼/박스)에서 진행 중."
        ),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or sys.argv[1:])
    if "status" in argv:
        print(json.dumps({"snapshot": snapshot(), "last": json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else None}, ensure_ascii=False, indent=2))
        return 0
    launch_parallel(
        conti="no-conti" not in argv,
        shorts="no-shorts" not in argv,
        video_box="no-box" not in argv,
        blog_gui="no-gui" not in argv,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
