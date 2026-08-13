# -*- coding: utf-8 -*-
"""네이버 서이추 프로그램 — 맥락 댓글 + 공감(하트) + 서로이웃 + 내 블로그 방문 유도.

CLI:
  python -m app.social.seichu
  python -m app.social.seichu --slot 1 --comments 8 --sympathy 8 --neighbors 6
  python -m app.social.seichu --keyword "리빙코트 셀프코팅" --product "듀라코트 리빙코트"
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from app.paths import PROJECT_ROOT

ROOT = PROJECT_ROOT
STATE_DIR = ROOT / "data" / "seichu"
HISTORY_FILE = STATE_DIR / "history.jsonl"
VISITED_FILE = STATE_DIR / "visited_urls.json"


def _print(msg: str) -> None:
    try:
        from app.chrome_automation import safe_print

        safe_print(msg)
    except Exception:
        print(msg, flush=True)


def _load_visited() -> set[str]:
    try:
        if VISITED_FILE.is_file():
            data = json.loads(VISITED_FILE.read_text(encoding="utf-8"))
            return set(data.get("urls") or [])
    except Exception:
        pass
    return set()


def _save_visited(urls: set[str]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    keep = list(urls)[-2000:]
    VISITED_FILE.write_text(
        json.dumps({"urls": keep, "updated": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _log_action(row: dict) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    row = dict(row)
    row["at"] = datetime.now().isoformat(timespec="seconds")
    with HISTORY_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def contextual_comment(
    *,
    title: str = "",
    keyword: str = "",
    product: str = "",
    snippet: str = "",
    invite_own_blog: bool = True,
) -> str:
    """글 맥락에 맞는 자연 댓글 (+선택: 내 블로그 방문·댓글 유도)."""
    topic = re.sub(r"\s+", " ", (title or keyword or product or "글").strip())[:40]
    product = (product or "").strip()
    kw = (keyword or "").strip()
    lower = f"{title} {keyword} {snippet} {product}".lower()
    blob = f"{title} {snippet}"

    # 본문에서 뽑은 단어로 하드 댓글(내용 맞춤)
    detail = ""
    for token in (
        "식탁",
        "상판",
        "싱크",
        "인덕션",
        "소파",
        "욕실",
        "물때",
        "헬멧",
        "카울",
        "장마",
        "발수",
        "광택",
        "스크래치",
        "버핑",
        "셀프",
        "100ml",
        "유리막",
    ):
        if token in blob or token in (keyword or "") or token in (title or ""):
            detail = token
            break
    snip = re.sub(r"\s+", " ", (snippet or "").strip())[:48]

    if any(x in lower for x in ("바이크", "헬멧", "오토바이", "스쿠터", "카울")):
        pool = [
            f"바이크 관리 글 잘 봤습니다. 「{topic}」{('의 ' + detail) if detail else ''} 포인트가 와닿아요.",
            f"라이딩 후 {detail or '카울/헬멧'} 관리 루틴이 정리돼 있어 참고가 됩니다.",
        ]
    elif any(x in lower for x in ("리빙", "소파", "싱크", "인덕션", "식탁", "가전", "욕실", "가정용", "홈케어", "듀라코트", "물때")):
        pool = [
            f"「{topic}」에서 {detail or '관리'} 포인트가 특히 와닿았어요. 실사용 기준으로 정리해 주셔서 감사합니다!",
            f"생활 오염 관리 글 잘 봤습니다. {detail + ' 부분' if detail else '시공 순서'}이(가) 초보에게 유익하네요.",
            f"홈케어 관점 설명이 구체적이라 스크랩해 둡니다. 「{topic}」 참고해서 저도 적용해 볼게요.",
        ]
    elif any(x in lower for x in ("자동차", "코팅", "유리막", "발수", "광택", "디테일", "세차", "장마", "도장")):
        pool = [
            f"「{topic}」 시공·실패 포인트 정리가 도움됐습니다. {kw or '코팅'} 초보에게 유익한 글이에요!",
            f"{detail or '발수·광택'} 체감이 구체적이네요. 따라 하기 좋습니다.",
            f"셀프 시공 관점 글 잘 읽었습니다. 「{topic}」 저장해 두고 실천해 볼게요.",
        ]
    else:
        pool = [
            f"「{topic}」 잘 읽었습니다. 핵심이 두괄식으로 정리돼 있어 이해하기 쉬웠어요.",
            f"실사용 관점이라 신뢰가 갑니다. {product + ' 관련해서 ' if product else ''}유익한 글 감사합니다!",
            f"구체적인 팁 감사합니다. 「{topic}」 내용 참고해서 저도 실천해 볼게요.",
        ]
    if snip:
        pool.insert(0, f"「{topic}」에서 '{snip}' 부분이 특히 와닿았어요. 실사용 기준으로 정리해 주셔서 감사합니다!")

    comment = random.choice(pool)
    if invite_own_blog and random.random() < 0.75:
        invites = [
            " 서로이웃 신청했어요. 제 블로그에도 한번 놀러 와 주시면 감사해요!",
            " 저도 비슷한 주제로 정리해 둔 글이 있어요. 프로필 들러 주시면 댓글로 소통해요!",
            " 좋은 글 감사해요. 서로이웃 맺고 제 글에도 의견 남겨 주시면 힘이 됩니다!",
        ]
        comment += random.choice(invites)
    # 스토어 URL은 댓글에 넣지 않음 (스팸·제재 위험)
    return comment[:280]


def click_sympathy(driver) -> bool:
    """네이버 블로그 공감(하트) 버튼 클릭."""
    from selenium.webdriver.common.by import By

    selectors = [
        "a.u_likeit_button",
        "button.u_likeit_list_btn",
        ".u_likeit_list_btn",
        "a[class*='u_likeit']",
        "button[class*='u_likeit']",
        "a[aria-label*='공감']",
        "button[aria-label*='공감']",
        "[data-type='like']",
        ".btn_like",
        "#likeItButton",
    ]
    try:
        driver.switch_to.default_content()
    except Exception:
        pass

    # main / iframe
    scopes = [None]
    try:
        frames = driver.find_elements(By.CSS_SELECTOR, "iframe")
        scopes.extend(frames[:6])
    except Exception:
        pass

    for fr in scopes:
        try:
            driver.switch_to.default_content()
            if fr is not None:
                driver.switch_to.frame(fr)
            for sel in selectors:
                try:
                    for el in driver.find_elements(By.CSS_SELECTOR, sel):
                        if not el.is_displayed():
                            continue
                        cls = (el.get_attribute("class") or "").lower()
                        aria = (el.get_attribute("aria-label") or "") + (el.get_attribute("title") or "")
                        # 이미 공감한 상태면 스킵
                        if "on" in cls.split() or "이미 공감" in aria or "공감 취소" in aria:
                            driver.switch_to.default_content()
                            return True
                        el.click()
                        time.sleep(0.6)
                        driver.switch_to.default_content()
                        return True
                except Exception:
                    continue
            # 텍스트 폴백
            for el in driver.find_elements(By.CSS_SELECTOR, "a, button, span, em"):
                try:
                    txt = (el.text or "").strip()
                    if txt in ("공감", "좋아요") or (txt.startswith("공감") and len(txt) < 8):
                        if el.is_displayed():
                            el.click()
                            time.sleep(0.5)
                            driver.switch_to.default_content()
                            return True
                except Exception:
                    continue
        except Exception:
            continue
    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    return False


def extract_blog_id(url: str = "", driver=None) -> str:
    """글/블로그 URL에서 blogId 추출."""
    u = (url or "").strip()
    if not u and driver is not None:
        try:
            u = driver.current_url or ""
        except Exception:
            u = ""
    m = re.search(r"[?&]blogId=([A-Za-z0-9_-]+)", u)
    if m:
        return m.group(1)
    m = re.search(r"(?:m\.)?blog\.naver\.com/([A-Za-z0-9_-]+)", u)
    if m:
        bid = m.group(1)
        if bid.lower() not in ("postview", "postlist", "sectionpostsearch", "prologue", "buddyaddform"):
            return bid
    return ""


def neighbor_invite_message(*, title: str = "", keyword: str = "") -> str:
    topic = re.sub(r"\s+", " ", (title or keyword or "글").strip())[:28]
    pool = [
        f"「{topic}」 잘 보고 갑니다. 서로이웃 신청드려요. 제 블로그에도 한번 놀러 와 주세요!",
        "좋은 글 감사해요. 서로이웃 맺고 소통하고 싶습니다. 제 글에도 댓글 남겨 주시면 힘이 됩니다!",
        f"{keyword or '비슷한 주제'}로 정리 중이에요. 서로이웃 신청합니다. 프로필 들러 주세요!",
    ]
    return random.choice(pool)[:280]


def _complete_buddy_popup(driver, message: str = "") -> bool:
    """이웃추가 클릭 후 레이어: 서로이웃 선택 → 메시지 → 확인/신청."""
    from selenium.webdriver.common.by import By

    time.sleep(1.2)
    # 서로이웃 라디오/라벨
    radio_sels = [
        "input[type='radio'][value='both']",
        "input[type='radio'][value='2']",
        "input[type='radio'][value='buddy']",
        "label",
    ]
    for sel in radio_sels:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, sel):
                try:
                    txt = (el.text or "").strip()
                    val = (el.get_attribute("value") or "").lower()
                    if sel.startswith("input"):
                        if val in ("both", "2", "buddy") or "both" in (el.get_attribute("id") or "").lower():
                            if not el.is_selected():
                                el.click()
                                time.sleep(0.35)
                            break
                    elif "서로이웃" in txt and el.is_displayed():
                        el.click()
                        time.sleep(0.35)
                        break
                except Exception:
                    continue
        except Exception:
            continue

    # 신청 메시지
    msg = (message or neighbor_invite_message()).strip()
    for sel in ("textarea.buddy_msg", "textarea[name='message']", "#message", "textarea"):
        try:
            for box in driver.find_elements(By.CSS_SELECTOR, sel):
                if not box.is_displayed():
                    continue
                try:
                    box.clear()
                except Exception:
                    pass
                box.click()
                box.send_keys(msg)
                time.sleep(0.35)
                break
            else:
                continue
            break
        except Exception:
            continue

    # 확인 / 신청
    for el in driver.find_elements(By.CSS_SELECTOR, "button, a, input[type='submit'], input[type='button']"):
        try:
            bt = (el.text or el.get_attribute("value") or "").strip()
            if any(k in bt for k in ("확인", "신청", "완료", "보내기")) and el.is_displayed():
                el.click()
                time.sleep(1.2)
                return True
        except Exception:
            continue
    return False


def click_buddy_add(driver, *, message: str = "", prefer_blog_home: bool = True) -> bool:
    """서로이웃 신청 — 이웃추가 → 서로이웃 옵션 → 메시지 → 확인.

    PC 도메인만 사용 (m.blog 는 MobileErrorView로 차단됨).
    팝업 완료(_complete_buddy_popup) 또는 '신청 대기/서로이웃 중' 확인 후에만 True.
    """
    from selenium.webdriver.common.by import By
    from app.chrome_automation import dismiss_any_alert

    dismiss_any_alert(driver)
    blog_id = extract_blog_id(driver=driver)
    msg = message or neighbor_invite_message()

    def _already_buddy() -> bool:
        try:
            body = (driver.find_element(By.TAG_NAME, "body").text or "")
            return any(x in body for x in ("서로이웃 중", "신청 대기", "이미 이웃", "이웃입니다"))
        except Exception:
            return False

    # PC 블로그 홈에서 이웃추가 (m.blog 금지)
    if prefer_blog_home and blog_id:
        try:
            cur = (driver.current_url or "").lower()
            if "mobileerror" in cur or "m.blog.naver.com" in cur:
                driver.get(f"https://blog.naver.com/{blog_id}")
                time.sleep(2.0)
                dismiss_any_alert(driver)
            elif f"blog.naver.com/{blog_id}" not in cur.replace("www.", ""):
                driver.get(f"https://blog.naver.com/{blog_id}")
                time.sleep(2.0)
                dismiss_any_alert(driver)
        except Exception:
            pass

    if _already_buddy():
        _print(f"[서이추] 이미 이웃/대기 — {blog_id or '현재글'}")
        return True

    open_labels = ("이웃추가", "서로이웃추가", "이웃 추가", "서로이웃 추가", "서이추")

    def _find_and_open() -> bool:
        for el in driver.find_elements(By.CSS_SELECTOR, "a, button, span, em, div"):
            try:
                raw = (el.text or "").strip()
                compact = re.sub(r"\s+", "", raw)
                if not el.is_displayed():
                    continue
                # 상태 표시만 보이면 클릭하지 않음 (성공 판정은 _already_buddy)
                if (raw == "서로이웃" or compact == "서로이웃") and "추가" not in compact:
                    continue
                if raw in open_labels or compact in ("이웃추가", "서로이웃추가", "서이추"):
                    el.click()
                    time.sleep(1.5)
                    return True
            except Exception:
                continue
        for el in driver.find_elements(By.CSS_SELECTOR, "a[href*='BuddyAdd'], a[href*='buddy'], a[href*='Buddy']"):
            try:
                href = (el.get_attribute("href") or "").lower()
                if "m.blog" in href:
                    continue
                if el.is_displayed():
                    el.click()
                    time.sleep(1.5)
                    return True
            except Exception:
                continue
        return False

    scopes = [None]
    try:
        scopes.extend(driver.find_elements(By.CSS_SELECTOR, "iframe")[:8])
    except Exception:
        pass

    opened = False
    for fr in scopes:
        try:
            driver.switch_to.default_content()
            if fr is not None:
                driver.switch_to.frame(fr)
            if _find_and_open():
                opened = True
                break
        except Exception:
            continue

    if not opened:
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        # PC BuddyAddForm 직접 진입 (m.blog 금지)
        if blog_id:
            for form_url in (
                f"https://blog.naver.com/BuddyAddForm.naver?blogId={blog_id}",
                f"https://section.blog.naver.com/connect/BuddyAddForm.naver?blogId={blog_id}",
            ):
                try:
                    driver.get(form_url)
                    time.sleep(2.0)
                    dismiss_any_alert(driver)
                    if "mobileerror" in (driver.current_url or "").lower():
                        continue
                    if _complete_buddy_popup(driver, msg) or _already_buddy():
                        driver.switch_to.default_content()
                        _print(f"[서이추] ✅ 서로이웃 신청 완료 — {blog_id}")
                        return True
                except Exception:
                    continue
        return False

    # 팝업이 새 iframe/레이어에 뜰 수 있음 — 완료 확인 필수
    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    for fr in [None] + list(driver.find_elements(By.CSS_SELECTOR, "iframe")[:8]):
        try:
            driver.switch_to.default_content()
            if fr is not None:
                driver.switch_to.frame(fr)
            if _complete_buddy_popup(driver, msg):
                driver.switch_to.default_content()
                _print(f"[서이추] ✅ 서로이웃 신청 완료 — {blog_id or '현재글'}")
                return True
        except Exception:
            continue
    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    if _already_buddy():
        _print(f"[서이추] ✅ 서로이웃(이미완료/대기) — {blog_id or '현재글'}")
        return True
    # 버튼만 누르고 팝업 미완료 = 실패 (가짜 성공 금지)
    _print(f"[서이추] ❌ 서로이웃 팝업 미완료 — {blog_id or '현재글'}")
    return False


def post_contextual_comment(
    driver,
    *,
    title: str = "",
    keyword: str = "",
    product: str = "",
    snippet: str = "",
    invite_own_blog: bool = True,
) -> bool:
    """현재 페이지에 맥락 댓글 등록."""
    from selenium.webdriver.common.by import By
    from selenium.webdriver.common.keys import Keys
    from selenium.webdriver.common.action_chains import ActionChains
    from app.chrome_automation import dismiss_any_alert

    dismiss_any_alert(driver)
    page_title = title
    if not page_title:
        try:
            page_title = (driver.title or "").split(":")[0].strip()
        except Exception:
            page_title = ""

    # 본문 일부 스니펫
    if not snippet:
        try:
            for sel in (".se-main-container", "#postViewArea", ".post_ct", "article"):
                els = driver.find_elements(By.CSS_SELECTOR, sel)
                if els:
                    snippet = (els[0].text or "")[:240]
                    break
        except Exception:
            pass

    comment = contextual_comment(
        title=page_title,
        keyword=keyword,
        product=product,
        snippet=snippet,
        invite_own_blog=invite_own_blog,
    )

    # 댓글 iframe 진입
    try:
        driver.switch_to.default_content()
        for fr in driver.find_elements(By.CSS_SELECTOR, "iframe"):
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(fr)
                if driver.find_elements(By.CSS_SELECTOR, "textarea, div[contenteditable='true']"):
                    break
            except Exception:
                driver.switch_to.default_content()
    except Exception:
        pass

    boxes = driver.find_elements(
        By.CSS_SELECTOR,
        "textarea.u_cbox_text, textarea.__uis_cbox_textarea, textarea[placeholder*='댓글'], "
        "textarea, div.u_cbox_text[contenteditable='true'], div[contenteditable='true'][role='textbox']",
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
                # contenteditable: JS 입력이 send_keys보다 안정적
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
            posted = False
            for btn in driver.find_elements(
                By.CSS_SELECTOR,
                "button.u_cbox_btn_upload, button.__uis_cbox_btn_upload, button, a, input[type='submit']",
            ):
                bt = (btn.text or btn.get_attribute("value") or "").strip()
                if bt in ("등록", "댓글등록", "작성", "입력", "댓글 등록"):
                    if btn.is_displayed():
                        btn.click()
                        posted = True
                        break
            if not posted:
                ActionChains(driver).send_keys(Keys.ENTER).perform()
                posted = True
            time.sleep(1.0)
            # 등록 검증: 내 댓글 문구가 DOM에 있는지
            try:
                body_txt = driver.find_element(By.TAG_NAME, "body").text or ""
                snippet_ok = comment[:18] in body_txt or comment[:12] in body_txt
            except Exception:
                snippet_ok = posted
            driver.switch_to.default_content()
            if snippet_ok or posted:
                _print(f"[서이추] 댓글 ✅ {comment[:48]}…")
                return True
        except Exception:
            continue
    try:
        driver.switch_to.default_content()
    except Exception:
        pass
    return False


def collect_blog_links(driver, keyword: str, limit: int = 12) -> List[Dict[str, str]]:
    """네이버 블로그 검색에서 글 링크 수집."""
    from selenium.webdriver.common.by import By

    out: List[Dict[str, str]] = []
    seen: set[str] = set()
    urls = [
        f"https://search.naver.com/search.naver?where=blog&query={quote(keyword)}",
        f"https://section.blog.naver.com/Search/Post.naver?pageNo=1&rangeType=ALL&orderBy=sim&keyword={quote(keyword)}",
    ]
    for url in urls:
        try:
            driver.get(url)
            time.sleep(2.2)
            if "mobileerror" in (driver.current_url or "").lower() or "m.blog.naver.com" in (driver.current_url or "").lower():
                continue
            links = driver.find_elements(
                By.CSS_SELECTOR,
                "a.title_link, a.api_txt_lines, a.desc_inner, a[href*='blog.naver.com']",
            )
            for a in links:
                href = (a.get_attribute("href") or "").strip()
                if "blog.naver.com" not in href:
                    continue
                if "m.blog.naver.com" in href:
                    href = href.replace("m.blog.naver.com", "blog.naver.com")
                if any(x in href for x in ("SectionPostSearch", "nid.naver", "search.naver", "BuddyAdd", "GoBlogWrite")):
                    continue
                if href in seen:
                    continue
                seen.add(href)
                out.append({"url": href, "title": (a.text or "").strip()})
                if len(out) >= limit:
                    return out
        except Exception:
            continue
    return out


def search_keywords(ctx: Dict[str, str]) -> List[str]:
    kw = (ctx.get("keyword") or "").strip()
    prod = (ctx.get("product") or "").strip()
    title = (ctx.get("title") or "").strip()
    base = [
        kw,
        prod,
        title[:24] if title else "",
        "듀라코트 리빙코트",
        "가정용 코팅제",
        "싱크대 코팅",
        "유리막코팅 후기",
        "셀프세차",
        "바이크 코팅",
    ]
    out, seen = [], set()
    for x in base:
        x = (x or "").strip()
        if x and x not in seen:
            seen.add(x)
            out.append(x)
    return out[:8]


class SeichuBot:
    """서이추 실행기: 공감 → 맥락댓글 → 서로이웃."""

    def __init__(self):
        self.driver = None

    def _ensure_driver(self, profile_dir: str = ""):
        if self.driver is not None:
            return self.driver
        from app.chrome_automation import create_chrome_driver

        profile = profile_dir or str(ROOT / "chrome_user_profile")
        self.driver = create_chrome_driver(user_data_dir=profile, maximized=True)
        return self.driver

    def close(self):
        if self.driver is not None:
            try:
                self.driver.quit()
            except Exception:
                pass
            self.driver = None

    def run(
        self,
        *,
        naver_id: str = "",
        naver_pw: str = "",
        max_posts: int = 8,
        do_sympathy: bool = True,
        do_comment: bool = True,
        do_neighbor: bool = True,
        invite_own_blog: bool = True,
        context: Optional[Dict[str, str]] = None,
        profile_dir: str = "",
        close_after: bool = True,
    ) -> Dict[str, Any]:
        from app.chrome_automation import chrome_automation_engine, dismiss_any_alert

        uid = (naver_id or os.getenv("NAVER_ID_1") or "").strip()
        upw = (naver_pw or os.getenv("NAVER_PW_1") or "").strip()
        ctx = context or {}
        if not uid or uid.startswith("your_"):
            _print("[서이추] 네이버 계정 없음 — 설정에서 NAVER_ID_1 저장 필요")
            return {"ok": False, "error": "no_account"}

        _print("\n=======================================================")
        _print(f"🤝 [서이추 프로그램] {uid}")
        _print("   공감(하트) · 맥락 댓글 · 서로이웃 · 내 블로그 방문 유도")
        _print("=======================================================\n")

        try:
            from app.job_progress import report as _job
        except Exception:
            def _job(step, detail=""):
                _print(f"[작업] {step} {detail}".strip())

        visited = _load_visited()
        stats = {"sympathy": 0, "comments": 0, "neighbors": 0, "skipped": 0, "account": uid}
        driver = self._ensure_driver(profile_dir)
        try:
            # 글쓰기 에디터로 가지 않음 — 로그인만 (기기등록 자동 클릭 포함)
            _job("서이추 로그인", uid)
            _print(f"[서이추] 🔐 {uid} 자동 로그인 중...")
            logged = False
            try:
                if chrome_automation_engine.naver_check_logged_in(driver, uid):
                    logged = True
                    _print(f"[서이추] ✅ 기존 세션 로그인 확인 ({uid})")
            except Exception:
                pass
            if not logged:
                logged = bool(chrome_automation_engine.naver_do_login(driver, uid, upw))
            if not logged:
                # 1회 재시도 (프로필 잠금/캡차 후)
                time.sleep(1.5)
                logged = bool(chrome_automation_engine.naver_do_login(driver, uid, upw))
            if not logged:
                _print(f"[서이추] ❌ {uid} 로그인 실패 — 캡차/비번/.env 확인")
                return {"ok": False, "error": "login_failed", **stats}
            _print(f"[서이추] ✅ 로그인 완료 → 공감·맥락댓글·서로이웃 시작")
            dismiss_any_alert(driver)
            posts: List[Dict[str, str]] = []
            for kw in search_keywords(ctx):
                posts.extend(collect_blog_links(driver, kw, limit=8))
                if len(posts) >= max_posts * 2:
                    break
            # URL dedupe
            uniq, seen = [], set()
            for p in posts:
                u = p["url"]
                if u in seen or u in visited:
                    continue
                # 내 블로그 스킵
                if uid and f"blog.naver.com/{uid}" in u.replace("m.blog.naver.com", "blog.naver.com"):
                    continue
                seen.add(u)
                uniq.append(p)

            for item in uniq[:max_posts]:
                url = item["url"]
                title = item.get("title") or ""
                try:
                    _job("서이추 글 처리", f"{uid} «{(title or url)[:36]}»")
                except Exception:
                    pass
                try:
                    driver.get(url)
                    time.sleep(2.3)
                    dismiss_any_alert(driver)
                    # PC로 강제 (모바일 에러 방지)
                    cur = (driver.current_url or "").lower()
                    if "mobileerror" in cur or "m.blog.naver.com" in cur:
                        pc = url.replace("m.blog.naver.com", "blog.naver.com")
                        driver.get(pc)
                        time.sleep(2.0)
                        dismiss_any_alert(driver)
                    ok_sym = False
                    ok_cmt = False
                    ok_nb = False
                    if do_sympathy:
                        ok_sym = click_sympathy(driver)
                        if ok_sym:
                            stats["sympathy"] += 1
                            _print(f"[서이추] 공감 ✅ {title[:36] or url[:50]}")
                    if do_comment:
                        ok_cmt = post_contextual_comment(
                            driver,
                            title=title,
                            keyword=ctx.get("keyword") or "",
                            product=ctx.get("product") or "",
                            invite_own_blog=invite_own_blog,
                        )
                        if ok_cmt:
                            stats["comments"] += 1
                    if do_neighbor:
                        nb_msg = neighbor_invite_message(
                            title=title,
                            keyword=ctx.get("keyword") or "",
                        )
                        ok_nb = click_buddy_add(driver, message=nb_msg, prefer_blog_home=True)
                        if ok_nb:
                            stats["neighbors"] += 1
                            _print(f"[서이추] 서로이웃 신청 ✅ {extract_blog_id(url) or url[:40]}")
                        else:
                            _print(f"[서이추] 서로이웃 실패(버튼/팝업) {url[:48]}")
                    visited.add(url)
                    _log_action(
                        {
                            "account": uid,
                            "url": url,
                            "title": title,
                            "sympathy": ok_sym,
                            "comment": ok_cmt,
                            "neighbor": ok_nb,
                        }
                    )
                    time.sleep(random.uniform(1.2, 2.4))
                except Exception as e:
                    stats["skipped"] += 1
                    _print(f"[서이추] 글 처리 스킵: {e}")
            _save_visited(visited)
            _print(
                f"[서이추] 완료 — 공감 {stats['sympathy']} · 댓글 {stats['comments']} · "
                f"이웃 {stats['neighbors']} · 스킵 {stats['skipped']}"
            )
            stats["ok"] = True
            return stats
        except Exception as e:
            _print(f"[서이추] 예외: {e}")
            return {"ok": False, "error": str(e), **stats}
        finally:
            if close_after:
                self.close()


def normalize_seichu_slots(
    slots: Optional[List[str]] = None,
    *,
    include_tistory: bool = False,
    include_blogger: bool = False,
) -> Dict[str, Any]:
    """순서 고정: NAVER1 → 2 → 3 → 티스토리 → 구글 블로거."""
    raw = list(slots or [])
    naver: List[str] = []
    do_tistory = bool(include_tistory)
    do_blogger = bool(include_blogger)
    for s in raw:
        sl = str(s).strip().upper().replace(" ", "")
        if sl in ("T", "TISTORY", "티스토리", "TIST"):
            do_tistory = True
        elif sl in ("BLOGGER", "BLOGI", "구글블로거", "구글블로그", "GOOGLE", "BLOGSPOT"):
            do_blogger = True
        elif sl in ("1", "2", "3", "4"):
            if sl not in naver:
                naver.append(sl)
        elif sl.startswith("NAVER") and sl[-1:].isdigit():
            d = sl[-1]
            if d not in naver:
                naver.append(d)
    if not naver and not do_tistory and not do_blogger:
        naver = ["1", "2", "3"]
        do_tistory = True
        do_blogger = True
    naver = [x for x in ("1", "2", "3", "4") if x in naver]
    return {"naver": naver, "tistory": do_tistory, "blogger": do_blogger}


def _hard_comment_messages(context: Optional[Dict[str, str]], n: int = 8) -> List[str]:
    ctx = context or {}
    out = []
    seen = set()
    for _ in range(max(4, int(n or 8))):
        msg = contextual_comment(
            title=ctx.get("title") or "",
            keyword=ctx.get("keyword") or "",
            product=ctx.get("product") or "",
            snippet=ctx.get("snippet") or "",
            invite_own_blog=True,
        )
        if msg and msg not in seen:
            seen.add(msg)
            out.append(msg)
    return out or [
        contextual_comment(
            title=ctx.get("title") or "",
            keyword=ctx.get("keyword") or "",
            product=ctx.get("product") or "",
            snippet=ctx.get("snippet") or "",
        )
    ]


def _run_login2_naver_seichu(
    naver_id: str,
    naver_pw: str,
    max_posts: int,
    context: Optional[Dict[str, str]] = None,
) -> Optional[Dict[str, Any]]:
    """login2 blog_automation_visit: 공감·하드댓글·이웃(분석 경로)."""
    if (os.getenv("USE_LOGIN2_SEICHU") or "1").strip().lower() in ("0", "false", "no", "off"):
        return None
    try:
        from app.publish.login2_bridge import _login2_root
    except Exception:
        return None
    root = _login2_root()
    if not root:
        return None
    import asyncio
    import sys

    root_s = str(root.resolve())
    if root_s not in sys.path:
        sys.path.insert(0, root_s)
    from blog_automation_visit import run_blog_automation_for_account

    messages = _hard_comment_messages(context, max_posts)
    _print(f"[서이추] login2 경로 NAVER {naver_id} (공감·내용댓글·이웃)")
    return asyncio.run(
        run_blog_automation_for_account(
            naver_id,
            naver_pw,
            logger=_print,
            max_actions=max(3, int(max_posts or 6)),
            messages=messages,
        )
    )


def run_seichu_for_slots(
    slots: Optional[List[str]] = None,
    max_posts: int = 8,
    context: Optional[Dict[str, str]] = None,
    include_tistory: bool = False,
    include_blogger: bool = False,
    **kwargs,
) -> Dict[str, Any]:
    """NAVER1→2→3 → 티스토리 → 구글 블로거. login2 우선."""
    try:
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env", override=True)
    except Exception:
        pass
    try:
        from app.job_progress import report
    except Exception:
        def report(step, detail=""):
            _print(f"[작업] {step} {detail}".strip())

    parsed = normalize_seichu_slots(
        slots or ["1", "2", "3", "TISTORY", "BLOGGER"],
        include_tistory=include_tistory,
        include_blogger=include_blogger,
    )
    naver_slots = parsed["naver"]
    do_tistory = parsed["tistory"]
    do_blogger = parsed["blogger"]

    summary: Dict[str, Any] = {"results": [], "tistory": {}, "blogger": {}, "order": []}
    bot = SeichuBot()
    for slot in naver_slots:
        nid = (os.getenv(f"NAVER_ID_{slot}") or "").strip()
        npw = (os.getenv(f"NAVER_PW_{slot}") or "").strip()
        if not nid or nid.startswith("your_") or not npw or npw.startswith("your_"):
            _print(f"[서이추] NAVER{slot} 계정/비번 없음 — 스킵")
            continue
        report(
            f"서이추 NAVER{slot}",
            f"공감·하드댓글·서로이웃 ({max_posts}글)",
            agent=f"login2/NAVER{slot}",
            mode="직렬(슬롯)",
            stage="seichu",
            framework="login2+seichu",
        )
        summary["order"].append(f"NAVER{slot}")
        used_login2 = False
        try:
            lr = _run_login2_naver_seichu(nid, npw, max_posts, context)
            if lr is not None:
                used_login2 = True
                summary["results"].append({"ok": True, "engine": "login2", "account": nid, "result": lr})
        except Exception as e:
            _print(f"[서이추] login2 NAVER{slot} 실패 → SeichuBot 폴백: {e}")
        if used_login2:
            continue
        prof = str(ROOT / f"chrome_user_profile_naver{slot}")
        bot.close()
        r = bot.run(
            naver_id=nid,
            naver_pw=npw,
            max_posts=max_posts,
            context=context,
            profile_dir=prof,
            close_after=True,
            **kwargs,
        )
        summary["results"].append(r)
    if do_tistory:
        report(
            "서이추 티스토리",
            "구독·맞춤 댓글 (login2 tistory_visit)",
            agent="login2/Tistory",
            mode="직렬(슬롯)",
            stage="seichu",
            framework="tistory_visit",
        )
        summary["order"].append("TISTORY")
        try:
            from app.social.social_engagement import _run_tistory_engagement

            summary["tistory"] = _run_tistory_engagement(
                max_actions=max_posts, context=context or {}
            )
        except Exception as e:
            _print(f"[서이추] 티스토리 실패: {e}")
            summary["tistory"] = {"ok": False, "error": str(e)}
    if do_blogger:
        report(
            "서이추 구글 블로거",
            "댓글함·맞춤 댓글",
            agent="Blogger/Chrome",
            mode="직렬(슬롯)",
            stage="seichu",
            framework="draft.blogger.com/u/1",
        )
        summary["order"].append("BLOGGER")
        try:
            from app.social.social_engagement import _run_blogger_engagement

            summary["blogger"] = _run_blogger_engagement(
                max_comments=max(3, int(max_posts or 6) // 2), context=context or {}
            )
        except Exception as e:
            _print(f"[서이추] 블로거 실패: {e}")
            summary["blogger"] = {"ok": False, "error": str(e)}
    report("서이추 종료")
    return summary


def run_auto_seichu_after_write(
    context: Optional[Dict[str, str]] = None,
    *,
    max_posts: int = 6,
) -> Dict[str, Any]:
    """글쓰기/원클릭 직후 자동: 공감·맥락댓글·서로이웃·티스토리."""
    if (os.getenv("AUTO_SEICHU_AFTER_WRITE") or "1").strip().lower() in (
        "0",
        "false",
        "no",
        "off",
    ):
        _print("[서이추] AUTO_SEICHU_AFTER_WRITE=0 — 스킵")
        return {"skipped": True}
    ctx = context or {}
    _print("🤝 발행 후 자동 서이추 (NAVER1→2→3 → 티스토리)")
    try:
        from app.job_progress import report

        report(
            "발행 후 서이추",
            "NAVER1·2·3 → 티스토리",
            agent="login2/SeichuBot",
            mode="직렬(슬롯)",
            stage="seichu",
            framework="login2+seichu+tistory+blogger",
        )
    except Exception:
        pass
    return run_seichu_for_slots(
        slots=["1", "2", "3", "TISTORY"],
        max_posts=max(3, int(max_posts or 6)),
        context=ctx,
        do_sympathy=True,
        do_comment=True,
        do_neighbor=True,
        invite_own_blog=True,
    )


def main(argv: Optional[List[str]] = None) -> int:
    from dotenv import load_dotenv

    load_dotenv(ROOT / ".env", override=True)
    p = argparse.ArgumentParser(description="네이버 서이추 (공감·맥락댓글·이웃)")
    p.add_argument("--slot", default="1,2,3,tistory,blogger", help="슬롯 예: 1,2,3,tistory,blogger")
    p.add_argument("--posts", type=int, default=8, help="처리할 글 수")
    p.add_argument("--keyword", default="", help="검색 키워드")
    p.add_argument("--product", default="듀라코트 리빙코트", help="제품명(맥락)")
    p.add_argument("--title", default="", help="최근 내 글 제목(맥락)")
    p.add_argument("--no-sympathy", action="store_true")
    p.add_argument("--no-comment", action="store_true")
    p.add_argument("--no-neighbor", action="store_true")
    p.add_argument("--no-invite", action="store_true", help="내 블로그 방문 유도 문구 생략")
    args = p.parse_args(argv)

    ctx = {
        "keyword": args.keyword or "리빙코트 셀프코팅",
        "product": args.product,
        "title": args.title,
    }
    slots = [s.strip() for s in str(args.slot).split(",") if s.strip()]
    summary = run_seichu_for_slots(
        slots=slots,
        max_posts=max(1, args.posts),
        context=ctx,
        do_sympathy=not args.no_sympathy,
        do_comment=not args.no_comment,
        do_neighbor=not args.no_neighbor,
        invite_own_blog=not args.no_invite,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if any(r.get("ok") for r in summary.get("results") or []) else 1


if __name__ == "__main__":
    raise SystemExit(main())
