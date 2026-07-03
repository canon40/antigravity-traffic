# -*- coding: utf-8 -*-
"""Playwright Chromium 사전 점검·자동 설치 (GUI/pythonw 환경 포함)."""

from __future__ import annotations

import asyncio

import sys
import asyncio
if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except Exception:
        pass

import os
import subprocess
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))


def python_exe() -> str:
    """pythonw.exe 로 실행 중이면 동일 venv 의 python.exe 를 사용."""
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        alt = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.isfile(alt):
            return alt
    return exe


async def _probe_async(log=None) -> bool:
    try:
        from playwright.async_api import async_playwright

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True, timeout=25000)
            await browser.close()
        return True
    except Exception as e:
        if log:
            log(f"      [자가진단] Playwright 기동 테스트 실패: {e}")
        return False


def probe_playwright() -> bool:
    try:
        import sys
        if sys.platform == "win32":
            try:
                import asyncio
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
            except Exception:
                pass
        return asyncio.run(_probe_async())
    except Exception:
        return False


async def ensure_playwright_ready_async(log=None, *, auto_install: bool = True) -> bool:
    """async 컨텍스트에서 Playwright Chromium 준비를 확인한다."""
    log = log or (lambda _m: None)
    try:
        ok = await _probe_async(log)
        if ok:
            return True
    except Exception as e:
        log(f"      [경고] Playwright 1차 점검 중 에러: {e}")
        ok = False

    if not auto_install:
        log("   ⛔ Playwright 미설치 — run_fix_playwright.bat 실행 필요")
        return False

    # install_chromium은 동기 함수이므로 이벤트 루프를 막지 않기 위해 to_thread 사용
    ok = await asyncio.to_thread(install_chromium, log)
    if not ok:
        log("   ⛔ Playwright Chromium 드라이버 설치 실패")
        return False
    try:
        final_ok = await _probe_async(log)
        if not final_ok:
            log("   ⛔ Playwright Chromium 최종 기동 테스트에 실패했습니다.")
        return final_ok
    except Exception as e:
        log(f"   ⛔ Playwright 최종 점검 중 치명적 에러: {e}")
        return False


def install_chromium(log=None) -> bool:
    log = log or (lambda _m: None)
    py = python_exe()
    log("   🔧 Playwright Chromium 설치 중... (최초 1회, 수 분 걸릴 수 있음)")
    try:
        proc = subprocess.run(
            [py, "-m", "playwright", "install", "chromium"],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            timeout=600,
        )
    except Exception as e:
        log(f"   ❌ Playwright 설치 실패: {e}")
        return False
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()[:240]
        log(f"   ❌ Playwright 설치 실패: {detail or proc.returncode}")
        return False
    log("   ✅ Playwright Chromium 설치 완료")
    return True


def ensure_playwright_ready(log=None, *, auto_install: bool = True) -> bool:
    """브라우저 자동화 전 호출. 실패 시 False."""
    log = log or (lambda _m: None)
    if probe_playwright():
        return True
    if not auto_install:
        log("   ⛔ Playwright 미설치 — run_fix_playwright.bat 실행 필요")
        return False
    if not install_chromium(log):
        return False
    ok = probe_playwright()
    if not ok:
        log("   ⛔ Playwright 점검 실패 — run_fix_playwright.bat 실행 후 재시도")
    return ok