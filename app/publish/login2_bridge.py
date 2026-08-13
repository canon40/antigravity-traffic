# -*- coding: utf-8 -*-
"""login2(Playwright) 네이버 글쓰기 — AUTO BLOG [글쓰기 시작]의 기본 엔진.

D:\\@code\\antigravity\\blogauto\\login2 의 NaverBlogWriter/Publisher 를 그대로 호출.
최대 2회만 시도. Selenium 폴백은 chrome_automation 쪽에서 SELENIUM_FALLBACK=1 일 때만.
"""
from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_LOGIN2 = Path(r"D:\@code\antigravity\blogauto\login2")


def _login2_root() -> Optional[Path]:
    try:
        from app.publish.login2_paths import resolve_login2_root

        return resolve_login2_root(need="naver")
    except Exception:
        env = (os.getenv("LOGIN2_PATH") or "").strip()
        for p in (Path(env) if env else None, DEFAULT_LOGIN2, Path(__file__).resolve().parents[2]):
            if p is None:
                continue
            if (p / "naver_module.py").exists():
                return p
        return None


def login2_available() -> bool:
    if (os.getenv("USE_LOGIN2_WRITER") or "1").strip() in ("0", "false", "False", "no"):
        return False
    return _login2_root() is not None


def _print(msg: str, *args, **kwargs):
    """login2 NaverBlogWriter.log(msg, level) 호환 — 2번째 인자는 무시."""
    try:
        extra = " ".join(str(a) for a in args if a is not None)
        line = f"[login2] {msg}" + (f" {extra}" if extra else "")
        print(line, flush=True)
    except Exception:
        pass


def _ensure_playwright() -> Optional[str]:
    try:
        from playwright.async_api import async_playwright  # noqa: F401

        return None
    except ImportError:
        return "playwright 미설치 — pip install playwright && playwright install chromium"


async def _open_latest_own_post(page, naver_id: str) -> bool:
    """발행 직후 본인 최신 글 페이지로 이동 (구매링크 댓글용)."""
    bid = (naver_id or "").strip()
    if not bid:
        return False
    # PC 도메인만 사용 — m.blog 는 자동화 세션에서 MobileErrorView(일시적 오류)로 차단됨
    candidates = [
        f"https://blog.naver.com/PostList.naver?blogId={bid}&from=postList",
        f"https://blog.naver.com/{bid}",
    ]
    for list_url in candidates:
        try:
            await page.goto(list_url, wait_until="domcontentloaded", timeout=25000)
            await asyncio.sleep(1.8)
            # 모바일 에러로 튕겼으면 PC 리스트로 강제 복귀
            cur = (page.url or "").lower()
            if "mobileerror" in cur or "m.blog.naver.com" in cur:
                await page.goto(
                    f"https://blog.naver.com/PostList.naver?blogId={bid}&from=postList",
                    wait_until="domcontentloaded",
                    timeout=25000,
                )
                await asyncio.sleep(1.5)
            # 최신 글 링크
            for sel in (
                f"a[href*='blog.naver.com/{bid}/']",
                "a.link_title",
                "a.title_link",
                "#postListBody a",
                ".list_post a",
                "a[href*='logNo=']",
            ):
                try:
                    loc = page.locator(sel).first
                    if await loc.count() == 0:
                        continue
                    href = await loc.get_attribute("href")
                    if not href:
                        continue
                    if "GoBlogWrite" in href or "Redirect=Write" in href:
                        continue
                    await page.goto(href, wait_until="domcontentloaded", timeout=25000)
                    await asyncio.sleep(1.6)
                    return True
                except Exception:
                    continue
        except Exception:
            continue
    return False


async def _type_comment_in_scope(scope, text: str) -> bool:
    """page 또는 frame에서 댓글 입력·등록."""
    for sel in (
        "textarea.u_cbox_text",
        "textarea.__uis_cbox_textarea",
        "textarea[placeholder*='댓글']",
        "textarea[name*='comment']",
        "div.u_cbox_text[contenteditable='true']",
        "[contenteditable='true'][role='textbox']",
        "textarea",
    ):
        try:
            loc = scope.locator(sel).first
            if await loc.count() == 0:
                continue
            try:
                if not await loc.is_visible(timeout=1500):
                    continue
            except Exception:
                continue
            await loc.click(timeout=4000)
            await asyncio.sleep(0.2)
            try:
                await loc.fill(text)
            except Exception:
                try:
                    await loc.press("Control+a")
                except Exception:
                    pass
                await loc.type(text, delay=12)
            await asyncio.sleep(0.35)
            for bsel in (
                "button.u_cbox_btn_upload",
                "button.__uis_cbox_btn_upload",
                "button:has-text('등록')",
                "a:has-text('등록')",
                "button:has-text('댓글등록')",
                "input[type='submit'][value*='등록']",
            ):
                try:
                    btn = scope.locator(bsel).first
                    if await btn.count() and await btn.is_visible():
                        await btn.click(timeout=4000)
                        await asyncio.sleep(1.0)
                        return True
                except Exception:
                    continue
            # Enter 폴백
            try:
                await loc.press("Enter")
                await asyncio.sleep(0.8)
                return True
            except Exception:
                continue
        except Exception:
            continue
    return False


async def _leave_first_comment(page, comment: str, naver_id: str = "") -> bool:
    """발행 직후 본인 글에 첫 댓글(구매 링크) 남기기 — iframe 포함."""
    text = (comment or "").strip()
    if not text:
        return False
    try:
        await asyncio.sleep(1.5)
        url = (page.url or "").lower()
        on_post = (
            "blog.naver.com" in url
            and "write" not in url
            and "redirect" not in url
            and ("logno=" in url or "/" + (naver_id or "").lower() + "/" in url)
        )
        if not on_post:
            ok = await _open_latest_own_post(page, naver_id)
            if not ok:
                _print("첫 댓글: 최신 글 페이지 이동 실패")
                return False
            _print(f"첫 댓글: 글 페이지 진입 {(page.url or '')[:70]}")

        # 댓글 영역으로 스크롤
        try:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await asyncio.sleep(0.6)
        except Exception:
            pass

        scopes = [page]
        try:
            for fr in page.frames:
                if fr is not page.main_frame:
                    scopes.append(fr)
        except Exception:
            pass

        for scope in scopes:
            try:
                if await _type_comment_in_scope(scope, text):
                    _print("첫 댓글(구매링크) 등록 완료")
                    return True
            except Exception:
                continue

        # 모바일 댓글 URL 폴백
        if naver_id:
            try:
                import re

                m = re.search(r"logNo=(\d+)|/(\d{8,})", page.url or "")
                log_no = (m.group(1) or m.group(2)) if m else ""
                if log_no:
                    # PC 댓글 경로 우선 (m.blog 는 MobileErrorView 유발)
                    for curl in (
                        f"https://blog.naver.com/CommentList.naver?blogId={naver_id}&logNo={log_no}",
                        f"https://blog.naver.com/PostView.naver?blogId={naver_id}&logNo={log_no}",
                    ):
                        try:
                            await page.goto(curl, wait_until="domcontentloaded", timeout=20000)
                            await asyncio.sleep(1.2)
                            if "mobileerror" in (page.url or "").lower():
                                continue
                            if await _type_comment_in_scope(page, text):
                                _print("첫 댓글(구매링크) PC 경로 등록 완료")
                                return True
                        except Exception:
                            continue
            except Exception as e:
                _print(f"첫 댓글 모바일 폴백 실패: {e}")

        _print("첫 댓글 영역을 찾지 못함 — 본문 구매링크는 유지됨")
    except Exception as e:
        _print(f"첫 댓글 스킵: {e}")
    return False


async def _post_naver_once(
    naver_id: str,
    naver_pw: str,
    title: str,
    body: str,
    tags: str,
    img_paths: List[str],
    video_path: Optional[str] = None,
    video_paths: Optional[List[str]] = None,
    youtube_urls: Optional[List[str]] = None,
    user_data_dir: Optional[str] = None,
    first_comment: str = "",
) -> bool:
    root = _login2_root()
    if not root:
        raise RuntimeError("login2 경로 없음")

    err = _ensure_playwright()
    if err:
        raise RuntimeError(err)

    root_s = str(root.resolve())
    if root_s not in sys.path:
        sys.path.insert(0, root_s)

    from playwright.async_api import async_playwright

    try:
        from browser_stealth import BROWSER_LAUNCH_ARGS, IGNORE_AUTOMATION_ARGS, apply_stealth_to_context
    except Exception:
        BROWSER_LAUNCH_ARGS = []
        IGNORE_AUTOMATION_ARGS = []
        apply_stealth_to_context = None

    from naver_module import NaverBlogPublisher, NaverBlogWriter
    from app.browser_visible import force_visible_env, launch_visible_persistent

    force_visible_env()

    # YouTube Studio/구글 로그인 창이 네이버 프로필을 가로채지 않게 정리
    try:
        from app.paths import PROJECT_ROOT
        from app.chrome_automation import kill_orphaned_chromedrivers

        kill_orphaned_chromedrivers(
            user_data_dir=str(PROJECT_ROOT / "chrome_user_profile_social")
        )
        _print("YouTube Studio/소셜 크롬 정리 후 네이버 글쓰기")
    except Exception:
        pass

    # login2 / AUTO BLOG 네이버 계정별 프로필
    try:
        from app.publish.login2_paths import naver_profile_dir

        profile = user_data_dir or naver_profile_dir(naver_id, root)
    except Exception:
        profile = user_data_dir or str(root / "chrome_profiles" / f"naver_{naver_id}")
    os.makedirs(profile, exist_ok=True)
    _print(f"프로필: {profile}")
    _print("크롬 창을 화면에 띄워 글쓰기를 보여 줍니다")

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

            await reveal_playwright(page, "네이버 글쓰기")
        except Exception:
            pass
        writer = NaverBlogWriter(page, _print)
        publisher = NaverBlogPublisher(page, _print)

        posted = False
        for attempt in range(1, 3):
            if attempt > 1:
                _print(f"글쓰기 재시도 ({attempt}/2)")
            frame = await writer.navigate_to_editor({"naver_id": naver_id, "naver_pw": naver_pw})
            publisher.page = writer.page
            if not frame:
                _print("에디터 진입 실패")
                continue
            imgs = [x for x in (img_paths or []) if x and os.path.isfile(x)]
            if imgs:
                try:
                    from app.content.image_markers import inject_article_image_markers, count_image_markers

                    body = inject_article_image_markers(body, count=len(imgs))
                    _print(f"본문 중간·끝 [IMAGE] 마커 {count_image_markers(body)}개 / 이미지 {len(imgs)}장")
                except Exception as e:
                    _print(f"이미지 마커 주입 스킵: {e}")
            vids: List[str] = []
            for vp in list(video_paths or []) + ([video_path] if video_path else []):
                if vp and os.path.isfile(vp) and vp not in vids:
                    vids.append(vp)
            primary = vids[0] if vids else None
            extras = vids[1:] if len(vids) > 1 else []
            if vids:
                _print(f"영상 첨부: {len(vids)}개 · " + ", ".join(os.path.basename(v) for v in vids[:4]))
            # 유튜브: insert_youtube_url 없으면 본문 말미에 URL 블록 부착
            yt_list = [u for u in (youtube_urls or []) if u and "youtu" in str(u).lower()]
            can_insert_yt = hasattr(writer, "insert_youtube_url") and callable(
                getattr(writer, "insert_youtube_url", None)
            )
            if yt_list and not can_insert_yt and "youtu" not in (body or "").lower():
                try:
                    from app.content.product_links import youtube_attach_block

                    body = (body or "").rstrip() + youtube_attach_block("", "", yt_list[0])
                    _print(f"유튜브 URL 본문 부착: {yt_list[0]}")
                except Exception as e:
                    body = (body or "").rstrip() + f"\n\n[시연 영상]\n{yt_list[0]}\n"
                    _print(f"유튜브 URL 본문 부착(폴백): {e}")
            if not await writer.write_content(frame, title, body, imgs):
                _print("본문 작성 실패")
                continue
            # 로컬 영상은 kwargs 없이 본문 후 업로드 (프로젝트 naver_module 시그니처)
            for i, vp in enumerate(([primary] if primary else []) + list(extras or []), start=1):
                if not vp:
                    continue
                try:
                    _print(f"영상 업로드 #{i}: {os.path.basename(vp)}")
                    if hasattr(writer, "upload_video"):
                        await writer.upload_video(frame, vp)
                except Exception as e:
                    _print(f"영상 업로드 #{i} 실패: {e}")
            if can_insert_yt:
                for j, yu in enumerate(yt_list[:4], start=1):
                    try:
                        _print(f"유튜브 삽입 #{j}: {yu}")
                        await writer.insert_youtube_url(frame, yu)
                    except Exception as e:
                        _print(f"유튜브 삽입 #{j} 실패: {e}")
            if not await publisher.open_publish_layer(frame):
                _print("발행 레이어 실패")
                continue
            await publisher.set_tags(frame, tags or "")
            await publisher.finalize_publish(frame)
            _print(f"포스팅 완료 ({naver_id})")
            posted = True
            if first_comment:
                try:
                    # 발행 후 내 블로그 최신글로 이동해 구매링크 댓글
                    await _leave_first_comment(writer.page, first_comment, naver_id=naver_id)
                except Exception as e:
                    _print(f"첫 댓글 후처리 스킵: {e}")
            break

        try:
            await asyncio.sleep(1.5)
            await browser.close()
        except Exception:
            pass
        return posted


async def _write_one_naver(
    writer,
    publisher,
    *,
    naver_id: str,
    naver_pw: str,
    title: str,
    body: str,
    tags: str,
    img_paths: List[str],
    video_path: Optional[str] = None,
    video_paths: Optional[List[str]] = None,
    youtube_urls: Optional[List[str]] = None,
    first_comment: str = "",
) -> bool:
    """열린 네이버 세션에서 글 1편 작성."""
    frame = await writer.navigate_to_editor({"naver_id": naver_id, "naver_pw": naver_pw})
    publisher.page = writer.page
    if not frame:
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
    vids: List[str] = []
    for vp in list(video_paths or []) + ([video_path] if video_path else []):
        if vp and os.path.isfile(vp) and vp not in vids:
            vids.append(vp)
    primary = vids[0] if vids else None
    extras = vids[1:] if len(vids) > 1 else []
    yt_list = [u for u in (youtube_urls or []) if u and "youtu" in str(u).lower()]
    can_insert_yt = hasattr(writer, "insert_youtube_url") and callable(
        getattr(writer, "insert_youtube_url", None)
    )
    if yt_list and not can_insert_yt and "youtu" not in (body_use or "").lower():
        try:
            from app.content.product_links import youtube_attach_block

            body_use = (body_use or "").rstrip() + youtube_attach_block("", "", yt_list[0])
        except Exception:
            body_use = (body_use or "").rstrip() + f"\n\n[시연 영상]\n{yt_list[0]}\n"
    if not await writer.write_content(frame, title, body_use, imgs):
        _print("본문 작성 실패")
        return False
    for i, vp in enumerate(([primary] if primary else []) + list(extras or []), start=1):
        if not vp:
            continue
        try:
            if hasattr(writer, "upload_video"):
                await writer.upload_video(frame, vp)
        except Exception as e:
            _print(f"영상 업로드 #{i} 실패: {e}")
    if can_insert_yt:
        for j, yu in enumerate(yt_list[:4], start=1):
            try:
                await writer.insert_youtube_url(frame, yu)
            except Exception as e:
                _print(f"유튜브 삽입 #{j} 실패: {e}")
    if not await publisher.open_publish_layer(frame):
        _print("발행 레이어 실패")
        return False
    await publisher.set_tags(frame, tags or "")
    await publisher.finalize_publish(frame)
    _print(f"포스팅 완료 ({naver_id})")
    if first_comment:
        try:
            await _leave_first_comment(writer.page, first_comment, naver_id=naver_id)
        except Exception as e:
            _print(f"첫 댓글 후처리 스킵: {e}")
    return True


async def _publish_naver_batch_async(
    naver_id: str,
    naver_pw: str,
    posts: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """네이버 계정 1세션 → N편 연속."""
    results: List[Dict[str, Any]] = []
    if not posts:
        return results
    root = _login2_root()
    if not root:
        return [{"posted": False, "message": "login2 경로 없음"} for _ in posts]
    err = _ensure_playwright()
    if err:
        return [{"posted": False, "message": err} for _ in posts]

    root_s = str(root.resolve())
    if root_s not in sys.path:
        sys.path.insert(0, root_s)

    from playwright.async_api import async_playwright

    try:
        from browser_stealth import BROWSER_LAUNCH_ARGS, IGNORE_AUTOMATION_ARGS, apply_stealth_to_context
    except Exception:
        BROWSER_LAUNCH_ARGS = []
        IGNORE_AUTOMATION_ARGS = []
        apply_stealth_to_context = None

    from naver_module import NaverBlogPublisher, NaverBlogWriter
    from app.browser_visible import force_visible_env, launch_visible_persistent

    force_visible_env()
    try:
        from app.publish.login2_paths import naver_profile_dir

        profile = naver_profile_dir(naver_id, root)
    except Exception:
        profile = str(root / "chrome_profiles" / f"naver_{naver_id}")
    os.makedirs(profile, exist_ok=True)

    _print(f"★ 네이버 세션 배치 ({naver_id}): {len(posts)}편 연속")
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

            await reveal_playwright(page, f"네이버 배치 {naver_id}")
        except Exception:
            pass
        writer = NaverBlogWriter(page, _print)
        publisher = NaverBlogPublisher(page, _print)

        for i, post in enumerate(posts, start=1):
            title = (post.get("title") or "")[:200]
            _print(f"── 네이버 {i}/{len(posts)} «{title[:36]}»")
            try:
                ok = await _write_one_naver(
                    writer,
                    publisher,
                    naver_id=naver_id,
                    naver_pw=naver_pw,
                    title=title,
                    body=post.get("body") or post.get("content") or "",
                    tags=post.get("tags") or post.get("hashtags") or "",
                    img_paths=list(post.get("images") or []),
                    video_path=post.get("video") or None,
                    video_paths=list(post.get("video_paths") or []) or None,
                    youtube_urls=list(post.get("youtube_urls") or ([post.get("youtube_url")] if post.get("youtube_url") else [])) or None,
                    first_comment=post.get("comment_funnel") or post.get("first_comment") or "",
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
    _print(f"★ 네이버 세션 종료 — 성공 {sum(1 for r in results if r.get('posted'))}/{len(results)}")
    return results


def publish_naver_batch(
    naver_id: str,
    naver_pw: str,
    posts: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """네이버: 접속 1번 → posts 전부 작성."""
    if not login2_available():
        return [{"posted": False, "message": "login2 미가용"} for _ in (posts or [])]
    if not naver_id:
        return [
            {
                "posted": False,
                "message": "NAVER ID 없음 — GUI 설정 또는 .env에 NAVER_ID_1~3 저장",
            }
            for _ in (posts or [])
        ]
    if not posts:
        return []
    _print(f"Playwright 네이버 배치 {len(posts)}편 ({naver_id})")
    try:
        from app.publish.async_bridge import run_coro_blocking

        return run_coro_blocking(_publish_naver_batch_async(naver_id, naver_pw or "", list(posts)))
    except Exception as e:
        return [{"posted": False, "message": f"naver batch 예외: {e}"} for _ in posts]


def publish_naver_with_login2(
    naver_id: str,
    naver_pw: str,
    title: str,
    body: str,
    tags: str = "",
    img_paths: Optional[List[str]] = None,
    video_path: Optional[str] = None,
    video_paths: Optional[List[str]] = None,
    youtube_urls: Optional[List[str]] = None,
    first_comment: str = "",
) -> Dict[str, Any]:
    """동기 래퍼 — GUI [글쓰기 시작] / 파이프라인에서 호출."""
    if not login2_available():
        return {"status": "failed", "posted": False, "message": "login2 미가용", "engine": "-"}
    if not naver_id:
        return {
            "status": "failed",
            "posted": False,
            "message": "NAVER ID 없음 — GUI 설정 또는 .env에 NAVER_ID_1~3 저장",
            "engine": "-",
        }

    _print(f"Playwright 글쓰기 시작: {naver_id} | {(title or '')[:40]}")
    try:
        from app.self_heal_agent import run_self_heal

        run_self_heal("before_login2_write")
    except Exception:
        pass

    def _once() -> bool:
        from app.publish.async_bridge import run_coro_blocking

        return run_coro_blocking(
            _post_naver_once(
                naver_id=naver_id,
                naver_pw=naver_pw or "",
                title=title,
                body=body,
                tags=tags or "",
                img_paths=list(img_paths or []),
                video_path=video_path,
                video_paths=list(video_paths or []) if video_paths else None,
                youtube_urls=list(youtube_urls or []) if youtube_urls else None,
                first_comment=first_comment or "",
            )
        )

    try:
        ok = _once()
    except Exception as e:
        _print(f"예외: {e}")
        try:
            from app.self_heal_agent import heal_write_error

            h = heal_write_error(f"login2 예외: {e}", platform="NAVER")
            _print(f"SELF_HEAL: {len(h.get('applied') or [])}건 — 글쓰기 재시도")
            if h.get("retry") and (os.getenv("WRITE_AUTO_RETRY") or "1").strip() not in ("0", "false", "no"):
                try:
                    ok = _once()
                    if ok:
                        return {
                            "status": "success",
                            "posted": True,
                            "message": "login2 치유 후 발행 완료",
                            "engine": "login2",
                            "healed": True,
                        }
                except Exception as e2:
                    return {
                        "status": "failed",
                        "posted": False,
                        "message": f"login2 예외(치유후): {e2}",
                        "engine": "login2",
                    }
        except Exception:
            pass
        return {"status": "failed", "posted": False, "message": f"login2 예외: {e}", "engine": "login2"}

    if ok:
        return {"status": "success", "posted": True, "message": "login2 Playwright 발행 완료", "engine": "login2"}

    # 실패 → 즉시 치유 후 1회 재시도
    try:
        from app.self_heal_agent import heal_write_error

        h = heal_write_error(
            "login2 발행 실패(2회) — 에디터/기기등록/발행버튼",
            platform="NAVER",
        )
        _print(f"SELF_HEAL: {len(h.get('applied') or [])}건 ({h.get('symptom')}) — 자동 재시도")
        if h.get("retry") and (os.getenv("WRITE_AUTO_RETRY") or "1").strip() not in ("0", "false", "no"):
            ok = _once()
            if ok:
                return {
                    "status": "success",
                    "posted": True,
                    "message": "login2 치유 후 발행 완료",
                    "engine": "login2",
                    "healed": True,
                }
    except Exception as e:
        _print(f"치유/재시도 예외: {e}")

    return {
        "status": "failed",
        "posted": False,
        "message": "login2 발행 실패(치유 후 재시도 포함) — 캡차/에디터/계정 확인",
        "engine": "login2",
    }
