"""네이버1/2/3 · 티스토리 · 블로거 서이추(이웃/구독) + 글 내용 맞춤 답글."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import random
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains

from app.chrome_automation import create_chrome_driver, safe_print, dismiss_any_alert


def contextual_comment(
    *,
    title: str = "",
    keyword: str = "",
    product: str = "",
    snippet: str = "",
) -> str:
    """이웃 글 제목/키워드/제품에 맞춘 자연스러운 답글 (+내 블로그 방문 유도)."""
    try:
        from app.social.seichu import contextual_comment as _ctx

        return _ctx(
            title=title,
            keyword=keyword,
            product=product,
            snippet=snippet,
            invite_own_blog=True,
        )
    except Exception:
        pass
    topic = (title or keyword or product or "글").strip()
    topic = re.sub(r"\s+", " ", topic)[:36]
    product = (product or "").strip()
    kw = (keyword or "").strip()
    lower = f"{title} {keyword} {snippet} {product}".lower()

    if any(x in lower for x in ("코팅", "유리막", "발수", "광택", "디테일")):
        pool = [
            f"「{topic}」내용 중 시공 순서 정리된 부분이 특히 도움이 됐어요. 실사용 팁 감사합니다!",
            f"{kw or '코팅'} 관점에서 실패 포인트까지 짚어 주셔서 초보에게 유익합니다. 좋은 글 잘 보고 갑니다.",
            f"발수·광택 체감 설명이 구체적이네요. 「{topic}」 저장해 두고 따라 해 볼게요.",
        ]
    elif any(x in lower for x in ("바이크", "헬멧", "오토바이", "스쿠터")):
        pool = [
            f"바이크 관리 글 잘 봤습니다. 「{topic}」처럼 카울/헬멧 관리 포인트가 와닿아요.",
            f"라이딩 후 관리 루틴이 정리돼 있어 참고가 됩니다. 서로이웃 신청했어요!",
        ]
    elif any(x in lower for x in ("리빙", "소파", "싱크", "인덕션", "가전", "욕실")):
        pool = [
            f"리빙 코팅/관리 팁이 실용적이네요. 「{topic}」 내용 덕분에 적용 순서가 명확해졌어요.",
            f"생활 오염 관리 관점이 좋아 스크랩해 둡니다. 유익한 정보 감사합니다!",
        ]
    else:
        pool = [
            f"「{topic}」 잘 읽었습니다. 핵심이 두괄식으로 정리돼 있어 이해하기 쉬웠어요.",
            f"실사용 관점 글이라 신뢰가 갑니다. {product + ' 관련해서 ' if product else ''}자주 소통해요!",
            f"구체적인 팁 감사합니다. 「{topic}」 내용 참고해서 저도 실천해 볼게요.",
            f"좋은 정보 공유 감사해요. 서로이웃 신청하고 갑니다!",
        ]
    comment = random.choice(pool)
    if random.random() < 0.7:
        comment += " 제 블로그에도 놀러 와 주시면 댓글로 소통해요!"
    return comment


class NaverSocialEngagementBot:
    def __init__(self):
        self.driver = None

    def _ensure_driver(self, profile_dir: str = None):
        if self.driver is not None:
            return self.driver
        base = str(PROJECT_ROOT)
        profile = profile_dir or os.path.join(base, "chrome_user_profile")
        self.driver = create_chrome_driver(user_data_dir=profile, maximized=True)
        return self.driver

    def close(self):
        if self.driver is not None:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def run_after_posting(
        self,
        naver_id: str = "",
        naver_pw: str = "",
        max_neighbors: int = 8,
        max_comments: int = 8,
        context: Optional[Dict[str, str]] = None,
        profile_dir: str = None,
        close_after: bool = True,
    ):
        """포스팅 완료 후 서이추 + 맞춤 댓글."""
        from app.chrome_automation import chrome_automation_engine

        uid = naver_id or os.getenv("NAVER_ID_1", "")
        upw = naver_pw or os.getenv("NAVER_PW_1", "")
        ctx = context or {}
        if not uid:
            safe_print("[서이추] 네이버 계정이 없어 이웃소통을 건너뜁니다.")
            return {"neighbors": 0, "comments": 0}

        safe_print("\n=======================================================")
        safe_print(f"🤝 [서이추/댓글] {uid} — 내용 맞춤 답글")
        safe_print("=======================================================\n")

        driver = self._ensure_driver(profile_dir)
        try:
            chrome_automation_engine.naver_login_full(driver, uid, upw)
            neighbors = self._add_buddy_neighbors(driver, max_neighbors, ctx)
            comments = self._leave_topic_comments(driver, max_comments, ctx)
            safe_print(f"[서이추] {uid} 완료 — 이웃신청 {neighbors}건, 댓글 {comments}건")
            return {"neighbors": neighbors, "comments": comments, "account": uid}
        except Exception as e:
            safe_print(f"[서이추] 예외({uid}): {e}")
            return {"neighbors": 0, "comments": 0, "error": str(e), "account": uid}
        finally:
            if close_after:
                self.close()

    def _search_keywords(self, ctx: Dict[str, str]) -> List[str]:
        kw = (ctx.get("keyword") or "").strip()
        prod = (ctx.get("product") or "").strip()
        base = [x for x in [kw, prod, "유리막코팅", "셀프세차", "디테일링", "자동차광택", "바이크코팅"] if x]
        # 중복 제거 유지 순서
        out, seen = [], set()
        for x in base:
            if x not in seen:
                seen.add(x)
                out.append(x)
        return out[:6]

    def _add_buddy_neighbors(self, driver, max_count: int, ctx: Dict[str, str]) -> int:
        keywords = self._search_keywords(ctx)
        done = 0
        for kw in keywords:
            if done >= max_count:
                break
            try:
                driver.get(
                    f"https://search.naver.com/search.naver?where=blog&query={quote(kw)}"
                )
                time.sleep(2.5)
                dismiss_any_alert(driver)
                if "mobileerror" in (driver.current_url or "").lower():
                    continue
                links = driver.find_elements(
                    By.CSS_SELECTOR, "a.title_link, a.api_txt_lines, a[href*='blog.naver.com']"
                )
                hrefs = []
                for a in links:
                    href = a.get_attribute("href") or ""
                    if "m.blog.naver.com" in href:
                        href = href.replace("m.blog.naver.com", "blog.naver.com")
                    if "blog.naver.com" in href and href not in hrefs and "BuddyAdd" not in href:
                        hrefs.append(href)
                for href in hrefs[:4]:
                    if done >= max_count:
                        break
                    if self._try_buddy_add(driver, href):
                        done += 1
                        time.sleep(1.2)
            except Exception as e:
                safe_print(f"[서이추] 키워드 '{kw}' 처리 알림: {e}")
        return done

    def _try_buddy_add(self, driver, post_url: str) -> bool:
        try:
            from app.social.seichu import click_buddy_add, neighbor_invite_message

            driver.get(post_url)
            time.sleep(2.0)
            dismiss_any_alert(driver)
            ok = click_buddy_add(
                driver,
                message=neighbor_invite_message(),
                prefer_blog_home=True,
            )
            if ok:
                safe_print(f"[서이추] ✅ 서로이웃 신청: {post_url[:60]}")
            return ok
        except Exception:
            pass
        return False

    def _leave_topic_comments(self, driver, max_count: int, ctx: Dict[str, str]) -> int:
        keywords = self._search_keywords(ctx) or ["셀프 유리막코팅", "자동차 광택", "세차 후기"]
        done = 0
        for kw in keywords:
            if done >= max_count:
                break
            try:
                driver.get(f"https://search.naver.com/search.naver?where=blog&query={quote(kw)}")
                time.sleep(2.0)
                links = driver.find_elements(
                    By.CSS_SELECTOR, "a.title_link, a.api_txt_lines, a[href*='blog.naver.com']"
                )
                hrefs = []
                titles = {}
                for a in links:
                    href = a.get_attribute("href") or ""
                    if "blog.naver.com" in href and href not in hrefs:
                        hrefs.append(href)
                        titles[href] = (a.text or "").strip()
                for href in hrefs[:3]:
                    if done >= max_count:
                        break
                    if self._post_comment(
                        driver,
                        href,
                        title=titles.get(href, ""),
                        keyword=kw,
                        product=ctx.get("product") or "",
                    ):
                        done += 1
                        time.sleep(1.5)
            except Exception as e:
                safe_print(f"[댓글] 키워드 '{kw}' 처리 알림: {e}")
        return done

    def _post_comment(
        self,
        driver,
        post_url: str,
        title: str = "",
        keyword: str = "",
        product: str = "",
    ) -> bool:
        try:
            driver.get(post_url)
            time.sleep(2.2)
            dismiss_any_alert(driver)
            page_title = title
            try:
                if not page_title:
                    page_title = (driver.title or "").split(":")[0].strip()
            except Exception:
                pass
            try:
                driver.switch_to.default_content()
                frames = driver.find_elements(By.CSS_SELECTOR, "iframe")
                for fr in frames:
                    try:
                        driver.switch_to.default_content()
                        driver.switch_to.frame(fr)
                        if driver.find_elements(By.CSS_SELECTOR, "textarea, div[contenteditable='true']"):
                            break
                    except Exception:
                        driver.switch_to.default_content()
            except Exception:
                pass

            comment = contextual_comment(title=page_title, keyword=keyword, product=product)
            # 공감(하트) 먼저
            try:
                from app.social.seichu import click_sympathy

                if click_sympathy(driver):
                    safe_print("[서이추] 공감 ✅")
            except Exception:
                pass
            boxes = driver.find_elements(
                By.CSS_SELECTOR,
                "textarea.u_cbox_text, textarea.__uis_cbox_textarea, textarea[placeholder*='댓글'], "
                "textarea, div[contenteditable='true'][role='textbox'], div[contenteditable='true']",
            )
            for box in boxes:
                try:
                    if not box.is_displayed():
                        continue
                    box.click()
                    time.sleep(0.25)
                    tag = (box.tag_name or "").lower()
                    if tag == "textarea":
                        try:
                            box.clear()
                        except Exception:
                            pass
                        box.send_keys(comment)
                    else:
                        try:
                            driver.execute_script(
                                "arguments[0].focus(); arguments[0].innerText = arguments[1];"
                                "arguments[0].dispatchEvent(new Event('input', {bubbles:true}));",
                                box,
                                comment,
                            )
                        except Exception:
                            box.send_keys(comment)
                    time.sleep(0.45)
                    clicked = False
                    for btn in driver.find_elements(
                        By.CSS_SELECTOR,
                        "button.u_cbox_btn_upload, button.__uis_cbox_btn_upload, button, a, input[type='submit']",
                    ):
                        bt = (btn.text or btn.get_attribute("value") or "").strip()
                        if bt in ("등록", "댓글등록", "작성", "입력", "댓글 등록"):
                            if btn.is_displayed():
                                btn.click()
                                clicked = True
                                break
                    if not clicked:
                        ActionChains(driver).send_keys(Keys.ENTER).perform()
                    time.sleep(1.0)
                    safe_print(f"[댓글] ✅ 맞춤답글: {comment[:40]}…")
                    driver.switch_to.default_content()
                    return True
                except Exception:
                    continue
            driver.switch_to.default_content()
        except Exception:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
        return False


def _run_tistory_engagement(max_actions: int = 8, context: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """login2 tistory_visit 구독+맞춤 댓글 (수동 로그인 세션 재사용 가능)."""
    ctx = context or {}
    messages = [
        contextual_comment(
            title=ctx.get("title") or "",
            keyword=ctx.get("keyword") or "",
            product=ctx.get("product") or "",
        )
        for _ in range(8)
    ]
    t_id = (os.getenv("TISTORY_ID") or os.getenv("TISTORY_EMAIL") or "").strip()
    t_pw = (os.getenv("TISTORY_PW") or "").strip()
    # 수동 로그인 모드: ID/PW 없어도 세션 있으면 진행 시도 (빈 문자열 전달)
    try:
        from app.publish.tistory_bridge import _login2_root
        import sys
        import asyncio

        root = _login2_root()
        if not root:
            safe_print("[티스토리 서이추] login2 경로 없음 — 스킵")
            return {"ok": False, "reason": "no_login2"}
        root_s = str(root.resolve())
        if root_s not in sys.path:
            sys.path.insert(0, root_s)
        from tistory_visit import run_tistory_neighbor_comment

        try:
            from app.job_progress import report as _job

            _job("서이추 티스토리", "구독·맞춤 댓글 (로그인 세션)")
        except Exception:
            pass
        try:
            from app.browser_visible import force_visible_env

            force_visible_env()
        except Exception:
            pass
        safe_print("[티스토리 서이추] 크롬 창을 띄워 구독·맞춤 댓글 시작 (로그인 세션 필요)")

        async def _go():
            return await run_tistory_neighbor_comment(
                t_id=t_id or "manual",
                t_pw=t_pw or "manual",
                logger=lambda m: safe_print(f"[티스토리 서이추] {m}"),
                max_actions=max_actions,
                messages=messages,
            )

        result = asyncio.run(_go())
        return {"ok": True, "result": result}
    except Exception as e:
        safe_print(f"[티스토리 서이추] 실패: {e}")
        return {"ok": False, "error": str(e)}


def _run_blogger_engagement(max_comments: int = 5, context: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Blogger 공개 글에 맞춤 댓글 (로그인 세션 필요)."""
    ctx = context or {}
    kw = (ctx.get("keyword") or ctx.get("product") or "car coating").strip()
    base = str(PROJECT_ROOT)
    profile = os.path.join(base, "chrome_user_profile_blogger")
    driver = None
    done = 0
    try:
        driver = create_chrome_driver(user_data_dir=profile, maximized=True)
        try:
            from app.config import canonical_blogger_comments_url
            from app.job_progress import report as _job

            comments_url = canonical_blogger_comments_url()
            _job(
                "Blogger 댓글함",
                comments_url,
                agent="Blogger/Chrome",
                mode="직렬",
                stage="seichu",
                framework="draft.blogger.com/u/1/comments",
            )
            safe_print(f"[블로거] 필수 직접 진입: {comments_url}")
            driver.get(comments_url)
            time.sleep(3.0)
        except Exception as e:
            safe_print(f"[블로거] 댓글함 진입 실패 → 검색 폴백: {e}")
        # 이어서 관련 블로그스팟 글에도 맞춤 댓글
        q = quote(f"{kw} site:blogspot.com")
        driver.get(f"https://www.google.com/search?q={q}&hl=ko")
        time.sleep(2.5)
        links = driver.find_elements(By.CSS_SELECTOR, "a[href*='blogspot.com']")
        hrefs = []
        for a in links:
            href = a.get_attribute("href") or ""
            if "blogspot.com" in href and href not in hrefs and "/search?" not in href:
                hrefs.append(href)
        for href in hrefs[: max_comments * 2]:
            if done >= max_comments:
                break
            try:
                driver.get(href)
                time.sleep(2.0)
                title = ""
                try:
                    title = (driver.title or "").split("-")[0].strip()
                except Exception:
                    pass
                comment = contextual_comment(
                    title=title,
                    keyword=ctx.get("keyword") or "",
                    product=ctx.get("product") or "",
                )
                boxes = driver.find_elements(
                    By.CSS_SELECTOR,
                    "textarea#comment-editor, textarea[name='commentBody'], textarea, div[contenteditable='true']",
                )
                posted = False
                for box in boxes:
                    try:
                        if not box.is_displayed():
                            continue
                        box.click()
                        box.send_keys(comment)
                        time.sleep(0.3)
                        for btn in driver.find_elements(By.CSS_SELECTOR, "button, input[type='submit'], a"):
                            bt = (btn.text or btn.get_attribute("value") or "").strip().lower()
                            if any(x in bt for x in ("게시", "publish", "등록", "post comment", "댓글")):
                                if btn.is_displayed():
                                    btn.click()
                                    posted = True
                                    break
                        if posted:
                            break
                    except Exception:
                        continue
                if posted:
                    done += 1
                    safe_print(f"[블로거 댓글] ✅ {comment[:40]}…")
                    time.sleep(1.5)
            except Exception:
                continue
        # 가벼운 '이웃' 대체: 프로필/팔로우 버튼이 있으면 클릭
        follows = 0
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, "a, button, span"):
                t = (el.text or "").strip().lower()
                if t in ("follow", "팔로우", "구독"):
                    if el.is_displayed():
                        el.click()
                        follows += 1
                        time.sleep(0.8)
                        if follows >= 3:
                            break
        except Exception:
            pass
        safe_print(f"[블로거 서이추] 댓글 {done}건, 팔로우 {follows}건")
        return {"comments": done, "follows": follows}
    except Exception as e:
        safe_print(f"[블로거 서이추] 실패: {e}")
        return {"comments": 0, "error": str(e)}
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass


def run_all_platform_engagement(
    max_neighbors: int = 6,
    max_comments: int = 6,
    context: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """네이버1→2→3 → 티스토리 → 구글 블로거. login2 공감·하드댓글·이웃."""
    ctx = context or {}
    safe_print("\n========== 전 플랫폼 서이추·맞춤 답글 ==========")
    summary: Dict[str, Any] = {}
    try:
        from app.social.seichu import run_auto_seichu_after_write

        summary = run_auto_seichu_after_write(
            ctx,
            max_posts=max(int(max_neighbors or 6), int(max_comments or 6), 6),
        )
    except Exception as e:
        safe_print(f"[서이추] SeichuBot 실패: {e}")
        summary = {"error": str(e)}
    safe_print("========== 서이추·맞춤 답글 종료 ==========\n")
    return summary


naver_social_bot = NaverSocialEngagementBot()
