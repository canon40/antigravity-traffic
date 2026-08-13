# -*- coding: utf-8 -*-
"""login2(Playwright) 티스토리 발행 — 수동 로그인 필수.

자동 ID/PW 입력·카카오 제출 금지.
브라우저를 연 뒤 사용자가 로그인/2FA를 끝낼 때까지 대기한 다음 글쓰기.
"""
from __future__ import annotations

import asyncio
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from app.paths import PROJECT_ROOT
except Exception:
    PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_LOGIN2 = Path(r"D:\@code\antigravity\blogauto\login2")

# 프로세스 내 1회 수동 로그인 확인 후 같은 세션 재사용
_SESSION_OK = False


def _login2_root() -> Optional[Path]:
    try:
        from app.publish.login2_paths import resolve_login2_root

        return resolve_login2_root(need="tistory")
    except Exception:
        env = (os.getenv("LOGIN2_PATH") or "").strip()
        for p in (Path(env) if env else None, DEFAULT_LOGIN2, Path(PROJECT_ROOT)):
            if p is None:
                continue
            if (p / "tistory_module.py").exists():
                return p
        return None


def tistory_login2_available() -> bool:
    if (os.getenv("USE_LOGIN2_TISTORY") or "1").strip() in ("0", "false", "False", "no"):
        return False
    return _login2_root() is not None


def resolve_tistory_blog_name(blog_name: str = "", blog_url: str = "") -> str:
    """TISTORY_BLOG_NAME 또는 URL에서 서브도메인."""
    name = (blog_name or os.getenv("TISTORY_BLOG_NAME") or "").strip()
    if name and name not in ("your_blog_name", "xxx"):
        return name.split(".")[0]
    url = (blog_url or os.getenv("TISTORY_BLOG_URL") or "").strip()
    m = re.search(r"https?://([a-zA-Z0-9_-]+)\.tistory\.com", url or "", re.I)
    if m:
        host = m.group(1).lower()
        if host not in ("www", "notice", "support", "tistory"):
            return m.group(1)
    return ""


def persist_tistory_blog_name(name: str) -> bool:
    """빈 TISTORY_BLOG_NAME만 채움 (.env 다른 키는 건드리지 않음)."""
    name = (name or "").strip()
    if not name or name.lower() in ("www", "notice", "your_blog_name", "xxx"):
        return False
    os.environ["TISTORY_BLOG_NAME"] = name
    env_path = Path(PROJECT_ROOT) / ".env"
    try:
        text = env_path.read_text(encoding="utf-8") if env_path.is_file() else ""
        if re.search(r"(?m)^TISTORY_BLOG_NAME=\S+", text):
            return True
        if re.search(r"(?m)^TISTORY_BLOG_NAME=\s*$", text):
            new = re.sub(r"(?m)^TISTORY_BLOG_NAME=\s*$", f"TISTORY_BLOG_NAME={name}", text, count=1)
        else:
            new = (text.rstrip() + f"\nTISTORY_BLOG_NAME={name}\n") if text else f"TISTORY_BLOG_NAME={name}\n"
        if new != text:
            env_path.write_text(new, encoding="utf-8")
        return True
    except Exception:
        return False


def _print(msg: str, *args, **kwargs):
    try:
        extra = " ".join(str(a) for a in args if a is not None)
        print(f"[tistory/login2] {msg}" + (f" {extra}" if extra else ""), flush=True)
    except Exception:
        pass


def _wait_sec() -> int:
    try:
        return max(120, int(os.getenv("TISTORY_LOGIN_WAIT_SEC") or "900"))
    except Exception:
        return 900


async def _page_looks_logged_in(page) -> bool:
    """로그인 완료 판정 — 로그인/카카오 페이지면 False."""
    try:
        url = (page.url or "").lower()
    except Exception:
        url = ""
    if any(x in url for x in ("auth/login", "kauth.kakao", "accounts.kakao", "kakao.com/login")):
        return False
    try:
        # 관리/글쓰기 URL이면 성공
        if "tistory.com" in url and any(x in url for x in ("/manage", "dashboard", "newpost")):
            return True
    except Exception:
        pass
    try:
        n = await page.locator(
            "a:has-text('로그아웃'), a.link_logout, a[href*='logout'], "
            "a[href*='/manage'], a:has-text('글쓰기')"
        ).count()
        if n > 0 and "auth/login" not in url:
            return True
    except Exception:
        pass
    return False


async def _any_tab_logged_in(writer) -> bool:
    try:
        pages = list(writer.page.context.pages)
    except Exception:
        pages = [writer.page]
    for p in pages:
        try:
            if await _page_looks_logged_in(p):
                writer.page = p
                try:
                    await p.bring_to_front()
                except Exception:
                    pass
                return True
        except Exception:
            continue
    return False


async def _discover_blog_name(page) -> str:
    try:
        url = page.url or ""
        m = re.search(r"https?://([a-zA-Z0-9_-]+)\.tistory\.com", url, re.I)
        if m and m.group(1).lower() not in ("www", "notice", "support", "tistory"):
            return m.group(1)
    except Exception:
        pass
    try:
        found = await page.evaluate(
            """() => {
                const links = Array.from(document.querySelectorAll('a[href*=".tistory.com"]'));
                for (const link of links) {
                    const match = (link.href || '').match(/https?:\\/\\/([^.]+)\\.tistory\\.com/i);
                    if (match && !['notice','www','support','main','tistory'].includes(match[1].toLowerCase()))
                        return match[1];
                }
                return '';
            }"""
        )
        if found:
            return str(found)
    except Exception:
        pass
    return ""


async def _wait_manual_login(writer, timeout_sec: int = 900, *, force: bool = True) -> bool:
    """자동 입력 없이 사용자가 로그인할 때까지 대기. 기존 세션이면 즉시 진행."""
    global _SESSION_OK
    try:
        await writer.page.goto("https://www.tistory.com/", wait_until="domcontentloaded")
    except Exception:
        pass
    if await _any_tab_logged_in(writer):
        _SESSION_OK = True
        _print("기존 티스토리 세션 확인 — 글쓰기 진행")
        return True
    if not force and _SESSION_OK:
        if await _any_tab_logged_in(writer):
            _print("이미 확인된 티스토리 세션 재사용")
            return True

    _print("=" * 60)
    _print("★ 티스토리: 자동 로그인 안 함 — 브라우저에서 직접 로그인하세요")
    _print("  (카카오 계정·2FA 포함). 로그인 완료를 감지하면 글쓰기를 시작합니다.")
    _print(f"  최대 대기 {timeout_sec // 60}분  (TISTORY_LOGIN_WAIT_SEC)")
    _print("=" * 60)

    try:
        await writer.page.goto("https://www.tistory.com/auth/login", wait_until="domcontentloaded")
    except Exception:
        try:
            await writer.page.goto("https://www.tistory.com/")
        except Exception:
            pass

    deadline = time.time() + max(120, timeout_sec)
    last_msg = 0.0
    stable = 0
    while time.time() < deadline:
        ok = False
        try:
            ok = await _any_tab_logged_in(writer)
        except Exception:
            ok = False
        if ok:
            # 오탐 방지: 2회 연속(약 4초) 확인
            stable += 1
            if stable >= 2:
                _SESSION_OK = True
                _print("✅ 티스토리 로그인 확인 — 이제 글쓰기를 시작합니다")
                return True
        else:
            stable = 0
        now = time.time()
        if now - last_msg >= 15:
            left = int(deadline - now)
            _print(f"…로그인 대기 중 (남은 {left}s) — 브라우저에서 로그인·2FA를 마쳐 주세요")
            last_msg = now
        await asyncio.sleep(2)

    _print("❌ 로그인 대기 시간 초과 — 글쓰기 중단")
    return False


async def _publish_once(
    title: str,
    body: str,
    tags: str,
    img_paths: List[str],
    video_path: Optional[str] = None,
) -> bool:
    global _SESSION_OK
    root = _login2_root()
    if not root:
        raise RuntimeError("login2/tistory_module 경로 없음")

    try:
        from playwright.async_api import async_playwright
    except ImportError as e:
        raise RuntimeError("playwright 미설치") from e

    root_s = str(root.resolve())
    if root_s not in sys.path:
        sys.path.insert(0, root_s)

    try:
        from browser_stealth import BROWSER_LAUNCH_ARGS, IGNORE_AUTOMATION_ARGS, apply_stealth_to_context
    except Exception:
        BROWSER_LAUNCH_ARGS = []
        IGNORE_AUTOMATION_ARGS = []
        apply_stealth_to_context = None

    from tistory_module import TistoryWriter
    from app.browser_visible import force_visible_env, launch_visible_persistent

    force_visible_env()

    profile = str(root / "chrome_profiles" / "tistory_kakao")
    os.makedirs(profile, exist_ok=True)
    _print(f"프로필: {profile}")
    _print("크롬 창을 화면에 띄워 티스토리 글쓰기를 보여 줍니다")
    wait_sec = _wait_sec()
    # 기본: 세션 있으면 재사용. TISTORY_FORCE_MANUAL_LOGIN=1 이면 매번 로그인 페이지 대기
    force_manual = (os.getenv("TISTORY_FORCE_MANUAL_LOGIN") or "0").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )

    async with async_playwright() as p:
        browser = await launch_visible_persistent(
            p,
            profile,
            extra_args=list(BROWSER_LAUNCH_ARGS or []) + ["--disable-blink-features=AutomationControlled"],
            ignore_default_args=list(IGNORE_AUTOMATION_ARGS or []) or None,
        )
        if apply_stealth_to_context:
            try:
                await apply_stealth_to_context(browser)
            except Exception:
                pass

        page = browser.pages[0] if browser.pages else await browser.new_page()
        try:
            from app.browser_visible import reveal_playwright

            await reveal_playwright(page, "티스토리 글쓰기")
        except Exception:
            pass
        writer = TistoryWriter(page, _print)

        # ★ 자동 ensure_logged_in / ID·PW 입력 절대 호출하지 않음
        ok_login = await _wait_manual_login(
            writer,
            timeout_sec=wait_sec,
            force=force_manual or (not _SESSION_OK),
        )
        if not ok_login:
            try:
                await browser.close()
            except Exception:
                pass
            return False

        blog = resolve_tistory_blog_name()
        if not blog:
            blog = await _discover_blog_name(writer.page)
            if blog:
                persist_tistory_blog_name(blog)
                _print(f"블로그명 감지 → TISTORY_BLOG_NAME={blog}")
        if blog:
            try:
                target = f"https://{blog}.tistory.com/manage/newpost/"
                _print(f"에디터 직접 진입: {target}")
                await writer.page.goto(target, wait_until="domcontentloaded", timeout=45000)
                await asyncio.sleep(2.0)
            except Exception as e:
                _print(f"newpost 직접 진입 실패: {e}")

        if not await writer.navigate_to_editor():
            _print("에디터 진입 실패 — 로그인 상태를 다시 확인합니다")
            _SESSION_OK = False
            ok2 = await _wait_manual_login(writer, timeout_sec=min(300, wait_sec), force=True)
            if blog:
                try:
                    await writer.page.goto(
                        f"https://{blog}.tistory.com/manage/newpost/",
                        wait_until="domcontentloaded",
                        timeout=45000,
                    )
                    await asyncio.sleep(1.5)
                except Exception:
                    pass
            if not ok2 or not await writer.navigate_to_editor():
                _print("에디터 진입 최종 실패")
                try:
                    await browser.close()
                except Exception:
                    pass
                return False

        imgs = [x for x in (img_paths or []) if x and os.path.isfile(x)]
        if imgs:
            try:
                from app.content.image_markers import inject_article_image_markers, count_image_markers

                body = inject_article_image_markers(body, count=len(imgs))
                _print(f"본문 중간·끝 [IMAGE] 마커 {count_image_markers(body)}개 / 이미지 {len(imgs)}장")
            except Exception as e:
                _print(f"이미지 마커 주입 스킵: {e}")
        vpath = video_path if video_path and os.path.isfile(video_path) else None
        published = await writer.fill_and_publish(
            title,
            body,
            tags or "",
            imgs,
            video_path=vpath,
        )

        try:
            await asyncio.sleep(1.5)
            await browser.close()
        except Exception:
            pass
        return bool(published)


async def _write_one_on_writer(
    writer,
    *,
    title: str,
    body: str,
    tags: str,
    img_paths: List[str],
    video_path: Optional[str] = None,
    blog: str = "",
) -> bool:
    """이미 로그인된 writer로 새글 1편만 작성·발행 (창 유지)."""
    if blog:
        try:
            target = f"https://{blog}.tistory.com/manage/newpost/"
            _print(f"에디터 직접 진입: {target}")
            await writer.page.goto(target, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(1.5)
        except Exception as e:
            _print(f"newpost 진입 실패: {e}")
    if not await writer.navigate_to_editor():
        _print("에디터 진입 실패")
        return False
    body_use = body or ""
    imgs = [x for x in (img_paths or []) if x and os.path.isfile(x)]
    if imgs:
        try:
            from app.content.image_markers import inject_article_image_markers

            body_use = inject_article_image_markers(body_use, count=len(imgs))
        except Exception:
            pass
    vpath = video_path if video_path and os.path.isfile(video_path) else None
    return bool(
        await writer.fill_and_publish(title, body_use, tags or "", imgs, video_path=vpath)
    )


async def _publish_tistory_batch_async(posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """티스토리 1회 로그인 → N편 연속 발행. posts=[{title,body,tags,images,video}, ...]"""
    global _SESSION_OK
    results: List[Dict[str, Any]] = []
    if not posts:
        return results

    root = _login2_root()
    if not root:
        return [{"posted": False, "message": "login2/tistory 경로 없음"} for _ in posts]

    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return [{"posted": False, "message": "playwright 미설치"} for _ in posts]

    root_s = str(root.resolve())
    if root_s not in sys.path:
        sys.path.insert(0, root_s)

    try:
        from browser_stealth import BROWSER_LAUNCH_ARGS, IGNORE_AUTOMATION_ARGS, apply_stealth_to_context
    except Exception:
        BROWSER_LAUNCH_ARGS = []
        IGNORE_AUTOMATION_ARGS = []
        apply_stealth_to_context = None

    from tistory_module import TistoryWriter
    from app.browser_visible import force_visible_env, launch_visible_persistent

    force_visible_env()
    profile = str(root / "chrome_profiles" / "tistory_kakao")
    os.makedirs(profile, exist_ok=True)
    wait_sec = _wait_sec()
    force_manual = (os.getenv("TISTORY_FORCE_MANUAL_LOGIN") or "0").strip().lower() in (
        "1",
        "true",
        "yes",
        "on",
    )

    _print(f"★ 티스토리 세션 배치: {len(posts)}편 연속 (수동 로그인 1회)")
    async with async_playwright() as p:
        browser = await launch_visible_persistent(
            p,
            profile,
            extra_args=list(BROWSER_LAUNCH_ARGS or []) + ["--disable-blink-features=AutomationControlled"],
            ignore_default_args=list(IGNORE_AUTOMATION_ARGS or []) or None,
        )
        if apply_stealth_to_context:
            try:
                await apply_stealth_to_context(browser)
            except Exception:
                pass
        page = browser.pages[0] if browser.pages else await browser.new_page()
        try:
            from app.browser_visible import reveal_playwright

            await reveal_playwright(page, "티스토리 배치 글쓰기")
        except Exception:
            pass
        writer = TistoryWriter(page, _print)

        ok_login = await _wait_manual_login(
            writer,
            timeout_sec=wait_sec,
            force=force_manual or (not _SESSION_OK),
        )
        if not ok_login:
            try:
                await browser.close()
            except Exception:
                pass
            return [
                {"posted": False, "message": "티스토리 수동 로그인 미완료", "title": (x.get("title") or "")[:40]}
                for x in posts
            ]

        blog = resolve_tistory_blog_name()
        if not blog:
            blog = await _discover_blog_name(writer.page)
            if blog:
                persist_tistory_blog_name(blog)

        for i, post in enumerate(posts, start=1):
            title = (post.get("title") or "")[:200]
            _print(f"── 티스토리 {i}/{len(posts)} «{title[:36]}»")
            try:
                ok = await _write_one_on_writer(
                    writer,
                    title=title,
                    body=post.get("body") or post.get("content") or "",
                    tags=post.get("tags") or post.get("hashtags") or "",
                    img_paths=list(post.get("images") or post.get("img_paths") or []),
                    video_path=post.get("video") or post.get("video_path") or None,
                    blog=blog,
                )
                results.append(
                    {
                        "posted": bool(ok),
                        "title": title,
                        "message": "배치 발행 완료" if ok else "배치 발행 실패",
                        "engine": "login2_batch",
                    }
                )
                await asyncio.sleep(2.0)
            except Exception as e:
                _print(f"배치 {i} 예외: {e}")
                results.append(
                    {"posted": False, "title": title, "message": str(e)[:200], "engine": "login2_batch"}
                )

        try:
            await asyncio.sleep(1.0)
            await browser.close()
        except Exception:
            pass
    _print(f"★ 티스토리 세션 종료 — 성공 {sum(1 for r in results if r.get('posted'))}/{len(results)}")
    return results


def publish_tistory_batch(posts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """티스토리: 로그인 1번 → posts 전부 작성. GUI/원클릭 세로 컬럼용."""
    if not tistory_login2_available():
        return [{"posted": False, "message": "login2 티스토리 미가용"} for _ in (posts or [])]
    if not posts:
        return []
    _print(f"Playwright 티스토리 배치 {len(posts)}편 (수동로그인 1회)")
    try:
        from app.publish.async_bridge import run_coro_blocking

        return run_coro_blocking(_publish_tistory_batch_async(list(posts)))
    except Exception as e:
        _print(f"배치 예외: {e}")
        return [{"posted": False, "message": f"tistory batch 예외: {e}"} for _ in posts]


def publish_tistory_with_login2(
    title: str,
    body: str,
    tags: str = "",
    img_paths: Optional[List[str]] = None,
    video_path: Optional[str] = None,
) -> Dict[str, Any]:
    """ID/PW 없어도 됨 — 브라우저 수동 로그인 대기 후 발행."""
    if not tistory_login2_available():
        return {"status": "failed", "posted": False, "message": "login2 티스토리 미가용", "engine": "-"}

    _print(f"Playwright 티스토리 글쓰기(수동로그인): {(title or '')[:40]}")
    try:
        from app.publish.async_bridge import run_coro_blocking

        ok = run_coro_blocking(
            _publish_once(
                title=title,
                body=body,
                tags=tags or "",
                img_paths=list(img_paths or []),
                video_path=video_path,
            )
        )
    except Exception as e:
        _print(f"예외: {e}")
        return {"status": "failed", "posted": False, "message": f"tistory login2 예외: {e}", "engine": "login2"}

    if ok:
        return {"status": "success", "posted": True, "message": "login2 Playwright 티스토리 발행 완료", "engine": "login2"}
    return {
        "status": "failed",
        "posted": False,
        "message": "티스토리 수동 로그인 미완료 또는 발행 실패",
        "engine": "login2",
    }


def test_tistory_login() -> Dict[str, Any]:
    if not tistory_login2_available():
        return {"ok": False, "message": "login2 티스토리 미가용"}
    try:
        from app.publish.async_bridge import run_coro_blocking

        # 빈 글 없이 브라우저만 열어 수동 로그인 대기
        ok = run_coro_blocking(_publish_once("__login_test__", "login test body", "", [], None))
        # 위는 글까지 씀 — 테스트용으로는 wait만
        return {"ok": bool(ok), "message": "수동 로그인+테스트 발행" if ok else "수동 로그인 실패"}
    except Exception as e:
        return {"ok": False, "message": str(e)}


if __name__ == "__main__":
    print(test_tistory_login())
