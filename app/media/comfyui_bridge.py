# -*- coding: utf-8 -*-
"""ComfyUI 브릿지 — Deno RTX 2-pass 업스케일 + Seedance 프롬프트 자동 생성.

Deno 영상(RTX Super Upscaler + Video Compare) + 제공 워크플로(_ref_comfyui)를
AUTO BLOG 동영상 박스에서 원클릭 실행한다.

CLI:
  python -m app.comfyui_bridge status
  python -m app.comfyui_bridge install
  python -m app.comfyui_bridge upscale path.mp4 [--ratio 9:16] [--batch 16]
  python -m app.comfyui_bridge prompt "식탁 상판 세라믹코팅제"
  python -m app.comfyui_bridge open-workflow rtx
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
REF = ROOT / "_ref_comfyui"
OUT_DIR = ROOT / "generated_videos" / "rtx_upscale"
PROMPT_DIR = ROOT / "ad_videos" / "seedance_prompts"

DENO_GIT = "https://github.com/Deno2026/comfyui-deno-custom-nodes.git"
VHS_GIT = "https://github.com/Kosinkadink/ComfyUI-VideoHelperSuite.git"
RTX_ZIP = (
    "https://github.com/Deno2026/comfyui-deno-custom-nodes/raw/refs/heads/main/"
    "tools/install_rtx_vfx_bat.zip"
)
TUTORIAL = "https://youtu.be/1KgDAXLi4ws"

_CANDIDATE_ROOTS = (
    os.getenv("COMFYUI_ROOT") or "",
    r"D:\ComfyUI-Easy-Install\ComfyUI-Easy-Install\ComfyUI",
    r"D:\ComfyUI-Easy-Install\ComfyUI",
    r"D:\ComfyUI",
    r"C:\ComfyUI",
    str(Path.home() / "ComfyUI"),
    str(Path.home() / "Documents" / "ComfyUI"),
    r"C:\Users\hymin\pinokio\api\comfyui.git\app",
)


def _print(msg: str) -> None:
    try:
        print(f"[ComfyUI] {msg}", flush=True)
    except Exception:
        pass


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default or "").strip()


def _env_bool(name: str, default: bool = False) -> bool:
    raw = _env(name, "1" if default else "0").lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "y", "on")


def comfy_url() -> str:
    return (_env("COMFYUI_URL") or "http://127.0.0.1:8188").rstrip("/")


def find_comfy_root() -> str:
    env = _env("COMFYUI_ROOT")
    if env and Path(env, "main.py").is_file():
        return str(Path(env).resolve())
    for c in _CANDIDATE_ROOTS:
        p = Path(c)
        if p.is_file() and p.name == "main.py":
            return str(p.parent.resolve())
        if (p / "main.py").is_file():
            return str(p.resolve())
        if (p / "ComfyUI" / "main.py").is_file():
            return str((p / "ComfyUI").resolve())
    return ""


def find_comfy_python(comfy_root: str = "") -> str:
    env = _env("COMFYUI_PYTHON")
    if env and Path(env).is_file():
        return env
    root = Path(comfy_root or find_comfy_root() or ".")
    for rel in (
        "../python_embeded/python.exe",
        "../../python_embeded/python.exe",
        "venv/Scripts/python.exe",
        ".venv/Scripts/python.exe",
        "python_embeded/python.exe",
    ):
        p = (root / rel).resolve()
        if p.is_file():
            return str(p)
    return shutil.which("python") or sys.executable


def find_start_bat(comfy_root: str = "") -> str:
    root = Path(comfy_root or find_comfy_root() or ".")
    for rel in (
        "../run_nvidia_gpu.bat",
        "../../run_nvidia_gpu.bat",
        "../run_nvidia_gpu_fast_fp16.bat",
        "run_nvidia_gpu.bat",
        "../run_cpu.bat",
    ):
        p = (root / rel).resolve()
        if p.is_file():
            return str(p)
    return ""


def ping(timeout: float = 2.5) -> bool:
    try:
        import requests

        r = requests.get(f"{comfy_url()}/system_stats", timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def _custom_nodes_dir(comfy_root: str = "") -> Path:
    return Path(comfy_root or find_comfy_root() or ".") / "custom_nodes"


def _find_deno_dir(comfy_root: str = "") -> Optional[Path]:
    if not comfy_root:
        return None
    cn = _custom_nodes_dir(comfy_root)
    for name in ("deno-custom-nodes", "Deno_Custom_Nodes", "comfyui-deno-custom-nodes"):
        p = cn / name
        if p.is_dir():
            return p
    return None


def diagnose() -> Dict[str, Any]:
    root = find_comfy_root()
    deno = _find_deno_dir(root)
    vhs: Optional[Path] = None
    if root:
        cn = _custom_nodes_dir(root)
        for name in ("ComfyUI-VideoHelperSuite", "comfyui-videohelpersuite"):
            if (cn / name).is_dir():
                vhs = cn / name
                break
    tools = (deno / "tools") if deno else Path()
    bat = ""
    if deno and tools.is_dir():
        for p in tools.rglob("install_rtx_vfx.bat"):
            bat = str(p)
            break
        if not bat:
            for p in tools.rglob("inst_RTX_VFX.bat"):
                bat = str(p)
                break
    return {
        "comfy_root": root,
        "comfy_python": find_comfy_python(root) if root else "",
        "start_bat": find_start_bat(root) if root else "",
        "url": comfy_url(),
        "online": ping(),
        "deno_nodes": str(deno) if isinstance(deno, Path) and deno.is_dir() and deno.name not in (".", "") else "",
        "vhs_nodes": str(vhs) if isinstance(vhs, Path) and vhs.is_dir() and vhs.name not in (".", "") else "",
        "rtx_vfx_bat": bat,
        "workflows": str(REF) if REF.is_dir() else "",
        "tutorial": TUTORIAL,
        "upscale_default": {
            "first_pass": "Deblur",
            "first_quality": "Ultra",
            "upscale_pass": "High Bitrate",
            "upscale_quality": "High",
            "note": "AI 영상은 De-noise 비추천 (흐려짐)",
        },
    }


def _git_clone(url: str, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_dir() and any(dest.iterdir()):
        try:
            subprocess.run(
                ["git", "-C", str(dest), "pull", "--ff-only"],
                check=False,
                timeout=120,
                capture_output=True,
            )
            return True
        except Exception:
            return True
    try:
        r = subprocess.run(
            ["git", "clone", "--depth", "1", url, str(dest)],
            timeout=180,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if r.returncode == 0:
            return True
        _print(f"git clone 실패: {(r.stderr or r.stdout or '')[:240]}")
        return False
    except Exception as e:
        _print(f"git clone 예외: {e}")
        return False


def install_nodes(*, install_rtx_vfx: bool = True) -> Dict[str, Any]:
    """Deno + VHS 커스텀 노드 설치. ComfyUI는 꺼 둔 뒤 RTX VFX BAT 실행."""
    info = diagnose()
    root = info.get("comfy_root") or ""
    applied: List[str] = []
    if not root:
        return {
            "ok": False,
            "error": "ComfyUI 경로를 못 찾음. .env COMFYUI_ROOT=...\\ComfyUI 로 지정",
            "diagnose": info,
        }
    if ping():
        _print("ComfyUI가 켜져 있음 — RTX VFX BAT는 종료 후 실행하는 편이 안전")
    cn = _custom_nodes_dir(root)
    cn.mkdir(parents=True, exist_ok=True)
    deno_dest = cn / "deno-custom-nodes"
    vhs_dest = cn / "ComfyUI-VideoHelperSuite"
    if _git_clone(DENO_GIT, deno_dest):
        applied.append("git:deno-custom-nodes")
    if _git_clone(VHS_GIT, vhs_dest):
        applied.append("git:VideoHelperSuite")

    bat_path = ""
    tools = deno_dest / "tools"
    tools.mkdir(parents=True, exist_ok=True)
    try:
        import urllib.request
        import zipfile

        zpath = tools / "install_rtx_vfx_bat.zip"
        urllib.request.urlretrieve(RTX_ZIP, zpath)
        applied.append("download:install_rtx_vfx_bat.zip")
        with zipfile.ZipFile(zpath, "r") as zf:
            zf.extractall(tools)
        applied.append("extract:rtx_vfx_bat")
    except Exception as e:
        _print(f"RTX VFX zip 다운로드 스킵: {e}")

    for p in tools.rglob("install_rtx_vfx.bat"):
        bat_path = str(p)
        break
    if not bat_path:
        for p in tools.rglob("inst_RTX_VFX.bat"):
            bat_path = str(p)
            break

    if install_rtx_vfx and bat_path and Path(bat_path).is_file():
        py = find_comfy_python(root)
        env = os.environ.copy()
        if py:
            env["COMFYUI_PYTHON"] = py
        _print(f"RTX VFX 설치 BAT 실행: {bat_path}")
        try:
            proc = subprocess.run(
                ["cmd", "/c", f'echo Y| "{bat_path}"'],
                cwd=str(Path(bat_path).parent),
                timeout=600,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
            )
            log = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip()[-800:]
            applied.append(f"rtx_vfx_bat:rc={proc.returncode}")
            info["rtx_vfx_log"] = log
        except Exception as e:
            applied.append(f"rtx_vfx_bat_error:{e}")
    elif install_rtx_vfx:
        applied.append("rtx_vfx_bat:missing — Manager에서 Deno Custom Nodes 설치 후 tools/BAT 실행")

    info2 = diagnose()
    info2["applied"] = applied
    info2["ok"] = bool(info2.get("deno_nodes"))
    return info2


def start_comfyui() -> Dict[str, Any]:
    if ping():
        return {"ok": True, "already": True, "url": comfy_url()}
    root = find_comfy_root()
    bat = find_start_bat(root)
    if bat:
        subprocess.Popen(
            ["cmd", "/c", bat],
            cwd=str(Path(bat).parent),
            creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0,
        )
        for _ in range(60):
            time.sleep(2)
            if ping():
                return {"ok": True, "started": bat, "url": comfy_url()}
        return {"ok": False, "started": bat, "error": "8188 대기 시간 초과 — ComfyUI 창 확인"}
    if root:
        py = find_comfy_python(root)
        subprocess.Popen(
            [py, "-u", str(Path(root) / "main.py"), "--listen", "127.0.0.1", "--port", "8188"],
            cwd=root,
            creationflags=subprocess.CREATE_NEW_CONSOLE if os.name == "nt" else 0,
        )
        for _ in range(60):
            time.sleep(2)
            if ping():
                return {"ok": True, "started": "main.py", "url": comfy_url()}
    return {"ok": False, "error": "ComfyUI 시작 스크립트를 찾지 못함"}


def build_rtx_prompt(
    video_name: str,
    *,
    first_pass: str = "Deblur",
    first_quality: str = "Ultra",
    upscale_pass: str = "High Bitrate",
    upscale_quality: str = "High",
    scale: float = 2.0,
    ratio: str = "9:16",
    frames_per_batch: int = 16,
    filename_prefix: str = "RTX",
    low_ram: bool = True,
) -> Dict[str, Any]:
    """DenoRTXVFXVideoFinisher 2-pass (AI 영상: Deblur Ultra + High Bitrate High)."""
    shorts = str(ratio).strip() in ("9:16", "9/16", "portrait")
    w, h = (1080, 1920) if shorts else (3840, 2160)
    ratio_preset = "9:16" if shorts else "16:9"
    load_in: Dict[str, Any] = {
        "video": video_name,
        "force_rate": 0,
        "custom_width": 0,
        "custom_height": 0,
        "frame_load_cap": 0,
        "skip_first_frames": 0,
        "select_every_nth": 1,
        "format": "AnimateDiff",
    }
    finish_in: Dict[str, Any] = {
        "images": ["2", 0],
        "first_pass": first_pass or "Deblur",
        "first_quality": first_quality or "Ultra",
        "upscale_pass": upscale_pass or "High Bitrate",
        "upscale_quality": upscale_quality or "High",
        "resize_type": "Scale",
        "scale": float(scale or 2),
        "megapixels": 4.0,
        "width": w,
        "height": h,
        "divisible_by": "32",
        "ratio_preset": ratio_preset,
        "resize_method": "Center Crop (Fill)",
    }
    combine_in: Dict[str, Any] = {
        "images": ["3", 0],
        "audio": ["2", 2],
        "frame_rate": ["28", 0],
        "loop_count": 0,
        "filename_prefix": filename_prefix or "RTX",
        "format": "video/h264-mp4",
        "pingpong": False,
        "save_output": True,
        "pix_fmt": "yuv420p",
        "crf": 15,
        "save_metadata": False,
        "trim_to_audio": False,
    }
    prompt: Dict[str, Any] = {
        "2": {"class_type": "VHS_LoadVideo", "inputs": load_in},
        "28": {"class_type": "VHS_VideoInfoSource", "inputs": {"video_info": ["2", 3]}},
        "3": {"class_type": "DenoRTXVFXVideoFinisher", "inputs": finish_in},
        "5": {"class_type": "VHS_VideoCombine", "inputs": combine_in},
    }
    if low_ram:
        prompt["19"] = {
            "class_type": "VHS_BatchManager",
            "inputs": {"frames_per_batch": max(8, int(frames_per_batch or 16))},
        }
        prompt["2"]["inputs"]["meta_batch"] = ["19", 0]
        prompt["5"]["inputs"]["meta_batch"] = ["19", 0]
    return prompt


def _copy_input_video(src: str, comfy_root: str) -> str:
    src_p = Path(src).resolve()
    if not src_p.is_file():
        raise FileNotFoundError(src)
    inp = Path(comfy_root) / "input"
    inp.mkdir(parents=True, exist_ok=True)
    name = f"ab_{uuid.uuid4().hex[:8]}_{src_p.name}"
    dest = inp / name
    shutil.copy2(src_p, dest)
    return dest.name


def _history_outputs(hist: dict) -> List[str]:
    out: List[str] = []
    block = hist.get("outputs") or {}
    if not isinstance(block, dict):
        return out
    for node in block.values():
        if not isinstance(node, dict):
            continue
        for key in ("gifs", "videos", "images", "filenames"):
            items = node.get(key) or []
            if isinstance(items, dict):
                items = [items]
            for it in items:
                if isinstance(it, str) and it.lower().endswith((".mp4", ".webm", ".mov")):
                    out.append(it)
                elif isinstance(it, dict):
                    fn = it.get("filename") or it.get("name") or ""
                    sub = it.get("subfolder") or ""
                    typ = it.get("type") or "output"
                    if fn:
                        out.append(json.dumps({"filename": fn, "subfolder": sub, "type": typ}))
    return out


def _download_view(meta: dict, dest: Path) -> str:
    import requests

    q = {
        "filename": meta.get("filename"),
        "subfolder": meta.get("subfolder") or "",
        "type": meta.get("type") or "output",
    }
    r = requests.get(f"{comfy_url()}/view", params=q, timeout=120)
    r.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(r.content)
    return str(dest.resolve())


def _latest_output_mp4(comfy_root: str, prefix: str = "RTX") -> str:
    out = Path(comfy_root) / "output"
    if not out.is_dir():
        return ""
    cands = sorted(out.glob(f"{prefix}*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not cands:
        cands = sorted(out.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    return str(cands[0]) if cands else ""


def upscale_video(
    video_path: str,
    *,
    ratio: str = "",
    scale: float = 2.0,
    frames_per_batch: int = 16,
    wait: bool = True,
    timeout_sec: Optional[int] = None,
    start_if_needed: bool = True,
) -> str:
    """로컬 mp4 → Deno RTX 2-pass (Deblur Ultra). 결과를 generated_videos/rtx_upscale 에 복사."""
    src = Path(video_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(str(src))
    info = diagnose()
    root = info.get("comfy_root") or ""
    if not root:
        raise RuntimeError("COMFYUI_ROOT 없음 — ComfyUI 설치 경로를 .env에 넣으세요")
    if not info.get("deno_nodes"):
        _print("Deno 노드 없음 → 자동 설치 시도")
        install_nodes(install_rtx_vfx=False)
        info = diagnose()
        if not info.get("deno_nodes"):
            raise RuntimeError("deno-custom-nodes 설치 실패 — video_box에서 ComfyUI Deno 설치 실행")
    if not ping():
        if start_if_needed:
            st = start_comfyui()
            if not st.get("ok"):
                raise RuntimeError(st.get("error") or "ComfyUI를 먼저 실행하세요 (8188)")
        else:
            raise RuntimeError("ComfyUI가 꺼져 있음 (http://127.0.0.1:8188)")

    ratio = (ratio or _env("COMFYUI_RATIO") or "9:16").strip()
    try:
        timeout_sec = int(timeout_sec or _env("COMFYUI_TIMEOUT") or "1200")
    except Exception:
        timeout_sec = 1200
    try:
        frames_per_batch = int(_env("COMFYUI_BATCH") or frames_per_batch or 16)
    except Exception:
        frames_per_batch = 16

    import requests

    vid_name = _copy_input_video(str(src), root)
    prefix = f"RTX_{src.stem[:20]}"
    prompt = build_rtx_prompt(
        vid_name,
        scale=scale,
        ratio=ratio,
        frames_per_batch=frames_per_batch,
        filename_prefix=prefix,
        low_ram=_env_bool("COMFYUI_LOW_RAM", True),
    )
    client_id = uuid.uuid4().hex
    r = requests.post(
        f"{comfy_url()}/prompt",
        json={"prompt": prompt, "client_id": client_id},
        timeout=60,
    )
    r.raise_for_status()
    body = r.json() if r.content else {}
    pid = str(body.get("prompt_id") or "")
    if not pid:
        err = body.get("error") or body
        raise RuntimeError(f"ComfyUI prompt 거부: {err}")
    _print(f"RTX 업스케일 큐: {pid} ← {src.name} ({ratio}, batch={frames_per_batch})")
    if not wait:
        return pid

    t0 = time.time()
    last = ""
    while time.time() - t0 < timeout_sec:
        h = requests.get(f"{comfy_url()}/history/{pid}", timeout=30)
        hist = (h.json() or {}).get(pid) or {}
        if hist.get("status", {}).get("completed") or hist.get("outputs"):
            last = json.dumps(hist.get("outputs") or {})[:200]
            break
        st = hist.get("status") or {}
        if str(st.get("status_str") or "").lower() in ("error", "failed"):
            raise RuntimeError(f"ComfyUI 실패: {st}")
        time.sleep(3)
    else:
        raise TimeoutError(f"RTX 업스케일 {timeout_sec}s 초과 (prompt_id={pid})")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUT_DIR / f"{src.stem}_rtx{src.suffix or '.mp4'}"
    for raw in _history_outputs(hist if isinstance(hist, dict) else {}):
        try:
            meta = json.loads(raw) if raw.startswith("{") else {"filename": raw, "type": "output"}
            if str(meta.get("filename") or "").lower().endswith((".mp4", ".webm", ".mov")):
                return _download_view(meta, dest)
        except Exception:
            continue
    local = _latest_output_mp4(root, prefix.split("_")[0])
    if local and Path(local).is_file():
        shutil.copy2(local, dest)
        return str(dest.resolve())
    raise RuntimeError(f"출력 mp4를 찾지 못함. history={last[:180]}")


def maybe_upscale(video_path: str) -> str:
    """COMFYUI_UPSCALE=1 이면 RTX, 아니면 원본 경로."""
    if not video_path or not os.path.isfile(video_path):
        return video_path or ""
    if not _env_bool("COMFYUI_UPSCALE", False):
        return video_path
    try:
        got = upscale_video(video_path)
        return got or video_path
    except Exception as e:
        _print(f"업스케일 스킵: {e}")
        return video_path


def build_seedance_prompt(
    topic: str,
    *,
    product: str = "듀라코트 리빙코트",
    seconds: int = 10,
    vertical: bool = True,
    speak: bool = True,
) -> Dict[str, str]:
    """시댄스 2.5 규칙(시간·소리채움·한국어 대사줄)으로 제출용 프롬프트 생성."""
    topic = (topic or product or "코팅").strip()
    sec = max(4, min(29, int(seconds or 10)))
    aspect = "9:16 세로 숏폼" if vertical else "16:9 가로"
    end_state = f"{product} 병이 보이는 광택 난 표면, 물방울이 맺힌 상태"
    sound = (
        "BGM 없이 마이크로파이버가 표면을 문지르는 마찰음과 "
        "머리 위 조명 낮은 전기 웅웅거림만 끊기지 않고 깔린다."
    )
    vo1 = f"한국어로 {{아직도 {topic} 때문에 매일 닦고 있나요}}라고 말한다."
    vo2 = f"한국어로 {{{product}로 10분이면 달라집니다}}라고 말한다."
    vo3 = "한국어로 {구매 링크는 설명란을 확인하세요}라고 말한다."
    lines = [
        f"{aspect}. 자막 없음. 좌우 반전 없음. 카메라는 한 면에서만 찍는다.",
        sound,
        f"소품: {product} 병 1, 마이크로파이버 1, 깨끗한 표면 1. 개수는 끝까지 변하지 않는다.",
        f"0-{min(3, sec)}초: 오염·지문이 남은 {topic} 표면이 보인다. "
        f"{'여자가 ' + vo1 if speak else '나레이션 없이 표면만 보여준다.'} "
        f"끝날 때 손은 아직 병에 닿지 않은 상태.",
        f"{min(3, sec)}-{min(7, sec)}초: 병 뚜껑을 열고 어플리케이터로 얇게 펴 바른다. "
        f"{'여자가 ' + vo2 if speak else ''} "
        f"끝날 때 표면이 젖은 코팅막으로 덮인 상태.",
        f"{min(7, sec)}-{sec}초: 버핑 후 물방울이 구슬처럼 맺힌다. 카메라 슬로우 푸시인. "
        f"{'여자가 ' + vo3 if speak else ''} "
        f"끝날 때 {end_state}.",
    ]
    prompt = "\n".join(lines)
    PROMPT_DIR.mkdir(parents=True, exist_ok=True)
    slug = "".join(ch if ch.isalnum() else "_" for ch in topic)[:40] or "seedance"
    path = PROMPT_DIR / f"{time.strftime('%Y%m%d_%H%M%S')}_{slug}.md"
    path.write_text(
        f"# Seedance 2.5 prompt\n\n- topic: {topic}\n- product: {product}\n- seconds: {sec}\n\n```\n{prompt}\n```\n",
        encoding="utf-8",
    )
    return {"prompt": prompt, "path": str(path), "seconds": str(sec), "aspect": aspect}


def workflow_path(kind: str = "rtx") -> str:
    k = (kind or "rtx").lower()
    mapping = {
        "rtx": REF / "RTX 2pass Upscale workflow" / "RTX 2pass upscale workflow.json",
        "ltx": REF / "LTX2.3" / "Image to Video" / "ver2 (dynamic) (260329)" / "Ltx2.3 ver2-image to video Deno workflow .json",
        "ltx8g": REF / "LTX2.3" / "8GB VRAM Workflow" / "LTX2.3 8GB VRAM workflow.json",
        "bernini": REF / "Bernini" / "Bernini workflow (Deno) (0604 fixed).json",
        "ideogram": REF / "IDEOGRAM Director" / "ideogram-director.json",
        "zimage": REF / "Z image" / "Z image turbo.json",
    }
    p = mapping.get(k) or mapping["rtx"]
    return str(p) if p.is_file() else ""


def open_workflow(kind: str = "rtx") -> str:
    p = workflow_path(kind)
    if not p:
        raise FileNotFoundError(kind)
    if os.name == "nt":
        os.startfile(p)  # type: ignore[attr-defined]
    return p


def enable_dev_mode(comfy_root: str = "") -> Dict[str, Any]:
    """Save (API Format) 노출: Comfy.DevMode = true."""
    root = comfy_root or find_comfy_root()
    applied: List[str] = []
    payload = {"Comfy.DevMode": True, "Comfy.EnableDevMode": True}
    targets: List[Path] = []
    if root:
        base = Path(root)
        targets.extend(
            [
                base / "user" / "default" / "comfy.settings.json",
                base / "user" / "comfy.settings.json",
                base / "web" / "user" / "default" / "comfy.settings.json",
            ]
        )
    staging = REF / "user_default"
    staging.mkdir(parents=True, exist_ok=True)
    targets.append(staging / "comfy.settings.json")
    for path in targets:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            cur: Dict[str, Any] = {}
            if path.is_file():
                try:
                    cur = json.loads(path.read_text(encoding="utf-8"))
                    if not isinstance(cur, dict):
                        cur = {}
                except Exception:
                    cur = {}
            cur.update(payload)
            path.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
            applied.append(str(path))
        except Exception as e:
            applied.append(f"fail:{path}:{e}")
    return {"ok": bool(applied), "files": applied, "comfy_root": root or ""}


def object_info() -> Dict[str, Any]:
    import requests

    r = requests.get(f"{comfy_url()}/object_info", timeout=20)
    r.raise_for_status()
    data = r.json()
    return data if isinstance(data, dict) else {}


def inject_text_prompt(workflow: Dict[str, Any], prompt_text: str) -> Dict[str, Any]:
    wf = json.loads(json.dumps(workflow))
    text = (prompt_text or "").strip()
    hit = False
    for node in wf.values():
        if not isinstance(node, dict):
            continue
        if node.get("class_type") in ("CLIPTextEncode", "CLIPTextEncodeSDXL", "CLIPTextEncodeSDXLRefiner"):
            inputs = node.setdefault("inputs", {})
            cur = str(inputs.get("text") or "")
            if cur in ("POSITIVE_PROMPT", "") or "POSITIVE" in cur.upper() or not hit:
                inputs["text"] = text
                hit = True
                break
    if not hit:
        for node in wf.values():
            if isinstance(node, dict) and isinstance(node.get("inputs"), dict) and "text" in node["inputs"]:
                node["inputs"]["text"] = text
                break
    return wf


def _first_checkpoint(info: Optional[Dict[str, Any]] = None) -> str:
    try:
        data = info if isinstance(info, dict) and info else object_info()
        names = (
            (((data.get("CheckpointLoaderSimple") or {}).get("input") or {}).get("required") or {}).get("ckpt_name")
            or [[]]
        )
        opts = names[0] if isinstance(names, (list, tuple)) and names else []
        if opts:
            return str(opts[0])
    except Exception:
        pass
    return "sd_xl_base_1.0.safetensors"


def queue_api_workflow(
    workflow: Dict[str, Any],
    *,
    wait: bool = True,
    timeout_sec: int = 300,
) -> Dict[str, Any]:
    import requests

    client_id = uuid.uuid4().hex
    r = requests.post(
        f"{comfy_url()}/prompt",
        json={"prompt": workflow, "client_id": client_id},
        timeout=60,
    )
    r.raise_for_status()
    body = r.json() if r.content else {}
    pid = str(body.get("prompt_id") or "")
    if not pid:
        raise RuntimeError(f"ComfyUI prompt 거부: {body.get('error') or body}")
    if not wait:
        return {"ok": True, "prompt_id": pid, "waited": False}
    t0 = time.time()
    hist: Dict[str, Any] = {}
    while time.time() - t0 < timeout_sec:
        h = requests.get(f"{comfy_url()}/history/{pid}", timeout=30)
        hist = (h.json() or {}).get(pid) or {}
        if hist.get("status", {}).get("completed") or hist.get("outputs"):
            break
        st = hist.get("status") or {}
        if str(st.get("status_str") or "").lower() in ("error", "failed"):
            raise RuntimeError(f"ComfyUI 실패: {st}")
        time.sleep(2)
    else:
        raise TimeoutError(f"ComfyUI {timeout_sec}s 초과 (prompt_id={pid})")
    images: List[str] = []
    dest_dir = ROOT / "generated_images" / "glm_t2i"
    for raw in _history_outputs(hist):
        try:
            meta = json.loads(raw) if raw.startswith("{") else {"filename": raw, "type": "output"}
            fn = str(meta.get("filename") or "")
            if fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                images.append(_download_view(meta, dest_dir / fn))
        except Exception:
            continue
    return {"ok": True, "prompt_id": pid, "images": images, "waited": True}


def glm_text_to_image(concept: str, *, wait: bool = True) -> Dict[str, Any]:
    """GLM-5.2가 SDXL 프롬프트를 만들고 ComfyUI API 워크플로에 넣어 생성."""
    from app.llm.openrouter_glm import sdxl_prompt

    enable_dev_mode()
    concept = (concept or "hyperreal product close-up coating water beading").strip()
    sd = sdxl_prompt(concept)
    wf_path = REF / "sdxl_t2i_api.json"
    workflow = json.loads(wf_path.read_text(encoding="utf-8"))
    workflow = inject_text_prompt(workflow, sd)
    if ping():
        ckpt = _first_checkpoint()
        for node in workflow.values():
            if isinstance(node, dict) and node.get("class_type") == "CheckpointLoaderSimple":
                node.setdefault("inputs", {})["ckpt_name"] = ckpt
        queued = queue_api_workflow(workflow, wait=wait)
        queued["sdxl_prompt"] = sd
        queued["concept"] = concept
        return queued
    out = ROOT / "data" / "comfy_glm_last.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"concept": concept, "sdxl_prompt": sd, "workflow": workflow}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {
        "ok": False,
        "queued": False,
        "sdxl_prompt": sd,
        "concept": concept,
        "saved": str(out),
        "error": "ComfyUI 8188 offline — 프롬프트·워크플로만 저장",
    }


def install_llm_bridge() -> Dict[str, Any]:
    dest_ref = REF / "comfyui-llm-bridge"
    ok = _git_clone("https://github.com/huikku/comfyui-llm-bridge.git", dest_ref)
    copied = ""
    root = find_comfy_root()
    if root and dest_ref.is_dir():
        target = _custom_nodes_dir(root) / "comfyui-llm-bridge"
        try:
            if not target.exists():
                shutil.copytree(dest_ref, target)
            copied = str(target)
        except Exception as e:
            copied = f"copy_fail:{e}"
    return {"ok": dest_ref.is_dir(), "repo": str(dest_ref), "custom_nodes": copied, "comfy_root": root}


def latest_local_video() -> str:
    cands: List[Path] = []
    try:
        from app.paths import shorts_video_dir

        shorts = shorts_video_dir()
        if shorts.is_dir():
            cands.extend(shorts.rglob("*.mp4"))
    except Exception:
        pass
    for d in (
        ROOT / "generated_videos",
        ROOT / "data" / "social_ads",
        ROOT / "ad_videos",
        ROOT / "archive" / "social_ads",
    ):
        if d.is_dir():
            cands.extend(d.rglob("*.mp4"))
    cands = [p for p in cands if p.is_file() and "rtx_upscale" not in str(p)]
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return str(cands[0]) if cands else ""


def main(argv: Optional[List[str]] = None) -> int:
    import argparse

    p = argparse.ArgumentParser(description="ComfyUI Deno RTX 업스케일 / Seedance 프롬프트 / GLM T2I")
    sub = p.add_subparsers(dest="cmd")
    sub.add_parser("status")
    sub.add_parser("install")
    sub.add_parser("start")
    sub.add_parser("enable-dev")
    sub.add_parser("object-info")
    sub.add_parser("install-llm-bridge")
    gt = sub.add_parser("glm-t2i")
    gt.add_argument("concept", nargs="?", default="식탁 상판 세라믹 코팅 클로즈업 실사")
    up = sub.add_parser("upscale")
    up.add_argument("video", nargs="?", default="")
    up.add_argument("--ratio", default="")
    up.add_argument("--batch", type=int, default=16)
    up.add_argument("--scale", type=float, default=2.0)
    pr = sub.add_parser("prompt")
    pr.add_argument("topic", nargs="?", default="식탁 상판 세라믹코팅제")
    pr.add_argument("--product", default="듀라코트 리빙코트")
    pr.add_argument("--seconds", type=int, default=10)
    ow = sub.add_parser("open-workflow")
    ow.add_argument("kind", nargs="?", default="rtx")
    args = p.parse_args(argv)
    cmd = args.cmd or "status"
    if cmd == "status":
        print(json.dumps(diagnose(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "install":
        print(json.dumps(install_nodes(install_rtx_vfx=True), ensure_ascii=False, indent=2, default=str))
        return 0
    if cmd == "start":
        print(json.dumps(start_comfyui(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "enable-dev":
        print(json.dumps(enable_dev_mode(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "object-info":
        if not ping():
            print(json.dumps({"ok": False, "error": "8188 offline"}, ensure_ascii=False))
            return 2
        info = object_info()
        print(json.dumps({"ok": True, "nodes": sorted(info.keys())[:80], "count": len(info)}, ensure_ascii=False, indent=2))
        return 0
    if cmd == "install-llm-bridge":
        print(json.dumps(install_llm_bridge(), ensure_ascii=False, indent=2, default=str))
        return 0
    if cmd == "glm-t2i":
        print(json.dumps(glm_text_to_image(args.concept), ensure_ascii=False, indent=2))
        return 0
    if cmd == "upscale":
        vid = (args.video or "").strip() or latest_local_video()
        if not vid:
            _print("업스케일할 mp4가 없음 (generated_videos / social_ads)")
            return 2
        out = upscale_video(vid, ratio=args.ratio, scale=args.scale, frames_per_batch=args.batch)
        _print(f"완료: {out}")
        return 0
    if cmd == "prompt":
        r = build_seedance_prompt(args.topic, product=args.product, seconds=args.seconds)
        print(r["prompt"])
        _print(f"저장: {r['path']}")
        return 0
    if cmd == "open-workflow":
        _print(open_workflow(args.kind))
        return 0
    p.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
