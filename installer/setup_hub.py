# -*- coding: utf-8 -*-
"""설치 EXE: 허브를 %LOCALAPPDATA%\\PermacoatSEOHub 에 풀고 바로 실행."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

APP_NAME = "PermacoatSEOHub"
PAYLOAD = "hub_payload.zip"


def _meipass() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _target() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    return base / APP_NAME


def _create_shortcut(exe: Path) -> None:
    desktop = Path(os.environ.get("USERPROFILE") or Path.home()) / "Desktop"
    start = Path(os.environ.get("APPDATA") or "") / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    ps = f"""
$ws = New-Object -ComObject WScript.Shell
foreach ($dir in @({repr(str(desktop))}, {repr(str(start))})) {{
  if (-not (Test-Path $dir)) {{ continue }}
  $lnk = Join-Path $dir '{APP_NAME}.lnk'
  $s = $ws.CreateShortcut($lnk)
  $s.TargetPath = {repr(str(exe))}
  $s.WorkingDirectory = {repr(str(exe.parent))}
  $s.Description = 'Permacoat SEO Hub'
  $s.Save()
}}
"""
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def main() -> int:
    payload = _meipass() / PAYLOAD
    if not payload.is_file():
        print("설치 패키지가 없습니다. build_exe.bat 으로 다시 만드세요.")
        input("Enter...")
        return 1
    dest = _target()
    dest.mkdir(parents=True, exist_ok=True)
    print(f"설치 위치: {dest}")
    print("압축 해제 중...")
    with zipfile.ZipFile(payload, "r") as zf:
        zf.extractall(dest)
    exe = dest / f"{APP_NAME}.exe"
    if not exe.is_file():
        nested = dest / APP_NAME / f"{APP_NAME}.exe"
        if nested.is_file():
            exe = nested
    if not exe.is_file():
        print("실행 파일을 찾지 못했습니다.")
        input("Enter...")
        return 1
    _create_shortcut(exe)
    print("바로가기를 바탕화면·시작 메뉴에 만들었습니다.")
    print("허브를 시작합니다...")
    os.chdir(str(exe.parent))
    os.startfile(str(exe))  # type: ignore[attr-defined]
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
