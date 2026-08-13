# -*- coding: utf-8 -*-
"""글쓰기·서이추는 항상 실제 Chrome 창을 화면에 보여 준다."""
from __future__ import annotations

import os
import time
from typing import Any, Iterable, List, Optional


def chrome_should_be_visible() -> bool:
    """기본 ON. CHROME_HEADLESS=1 / BLOG_HEADLESS=1 만 숨김."""
    for k in ("CHROME_HEADLESS", "BLOG_HEADLESS"):
        v = (os.getenv(k) or "").strip().lower()
        if v in ("1", "true", "yes", "on"):
            return False
    vis = (os.getenv("CHROME_VISIBLE") or "1").strip().lower()
    return vis not in ("0", "false", "no", "off")


def force_visible_env() -> None:
    """login2 등 하위 모듈이 BLOG_HEADLESS 를 읽지 못하게 고정."""
    os.environ["CHROME_VISIBLE"] = "1"
    os.environ["BLOG_HEADLESS"] = "0"
    os.environ["CHROME_HEADLESS"] = "0"


def visible_chrome_args(extra: Optional[Iterable[str]] = None) -> List[str]:
    args: List[str] = [
        "--start-maximized",
        "--window-position=0,0",
        "--disable-blink-features=AutomationControlled",
        "--disable-infobars",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    for a in extra or []:
        s = str(a or "").strip()
        if not s:
            continue
        sl = s.lower()
        if "headless" in sl or sl.startswith("--window-size="):
            continue
        if s not in args:
            args.append(s)
    return args


def _report(label: str) -> None:
    try:
        from app.job_progress import report

        report("크롬 창", f"{label} — 화면에서 작업 확인")
    except Exception:
        pass
    try:
        print(f"[Chrome] 창 표시: {label}", flush=True)
    except Exception:
        pass


def _win32_foreground_chrome() -> bool:
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        GetWindowTextW = user32.GetWindowTextW
        GetWindowTextLengthW = user32.GetWindowTextLengthW
        IsWindowVisible = user32.IsWindowVisible
        ShowWindow = user32.ShowWindow
        SetForegroundWindow = user32.SetForegroundWindow
        SW_RESTORE, SW_SHOW, SW_MAXIMIZE = 9, 5, 3
        skip = (
            "accounts.google",
            "google 계정",
            "youtube studio",
            "studio.youtube",
            "youtube.com",
        )
        prefer = ("네이버", "blog.naver", "글쓰기", "스마트에디터", "blogger", "티스토리", "tistory")
        keys = ("chrome", "chromium")
        found: List[int] = []
        preferred: List[int] = []

        def _cb(hwnd, _lp):
            if not IsWindowVisible(hwnd):
                return True
            n = GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            GetWindowTextW(hwnd, buf, n + 1)
            title = (buf.value or "").lower()
            if any(k in title for k in skip):
                return True
            if any(k in title for k in prefer):
                preferred.append(hwnd)
            elif any(k in title for k in keys):
                found.append(hwnd)
            return True

        user32.EnumWindows(EnumWindowsProc(_cb), 0)
        for hwnd in (preferred + found)[:4]:
            ShowWindow(hwnd, SW_RESTORE)
            ShowWindow(hwnd, SW_SHOW)
            ShowWindow(hwnd, SW_MAXIMIZE)
            SetForegroundWindow(hwnd)
        return bool(found)
    except Exception:
        return False


def reveal_selenium(driver: Any, label: str = "Chrome") -> None:
    if driver is None:
        return
    _report(label)
    try:
        driver.set_window_position(0, 0)
    except Exception:
        pass
    try:
        driver.maximize_window()
    except Exception:
        try:
            driver.set_window_size(1400, 900)
        except Exception:
            pass
    try:
        driver.switch_to.window(driver.current_window_handle)
        driver.execute_script("window.focus();")
    except Exception:
        pass
    _win32_foreground_chrome()


async def reveal_playwright(page_or_context: Any, label: str = "Chrome") -> None:
    _report(label)
    page = None
    try:
        pages = getattr(page_or_context, "pages", None)
        if pages is not None:
            page = pages[0] if pages else None
        else:
            page = page_or_context
    except Exception:
        page = page_or_context
    if page is not None:
        try:
            await page.bring_to_front()
        except Exception:
            pass
        try:
            await page.evaluate("() => window.focus()")
        except Exception:
            pass
    _win32_foreground_chrome()


async def launch_visible_persistent(
    playwright_obj: Any,
    user_data_dir: str,
    extra_args: Optional[Iterable[str]] = None,
    locale: str = "ko-KR",
    ignore_default_args: Optional[List[str]] = None,
):
    """Playwright persistent Chrome — 항상 화면 앞."""
    force_visible_env()
    visible = chrome_should_be_visible()
    args = visible_chrome_args(extra_args)
    os.makedirs(user_data_dir, exist_ok=True)
    kw: dict = {
        "headless": (not visible),
        "args": args,
        "locale": locale,
    }
    if visible:
        kw["no_viewport"] = True
    else:
        kw["viewport"] = {"width": 1280, "height": 900}
    if ignore_default_args:
        kw["ignore_default_args"] = ignore_default_args

    try:
        ctx = await playwright_obj.chromium.launch_persistent_context(
            user_data_dir, channel="chrome", **kw
        )
    except Exception as e:
        try:
            print(f"[Chrome] channel=chrome 실패 → Chromium: {e}", flush=True)
        except Exception:
            pass
        ctx = await playwright_obj.chromium.launch_persistent_context(user_data_dir, **kw)
    try:
        time.sleep(0.35)
    except Exception:
        pass
    await reveal_playwright(ctx, "Chrome")
    return ctx
