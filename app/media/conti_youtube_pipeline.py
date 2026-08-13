# -*- coding: utf-8 -*-
"""콘티 → 동영상 → YouTube 업로드 → 글쓰기 URL 환류 파이프라인.

영상 저장·업로드 소스는 SHORTS_VIDEO_DIR (기본 D:\\쇼츠영상).
폴더에 mp4가 있으면 그걸 우선 올리고, 없으면 생성 후 같은 폴더에 저장한다.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from app.paths import PROJECT_ROOT, shorts_video_dir

ROOT = Path(PROJECT_ROOT)


def _print(msg: str) -> None:
    try:
        print(f"[콘티→YT] {msg}", flush=True)
    except Exception:
        pass


def _vid_dir() -> Path:
    d = shorts_video_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d


def run_conti_to_youtube(
    keyword: str,
    product: str = "",
    *,
    duration_sec: int = 15,
    aspect: str = "9:16",
    use_ai_stills: bool = True,
    upload: bool = True,
    try_motion: bool = True,
    studio_browser: Optional[bool] = None,
    on_status=None,
) -> Dict[str, Any]:
    """
    1) 쇼츠 폴더 기존 mp4 우선 (SHORTS_PREFER_EXISTING=1 기본)
    2) 없으면 콘티 → 영상 생성 → D:\\쇼츠영상 저장
    3) YouTube 업로드
    4) URL 환류
    """

    def _st(m: str):
        _print(m)
        if on_status:
            try:
                on_status(m)
            except Exception:
                pass

    keyword = (keyword or "").strip() or "리빙코트 셀프코팅"
    product = (product or "듀라코트 리빙코트").strip()
    out: Dict[str, Any] = {
        "ok": False,
        "keyword": keyword,
        "product": product,
        "title": f"{product} {keyword}",
        "conti_folder": "",
        "video": "",
        "youtube_url": "",
        "backend": "",
        "shorts_dir": str(_vid_dir()),
    }
    video = ""
    backend = ""
    narration = f"{product} {keyword} 실사용 가이드"
    pkg = None

    prefer_existing = (os.getenv("SHORTS_PREFER_EXISTING") or "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )
    if prefer_existing:
        try:
            from app.media.shorts_folder import pick_for_upload

            picked = pick_for_upload(prefer_unuploaded=True)
            if picked and picked.is_file():
                video = str(picked)
                backend = "shorts_folder"
                out["title"] = f"{product} {keyword}"
                _st(f"① 쇼츠 폴더 기존 영상: {picked.name} ({_vid_dir()})")
        except Exception as e:
            _st(f"쇼츠 폴더 조회 스킵: {e}")

    if not video:
        # ── 1) 콘티 ─────────────────────────────────────────
        _st(f"① 콘티 생성: {keyword}")
        try:
            from app.ad_video_studio import create_ad_video_package

            pkg = create_ad_video_package(
                keyword,
                product,
                duration_sec=duration_sec,
                aspect=aspect,
                use_ai_stills=use_ai_stills,
            )
            out["conti_folder"] = pkg.folder or ""
            out["title"] = getattr(pkg, "title", "") or keyword
            out["conti_pkg"] = pkg
            _st(f"콘티 저장: {pkg.folder}")
        except Exception as e:
            out["error"] = f"콘티 실패: {e}"
            _st(out["error"])
            return out

        narration_bits = []
        try:
            for s in getattr(pkg, "shots", []) or []:
                n = getattr(s, "narration", "") or ""
                if n:
                    narration_bits.append(n)
        except Exception:
            pass
        narration = " ".join(narration_bits)[:400] or f"{product} {keyword} 실사용 가이드"

        # ── 2) 영상 생성 → 쇼츠 폴더 ─────────────────────────
        out_dir = _vid_dir()
        try:
            from app.higgsfield_media import account_ready, generate_image_file, generate_video_file

            if account_ready():
                _st("② Higgsfield 영상 생성 → 쇼츠 폴더")
                stamp = time.strftime("%Y%m%d_%H%M%S")
                img_path = out_dir / f"conti_cover_{stamp}.jpg"
                vid_path = out_dir / f"conti_yt_{stamp}.mp4"
                cover = (
                    generate_image_file(
                        product,
                        keyword,
                        str(img_path),
                        title=out.get("title") or keyword,
                        content=narration,
                        step=0,
                    )
                    or ""
                )
                start_img = cover
                try:
                    shots_dir = Path(pkg.folder) / "shots"
                    if shots_dir.is_dir():
                        stills = sorted(shots_dir.glob("shot_*_still.jpg"))
                        if stills:
                            start_img = str(stills[0])
                except Exception:
                    pass
                video = (
                    generate_video_file(
                        product,
                        keyword,
                        str(vid_path),
                        title=out.get("title") or keyword,
                        content=narration,
                        start_image=start_img or "",
                        narration=narration,
                        force=True,
                    )
                    or ""
                )
                if video and Path(video).is_file() and Path(video).stat().st_size > 80_000:
                    backend = "higgsfield"
                    _st(f"영상 OK: {Path(video).name}")
                else:
                    video = ""
                    raise RuntimeError("Higgsfield 영상 파일 없거나 너무 작음")
            else:
                raise RuntimeError("Higgsfield 미인증")
        except Exception as e:
            _st(f"Higgsfield 스킵: {e}")
            if try_motion:
                try:
                    from app.motion_video_bridge import export_ad_package_to_motion, run_motion_pipeline

                    _st("② 모션 파이프라인 폴백 (TTS→Remotion)")
                    motion = export_ad_package_to_motion(package=pkg)
                    folder = motion.get("folder") or ""
                    if folder:
                        res = run_motion_pipeline(folder)
                        mp4 = res.get("output_mp4") or ""
                        if mp4 and Path(mp4).is_file() and Path(mp4).stat().st_size > 80_000:
                            video = mp4
                            backend = "motion_remotion"
                            _st(f"모션 영상 OK: {Path(mp4).name}")
                        else:
                            _st(f"모션 렌더 미완: {res.get('hint') or res.get('error') or res.get('skipped')}")
                except Exception as e2:
                    _st(f"모션 폴백 실패: {e2}")

        # 무료 Colab SD (로컬 CUDA 있으면 즉시, 없으면 잡 JSON)
        if not video:
            try:
                from app.media.colab_sd_video import make_video as colab_sd_make

                _st("② 무료 Colab SD 연사→MP4 (유료 GPU 불필요)")
                sd = colab_sd_make(
                    product,
                    keyword,
                    narration=narration,
                    num_frames=int(os.getenv("COLAB_SD_FRAMES") or "10"),
                    on_status=_st,
                )
                if sd.get("ok") and sd.get("video") and Path(sd["video"]).is_file():
                    video = sd["video"]
                    backend = "colab_sd_free"
                    _st(f"Colab-SD OK: {Path(video).name}")
                elif sd.get("job"):
                    out["colab_sd_job"] = sd.get("job")
            except Exception as e_sd:
                _st(f"Colab-SD 스킵: {e_sd}")

        if not video:
            try:
                from app.media.local_storyboard_video import make_video_from_conti

                _st("② 로컬 폴백: 콘티 이미지 → ffmpeg 숏폼 → 쇼츠 폴더")
                stamp = time.strftime("%Y%m%d_%H%M%S")
                local = make_video_from_conti(
                    out.get("conti_folder") or getattr(pkg, "folder", "") or "",
                    keyword=keyword,
                    product=product,
                    duration_sec=12,
                    out_path=str(out_dir / f"local_conti_{stamp}.mp4"),
                )
                if local and Path(local).is_file() and Path(local).stat().st_size > 20_000:
                    video = local
                    backend = "local_ffmpeg"
                    _st(f"로컬 영상 OK: {Path(local).name}")
            except Exception as e3:
                _st(f"로컬 영상 폴백 실패: {e3}")

    # 생성물이 쇼츠 폴더 밖이면 복사
    if video:
        try:
            from app.media.shorts_folder import ensure_in_shorts

            parked = ensure_in_shorts(video)
            if parked:
                video = parked
                _st(f"쇼츠 폴더 보관: {Path(video).name}")
        except Exception as e:
            _st(f"쇼츠 폴더 복사 스킵: {e}")

    out["video"] = video
    out["backend"] = backend
    if not video:
        out["error"] = (
            f"영상 없음 — `{_vid_dir()}` 에 mp4를 넣거나, "
            "무료 Colab(`colab/generate_video.py`) / Higgsfield / 콘티 ffmpeg 후 다시 시도하세요."
        )
        _st(out["error"])
        out["ok"] = False
        return out

    # ── 3) YouTube 업로드 ───────────────────────────────
    yt_url = ""
    skip_studio = studio_browser is False or (
        studio_browser is not True
        and (os.getenv("YOUTUBE_SKIP_STUDIO") or "1").strip().lower()
        in ("1", "true", "yes", "on")
    )
    if upload:
        _st("③ YouTube 업로드" + (" (Studio 생략)" if skip_studio else "") + f" ← {Path(video).name}")
        try:
            from app.social_publishers import upload_youtube_short, upload_youtube_browser

            title = (out.get("title") or f"{product} {keyword}")[:90]
            desc = (
                f"{narration}\n\n"
                f"키워드: {keyword}\n제품: {product}\n"
                f"#Shorts #코팅 #셀프코팅"
            )
            yt = upload_youtube_short(
                video,
                title=title,
                description=desc,
                tags=[keyword, product, "Shorts", "코팅"],
                on_status=_st,
            )
            if not yt.get("ok") and not skip_studio:
                _st("API 실패 → Studio 브라우저 업로드 시도")
                yt = upload_youtube_browser(
                    video, title=title, description=desc, on_status=_st
                )
            elif not yt.get("ok"):
                _st("API 실패 — Studio 생략, 기존 YouTube URL 환류")
                yt = {"ok": False, "skipped": True}
            from app.media.youtube_url_store import normalize_yt

            raw_url = (yt.get("url") or "").strip() if yt.get("ok") else ""
            yt_url = normalize_yt(raw_url)
            out["youtube_upload"] = yt
            if yt_url:
                _st(f"업로드 완료: {yt_url}")
                try:
                    from app.media.shorts_folder import mark_uploaded

                    mark_uploaded(video, youtube_url=yt_url)
                except Exception:
                    pass
            else:
                msg = yt.get("error") or yt.get("message") or "YouTube 로그인/업로드 미완"
                _st(f"업로드 미확인: {msg}")
        except Exception as e:
            out["upload_error"] = str(e)
            _st(f"업로드 예외: {e}")

    # ── 4) URL 환류 ─────────────────────────────────────
    if not yt_url:
        try:
            from app.media.youtube_url_store import get_latest_youtube_url, normalize_yt

            yt_url = normalize_yt(get_latest_youtube_url(product, keyword) or "")
            if yt_url:
                _st(f"기존 YouTube URL 환류: {yt_url}")
        except Exception:
            pass
    if yt_url:
        try:
            from app.media.youtube_url_store import register_youtube_url

            yt_url = register_youtube_url(
                yt_url,
                video_path=video,
                product=product,
                keyword=keyword,
                title=out.get("title") or "",
                source=backend or "pipeline",
            )
        except Exception as e:
            _st(f"URL 저장 실패: {e}")
    out["youtube_url"] = yt_url
    out["ok"] = bool(video) and (bool(yt_url) if upload else True)

    try:
        pkg_dir = ROOT / "data" / "conti_youtube_packages"
        pkg_dir.mkdir(parents=True, exist_ok=True)
        path = pkg_dir / f"{time.strftime('%Y%m%d_%H%M%S')}_{keyword[:20].replace(' ', '_')}.json"
        dump = {k: v for k, v in out.items() if k != "conti_pkg"}
        path.write_text(json.dumps(dump, ensure_ascii=False, indent=2), encoding="utf-8")
        out["package_path"] = str(path)
    except Exception:
        pass

    _st(f"완료 ok={out['ok']} video={bool(video)} youtube={yt_url or '-'} dir={_vid_dir()}")
    return out
