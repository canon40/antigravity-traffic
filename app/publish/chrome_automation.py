from app.paths import PROJECT_ROOT
import os
import re
import sys
import time
import subprocess
import webbrowser
import urllib.parse
import pyperclip
from PIL import Image, ImageDraw
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.common.action_chains import ActionChains
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from app.config import (
    settings,
    canonical_blogger_posts_url,
    canonical_blogger_comments_url,
)
from app.copywriter import humanized_copywriter, DynamicProductKeywordManager


if sys.stdout and sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass


def safe_print(msg: str):
    try:
        print(msg)
        sys.stdout.flush()
    except Exception:
        try:
            print(msg.encode('ascii', 'ignore').decode('ascii'))
            sys.stdout.flush()
        except Exception:
            pass


def get_chrome_major_version():
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon")
        version, _ = winreg.QueryValueEx(key, "version")
        return int(version.split('.')[0])
    except Exception:
        return None


def create_chrome_driver(user_data_dir: str = None, maximized: bool = True, allow_temp_fallback: bool = True):
    """undetected-chromedriver 우선, 실패 시 webdriver-manager 폴백.
    allow_temp_fallback=False 이면(블로거 등) 임시 프로필로 떨어지지 않음 — 로그인 세션 필수.
    글쓰기/서이추는 기본적으로 크롬 창을 화면에 띄운다 (CHROME_VISIBLE=1).
    """
    try:
        from app.browser_visible import chrome_should_be_visible, force_visible_env, reveal_selenium

        force_visible_env()
        if chrome_should_be_visible():
            maximized = True
    except Exception:
        reveal_selenium = None  # type: ignore
    major_version = get_chrome_major_version()
    is_blogger_profile = bool(user_data_dir) and "blogger" in str(user_data_dir).lower()
    if is_blogger_profile:
        try:
            from app.publish.blogger_guard import acquire_blogger_chrome_lock

            acquire_blogger_chrome_lock()
        except Exception:
            pass
        # 기동 직전 1회만 정리. 기동 후/재시도에서 또 킬하면 로그인 창이 닫힌다.
        kill_orphaned_chromedrivers(user_data_dir=user_data_dir, protect_blogger=False)
    else:
        kill_orphaned_chromedrivers(user_data_dir=user_data_dir)
    if user_data_dir:
        os.makedirs(user_data_dir, exist_ok=True)
        remove_chrome_profile_locks(user_data_dir)

    common_args = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--remote-allow-origins=*",
        "--disable-gpu",
        "--disable-software-rasterizer",
        "--disable-extensions",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-features=TranslateUI",
        "--window-position=0,0",
    ]
    # UC는 디버그 포트를 자체 할당. --remote-debugging-port=0 을 넣으면
    # "session not created: cannot connect to chrome at 127.0.0.1:PORT" 가 난다.

    # 1) 네이버 봇 탐지 우회용 UC
    try:
        import undetected_chromedriver as uc
        options = uc.ChromeOptions()
        if user_data_dir:
            options.add_argument(f"--user-data-dir={user_data_dir}")
            options.add_argument("--profile-directory=Default")
        if maximized:
            options.add_argument("--start-maximized")
        for a in common_args:
            if str(a).startswith("--remote-debugging-port"):
                continue
            options.add_argument(a)
        kwargs = {"options": options, "use_subprocess": True}
        if major_version:
            kwargs["version_main"] = major_version
        try:
            driver = uc.Chrome(**kwargs)
        except Exception as uc_first:
            safe_print(f"[Chrome] UC version_main 실패 → 버전 자동: {uc_first}")
            kwargs.pop("version_main", None)
            # 블로거: 방금 뜬 로그인 창을 죽이지 않는다. chromedriver만 좀비일 때만 대기 후 재시도.
            if not is_blogger_profile:
                kill_orphaned_chromedrivers(user_data_dir=user_data_dir)
            time.sleep(1.2 if is_blogger_profile else 0.6)
            driver = uc.Chrome(**kwargs)
        safe_print("[Chrome] undetected_chromedriver 세션 시작 (창 표시)")
        try:
            time.sleep(0.35)
            if reveal_selenium:
                reveal_selenium(driver, "Selenium")
        except Exception:
            pass
        return driver
    except Exception as uc_err:
        safe_print(f"[Chrome] UC 실패 → webdriver-manager 폴백: {uc_err}")
        if not is_blogger_profile:
            kill_orphaned_chromedrivers(user_data_dir=user_data_dir)
        time.sleep(0.8)

    # 2) selenium + webdriver-manager (동일 프로필)
    try:
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        options = Options()
        if user_data_dir:
            options.add_argument(f"--user-data-dir={user_data_dir}")
            options.add_argument("--profile-directory=Default")
        if maximized:
            options.add_argument("--start-maximized")
        for a in common_args:
            options.add_argument(a)
        options.add_argument("--disable-blink-features=AutomationControlled")
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        safe_print("[Chrome] webdriver-manager 세션 시작 (창 표시)")
        try:
            time.sleep(0.35)
            if reveal_selenium:
                reveal_selenium(driver, "Selenium")
        except Exception:
            pass
        return driver
    except Exception as wdm_err:
        safe_print(f"[Chrome] 프로필 모드 실패: {wdm_err}")
        if not allow_temp_fallback:
            safe_print("[Chrome] 임시 프로필 금지(로그인 세션 유지 필요) — 프로필 잠금/중복 Chrome 종료 후 재시도하세요")
            raise

    # 3) 임시 프로필 (로그인 세션은 없지만 크래시 회피)
    try:
        import tempfile
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from webdriver_manager.chrome import ChromeDriverManager

        tmp_profile = os.path.join(tempfile.gettempdir(), f"autoblog_chrome_{os.getpid()}")
        os.makedirs(tmp_profile, exist_ok=True)
        options = Options()
        options.add_argument(f"--user-data-dir={tmp_profile}")
        if maximized:
            options.add_argument("--start-maximized")
        for a in common_args:
            options.add_argument(a)
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        safe_print(f"[Chrome] 임시 프로필 세션 시작 (창 표시): {tmp_profile}")
        try:
            time.sleep(0.35)
            if reveal_selenium:
                reveal_selenium(driver, "Selenium")
        except Exception:
            pass
        return driver
    except Exception as final_err:
        safe_print(f"[Chrome] 최종 실패: {final_err}")
        raise


def remove_chrome_profile_locks(user_data_dir: str = None):
    """chrome_user_profile 내 잔여 SingletonLock 등 크롬 잠금 파일 제거"""
    if not user_data_dir:
        user_data_dir = os.path.join(str(PROJECT_ROOT), "chrome_user_profile")
    if os.path.exists(user_data_dir):
        for root, dirs, files in os.walk(user_data_dir):
            for file in files:
                if "Singleton" in file or file == "lockfile":
                    try:
                        os.remove(os.path.join(root, file))
                    except Exception:
                        pass


def kill_orphaned_chromedrivers(user_data_dir: str = None, protect_blogger: bool = None):
    """잔여 ChromeDriver 및 지정/기본 프로필 Chrome 프로세스·잠금 정리.

    블로거 글쓰기 중(protect / live lock)에는 chromedriver·blogger 프로필을
    절대 죽이지 않는다. `*chrome_user_profile*` 광역 like 매칭도 금지
    (blogger/social 프로필까지 같이 죽는 오탐이 로그인→닫힘 루프의 원인).
    """
    try:
        from app.publish.blogger_guard import (
            BLOGGER_PROFILE_NAME,
            blogger_chrome_is_live,
            profiles_to_kill,
            should_kill_chromedriver,
        )
    except Exception:
        BLOGGER_PROFILE_NAME = "chrome_user_profile_blogger"
        blogger_chrome_is_live = lambda: False  # noqa: E731
        profiles_to_kill = None  # type: ignore
        should_kill_chromedriver = lambda **k: True  # noqa: E731

    if protect_blogger is None:
        try:
            protect_blogger = bool(blogger_chrome_is_live())
        except Exception:
            protect_blogger = False

    if should_kill_chromedriver(protect_blogger=protect_blogger):
        try:
            subprocess.run(
                ["taskkill", "/f", "/im", "chromedriver.exe"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            pass
    else:
        safe_print("[Chrome] blogger 세션 보호 — chromedriver.exe / blogger 프로필 킬 스킵")

    if profiles_to_kill:
        names = profiles_to_kill(user_data_dir=user_data_dir, protect_blogger=protect_blogger)
    else:
        names = []
        if user_data_dir:
            names = [os.path.basename(str(user_data_dir).rstrip("\\/"))]
        else:
            names = ["chrome_user_profile", "chrome_user_profile_blogger", "chrome_user_profile_social"]
        if protect_blogger:
            names = [n for n in names if "blogger" not in (n or "").lower()]

    for pat in names:
        if not pat:
            continue
        if protect_blogger and "blogger" in pat.lower():
            continue
        # 정확 매칭: \chrome_user_profile 다음이 _blogger/_social 이 아님
        try:
            esc = pat.replace("'", "''")
            cmd = (
                "$pat = [regex]::Escape('" + esc + "'); "
                "Get-CimInstance Win32_Process -Filter \"name = 'chrome.exe'\" | "
                "Where-Object { $_.CommandLine -and ($_.CommandLine -match "
                "('[\\\\/]' + $pat + '(?![A-Za-z0-9_])')) } | "
                "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception:
            continue

    if user_data_dir and not (protect_blogger and "blogger" in str(user_data_dir).lower()):
        remove_chrome_profile_locks(user_data_dir)
    if not protect_blogger:
        remove_chrome_profile_locks(os.path.join(str(PROJECT_ROOT), "chrome_user_profile_blogger"))
        remove_chrome_profile_locks(os.path.join(str(PROJECT_ROOT), "chrome_user_profile_social"))
    elif user_data_dir and "blogger" not in str(user_data_dir).lower():
        remove_chrome_profile_locks(os.path.join(str(PROJECT_ROOT), "chrome_user_profile_social"))



def _keyword_scene(keyword: str) -> str:
    kw = (keyword or "").lower()
    if any(x in kw for x in ["바이크", "오토바이", "헬멧", "스쿠터", "카울"]):
        return "bike"
    if any(x in kw for x in ["소파", "식탁", "싱크", "리빙", "가전", "가구", "욕실", "인덕션"]):
        return "living"
    if any(x in kw for x in ["범퍼", "가니쉬", "플라스틱", "백화", "레진"]):
        return "trim"
    if any(x in kw for x in ["발수", "비", "장마", "물방울", "방수"]):
        return "water"
    if any(x in kw for x in ["신차", "도막", "클리어"]):
        return "newcar"
    return "car"


def generate_product_image(product_name: str, output_path: str = "temp_product_image.jpg", keyword: str = "", step: int = 0) -> str:
    """와이어프레임 PIL 금지 — 하이퍼리얼(또는 실사 폴백)만 사용."""
    from app.hyperreal_images import generate_hyperreal_image, is_wireframe_image

    safe_print("[이미지] 구버전 와이어프레임 생성 차단 → 하이퍼리얼 경로로 전환")
    path = generate_hyperreal_image(product_name, keyword or product_name, output_path, step=step)
    if path and is_wireframe_image(path):
        safe_print("[이미지] 와이어프레임 파일 감지 → 폐기")
        try:
            os.remove(path)
        except Exception:
            pass
        return ""
    return path or ""


def prepare_post_images(
    product_name: str,
    keyword: str = "",
    count: int = None,
    title: str = "",
    content: str = "",
) -> list:
    """글 맞춤 하이퍼리얼 이미지 (Higgsfield 우선) — 와이어프레임 절대 첨부 금지."""
    from app.hyperreal_images import prepare_hyperreal_images, filter_out_wireframes

    try:
        from app.content.product_content_manager import lock_job_resources

        _lock = lock_job_resources(product_name, keyword)
        product_name = _lock["product_name"]
        keyword = _lock.get("scene_keyword") or keyword
    except Exception:
        _lock = None
    if count is None:
        from app.config import live_post_image_count

        count = live_post_image_count()
    paths = prepare_hyperreal_images(
        product_name, keyword, count=count, title=title, content=content
    )
    if len(paths) < max(1, count):
        safe_print(f"[이미지] 하이퍼리얼 부족 ({len(paths)}/{count}) — 재시도")
        extra = prepare_hyperreal_images(
            product_name,
            f"{keyword} unique {int(time.time())}",
            count=max(1, count - len(paths)),
            title=title,
            content=content,
        )
        for p in extra:
            if p not in paths:
                paths.append(p)
    paths = filter_out_wireframes(paths)
    try:
        from app.content.product_content_manager import merge_locked_images

        paths = merge_locked_images(
            paths, product_name, max_count=max(2, int(count or 2)), prefer_folder=not bool(paths)
        )
    except Exception:
        pass
    if not paths:
        safe_print("[이미지] 치명: 0장 — Higgsfield 인증/크레딧 또는 Gemini·POLLINATIONS 확인")
    else:
        safe_print(f"[이미지] 실사급 {len(paths)}장 준비 완료 (Higgsfield/하이퍼리얼) product={product_name}")
    return paths


def dismiss_any_alert(driver):
    """브라우저 얼럿 팝업 감지 시 자동 수락/닫기"""
    try:
        alert = driver.switch_to.alert
        text = alert.text
        alert.accept()
        safe_print(f"[Chrome 알림창 감지 및 수락] {text}")
        time.sleep(0.5)
    except Exception:
        pass


def dismiss_naver_device_confirm(driver, prefer_register: bool | None = None) -> bool:
    """네이버 '새로운 기기(브라우저) 로그인' → 등록/등록안함 처리.

    기본: 「등록」 클릭 (NAVER_DEVICE_REGISTER=0 이면 「등록안함」).
    「등록」은 부분문자열이 아니라 정확 일치만 (등록안함과 구분).
    """
    if prefer_register is None:
        prefer_register = (os.getenv("NAVER_DEVICE_REGISTER") or "1").strip().lower() not in (
            "0",
            "false",
            "no",
            "off",
            "등록안함",
        )

    try:
        cur = (driver.current_url or "").lower()
    except Exception:
        cur = ""
    body_txt = ""
    try:
        body_txt = driver.find_element(By.TAG_NAME, "body").text or ""
    except Exception:
        pass
    looks = (
        "deviceconfirm" in cur
        or ("device" in cur and "confirm" in cur)
        or "새로운 기기" in body_txt
        or ("기기" in body_txt and "등록" in body_txt and "로그인되었습니다" in body_txt)
        or ("자주 사용하는 기기" in body_txt)
    )

    # 전용 셀렉터 우선 (nid 기기확인 페이지 표준 id)
    REGISTER_CSS = (
        "#new\\.save",
        "a#new\\.save",
        ".btn_save",
        "a.btn_save",
        "button.btn_save",
        "a[id='new.save']",
        "a[id*=\"save\"]:not([id*=\"dont\"]):not([id*=\"Dont\"])",
        ".btn_confirm",
        "a.btn_confirm",
        ".btn_primary",
        "a.btn_primary",
    )
    SKIP_CSS = (
        "#new\\.dontsave",
        "a#new\\.dontsave",
        ".btn_dontsave",
        "a.btn_dontsave",
        "a[id*='dontsave']",
        "a[class*='dontsave']",
        ".btn_cancel",
        "button.btn_cancel",
    )

    def _force_click(el) -> bool:
        try:
            driver.execute_script(
                "arguments[0].scrollIntoView({block:'center', inline:'center'});", el
            )
            time.sleep(0.12)
        except Exception:
            pass
        for attempt in (
            lambda: el.click(),
            lambda: ActionChains(driver).move_to_element(el).pause(0.05).click().perform(),
            lambda: driver.execute_script(
                "arguments[0].dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,view:window}));",
                el,
            ),
            lambda: driver.execute_script("arguments[0].click();", el),
        ):
            try:
                attempt()
                return True
            except Exception:
                continue
        return False

    def _click_css(selectors) -> bool:
        for sel in selectors:
            try:
                for btn in driver.find_elements(By.CSS_SELECTOR, sel):
                    try:
                        if not btn.is_displayed():
                            continue
                        txt = (btn.text or btn.get_attribute("value") or "").strip().replace("\n", " ")
                        # 「등록」 CSS라도 텍스트가 등록안함이면 스킵
                        if prefer_register and "등록안함" in txt and txt != "등록":
                            continue
                        if not prefer_register and txt == "등록":
                            continue
                        if _force_click(btn):
                            return True
                    except Exception:
                        continue
            except Exception:
                continue
        return False

    def _click_label(label: str) -> bool:
        xpaths = [
            f"//a[normalize-space()='{label}']",
            f"//button[normalize-space()='{label}']",
            f"//input[@type='button' and @value='{label}']",
            f"//input[@type='submit' and @value='{label}']",
            f"//span[normalize-space()='{label}']/ancestor::a[1]",
            f"//span[normalize-space()='{label}']/ancestor::button[1]",
            f"//*[@role='button' and normalize-space()='{label}']",
            f"//*[normalize-space()='{label}' and (self::a or self::button or @role='button')]",
        ]
        for xp in xpaths:
            try:
                for el in driver.find_elements(By.XPATH, xp):
                    try:
                        if not el.is_displayed():
                            continue
                        txt = (el.text or el.get_attribute("value") or "").strip()
                        if label == "등록" and ("등록안함" in txt or txt != "등록"):
                            # span만 맞고 조상이 둘 다 포함하면 스킵
                            if txt and txt != "등록":
                                continue
                        if label == "등록안함" and txt and "등록안함" not in txt and txt != "등록안함":
                            continue
                        if _force_click(el):
                            return True
                    except Exception:
                        continue
            except Exception:
                continue
        if label == "등록":
            return _click_css(REGISTER_CSS)
        if label == "등록안함":
            return _click_css(SKIP_CSS)
        return False

    # 화면이 아니면 CSS id만 빠르게 확인 후 종료 (오클릭 방지)
    if not looks:
        try:
            has_btn = bool(
                driver.find_elements(By.CSS_SELECTOR, "#new\\.save, #new\\.dontsave, .btn_save, .btn_dontsave")
            )
        except Exception:
            has_btn = False
        if not has_btn:
            return False

    primary = ["등록"] if prefer_register else ["등록안함"]
    fallback = ["등록안함", "다음에", "아니오", "닫기"] if prefer_register else ["등록"]
    order = primary + fallback

    # 1) 전용 CSS 먼저 (등록 / 등록안함)
    if prefer_register and _click_css(REGISTER_CSS):
        safe_print("[Chrome 에이전트] 🛡️ 기기 확인 「등록」(CSS) 클릭")
        time.sleep(1.0)
        dismiss_any_alert(driver)
        return True
    if (not prefer_register) and _click_css(SKIP_CSS):
        safe_print("[Chrome 에이전트] 🛡️ 기기 확인 「등록안함」(CSS) 클릭")
        time.sleep(1.0)
        dismiss_any_alert(driver)
        return True

    # 2) JS exact text (등록 ≠ 등록안함)
    try:
        prefer = "등록" if prefer_register else "등록안함"
        other = "등록안함" if prefer_register else "등록"
        clicked = driver.execute_script(
            """
            const prefer = arguments[0], other = arguments[1];
            const nodes = Array.from(document.querySelectorAll(
              'a,button,input[type=button],input[type=submit],span,div[role=button],*[role=button]'
            ));
            const norm = (n) => (n.innerText || n.value || n.textContent || '')
              .replace(/\\s+/g,' ').trim();
            const pick = (lab) => nodes.find(n => {
              const t = norm(n);
              if (t !== lab) return false;
              if (lab === '등록' && (t.indexOf('등록안함') >= 0)) return false;
              const r = n.getBoundingClientRect();
              return r.width > 2 && r.height > 2;
            });
            // id 우선
            const byId = (id) => document.getElementById(id) || document.querySelector('[id=\"'+id+'\"]');
            let el = null;
            if (prefer === '등록') el = byId('new.save') || document.querySelector('.btn_save');
            if (prefer === '등록안함') el = byId('new.dontsave') || document.querySelector('.btn_dontsave');
            el = el || pick(prefer) || pick(other);
            if (!el) return '';
            el.scrollIntoView({block:'center'});
            try { el.click(); } catch (e) {
              el.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,view:window}));
            }
            return norm(el) || prefer;
            """,
            prefer,
            other,
        )
        if clicked:
            safe_print(f"[Chrome 에이전트] 🛡️ 기기 확인 「{clicked}」 클릭")
            time.sleep(1.0)
            dismiss_any_alert(driver)
            return True
    except Exception:
        pass

    for lab in order:
        if _click_label(lab):
            safe_print(f"[Chrome 에이전트] 🛡️ 기기 확인 「{lab}」 클릭")
            time.sleep(1.0)
            dismiss_any_alert(driver)
            return True

    # iframe 내부
    try:
        frames = driver.find_elements(By.CSS_SELECTOR, "iframe")
        for fr in frames[:6]:
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(fr)
                if prefer_register and _click_css(REGISTER_CSS):
                    safe_print("[Chrome 에이전트] 🛡️ 기기 확인(iframe) 「등록」")
                    driver.switch_to.default_content()
                    time.sleep(1.0)
                    return True
                for lab in order:
                    if _click_label(lab):
                        safe_print(f"[Chrome 에이전트] 🛡️ 기기 확인(iframe) 「{lab}」")
                        driver.switch_to.default_content()
                        time.sleep(1.0)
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


def _naver_url_is_login(url: str) -> bool:
    u = (url or "").lower()
    return "nid.naver.com" in u and ("login" in u or "deviceconfirm" in u)


def _naver_url_is_public_home(url: str) -> bool:
    """비로그인 블로그 홈/섹션 — 글쓰기 아님 (주의: section.blog.naver.com 에도 'blog.naver.com' 부분문자열이 있음)"""
    u = (url or "").lower()
    markers = (
        "section.blog.naver.com",
        "bloghome.naver",
        "/bloghome",
        "directoryno=",
        "blog.naver.com/bloghome",
    )
    return any(m in u for m in markers)


def _naver_url_is_write_editor(url: str) -> bool:
    """스마트에디터(글쓰기) URL만 True.
    주의: ?Redirect=Write 는 '게시물 삭제/변경' 알림만 뜨는 경우가 많아 성공으로 치지 않음.
    """
    u = (url or "").lower()
    if not u or _naver_url_is_login(u) or _naver_url_is_public_home(u):
        return False
    if "section.blog." in u:
        return False
    # Redirect=Write 단독은 실패 URL로 취급
    if "redirect=write" in u and "goblogwrite" not in u and "postwrite" not in u:
        return False
    markers = (
        "goblogwrite",
        "postwrite",
        "postwriteform",
        "blogwrite",
        "editor.blog.naver.com",
    )
    return any(m in u for m in markers)


def naver_write_urls(user_id: str) -> list:
    """동작하는 글쓰기 진입 URL 우선순위 (?Redirect=Write 제외 — 알림 팝업 유발)"""
    uid = (user_id or "").strip()
    urls = [
        "https://blog.naver.com/GoBlogWrite.naver",
        "https://blog.naver.com/PostWriteForm.naver",
        "https://blog.naver.com/PostWrite.naver",
    ]
    if uid and not uid.startswith("your_"):
        urls.insert(1, f"https://blog.naver.com/{uid}/postwrite")
    return urls


def click_naver_write_entry(driver) -> bool:
    """블로그 홈/메인에서 '글쓰기' 진입 버튼·링크 클릭."""
    dismiss_any_alert(driver)
    dismiss_naver_device_confirm(driver)
    sels = (
        "a[href*='GoBlogWrite']",
        "a[href*='PostWriteForm']",
        "a[href*='PostWrite']",
        "a.col._checkBlock._rosRestrict",
        "a#btn_write_top",
        "a.btn_write",
        ".btn_area_write a",
        "a[class*='type_write']",
        "a[class*='link_tool'][class*='write']",
        "a[aria-label*='글쓰기']",
        "button[aria-label*='글쓰기']",
    )
    for sel in sels:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, sel):
                if not el.is_displayed():
                    continue
                try:
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
                    el.click()
                except Exception:
                    driver.execute_script("arguments[0].click();", el)
                safe_print(f"[Chrome 에이전트] 🖱 글쓰기 진입 클릭 ({sel})")
                time.sleep(1.2)
                dismiss_any_alert(driver)
                return True
        except Exception:
            continue
    # 정확 텍스트 (부분매칭 오클릭 방지)
    try:
        for el in driver.find_elements(By.XPATH, "//a[normalize-space()='글쓰기']|//button[normalize-space()='글쓰기']"):
            if not el.is_displayed():
                continue
            try:
                el.click()
            except Exception:
                driver.execute_script("arguments[0].click();", el)
            safe_print("[Chrome 에이전트] 🖱 글쓰기 진입 클릭 (텍스트)")
            time.sleep(1.2)
            return True
    except Exception:
        pass
    return False


def click_naver_publish_buttons(driver) -> bool:
    """1차 발행 → 레이어 최종 발행. 최신 data-testid/해시 클래스 포함."""
    dismiss_any_alert(driver)
    dismiss_naver_overlays(driver)
    first_sels = (
        "button[data-testid='se-publish-button']",
        "button[data-testid='seOnePublishBtn']",
        "[data-click-area='tpb.publish']",
        "button.publish_btn__Y5mLP",
        "button[class*='publish_btn']",
        "button.btn_publish",
        ".publish_btn",
        "button.se-btn-publish",
        "a.btn_publish",
        "button[class*='publish']",
    )
    confirm_sels = (
        "button[data-testid='seOnePublishBtn']",
        "button.confirm_btn__Dv9du",
        "button[class*='confirm_btn']",
        "button.btn_confirm",
        ".btn_apply",
        "button[class*='confirm']",
        ".btn_publish_confirm",
        ".se-btn-publish-confirm",
        "button[class*='submit']",
    )

    def _click_first(sels) -> bool:
        for sel in sels:
            try:
                for b in driver.find_elements(By.CSS_SELECTOR, sel):
                    if not b.is_displayed():
                        continue
                    txt = (b.text or "").strip()
                    if "임시" in txt and "발행" not in txt:
                        continue
                    try:
                        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", b)
                        b.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", b)
                    return True
            except Exception:
                continue
        # JS 텍스트 폴백
        try:
            ok = driver.execute_script(
                """
                const bad = ['임시저장','예약'];
                const nodes = Array.from(document.querySelectorAll('button,a,[role=button]'));
                const el = nodes.find(n => {
                  const t = (n.innerText||'').replace(/\\s+/g,' ').trim();
                  if (!t.includes('발행')) return false;
                  if (bad.some(b => t === b || t.startsWith(b))) return false;
                  const r = n.getBoundingClientRect();
                  return r.width > 2 && r.height > 2;
                });
                if (!el) return false;
                el.click();
                return true;
                """
            )
            return bool(ok)
        except Exception:
            return False

    if not _click_first(first_sels):
        safe_print("[Chrome 에이전트 오류] ⚠️ 1차 '발행' 버튼을 찾을 수 없습니다.")
        return False
    safe_print("[Chrome 에이전트] 1차 '발행' 버튼 클릭 성공")
    time.sleep(1.6)
    dismiss_any_alert(driver)
    if _click_first(confirm_sels):
        safe_print("[Chrome 에이전트] 🎉 네이버 블로그 최종 '발행' 버튼 클릭 성공!")
        time.sleep(2.0)
        return True
    safe_print("[Chrome 에이전트] 💡 1차 발행 완료 — 레이어 최종 발행을 재시도합니다.")
    time.sleep(1.0)
    if _click_first(confirm_sels):
        safe_print("[Chrome 에이전트] 🎉 네이버 블로그 최종 '발행' 버튼 클릭 성공!")
        return True
    return False


def dismiss_naver_overlays(driver):
    """블로그 마켓 툴팁·도움말 등 클릭 방해 오버레이 닫기"""
    dismiss_any_alert(driver)
    selectors = [
        "button.se-popup-button-cancel",
        ".se-help-panel-close-button",
        "button.btn_close",
        ".btn_close",
        "a.btn_close",
        "[class*='close'][role='button']",
        "button[aria-label*='닫기']",
        ".tooltip_close",
        ".ly_close",
    ]
    for sel in selectors:
        try:
            for el in driver.find_elements(By.CSS_SELECTOR, sel):
                if el.is_displayed():
                    try:
                        el.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", el)
                    time.sleep(0.2)
        except Exception:
            pass


class ChromeBlogAutomationEngine:
    """실제 사용자 세션 보존 Chrome 기반 로그인 -> 원고/이미지생성 -> 입력 -> 최종발행 완벽 자동화 엔진"""

    def __init__(self):
        self.current_naver_user_id = None

    @staticmethod
    def copy_to_clipboard(text: str) -> bool:
        """클립보드 복사 (pyperclip 및 PowerShell 듀얼 백업)"""
        try:
            pyperclip.copy(text)
            return True
        except Exception:
            try:
                process = subprocess.Popen(['powershell', '-Command', '$input | Set-Clipboard'], stdin=subprocess.PIPE, text=True, encoding='utf-8')
                process.communicate(input=text)
                return True
            except Exception as e:
                safe_print(f"[클립보드 복사 오류] {e}")
                return False

    def _paste_naver_login_field(self, driver, element_id: str, value: str) -> bool:
        """네이버 로그인 필드 — JS + 클립보드 이중 시도"""
        try:
            el = driver.find_element(By.ID, element_id)
            el.click()
            time.sleep(0.15)
            try:
                driver.execute_script(
                    """
                    const el = document.getElementById(arguments[0]);
                    if (!el) return;
                    el.focus();
                    el.value = '';
                    el.value = arguments[1];
                    el.dispatchEvent(new Event('input', {bubbles:true}));
                    el.dispatchEvent(new Event('change', {bubbles:true}));
                    """,
                    element_id,
                    value,
                )
            except Exception:
                pass
            self.copy_to_clipboard(value)
            try:
                ActionChains(driver).key_down(Keys.CONTROL).send_keys("a").key_up(Keys.CONTROL).perform()
            except Exception:
                pass
            time.sleep(0.08)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
            time.sleep(0.25)
            return True
        except Exception as e:
            safe_print(f"[네이버 로그인] 필드({element_id}) 입력 실패: {e}")
            return False

    def naver_check_logged_in(self, driver, user_id: str = "") -> bool:
        """글쓰기 URL을 절대 쓰지 않고 로그인 여부만 확인."""
        dismiss_any_alert(driver)
        probes = [
            "https://www.naver.com/",
            "https://blog.naver.com/MyBlog.naver",
        ]
        if user_id and not str(user_id).startswith("your_"):
            probes.append(f"https://blog.naver.com/{user_id}")
        for url in probes:
            try:
                driver.get(url)
                time.sleep(1.4)
                dismiss_any_alert(driver)
                cur = (driver.current_url or "").lower()
                if _naver_url_is_login(cur):
                    safe_print(f"[Chrome 에이전트] 로그인 필요 감지: {cur}")
                    return False
                # 네이버 홈: 로그아웃 링크 / 메일 등
                try:
                    logout = driver.find_elements(By.CSS_SELECTOR, "a#account_logout, a[href*='nidlogin.logout'], .MyView-module__link_logout")
                    if any(x.is_displayed() for x in logout):
                        safe_print("[Chrome 에이전트] ✅ 로그인 세션 확인 (로그아웃 링크)")
                        return True
                except Exception:
                    pass
                # 블로그 MyBlog / 본인 블로그
                if "myblog" in cur or (user_id and user_id.lower() in cur and "nid.naver.com" not in cur):
                    if "section.blog.naver.com" not in cur and "bloghome" not in cur:
                        # 로그인 버튼만 있는 섹션홈이면 실패
                        try:
                            login_btns = driver.find_elements(By.CSS_SELECTOR, "a[href*='nidlogin.login'], .login_btn, a.link_login")
                            visible_login = [b for b in login_btns if b.is_displayed()]
                            if visible_login and "myblog" not in cur:
                                continue
                        except Exception:
                            pass
                        safe_print(f"[Chrome 에이전트] ✅ 로그인 세션 확인: {cur[:80]}")
                        return True
                # nid login form 필드가 보이면 비로그인
                try:
                    if driver.find_elements(By.CSS_SELECTOR, "input#id, input#pw"):
                        if any(e.is_displayed() for e in driver.find_elements(By.ID, "id")):
                            return False
                except Exception:
                    pass
            except Exception as e:
                safe_print(f"[Chrome 에이전트] 로그인 확인 예외: {e}")
        # 최종: 로그인 페이지로 강제 이동해 세션 쿠키 확인
        try:
            driver.get("https://nid.naver.com/user2/help/myInfo?lang=ko_KR")
            time.sleep(1.5)
            dismiss_any_alert(driver)
            cur = (driver.current_url or "").lower()
            if _naver_url_is_login(cur) or "nidlogin.login" in cur:
                return False
            if "nid.naver.com" in cur and "login" not in cur:
                safe_print("[Chrome 에이전트] ✅ 내정보 페이지 접근 — 로그인됨")
                return True
        except Exception:
            pass
        return False

    def naver_do_login(self, driver, user_id: str, user_pw: str) -> bool:
        """로그인만 수행. 글쓰기 URL로 절대 바로 가지 않음."""
        if not user_id or user_id.startswith("your_naver"):
            safe_print("[Chrome 에이전트 오류] NAVER_ID 없음")
            return False
        if not user_pw or user_pw.startswith("your_naver"):
            safe_print("[Chrome 에이전트 오류] NAVER_PW 없음 — .env 확인")
            return False

        # 로그인 성공 후 랜딩 = 네이버 홈 (글쓰기 아님)
        ret = urllib.parse.quote("https://www.naver.com/", safe="")
        safe_print(f"[Chrome 에이전트] 🔑 STEP1 로그인 페이지 진입 ({user_id})")
        driver.get(f"https://nid.naver.com/nidlogin.login?mode=form&url={ret}")
        time.sleep(1.6)
        dismiss_any_alert(driver)

        # 이미 로그인된 상태면 폼이 없을 수 있음
        cur = driver.current_url or ""
        if not _naver_url_is_login(cur) and "nidlogin.login" not in cur.lower():
            safe_print("[Chrome 에이전트] 로그인 폼 없이 통과 — 세션 재확인")
            return self.naver_check_logged_in(driver, user_id)

        try:
            try:
                driver.switch_to.window(driver.current_window_handle)
                driver.execute_script("window.focus();")
            except Exception:
                pass

            if not self._paste_naver_login_field(driver, "id", user_id):
                return False
            if not self._paste_naver_login_field(driver, "pw", user_pw):
                return False

            safe_print("[Chrome 에이전트] STEP1 로그인 제출...")
            try:
                driver.find_element(By.ID, "log.login").click()
            except Exception:
                driver.find_element(By.ID, "pw").send_keys(Keys.ENTER)
            time.sleep(2.2)
            dismiss_any_alert(driver)
            # 새로운 기기(브라우저) 로그인 → 「등록」 우선 클릭
            for _ in range(10):
                time.sleep(0.6)
                dismiss_any_alert(driver)
                if dismiss_naver_device_confirm(driver):
                    time.sleep(0.8)
                cur = (driver.current_url or "").lower()
                if "deviceconfirm" not in cur and not _naver_url_is_login(cur):
                    break
                # 아직 nid에 있어도 등록 화면이면 계속 시도
                if "deviceconfirm" in cur or "새로운 기기" in (getattr(driver, "page_source", "") or "")[:8000]:
                    dismiss_naver_device_confirm(driver)

            if _naver_url_is_login(driver.current_url or ""):
                safe_print("[Chrome 에이전트] ⏳ 캡차/2FA/기기등록 — 브라우저에서 완료를 최대 120초 대기...")
                safe_print("[Chrome 에이전트] ※ 「등록」 버튼이 보이면 자동 클릭을 계속 시도합니다.")
                for i in range(60):
                    time.sleep(2.0)
                    dismiss_any_alert(driver)
                    dismiss_naver_device_confirm(driver)
                    cur = (driver.current_url or "").lower()
                    if "deviceconfirm" not in cur and not _naver_url_is_login(cur):
                        safe_print(f"[Chrome 에이전트] 로그인/기기등록 완료 ({i*2}초)")
                        break
                else:
                    safe_print("[Chrome 에이전트 오류] ❌ 로그인 미완료 (캡차/비번/2FA/기기등록)")
                    return False

            # 로그인 직검증 (글쓰기 URL 금지)
            if not self.naver_check_logged_in(driver, user_id):
                safe_print("[Chrome 에이전트 오류] ❌ 로그인 제출 후에도 세션 없음")
                return False
            self.current_naver_user_id = user_id
            safe_print("[Chrome 에이전트] ✅ STEP1 로그인 완료")
            return True
        except Exception as e:
            safe_print(f"[네이버 로그인 예외] {e}")
            return False

    def open_naver_write_editor(self, driver, user_id: str, wait_sec: float = 10.0, require_login: bool = True) -> bool:
        """로그인된 상태에서만 글쓰기 진입. 비로그인이면 글쓰기 URL을 열지 않음."""
        if require_login:
            if not self.naver_check_logged_in(driver, user_id):
                safe_print("[Chrome 에이전트] ⛔ 로그인 전 글쓰기 URL 진입 차단 (삭제/변경 알림 방지)")
                return False

        for url in naver_write_urls(user_id):
            try:
                safe_print(f"[Chrome 에이전트] STEP3 글쓰기 진입: {url}")
                driver.get(url)
                time.sleep(1.4)
                for _ in range(4):
                    dismiss_any_alert(driver)
                    dismiss_naver_device_confirm(driver)
                    time.sleep(0.3)
                dismiss_naver_overlays(driver)
                cur = driver.current_url or ""
                safe_print(f"[Chrome 에이전트] 현재 URL: {cur}")
                if _naver_url_is_login(cur):
                    safe_print("[Chrome 에이전트] 글쓰기 중 로그인 페이지로 떨어짐 → 실패")
                    return False
                if _naver_url_is_public_home(cur):
                    safe_print("[Chrome 에이전트] 블로그 홈으로 떨어짐 → 글쓰기 버튼 클릭 시도")
                    if click_naver_write_entry(driver):
                        time.sleep(1.5)
                        cur = driver.current_url or ""
                        if not _naver_url_is_public_home(cur) and not _naver_url_is_login(cur):
                            # 아래 에디터 대기 루프로 이어감
                            pass
                        else:
                            continue
                    else:
                        continue
                if "redirect=write" in cur.lower() and "goblogwrite" not in cur.lower():
                    safe_print("[Chrome 에이전트] Redirect=Write 잔존 → GoBlogWrite 재시도")
                    try:
                        driver.get("https://blog.naver.com/GoBlogWrite.naver")
                        time.sleep(1.5)
                        dismiss_any_alert(driver)
                        dismiss_naver_device_confirm(driver)
                    except Exception:
                        continue
                deadline = time.time() + wait_sec
                while time.time() < deadline:
                    dismiss_any_alert(driver)
                    dismiss_naver_device_confirm(driver)
                    dismiss_naver_overlays(driver)
                    cur = driver.current_url or ""
                    if _naver_url_is_login(cur):
                        break
                    if _naver_url_is_public_home(cur):
                        click_naver_write_entry(driver)
                        time.sleep(0.8)
                        continue
                    try:
                        driver.switch_to.default_content()
                        frames = driver.find_elements(
                            By.CSS_SELECTOR, "iframe#mainFrame, iframe[name='mainFrame']"
                        )
                        if frames:
                            driver.switch_to.frame(frames[0])
                        editables = driver.find_elements(
                            By.CSS_SELECTOR,
                            "div[contenteditable='true'], .se-text-paragraph, "
                            ".se-documentTitle, .se-section-documentTitle, .se-main-container",
                        )
                        visible = [e for e in editables if e.is_displayed()]
                        driver.switch_to.default_content()
                        if visible or _naver_url_is_write_editor(cur):
                            safe_print("[Chrome 에이전트] ✅ STEP3 스마트에디터 진입 확인")
                            return True
                    except Exception:
                        try:
                            driver.switch_to.default_content()
                        except Exception:
                            pass
                    time.sleep(0.55)
            except Exception as e:
                safe_print(f"[Chrome 에이전트] 글쓰기 URL 실패: {e}")
                dismiss_any_alert(driver)
        # 최종: 블로그 홈에서 글쓰기 버튼
        try:
            safe_print("[Chrome 에이전트] STEP3 폴백: 블로그 홈 → 글쓰기 버튼")
            driver.get(f"https://blog.naver.com/{user_id}")
            time.sleep(1.5)
            dismiss_naver_device_confirm(driver)
            if click_naver_write_entry(driver):
                deadline = time.time() + wait_sec
                while time.time() < deadline:
                    dismiss_any_alert(driver)
                    dismiss_naver_device_confirm(driver)
                    dismiss_naver_overlays(driver)
                    cur = driver.current_url or ""
                    if _naver_url_is_write_editor(cur):
                        safe_print("[Chrome 에이전트] ✅ STEP3 스마트에디터 진입 확인(폴백)")
                        return True
                    try:
                        driver.switch_to.default_content()
                        frames = driver.find_elements(
                            By.CSS_SELECTOR, "iframe#mainFrame, iframe[name='mainFrame']"
                        )
                        if frames:
                            driver.switch_to.frame(frames[0])
                        editables = driver.find_elements(
                            By.CSS_SELECTOR,
                            "div[contenteditable='true'], .se-documentTitle, .se-main-container",
                        )
                        visible = [e for e in editables if e.is_displayed()]
                        driver.switch_to.default_content()
                        if visible:
                            safe_print("[Chrome 에이전트] ✅ STEP3 스마트에디터 진입 확인(폴백)")
                            return True
                    except Exception:
                        try:
                            driver.switch_to.default_content()
                        except Exception:
                            pass
                    time.sleep(0.55)
        except Exception as e:
            safe_print(f"[Chrome 에이전트] 글쓰기 폴백 실패: {e}")
        return False

    def ensure_naver_write_ready(self, driver, user_id: str, user_pw: str) -> bool:
        """필수 순서: ①로그인확인 → ②로그인 → ③글쓰기 에디터. 완료 전 작성 금지."""
        safe_print("=" * 50)
        safe_print("[Chrome 에이전트] 네이버 발행 준비 — 로그인 → 글쓰기 순서 강제")
        safe_print("=" * 50)

        if not user_id or str(user_id).startswith("your_naver"):
            safe_print("[Chrome 에이전트 오류] NAVER_ID 없음")
            return False

        # 계정 전환
        if self.current_naver_user_id and self.current_naver_user_id != user_id:
            try:
                safe_print(f"[Chrome 에이전트] 계정 전환 로그아웃 ({self.current_naver_user_id} → {user_id})")
                driver.get("https://nid.naver.com/nidlogin.logout")
                time.sleep(1.5)
                dismiss_any_alert(driver)
                self.current_naver_user_id = None
            except Exception:
                pass

        # STEP1: 로그인
        safe_print("[Chrome 에이전트] ▶ STEP1/3 로그인 상태 확인 (글쓰기 URL 사용 안 함)")
        logged = self.naver_check_logged_in(driver, user_id)
        if not logged:
            safe_print("[Chrome 에이전트] ▶ STEP1/3 로그인 수행...")
            if not self.naver_do_login(driver, user_id, user_pw):
                return False
        else:
            safe_print("[Chrome 에이전트] ▶ STEP1/3 이미 로그인됨")
            self.current_naver_user_id = user_id

        # 새 기기(브라우저) 등록 화면이 끼어 있으면 「등록」 처리
        for _ in range(5):
            dismiss_any_alert(driver)
            if not dismiss_naver_device_confirm(driver):
                break
            time.sleep(0.5)

        # STEP2: 재확인
        safe_print("[Chrome 에이전트] ▶ STEP2/3 로그인 재확인...")
        if not self.naver_check_logged_in(driver, user_id):
            safe_print("[Chrome 에이전트 오류] STEP2 실패 — 로그인 세션 없음. 글쓰기 진입 중단")
            return False

        # STEP3: 글쓰기 (로그인 후에만)
        safe_print("[Chrome 에이전트] ▶ STEP3/3 글쓰기 에디터 진입...")
        if not self.open_naver_write_editor(driver, user_id, wait_sec=12.0, require_login=True):
            safe_print("[Chrome 에이전트 오류] STEP3 실패 — 에디터 미진입")
            return False

        safe_print("[Chrome 에이전트] ✅ 준비 완료 — 이제 제목/본문/이미지 입력을 시작합니다")
        return True

    def naver_login_full(self, driver, user_id: str, user_pw: str) -> bool:
        """하위 호환: 로그인+글쓰기 준비까지 (ensure_naver_write_ready)."""
        return self.ensure_naver_write_ready(driver, user_id, user_pw)

    def _is_inside_title(self, el) -> bool:
        try:
            return bool(el.find_element(
                By.XPATH,
                "./ancestor-or-self::*[contains(@class,'se-documentTitle') or contains(@class,'se-document-title') or contains(@class,'se-section-documentTitle')]"
            ))
        except Exception:
            return False

    def _find_title_editable(self, driver):
        """스마트에디터 제목 전용 입력 요소만 탐색 (.se-placeholder 등 본문 후보 제외)"""
        title_selectors = [
            ".se-section-documentTitle div[contenteditable='true']",
            ".se-documentTitle div[contenteditable='true']",
            ".se-document-title div[contenteditable='true']",
            ".se-documentTitle .se-text-paragraph",
            ".se-document-title .se-text-paragraph",
            ".se-title-text",
            "div.se-component.se-documentTitle p.se-text-paragraph",
        ]
        for sel in title_selectors:
            try:
                for el in driver.find_elements(By.CSS_SELECTOR, sel):
                    if el.is_displayed():
                        return el
            except Exception:
                pass
        return None

    def _activate_body_area(self, driver):
        """제목 입력 후 본문 영역으로 포커스 이동 (Enter 없이 Tab/클릭)"""
        try:
            ActionChains(driver).send_keys(Keys.TAB).perform()
            time.sleep(0.3)
        except Exception:
            pass
        for sel in [
            ".se-main-container .se-component.se-text",
            ".se-main-container .se-component-content",
            ".se-section-text",
            ".se-placeholder",
            ".se-main-container",
        ]:
            try:
                for el in driver.find_elements(By.CSS_SELECTOR, sel):
                    if not el.is_displayed() or self._is_inside_title(el):
                        continue
                    driver.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
                    ActionChains(driver).move_to_element(el).click().perform()
                    time.sleep(0.35)
                    return True
            except Exception:
                continue
        return False

    def _find_body_editable(self, driver):
        """제목 영역을 제외한 본문 contenteditable만 탐색"""
        self._activate_body_area(driver)
        body_selectors = [
            ".se-main-container .se-component.se-text .se-section-text div[contenteditable='true']",
            ".se-main-container .se-component.se-text p.se-text-paragraph",
            ".se-main-container .se-component:not(.se-documentTitle):not(.se-component-documentTitle) .se-section-text div[contenteditable='true']",
            ".se-main-container .se-component:not(.se-documentTitle) p.se-text-paragraph",
            ".se-main-container .se-component-text div[contenteditable='true']",
            ".se-section-text div[contenteditable='true']",
            ".se-main-container div[contenteditable='true']",
            "div[contenteditable='true']",
            "p.se-text-paragraph",
        ]
        for sel in body_selectors:
            try:
                for el in driver.find_elements(By.CSS_SELECTOR, sel):
                    if not el.is_displayed():
                        continue
                    if self._is_inside_title(el):
                        continue
                    return el
            except Exception:
                pass
        return None

    def _paste_into_element(self, driver, element, text: str, clear_first: bool = True):
        """지정 요소에만 포커스 후 클립보드 붙여넣기 (다른 영역 오염 방지)"""
        self.copy_to_clipboard(text)
        driver.execute_script("arguments[0].focus();", element)
        actions = ActionChains(driver)
        actions.click(element).pause(0.25)
        if clear_first:
            actions.key_down(Keys.CONTROL).send_keys('a').key_up(Keys.CONTROL).pause(0.1)
            actions.send_keys(Keys.DELETE).pause(0.15)
        actions.key_down(Keys.CONTROL).send_keys('v').key_up(Keys.CONTROL)
        actions.perform()
        time.sleep(0.35)

    def _last_body_editable(self, driver):
        """제목 제외 본문 contenteditable 중 마지막(이미지 뒤 이어쓰기용)"""
        try:
            candidates = driver.find_elements(
                By.CSS_SELECTOR,
                ".se-main-container div[contenteditable='true'], .se-main-container .se-text-paragraph",
            )
            body_els = [el for el in candidates if el.is_displayed() and not self._is_inside_title(el)]
            if body_els:
                return body_els[-1]
        except Exception:
            pass
        return None

    def _focus_body_end(self, driver):
        """문서 맨 끝으로 커서를 이동해 이어쓰기/이미지 삽입 위치 확보"""
        body_el = self._last_body_editable(driver)
        if not body_el:
            self._activate_body_area(driver)
            body_el = self._last_body_editable(driver) or self._find_body_editable(driver)
        if not body_el:
            return None
        try:
            driver.execute_script("arguments[0].scrollIntoView({block:'center'});", body_el)
            ActionChains(driver).click(body_el).pause(0.2).key_down(Keys.CONTROL).send_keys(Keys.END).key_up(Keys.CONTROL).perform()
            time.sleep(0.15)
            ActionChains(driver).send_keys(Keys.END).pause(0.1).send_keys(Keys.ENTER).perform()
            time.sleep(0.25)
            # 이미지 컴포넌트 뒤 새 문단이 생기면 그쪽으로 재포커스
            newer = self._last_body_editable(driver)
            if newer is not None:
                body_el = newer
                ActionChains(driver).click(body_el).pause(0.1).send_keys(Keys.END).perform()
                time.sleep(0.1)
        except Exception:
            try:
                ActionChains(driver).click(body_el).perform()
            except Exception:
                pass
        return body_el

    def _paste_at_cursor(self, driver, text: str):
        """현재 커서 위치에만 붙여넣기 (재클릭으로 위치가 튀는 것 방지)"""
        self.copy_to_clipboard(text)
        ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
        time.sleep(0.4)

    def _split_body_for_images(self, full_body: str, image_count: int) -> list:
        """본문을 이미지 개수+1 구간으로 나눠 중간에 사진을 끼움. [IMAGE] 마커 우선."""
        text = (full_body or "").strip()
        if not text:
            return [""]
        try:
            from app.content.image_markers import split_by_image_markers, count_image_markers

            if count_image_markers(text) > 0:
                parts = split_by_image_markers(text)
                return parts if parts else [text]
        except Exception:
            pass
        if int(image_count or 0) <= 0:
            return [text]
        parts_needed = int(image_count) + 1
        paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if len(paras) < 2:
            paras = [p.strip() for p in text.split("\n") if p.strip()]
        if len(paras) >= parts_needed:
            size = max(1, len(paras) // parts_needed)
            chunks = []
            for i in range(parts_needed):
                start_i = i * size
                end_i = len(paras) if i == parts_needed - 1 else (i + 1) * size
                chunks.append("\n\n".join(paras[start_i:end_i]).strip())
            return [c for c in chunks if c] or [text]
        chunk = max(80, len(text) // parts_needed)
        chunks = []
        cursor = 0
        for i in range(parts_needed):
            if i == parts_needed - 1:
                chunks.append(text[cursor:].strip())
                break
            end_i = min(len(text), cursor + chunk)
            piece = text[cursor:end_i]
            cut = -1
            for sep in ["다.\n", "요.\n", "니다.", "다.", "요.", ".\n", "!"]:
                idx = piece.rfind(sep)
                if idx > len(piece) * 0.35:
                    cut = idx + len(sep)
                    break
            if cut > 0:
                end_i = cursor + cut
            chunks.append(text[cursor:end_i].strip())
            cursor = end_i
        return [c for c in chunks if c] or [text]

    def _upload_single_image_at_cursor(self, driver, image_path: str) -> bool:
        """현재 본문 커서 위치에 이미지 1장 삽입"""
        if not image_path or not os.path.exists(image_path):
            return False
        abs_path = os.path.abspath(image_path)
        self._focus_body_end(driver)
        time.sleep(0.25)

        photo_selectors = [
            "button.se-image-toolbar-button",
            "button[data-name='image']",
            "button[data-type='image']",
            ".se-toolbar-item-image button",
            "button[class*='image']",
            "button[aria-label*='사진']",
            "button[title*='사진']",
            "button[title*='이미지']",
            "button.se-insert-image",
        ]
        for sel in photo_selectors:
            try:
                for btn in driver.find_elements(By.CSS_SELECTOR, sel):
                    if btn.is_displayed() and btn.is_enabled():
                        driver.execute_script("arguments[0].click();", btn)
                        time.sleep(0.7)
                        break
                else:
                    continue
                break
            except Exception:
                continue

        try:
            inputs = driver.find_elements(By.CSS_SELECTOR, "input[type='file']")
            ranked = []
            for f_inp in inputs:
                accept = (f_inp.get_attribute("accept") or "").lower()
                ranked.append((0 if ("image" in accept or accept == "") else 1, f_inp))
            ranked.sort(key=lambda x: x[0])
            for _, f_inp in ranked:
                try:
                    driver.execute_script(
                        "arguments[0].style.display='block'; arguments[0].style.opacity=1;"
                        " arguments[0].style.visibility='visible'; arguments[0].removeAttribute('hidden');",
                        f_inp,
                    )
                    f_inp.send_keys(abs_path)
                    time.sleep(2.8)
                    safe_print(f"[이미지] 본문 중간 삽입: {os.path.basename(abs_path)}")
                    try:
                        ActionChains(driver).send_keys(Keys.ENTER).pause(0.15).send_keys(Keys.ENTER).perform()
                    except Exception:
                        pass
                    time.sleep(0.45)
                    return True
                except Exception:
                    continue
        except Exception as e:
            safe_print(f"[이미지] 삽입 예외: {e}")
        safe_print(f"[이미지] 본문 삽입 실패: {os.path.basename(abs_path)}")
        return False

    def _upload_images_to_naver_editor(self, driver, image_paths: list) -> int:
        uploaded = 0
        for path in image_paths or []:
            if self._upload_single_image_at_cursor(driver, path):
                uploaded += 1
        return uploaded

    def automate_naver_editor_post_full(self, driver, article: dict, image_path: str = "", image_paths: list = None) -> bool:
        """제목 → 본문구간과 이미지 교차 삽입 → 발행"""
        try:
            safe_print("[Chrome 에이전트] 네이버 스마트에디터 접속 대기 중...")
            # '게시물이 삭제되었거나...' 알림 등 즉시 닫기
            for _ in range(4):
                dismiss_any_alert(driver)
                time.sleep(0.3)
            dismiss_naver_overlays(driver)
            time.sleep(1.0)

            cur = driver.current_url or ""
            # 로그인 페이지면 작성 중단 (여기서 글쓰기 URL로 도망가지 않음)
            if _naver_url_is_login(cur) or "nidlogin.login" in cur.lower():
                safe_print("[Chrome 에이전트 오류] 로그인 미완료 상태에서 작성 시도 차단")
                return False
            if _naver_url_is_public_home(cur) or ("redirect=write" in cur.lower() and "goblogwrite" not in cur.lower()):
                safe_print(f"[Chrome 에이전트] 에디터 아님 → 로그인 확인 후 재진입 | {cur}")
                uid = self.current_naver_user_id or getattr(settings, "NAVER_BLOG_ID", "") or os.getenv("NAVER_ID_1", "")
                pw = getattr(settings, "NAVER_BLOG_PW", "") or os.getenv("NAVER_PW_1", "")
                if not self.ensure_naver_write_ready(driver, uid, pw):
                    safe_print("[Chrome 에이전트 오류] 로그인→에디터 재진입 실패")
                    return False

            if "nid.naver.com" in (driver.current_url or "") and "login" in (driver.current_url or "").lower():
                safe_print("[Chrome 에이전트 오류] 로그인 미완료로 에디터 진입 실패")
                return False

            try:
                driver.switch_to.default_content()
                WebDriverWait(driver, 15).until(
                    EC.frame_to_be_available_and_switch_to_it((By.ID, "mainFrame"))
                )
                safe_print("[Chrome 에이전트] mainFrame 전환 성공")
            except Exception:
                try:
                    driver.switch_to.frame("mainFrame")
                except Exception:
                    driver.switch_to.default_content()
                    safe_print("[Chrome 에이전트] mainFrame 없음 - 상위 프레임 사용")

            try:
                WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, "div[contenteditable='true'], .se-text-paragraph, .se-documentTitle"))
                )
            except Exception:
                pass
            time.sleep(1.0)
            dismiss_any_alert(driver)

            for sel in [".se-popup-button-cancel", ".se-help-panel-close-button", "button.btn_cancel", ".se-btn-cancel", "button.se-popup-close-button"]:
                try:
                    for btn in driver.find_elements(By.CSS_SELECTOR, sel):
                        if btn.is_displayed():
                            btn.click()
                            time.sleep(0.35)
                except Exception:
                    pass

            paths = [os.path.abspath(p) for p in (image_paths or []) if p and os.path.exists(p)]
            if image_path and os.path.exists(image_path):
                one = os.path.abspath(image_path)
                if one not in paths:
                    paths.insert(0, one)
            if paths:
                try:
                    from app.content.image_markers import inject_article_image_markers

                    article["content"] = inject_article_image_markers(
                        article.get("content") or "", count=len(paths)
                    )
                except Exception:
                    pass

            title_text = (article.get("title") or "").strip()
            safe_print(f"[Chrome 에이전트] 제목 입력: '{title_text}'")
            title_el = self._find_title_editable(driver)
            if title_el:
                try:
                    self._paste_into_element(driver, title_el, title_text, clear_first=True)
                    safe_print("[Chrome 에이전트] 제목 입력 완수")
                except Exception as e:
                    safe_print(f"[Chrome 에이전트] 제목 예외: {e}")
            else:
                safe_print("[Chrome 에이전트 경고] 제목란을 찾지 못함")

            store = article.get("store_link") or ""
            tags = article.get("hashtags") or ""
            content = (article.get("content") or "").strip()
            # 본문에 이미 구매링크가 없으면 footer로 보강
            if store and store not in content:
                try:
                    from app.product_links import purchase_cta_block

                    content = (
                        content
                        + purchase_cta_block(
                            article.get("product") or "",
                            article.get("keyword") or "",
                            store,
                            for_naver_body=True,
                        )
                    ).strip()
                except Exception:
                    content = f"{content}\n\n[공식 스토어 — 구매 링크]\n{store}".strip()
            footer = (tags or "").strip()
            sections = self._split_body_for_images(content, len(paths))
            if sections and footer and footer not in sections[-1]:
                sections[-1] = (sections[-1] + "\n\n" + footer).strip()

            safe_print(f"[Chrome 에이전트] 본문 {len(sections)}구간 + 이미지 {len(paths)}장 교차 삽입 (글→사진→글)")
            body_ok = False
            img_ok = 0

            for i, section in enumerate(sections):
                if i == 0:
                    body_el = self._find_body_editable(driver)
                    if not body_el:
                        safe_print("[Chrome 에이전트 오류] 본문 입력란 없음")
                        break
                    try:
                        self._paste_into_element(driver, body_el, section, clear_first=True)
                        body_ok = True
                        safe_print(f"[Chrome 에이전트] 본문 구간 {i+1}/{len(sections)} 입력")
                        time.sleep(0.45)
                    except Exception as e:
                        safe_print(f"[Chrome 에이전트] 본문 구간 {i+1} 예외: {e}")
                else:
                    if not self._focus_body_end(driver):
                        safe_print("[Chrome 에이전트 오류] 본문 끝 포커스 실패")
                        break
                    try:
                        self._paste_at_cursor(driver, section)
                        body_ok = True
                        safe_print(f"[Chrome 에이전트] 본문 구간 {i+1}/{len(sections)} 이어붙임")
                        time.sleep(0.45)
                    except Exception as e:
                        safe_print(f"[Chrome 에이전트] 본문 구간 {i+1} 예외: {e}")

                if i < len(paths) and i < len(sections) - 1:
                    if self._upload_single_image_at_cursor(driver, paths[i]):
                        img_ok += 1
                    time.sleep(0.55)

            for j in range(img_ok, len(paths)):
                if self._upload_single_image_at_cursor(driver, paths[j]):
                    img_ok += 1

            try:
                title_check = self._find_title_editable(driver)
                sample = content[:40] if content else ""
                if title_check and sample and sample in (title_check.text or ""):
                    safe_print("[Chrome 에이전트] 제목 오염 감지 → 재설정")
                    self._paste_into_element(driver, title_check, title_text, clear_first=True)
            except Exception:
                pass

            safe_print(f"[Chrome 에이전트] 본문 중간 이미지 삽입: {img_ok}/{len(paths)}장")
            if not body_ok:
                safe_print("[Chrome 에이전트 오류] 본문 미입력으로 발행 중단")
                return False

            # 4. 1차 & 2차 최종 발행 버튼 클릭
            time.sleep(1.5)
            return click_naver_publish_buttons(driver)

        except Exception as e:
            safe_print(f"[네이버 에디터 처리 알림] {e}")
            return False

    def _try_blogger_api_publish(self, article: dict, interactive_auth: bool = False) -> dict | None:
        """Blogger API 발행 시도. 시크릿/토큰 경로를 해석해 빈 .env 덮어쓰기도 복구."""
        try:
            from app.publish.blogger_api import publish_from_article, _client_secrets_path, _token_path

            secrets = _client_secrets_path()
            token = _token_path()
            if not secrets or not os.path.exists(secrets):
                safe_print(f"[Blogger] OAuth client JSON 없음: {secrets or '(미설정)'}")
                return {"posted": False, "message": f"OAuth client 없음: {secrets}"}
            token_ok = bool(token and os.path.exists(token) and os.path.getsize(token) > 20)
            # 토큰 없을 때 interactive OAuth는 GUI/파이프라인을 막아 버림 → 별도 인증 안내 + Selenium 폴백
            if not token_ok and not interactive_auth:
                safe_print(
                    "[Blogger] 토큰 없음 → API 스킵. "
                    "한 번만 실행: python apps/auth_blogger_oauth.py 또는 run_blogger_oauth.bat"
                )
                # 백그라운드에서 OAuth 안내 URL 준비(비차단). 실제 승인은 사용자.
                try:
                    import subprocess
                    import sys

                    flag = os.path.join(str(PROJECT_ROOT), "data", "_blogger_oauth_started.flag")
                    if not os.path.exists(flag):
                        open(flag, "w", encoding="utf-8").write("1")
                        subprocess.Popen(
                            [sys.executable, "-u", os.path.join(str(PROJECT_ROOT), "apps", "auth_blogger_oauth.py")],
                            cwd=str(PROJECT_ROOT),
                            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
                        )
                        safe_print("[Blogger] OAuth 창을 새로 열었습니다 — Google 승인 후 토큰이 저장됩니다.")
                except Exception as e:
                    safe_print(f"[Blogger] OAuth 자동기동 스킵: {e}")
                return {
                    "posted": False,
                    "message": "blogger_token.json 없음 — apps/auth_blogger_oauth.py 실행 필요",
                    "need_oauth": True,
                }
            safe_print(
                f"[Blogger] API 발행 시도 (secrets={os.path.basename(secrets)}, "
                f"token={'Y' if token_ok else 'N'}, interactive={interactive_auth})"
            )
            return publish_from_article(
                article,
                blog_id=os.getenv("BLOGGER_BLOG_ID", "") or getattr(settings, "BLOGGER_BLOG_ID", ""),
                interactive_auth=interactive_auth,
            )
        except Exception as e:
            safe_print(f"[Blogger] API 예외: {e}")
            return {"posted": False, "message": str(e)}

    def _prepare_clipboard_package(self, article: dict, image_paths: list = None) -> str:
        store = article.get("store_link") or ""
        tags = article.get("hashtags") or ""
        body = (article.get("content") or "").strip()
        title = (article.get("title") or "").strip()
        img_note = ""
        if image_paths:
            names = ", ".join(os.path.basename(p) for p in image_paths if p)
            img_note = f"\n\n[로컬 이미지 폴더에 생성됨: {names}]\n"
        store_block = f"\n\n[공식 스토어 — 구매 링크]\n{store}\n" if store else ""
        package = f"{title}\n\n{body}{img_note}{store_block}\n{tags}".strip()
        self.copy_to_clipboard(package)
        return package

    def _blogger_body_iframe(self, driver):
        """본문 편집 iframe (큰 editable) 반환. 없으면 None."""
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        best = None
        best_h = 0
        for fr in driver.find_elements(By.CSS_SELECTOR, "iframe.editable, iframe.ZW3ZFc, iframe"):
            try:
                if not fr.is_displayed():
                    continue
                h = int((fr.size or {}).get("height") or 0)
                w = int((fr.size or {}).get("width") or 0)
                if h < 150 or w < 250:
                    continue
                if h > best_h:
                    best = fr
                    best_h = h
            except Exception:
                continue
        return best

    def _blogger_read_body_text(self, driver) -> str:
        fr = self._blogger_body_iframe(driver)
        if not fr:
            return ""
        try:
            driver.switch_to.frame(fr)
            txt = (
                driver.execute_script(
                    "return (document.body && (document.body.innerText || document.body.textContent)) || '';"
                )
                or ""
            )
            driver.switch_to.default_content()
            return str(txt).strip()
        except Exception:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            return ""

    def _blogger_fill_body_html(self, driver, body: str, raw_html: bool = False) -> bool:
        """본문 iframe에 HTML 단락으로 강제 주입 + input 이벤트 + 클립보드 붙여넣기.

        raw_html=True 이면 <img> 등 이미 만든 HTML을 escape 없이 insertHTML.
        """
        body = (body or "").strip()
        if not body:
            return False
        # 1) HTML 보기 모드 textarea 우선 (있으면 가장 확실)
        try:
            html_btns = driver.find_elements(
                By.XPATH,
                "//button[contains(.,'HTML') or contains(.,'html')]"
                " | //div[@role='button' and (contains(.,'HTML') or contains(.,'html'))]"
                " | //*[@aria-label='HTML' or @aria-label='html']",
            )
            for b in html_btns:
                if b.is_displayed():
                    try:
                        driver.execute_script("arguments[0].click();", b)
                        time.sleep(0.8)
                        break
                    except Exception:
                        pass
            for ta in driver.find_elements(By.CSS_SELECTOR, "textarea"):
                try:
                    if not ta.is_displayed():
                        continue
                    h = (ta.size or {}).get("height") or 0
                    if h < 120:
                        continue
                    if raw_html:
                        paras = body
                    else:
                        paras = "".join(
                            f"<p>{line}</p>" if line.strip() else "<p><br/></p>"
                            for line in body.split("\n")
                        )
                    self._paste_into_element(driver, ta, paras, clear_first=True)
                    # Compose 복귀
                    for b in driver.find_elements(
                        By.XPATH,
                        "//button[contains(.,'작성') or contains(.,'Compose') or contains(.,'작성 모드')]"
                        " | //*[@aria-label='작성' or contains(@aria-label,'Compose')]",
                    ):
                        if b.is_displayed():
                            try:
                                driver.execute_script("arguments[0].click();", b)
                                time.sleep(0.6)
                            except Exception:
                                pass
                            break
                    got = self._blogger_read_body_text(driver)
                    if len(got) >= min(80, len(body) // 4) or (body[:10] in got):
                        safe_print(f"[Blogger] HTML모드 본문 입력 OK ({len(got)}자)")
                        return True
                except Exception:
                    continue
        except Exception as e:
            safe_print(f"[Blogger] HTML모드 스킵: {e}")

        fr = self._blogger_body_iframe(driver)
        if not fr:
            safe_print("[Blogger] 본문 iframe 없음")
            return False
        try:
            driver.switch_to.frame(fr)
            # JS: 단락 HTML + 이벤트 (Blogger Closure 에디터용)
            ok = driver.execute_script(
                r"""
                const bodyText = arguments[0] || '';
                const rawHtml = !!arguments[1];
                const el = document.body;
                if (!el) return {ok:false, reason:'no-body'};
                el.setAttribute('contenteditable', 'true');
                el.focus();
                let paras = bodyText;
                if (!rawHtml) {
                  paras = bodyText.split(/\n/).map(line => {
                    const t = (line || '').replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
                    return t ? ('<p>'+t+'</p>') : '<p><br></p>';
                  }).join('');
                }
                try {
                  document.execCommand('selectAll', false, null);
                  document.execCommand('delete', false, null);
                } catch (e) {}
                let inserted = false;
                try {
                  inserted = document.execCommand('insertHTML', false, paras);
                } catch (e) {}
                if (!inserted && !rawHtml) {
                  try {
                    inserted = document.execCommand('insertText', false, bodyText);
                  } catch (e2) {}
                }
                if (!(el.innerText || '').trim() || (rawHtml && !el.querySelector('img') && /<img/i.test(paras))) {
                  el.innerHTML = paras;
                }
                ['input','change','keyup','blur'].forEach(ev => {
                  try { el.dispatchEvent(new Event(ev, {bubbles:true})); } catch (e) {}
                });
                try {
                  el.dispatchEvent(new InputEvent('input', {bubbles:true, inputType:'insertFromPaste', data: bodyText.slice(0,40)}));
                } catch (e) {}
                const got = (el.innerText || '').trim();
                const nImg = el.querySelectorAll('img').length;
                return {ok: got.length >= Math.min(40, Math.floor(bodyText.replace(/<[^>]+>/g,'').length/5)) || nImg>0,
                        len: got.length, imgs: nImg, head: got.slice(0,40)};
                """,
                body,
                bool(raw_html),
            ) or {}
            driver.switch_to.default_content()
            if ok.get("ok"):
                safe_print(f"[Blogger] JS본문 OK len={ok.get('len')}")
            else:
                safe_print(f"[Blogger] JS본문 미흡: {ok}")
        except Exception as e:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            safe_print(f"[Blogger] JS본문 예외: {e}")

        # 실제 키보드 붙여넣기 (모델 dirty 플래그) — raw HTML(이미지)은 덮어쓰지 않음
        fr = self._blogger_body_iframe(driver) if not raw_html else None
        if fr:
            try:
                driver.switch_to.frame(fr)
                body_el = driver.find_elements(By.CSS_SELECTOR, "body")[0]
                self.copy_to_clipboard(body)
                try:
                    body_el.click()
                except Exception:
                    driver.execute_script("arguments[0].focus();", body_el)
                time.sleep(0.2)
                ActionChains(driver).key_down(Keys.CONTROL).send_keys("a").key_up(
                    Keys.CONTROL
                ).pause(0.1).send_keys(Keys.DELETE).pause(0.15).key_down(
                    Keys.CONTROL
                ).send_keys("v").key_up(Keys.CONTROL).perform()
                time.sleep(0.8)
                # blur로 저장 트리거
                try:
                    driver.execute_script(
                        "document.body.blur(); "
                        "document.body.dispatchEvent(new Event('change',{bubbles:true}));"
                    )
                except Exception:
                    pass
                driver.switch_to.default_content()
            except Exception as e:
                try:
                    driver.switch_to.default_content()
                except Exception:
                    pass
                safe_print(f"[Blogger] 본문 붙여넣기 예외: {e}")

        time.sleep(1.2)  # autosave
        got = self._blogger_read_body_text(driver)
        need = min(80, max(40, len(body) // 8))
        ok = len(got) >= need or ((body[:12] in got) if len(body) >= 12 else bool(got))
        safe_print(f"[Blogger] 본문최종 len={len(got)} need>={need} ok={ok}")
        return ok

    def _blogger_js_fill(self, driver, title: str, body: str) -> dict:
        """draft.blogger.com — 제목=input[aria-label=제목], 본문=iframe.editable."""
        out = {"titleOk": False, "bodyOk": False, "nodes": 0, "meta": []}
        # 제목: Material input (type 속성 없는 경우 많음)
        try:
            title_ok = driver.execute_script(
                r"""
                const titleText = arguments[0] || '';
                const setNative = (el, text) => {
                  const proto = window.HTMLInputElement.prototype;
                  const desc = Object.getOwnPropertyDescriptor(proto, 'value');
                  if (desc && desc.set) desc.set.call(el, text); else el.value = text;
                  el.dispatchEvent(new Event('input', {bubbles:true}));
                  el.dispatchEvent(new Event('change', {bubbles:true}));
                };
                const els = Array.from(document.querySelectorAll('input, textarea'));
                const el = els.find(n => {
                  const a = (n.getAttribute('aria-label')||'').toLowerCase();
                  const r = n.getBoundingClientRect();
                  return (a === '제목' || a === 'title' || a.includes('제목') || a.includes('title'))
                    && r.width > 100 && r.height > 10;
                });
                if (!el) return {ok:false, reason:'no-title'};
                el.scrollIntoView({block:'center'});
                el.focus(); el.click();
                setNative(el, titleText);
                return {ok: (el.value||'').includes(titleText.slice(0, Math.min(6, titleText.length))),
                        value: (el.value||'').slice(0,40)};
                """,
                title or "",
            ) or {}
            out["titleOk"] = bool(title_ok.get("ok"))
            out["meta"].append({"title": title_ok})
        except Exception as e:
            out["meta"].append({"titleErr": str(e)})

        out["bodyOk"] = self._blogger_fill_body_html(driver, body)
        try:
            out["nodes"] = int(
                driver.execute_script(
                    "return document.querySelectorAll('input,textarea,iframe.editable,[contenteditable=true]').length;"
                )
                or 0
            )
        except Exception:
            pass
        return out

    def _blogger_keyboard_fill(self, driver, title: str, body: str) -> dict:
        """제목 input + 본문 iframe 에 클립보드/send_keys."""
        out = {"titleOk": False, "bodyOk": False}
        try:
            title_el = None
            for sel in (
                "input[aria-label='제목']",
                "input[aria-label='Title']",
                "input[aria-label*='제목']",
                "input[aria-label*='Title']",
            ):
                try:
                    for el in driver.find_elements(By.CSS_SELECTOR, sel):
                        if el.is_displayed() and (el.size.get("width") or 0) > 100:
                            title_el = el
                            break
                    if title_el:
                        break
                except Exception:
                    continue
            if title_el:
                self._paste_into_element(driver, title_el, title or "", clear_first=True)
                try:
                    out["titleOk"] = (title or "")[:6] in (title_el.get_attribute("value") or "")
                except Exception:
                    out["titleOk"] = True

            out["bodyOk"] = self._blogger_fill_body_html(driver, body or "")
            safe_print(
                f"[Blogger] 키보드 입력 시도 title={out['titleOk']} body={out['bodyOk']}"
            )
        except Exception as e:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            safe_print(f"[Blogger] 키보드 입력 실패: {e}")
        return out

    def _ensure_blogger_comments_entry(self, driver, comments_url: str = "") -> bool:
        """필수: https://draft.blogger.com/u/1/blog/comments/{id} 직접 진입."""
        comments_url = canonical_blogger_comments_url(comments_url or "")
        m = re.search(r"/blog/comments/(\d+)", comments_url)
        expect_id = m.group(1) if m else "80488746860695244"

        def _on_comments() -> bool:
            low = (driver.current_url or "").lower()
            if "accounts.google.com" in low or "/signin" in low or "servicelogin" in low:
                return False
            if "draft.blogger.com" not in low:
                return False
            got = re.search(r"/blog/comments/(\d+)", low)
            return bool(got) and got.group(1) == expect_id

        try:
            from app.job_progress import report as _job

            _job("Blogger 댓글함 진입", comments_url, agent="Blogger/Chrome", mode="직렬", stage="publish", framework="draft.blogger.com/u/1/comments")
        except Exception:
            pass
        safe_print(f"[Blogger] 필수 직접 진입(댓글함): {comments_url}")
        for attempt in range(1, 5):
            try:
                driver.get(comments_url)
            except Exception as e:
                safe_print(f"[Blogger] 댓글함 진입 시도 {attempt} 실패: {e}")
                time.sleep(2.0)
                continue
            time.sleep(3.0)
            cur = (driver.current_url or "").lower()
            if "accounts.google.com" in cur or "/signin" in cur or "servicelogin" in cur:
                wait_sec = 300
                try:
                    wait_sec = max(120, int(os.getenv("BLOGGER_LOGIN_WAIT_SEC") or "300"))
                except Exception:
                    wait_sec = 300
                safe_print(
                    f"[Blogger] Google 로그인 필요 — /u/1 계정으로 로그인하세요. "
                    f"완료 후 {comments_url} 재진입 (최대 {wait_sec}초)..."
                )
                deadline = time.time() + wait_sec
                while time.time() < deadline:
                    time.sleep(2.0)
                    c2 = (driver.current_url or "").lower()
                    if "accounts.google.com" not in c2 and "/signin" not in c2:
                        break
                try:
                    driver.get(comments_url)
                except Exception:
                    pass
                time.sleep(3.0)
            if _on_comments():
                safe_print(f"[Blogger] 댓글함 진입 확인: {driver.current_url}")
                return True
            safe_print(
                f"[Blogger] 잘못된 위치({(driver.current_url or '')[:110]}) → {comments_url} 강제 이동"
            )
        safe_print("[Blogger] draft.blogger.com/u/1/blog/comments 직접 진입 실패")
        return False

    def _ensure_blogger_posts_entry(self, driver, posts_url: str) -> bool:
        """댓글함(/u/1/comments) 먼저 진입한 뒤 같은 계정 글목록으로 이동."""
        if not self._ensure_blogger_comments_entry(driver):
            return False
        posts_url = canonical_blogger_posts_url(posts_url or "")
        m = re.search(r"/blog/posts/(\d+)", posts_url)
        expect_id = m.group(1) if m else "80488746860695244"

        def _on_list() -> bool:
            low = (driver.current_url or "").lower()
            if "accounts.google.com" in low or "/signin" in low or "servicelogin" in low:
                return False
            if "draft.blogger.com" not in low:
                return False
            got = re.search(r"/blog/posts/(\d+)", low)
            return bool(got) and got.group(1) == expect_id

        safe_print(f"[Blogger] 댓글함 확인 후 글목록: {posts_url}")
        for attempt in range(1, 4):
            try:
                driver.get(posts_url)
            except Exception as e:
                safe_print(f"[Blogger] 글목록 시도 {attempt} 실패: {e}")
                time.sleep(2.0)
                continue
            time.sleep(2.5)
            if _on_list():
                safe_print(f"[Blogger] 글목록 진입 확인: {driver.current_url}")
                return True
            safe_print(
                f"[Blogger] 글목록 아님({(driver.current_url or '')[:110]}) → {posts_url}"
            )
        safe_print("[Blogger] draft.blogger.com 글목록 진입 실패")
        return False

    def _blogger_open_create_editor(self, driver) -> bool:
        """글목록 → 「+ 새 글」→ /blog/post/edit/{blog}/{postId} (필드 필수).

        create URL(/edit/create/) 은 빈 SPA로 남는 경우가 많아 최후 수단만 사용.
        """
        bid = (settings.BLOGGER_BLOG_ID or "").strip() or "80488746860695244"
        create_url = settings.blogger_create_url
        if "draft.blogger.com" not in (create_url or "").lower():
            create_url = settings.blogger_create_url or (
                f"https://draft.blogger.com/u/1/blog/post/edit/create/{bid}?hl=ko"
            )
        posts_url = canonical_blogger_posts_url()

        def _on_editor_url(url: str) -> bool:
            u = (url or "").lower()
            if "draft.blogger.com" not in u:
                return False
            # /blog/post/edit/{blogId}/{postId} 또는 create
            return "/blog/post/edit/" in u or "/post/edit/" in u

        def _has_editor_fields() -> bool:
            try:
                n = driver.execute_script(
                    """
                    const title = Array.from(document.querySelectorAll('input,textarea')).some(el => {
                      const a = (el.getAttribute('aria-label')||'').toLowerCase();
                      const r = el.getBoundingClientRect();
                      return (a.includes('제목') || a === 'title' || a.includes('title'))
                        && r.width > 100 && r.height > 10;
                    });
                    const iframe = Array.from(document.querySelectorAll('iframe.editable, iframe.ZW3ZFc, iframe'))
                      .some(el => {
                        const r = el.getBoundingClientRect();
                        return r.height > 120 && r.width > 200;
                      });
                    return (title ? 1 : 0) + (iframe ? 1 : 0);
                    """
                )
                return int(n or 0) >= 1
            except Exception:
                return False

        def _click_new_post() -> bool:
            # 1) 사이드바 「+ 새 글」클릭 (create URL 직접 get 보다 SPA 클릭이 안정)
            try:
                clicked = driver.execute_script(
                    """
                    const norm = (n) => (n.innerText || n.textContent || n.getAttribute('aria-label') || '')
                      .replace(/\\s+/g,' ').trim();
                    const nodes = Array.from(document.querySelectorAll(
                      'a,button,[role=button],span,div'
                    ));
                    const cands = nodes.filter(n => {
                      const t = norm(n);
                      const aria = (n.getAttribute('aria-label')||'');
                      const hit = t === '+ 새 글' || t === '새 글' || t === '+'
                            || t === '+ New post' || t === 'New post' || t === 'New Post'
                            || t === 'Create post' || t === '글쓰기'
                            || (t.includes('+') && (t.includes('글') || t.toLowerCase().includes('post')))
                            || aria.includes('새 글') || aria.includes('글쓰기')
                            || aria.toLowerCase().includes('new post')
                            || aria.toLowerCase().includes('create post');
                      if (!hit) return false;
                      if (t.length > 28) return false;
                      const r = n.getBoundingClientRect();
                      return r.width > 8 && r.height > 8 && r.left < 480;
                    });
                    cands.sort((a,b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
                    const el = cands[0];
                    if (!el) return '';
                    const target = el.closest('a,button,[role=button]') || el;
                    target.scrollIntoView({block:'center'});
                    target.click();
                    return norm(target) || 'clicked';
                    """
                )
                if clicked:
                    safe_print(f"[Blogger] 새 글 버튼(JS): {clicked}")
                    return True
            except Exception as e:
                safe_print(f"[Blogger] 새 글 JS 클릭 예외: {e}")

            # 2) CSS/ActionChains
            for sel in (
                "button[aria-label*='새 글']",
                "a[aria-label*='새 글']",
                "[aria-label*='새 글']",
                "[aria-label*='New post']",
                "a[href*='post/edit/create']",
            ):
                try:
                    for el in driver.find_elements(By.CSS_SELECTOR, sel):
                        if not el.is_displayed():
                            continue
                        try:
                            ActionChains(driver).move_to_element(el).pause(0.25).click().perform()
                        except Exception:
                            driver.execute_script("arguments[0].click();", el)
                        safe_print(f"[Blogger] 새 글 버튼: {sel}")
                        return True
                except Exception:
                    continue

            # 3) href 직접 이동은 최후 (빈 create SPA 위험)
            try:
                hrefs = driver.execute_script(
                    """
                    return Array.from(document.querySelectorAll(
                      'a[href*="post/edit/create"]'
                    )).map(a => a.href || a.getAttribute('href') || '').filter(Boolean);
                    """
                ) or []
                for h in hrefs:
                    if h.startswith("/"):
                        h = "https://draft.blogger.com" + h
                    if "edit/create" in h:
                        safe_print(f"[Blogger] 새 글 href 직접 이동: {h[:100]}")
                        driver.get(h)
                        time.sleep(3.5)
                        return True
            except Exception as e:
                safe_print(f"[Blogger] href 수집 예외: {e}")
            return False

        def _wait_fields(sec: float = 12.0) -> bool:
            deadline = time.time() + sec
            while time.time() < deadline:
                if _has_editor_fields():
                    return True
                time.sleep(0.4)
            return _has_editor_fields()

        for attempt in range(1, 6):
            cur = (driver.current_url or "").lower()
            if "/blog/posts" not in cur:
                try:
                    driver.get(posts_url)
                except Exception:
                    pass
                time.sleep(2.5)

            # 오버레이/다이얼로그 닫기
            try:
                driver.execute_script(
                    """
                    for (const b of document.querySelectorAll('button,[role=button]')) {
                      const t = (b.innerText||b.getAttribute('aria-label')||'').trim();
                      if (t === '닫기' || t === 'Close' || t === '취소' || t === 'Cancel') {
                        try { b.click(); } catch(e) {}
                      }
                    }
                    document.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true}));
                    """
                )
            except Exception:
                pass
            time.sleep(0.6)

            # 새 글 버튼 등장 대기
            for _ in range(20):
                ready = driver.execute_script(
                    """
                    return Array.from(document.querySelectorAll('a,button,[role=button],[aria-label]'))
                      .some(n => {
                        const t = ((n.innerText||'')+(n.getAttribute('aria-label')||'')).replace(/\\s+/g,' ');
                        const r = n.getBoundingClientRect();
                        return (t.includes('새 글') || t.toLowerCase().includes('new post'))
                          && r.width > 8 && r.height > 8;
                      });
                    """
                )
                if ready:
                    break
                time.sleep(0.35)

            if not _click_new_post():
                safe_print(f"[Blogger] 새 글 버튼 미검출 ({attempt}/5)")
                time.sleep(1.0)
                continue

            # SPA: create → postId 리다이렉트 대기
            landed = False
            for _ in range(30):
                cur = (driver.current_url or "").lower()
                if "/blog/post/edit/" in cur and "/blog/posts" not in cur:
                    # create 페이지여도 필드가 생기면 OK, postId면 더 좋음
                    if _has_editor_fields():
                        landed = True
                        break
                    # create URL이면 리다이렉트 추가 대기
                    if "/edit/create/" in cur:
                        time.sleep(0.6)
                        continue
                    if _wait_fields(3.0):
                        landed = True
                        break
                time.sleep(0.45)

            if landed or _wait_fields(8.0):
                safe_print(f"[Blogger] 에디터 필드 감지 | {driver.current_url}")
                return True

            safe_print(
                f"[Blogger] 새 글 클릭 후 필드 없음 ({attempt}/5) url={(driver.current_url or '')[:90]}"
            )
            try:
                driver.get(posts_url)
            except Exception:
                pass
            time.sleep(2.0)

        # create URL 최후 수단 — 필드 없으면 글목록에서 한 번 더 클릭만
        safe_print(f"[Blogger] create URL 최후 시도: {create_url}")
        try:
            driver.get(create_url)
        except Exception as e:
            safe_print(f"[Blogger] create URL 실패: {e}")
            return False
        time.sleep(3.0)
        # create → 실제 postId 리다이렉트 대기
        for _ in range(25):
            cur = (driver.current_url or "").lower()
            if _has_editor_fields():
                safe_print(f"[Blogger] create URL 에디터 필드 감지 | {driver.current_url}")
                return True
            if "/edit/create/" not in cur and "/blog/post/edit/" in cur:
                if _wait_fields(8.0):
                    safe_print(f"[Blogger] 에디터 리다이렉트 필드 감지 | {driver.current_url}")
                    return True
            time.sleep(0.5)

        safe_print(f"[Blogger] 새 글 에디터 진입 실패 | url={(driver.current_url or '')[:100]}")
        return False

    def _blogger_click_insert_image(self, driver) -> bool:
        """draft.blogger.com 툴바 '이미지 삽입' 클릭."""
        driver.switch_to.default_content()
        sels = [
            "button[aria-label*='이미지']",
            "div[aria-label*='이미지']",
            "[aria-label*='Insert image']",
            "[aria-label*='Add image']",
            "button[aria-label*='사진']",
            "[aria-label*='Insert photo']",
            "button[data-tooltip*='이미지']",
            "//button[contains(@aria-label,'이미지') or contains(@aria-label,'Image')]",
            "//div[@role='button' and (contains(@aria-label,'이미지') or contains(.,'이미지'))]",
            "//span[normalize-space()='이미지']/ancestor::*[@role='button' or self::button][1]",
        ]
        for sel in sels:
            try:
                els = (
                    driver.find_elements(By.XPATH, sel)
                    if sel.startswith("//")
                    else driver.find_elements(By.CSS_SELECTOR, sel)
                )
                for el in els:
                    try:
                        if not el.is_displayed():
                            continue
                        driver.execute_script("arguments[0].click();", el)
                        time.sleep(0.8)
                        return True
                    except Exception:
                        continue
            except Exception:
                continue
        return False

    def _blogger_send_file_inputs(self, driver, abs_path: str) -> bool:
        """현재 컨텍스트 + iframe 안의 file input에 경로 전달."""
        def _try_here() -> bool:
            for f_inp in driver.find_elements(By.CSS_SELECTOR, "input[type='file']"):
                try:
                    accept = (f_inp.get_attribute("accept") or "").lower()
                    if accept and "video" in accept and "image" not in accept:
                        continue
                    driver.execute_script(
                        "arguments[0].style.display='block'; arguments[0].style.opacity=1;"
                        " arguments[0].style.visibility='visible'; arguments[0].removeAttribute('hidden');",
                        f_inp,
                    )
                    f_inp.send_keys(abs_path)
                    time.sleep(2.8)
                    return True
                except Exception:
                    continue
            return False

        driver.switch_to.default_content()
        if _try_here():
            return True
        frames = driver.find_elements(By.TAG_NAME, "iframe")
        for fr in frames:
            try:
                driver.switch_to.default_content()
                driver.switch_to.frame(fr)
                if _try_here():
                    driver.switch_to.default_content()
                    return True
            except Exception:
                continue
        try:
            driver.switch_to.default_content()
        except Exception:
            pass
        return False

    def _blogger_paste_image_in_body(self, driver, abs_path: str, para_index: int = 0) -> bool:
        """본문 iframe 문단 뒤에 클립보드 이미지 Ctrl+V."""
        from app.media.clipboard_image import copy_image_to_clipboard

        if not copy_image_to_clipboard(abs_path):
            return False
        fr = self._blogger_body_iframe(driver)
        if not fr:
            return False
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(fr)
            driver.execute_script(
                """
                const idx = Math.max(0, Number(arguments[0]) || 0);
                const ps = Array.from(document.querySelectorAll('p, div'));
                const target = ps[Math.min(idx, Math.max(0, ps.length - 1))] || document.body;
                const range = document.createRange();
                try { range.setStartAfter(target); } catch (e) { range.selectNodeContents(document.body); range.collapse(false); }
                range.collapse(true);
                const sel = window.getSelection();
                sel.removeAllRanges();
                sel.addRange(range);
                document.body.focus();
                """,
                para_index,
            )
            time.sleep(0.15)
            ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
            time.sleep(3.0)
            driver.switch_to.default_content()
            return True
        except Exception as e:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            safe_print(f"[Blogger] 클립보드 이미지 실패: {e}")
            return False

    def _blogger_image_para_indices(self, driver, n_img: int) -> list:
        """[IMAGE] 문단 또는 중간·끝 문단 인덱스."""
        fr = self._blogger_body_iframe(driver)
        if not fr:
            return []
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(fr)
            info = driver.execute_script(
                """
                const ps = Array.from(document.querySelectorAll('p, div'));
                const hits = [];
                ps.forEach((p, i) => {
                  const t = (p.innerText || '').trim();
                  if (/\\[IMAGE\\d*\\]|\\[이미지\\d*\\]/i.test(t)) hits.push(i);
                });
                return {hits, n: ps.length};
                """
            ) or {}
            driver.switch_to.default_content()
        except Exception:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            info = {}
        hits = list(info.get("hits") or [])
        n_p = int(info.get("n") or 0)
        want = max(1, min(int(n_img or 1), 3))
        if hits:
            return hits[:want]
        if n_p <= 1:
            return [0] * want
        if want == 1:
            return [max(0, n_p - 1)]
        if want == 2:
            return [max(0, n_p // 2), max(0, n_p - 1)]
        return [max(0, n_p // 3), max(1, (2 * n_p) // 3), max(2, n_p - 1)]

    def _blogger_strip_image_markers(self, driver) -> None:
        fr = self._blogger_body_iframe(driver)
        if not fr:
            return
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(fr)
            driver.execute_script(
                """
                const re = /\\[IMAGE\\d*\\]|\\[이미지\\d*\\]/gi;
                for (const p of document.querySelectorAll('p, div, span')) {
                  const t = p.innerText || '';
                  if (!/\\[IMAGE\\d*\\]|\\[이미지\\d*\\]/i.test(t)) continue;
                  p.innerText = t.replace(re, '').trim();
                }
                """
            )
            driver.switch_to.default_content()
        except Exception:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass

    def _blogger_count_body_imgs(self, driver) -> int:
        fr = self._blogger_body_iframe(driver)
        if not fr:
            return 0
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(fr)
            n = int(driver.execute_script("return (document.querySelectorAll('img')||[]).length;") or 0)
            driver.switch_to.default_content()
            return n
        except Exception:
            try:
                driver.switch_to.default_content()
            except Exception:
                pass
            return 0

    def _blogger_insert_content_images(self, driver, image_paths: list, body: str = "") -> int:
        """본문 중간·끝에 이미지 삽입 (인라인 HTML → 툴바 업로드 → 클립보드)."""
        paths = [os.path.abspath(p) for p in (image_paths or []) if p and os.path.isfile(p)][:3]
        if not paths:
            safe_print("[Blogger] 삽입할 이미지 파일 없음")
            return 0
        already = self._blogger_count_body_imgs(driver)
        if already >= len(paths):
            safe_print(f"[Blogger] 본문에 이미지 이미 {already}장 — 툴바 재삽입 스킵")
            self._blogger_strip_image_markers(driver)
            return already
        idxs = self._blogger_image_para_indices(driver, len(paths))
        ok = 0
        for i, path in enumerate(paths):
            para_i = idxs[i] if i < len(idxs) else (idxs[-1] if idxs else i)
            inserted = False
            try:
                self._blogger_click_insert_image(driver)
                time.sleep(0.4)
                inserted = self._blogger_send_file_inputs(driver, path)
            except Exception as e:
                safe_print(f"[Blogger] 툴바 업로드 예외: {e}")
            if not inserted:
                inserted = self._blogger_paste_image_in_body(driver, path, para_index=para_i)
            if inserted:
                ok += 1
                safe_print(f"[Blogger] 본문 중간/끝 이미지 {ok}/{len(paths)} (para={para_i}): {os.path.basename(path)}")
            else:
                safe_print(f"[Blogger] 이미지 실패: {os.path.basename(path)}")
        self._blogger_strip_image_markers(driver)
        return ok

    def automate_blogger_draft_editor(self, driver, article: dict, image_paths: list = None) -> bool:
        """draft.blogger.com/blog/posts/... 직접 진입 → 새 글 → 제목/본문 → 게시."""
        posts_url = canonical_blogger_posts_url()
        package = self._prepare_clipboard_package(article, image_paths)
        title = (article.get("title") or "").strip()
        body = (article.get("content") or "").strip()
        tags = (article.get("hashtags") or "").strip()
        img_list = [p for p in (image_paths or []) if p and os.path.isfile(p)]
        if img_list:
            try:
                from app.content.image_markers import inject_article_image_markers

                body = inject_article_image_markers(body, count=len(img_list))
                article["content"] = body
                safe_print(f"[Blogger] 본문 중간·끝 [IMAGE] 마커 주입 ({len(img_list)}장)")
            except Exception as e:
                safe_print(f"[Blogger] 이미지 마커 스킵: {e}")
        if tags and tags not in body:
            body = f"{body.rstrip()}\n\n{tags}"
        composed_html = ""
        try:
            from app.publish.blogger_guard import compose_blogger_body_html, count_img_tags

            composed_html = compose_blogger_body_html(body, img_list)
            article["html_content"] = (
                f"<div><h2>{title}</h2>{composed_html}<p>{tags}</p></div>"
            )
            safe_print(
                f"[Blogger] 인라인 이미지 HTML {count_img_tags(composed_html)}장 준비"
            )
        except Exception as e:
            safe_print(f"[Blogger] 인라인 HTML 스킵: {e}")
            composed_html = ""
        allow_draft_ok = (os.getenv("BLOGGER_ALLOW_DRAFT_OK") or "0").strip() in ("1", "true", "True", "yes")

        if not self._ensure_blogger_posts_entry(driver, posts_url):
            return False

        if not self._blogger_open_create_editor(driver):
            safe_print("[Blogger] 새 글 에디터 진입 실패")
            return False

        # SPA 필드 로드 대기
        for _ in range(30):
            try:
                n = int(
                    driver.execute_script(
                        "return document.querySelectorAll('[contenteditable=\"true\"], textarea, div[role=\"textbox\"]').length;"
                    )
                    or 0
                )
                if n >= 1:
                    break
            except Exception:
                pass
            time.sleep(0.4)
        time.sleep(1.0)

        filled = False
        body_ok = False

        for attempt in range(1, 4):
            # 1) 제목
            for sel in (
                "input[aria-label='제목']",
                "input[aria-label='Title']",
                "input[aria-label*='제목']",
                "input[aria-label*='Title']",
            ):
                try:
                    for el in driver.find_elements(By.CSS_SELECTOR, sel):
                        if not el.is_displayed():
                            continue
                        if (el.size.get("width") or 0) < 100:
                            continue
                        self._paste_into_element(driver, el, title, clear_first=True)
                        safe_print("[Blogger] 제목 셀렉터 붙여넣기")
                        break
                except Exception:
                    continue
            js = self._blogger_js_fill(driver, title, body)
            if composed_html:
                html_ok = self._blogger_fill_body_html(driver, composed_html, raw_html=True)
                js["bodyOk"] = bool(html_ok or js.get("bodyOk"))
            safe_print(
                f"[Blogger] 입력시도 titleClaim={js.get('titleOk')} "
                f"bodyClaim={js.get('bodyOk')} html={bool(composed_html)} (try {attempt})"
            )

            # 검증: 제목 value + 본문 iframe 길이(필수)
            try:
                probe = driver.execute_script(
                    """
                    const titleWant = (arguments[0]||'').slice(0,8);
                    let hasTitle = false, titleVal='';
                    for (const el of document.querySelectorAll('input, textarea')) {
                      const a = (el.getAttribute('aria-label')||'').toLowerCase();
                      if (a.includes('제목') || a.includes('title')) {
                        titleVal = el.value || '';
                        if (titleWant && titleVal.includes(titleWant)) hasTitle = true;
                      }
                    }
                    return {hasTitle, titleLen: (titleVal||'').length};
                    """,
                    title,
                ) or {}
                filled = bool(probe.get("hasTitle")) if title else True
            except Exception:
                filled = bool(js.get("titleOk"))

            got_body = self._blogger_read_body_text(driver)
            need = min(120, max(60, len(body or "") // 10))
            body_ok = len(got_body) >= need
            if body and len(body) >= 12 and body[:12] in got_body:
                body_ok = True
            # 너무 짧으면 본문 재주입
            if not body_ok:
                if composed_html:
                    body_ok = self._blogger_fill_body_html(driver, composed_html, raw_html=True)
                else:
                    body_ok = self._blogger_fill_body_html(driver, body)
                got_body = self._blogger_read_body_text(driver)
                body_ok = body_ok and (len(got_body) >= need or (body[:12] in got_body if body else False))
            if composed_html and self._blogger_count_body_imgs(driver) >= 1:
                body_ok = True

            safe_print(
                f"[Blogger] 입력검증 title={filled} body={body_ok} "
                f"bodyLen={len(got_body)} need>={need}"
            )

            if filled and body_ok:
                break
            safe_print(f"[Blogger] 입력 미완 (try {attempt}/3) → 재시도")
            time.sleep(1.2)

        # 이미지 — 인라인 HTML 부족분만 툴바/클립보드로 보강
        if body_ok:
            n_img = self._blogger_insert_content_images(driver, image_paths, body)
            safe_print(
                f"[Blogger] 본문 이미지 {n_img}/{len([p for p in (image_paths or []) if p])} "
                f"(iframe={self._blogger_count_body_imgs(driver)})"
            )

        # ★ 본문 없으면 절대 게시하지 않음 (제목만 올라가는 사고 방지)
        if not body_ok:
            safe_print("[Blogger] 본문 미입력 — 게시 중단 (제목만 발행 방지)")
            self.copy_to_clipboard(package)
            safe_print(f"[클립보드] 본문 준비됨 {len(body or '')}자 — 에디터에서 Ctrl+V")
            return False

        if not filled:
            safe_print("[Blogger] 제목 미확인 — 게시 중단")
            return False

        # 게시 직전 본문 재확인
        got_body = self._blogger_read_body_text(driver)
        if len(got_body) < 60:
            safe_print(f"[Blogger] 게시 직전 본문 소실({len(got_body)}자) — 재주입")
            refill = composed_html if composed_html else body
            if not self._blogger_fill_body_html(driver, refill, raw_html=bool(composed_html)):
                safe_print("[Blogger] 본문 재주입 실패 — 게시 중단")
                return False
            time.sleep(1.5)

        published = self._blogger_click_publish(driver)

        if published:
            safe_print("[Blogger] draft.blogger.com 게시 완료")
            return True

        if allow_draft_ok:
            safe_print("[Blogger] 본문 입력됨 (BLOGGER_ALLOW_DRAFT_OK=1) — 초안 성공 처리")
            return True

        time.sleep(1.0)
        published = self._blogger_click_publish(driver)
        if published:
            safe_print("[Blogger] draft.blogger.com 게시 완료(재시도)")
            return True
        safe_print("[Blogger] 제목/본문 입력은 됐으나 게시 미확정 → 실패(수동 게시 필요)")
        return False

    def _blogger_click_publish(self, driver) -> bool:
        """게시 → 확인 다이얼로그까지. 여러 셀렉터·JS·키보드."""
        publish_sels = [
            "div[aria-label*='게시']",
            "button[aria-label*='게시']",
            "button[aria-label*='Publish']",
            "div[role='button'][aria-label*='Publish']",
            "span[aria-label*='게시']",
            "//button[contains(normalize-space(.),'게시')]",
            "//div[@role='button' and contains(normalize-space(.),'게시')]",
            "//span[normalize-space()='게시']/ancestor::*[@role='button'][1]",
            "//span[normalize-space()='게시']/ancestor::button[1]",
            "//button[contains(.,'Publish')]",
            "//div[@role='button' and contains(.,'Publish')]",
        ]
        published = False
        # 제목/본문 dirty 후 게시 버튼 활성화 대기
        for _ in range(20):
            try:
                en = driver.execute_script(
                    """
                    const nodes = Array.from(document.querySelectorAll('button,div[role=button],[aria-label]'));
                    return nodes.some(n => {
                      const t = ((n.innerText||'')+(n.getAttribute('aria-label')||'')).replace(/\\s+/g,' ');
                      if (!(t.includes('게시') || t.toLowerCase().includes('publish'))) return false;
                      if (t.includes('미리보기') || t.includes('예약')) return false;
                      return n.getAttribute('aria-disabled') !== 'true' && !n.disabled;
                    });
                    """
                )
                if en:
                    break
            except Exception:
                pass
            time.sleep(0.4)
        for sel in publish_sels:
            try:
                buttons = (
                    driver.find_elements(By.XPATH, sel)
                    if sel.startswith("//")
                    else driver.find_elements(By.CSS_SELECTOR, sel)
                )
                for btn in buttons:
                    if not btn.is_displayed():
                        continue
                    try:
                        if (btn.get_attribute("disabled") is not None) or (
                            (btn.get_attribute("aria-disabled") or "").lower() == "true"
                        ):
                            continue
                    except Exception:
                        pass
                    txt = (btn.text or btn.get_attribute("aria-label") or "").strip()
                    if any(x in txt for x in ("미리보기", "Preview", "임시", "저장", "Save", "예약")):
                        continue
                    if "게시" not in txt and "Publish" not in txt and "publish" not in txt.lower():
                        continue
                    try:
                        driver.execute_script(
                            "arguments[0].scrollIntoView({block:'center'});", btn
                        )
                        btn.click()
                    except Exception:
                        driver.execute_script("arguments[0].click();", btn)
                    published = True
                    safe_print(f"[Blogger] 게시 버튼 클릭: {txt[:24] or sel}")
                    time.sleep(1.8)
                    break
                if published:
                    break
            except Exception:
                continue

        if not published:
            try:
                clicked = driver.execute_script(
                    """
                    const nodes = Array.from(document.querySelectorAll(
                      'button,div[role=button],span,[aria-label],a'
                    ));
                    const norm = (n) => (n.innerText || n.getAttribute('aria-label') || '')
                      .replace(/\\s+/g,' ').trim();
                    const el = nodes.find(n => {
                      if (n.disabled || n.getAttribute('aria-disabled') === 'true') return false;
                      const t = norm(n);
                      const low = t.toLowerCase();
                      if (t.includes('미리보기') || t.includes('임시') || t.includes('예약')
                          || low.includes('preview') || low.includes('schedule')) return false;
                      if (!(t.includes('게시') || low.includes('publish'))) return false;
                      const r = n.getBoundingClientRect();
                      return r.width > 8 && r.height > 8 && r.top >= 0;
                    });
                    if (!el) return '';
                    const target = el.closest('button,[role=button],a') || el;
                    target.click();
                    return norm(target);
                    """
                )
                if clicked:
                    published = True
                    safe_print(f"[Blogger] 게시 버튼(JS): {clicked}")
                    time.sleep(1.8)
            except Exception as e:
                safe_print(f"[Blogger] 게시 JS 예외: {e}")

        if not published:
            # 헤더 우측 영역 좌표 클릭 폴백
            try:
                hit = driver.execute_script(
                    """
                    const w = window.innerWidth, h = window.innerHeight;
                    const cand = Array.from(document.querySelectorAll('button,div[role=button],span'))
                      .filter(n => {
                        const t = (n.innerText||n.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim();
                        const low = t.toLowerCase();
                        if (t.includes('미리보기') || t.includes('임시') || t.includes('예약')
                            || low.includes('preview') || low.includes('schedule')) return false;
                        if (!(t.includes('게시') || low.includes('publish'))) return false;
                        if (n.disabled || n.getAttribute('aria-disabled')==='true') return false;
                        const r = n.getBoundingClientRect();
                        return r.top < 140 && r.right > w*0.50 && r.width>20;
                      })[0];
                    if (!cand) return null;
                    const r = cand.getBoundingClientRect();
                    cand.click();
                    return {t:(cand.innerText||'').trim(), x:r.x, y:r.y};
                    """
                )
                if hit:
                    published = True
                    safe_print(f"[Blogger] 게시 헤더 폴백: {hit}")
                    time.sleep(1.8)
            except Exception:
                pass

        if not published:
            return False

        # 확인 다이얼로그 (최대 ~8초)
        confirmed = False
        for _ in range(8):
            confirm_sels = [
                "button[aria-label*='확인']",
                "button[aria-label*='Confirm']",
                "div[role='button'][aria-label*='게시']",
                "//button[normalize-space()='확인' or normalize-space()='Confirm']",
                "//button[normalize-space()='게시' or normalize-space()='Publish']",
                "//div[@role='button' and (normalize-space()='확인' or normalize-space()='게시')]",
                "//span[normalize-space()='확인']/ancestor::button[1]",
                "//span[normalize-space()='게시']/ancestor::*[@role='button'][1]",
                "//div[@role='dialog']//button[contains(.,'게시') or contains(.,'Publish') or contains(.,'확인')]",
            ]
            clicked_confirm = False
            for sel in confirm_sels:
                try:
                    buttons = (
                        driver.find_elements(By.XPATH, sel)
                        if sel.startswith("//")
                        else driver.find_elements(By.CSS_SELECTOR, sel)
                    )
                    for btn in buttons:
                        if not btn.is_displayed():
                            continue
                        try:
                            if (btn.get_attribute("disabled") is not None) or (
                                (btn.get_attribute("aria-disabled") or "").lower() == "true"
                            ):
                                continue
                        except Exception:
                            pass
                        try:
                            driver.execute_script("arguments[0].click();", btn)
                        except Exception:
                            btn.click()
                        safe_print(f"[Blogger] 게시 확인 클릭: {sel}")
                        clicked_confirm = True
                        confirmed = True
                        time.sleep(1.5)
                        break
                    if clicked_confirm:
                        break
                except Exception:
                    continue
            # 다이얼로그 JS
            if not clicked_confirm:
                try:
                    ok = driver.execute_script(
                        """
                        const dlg = document.querySelector('[role=dialog], .modal, [aria-modal=true]');
                        const root = dlg || document;
                        const nodes = Array.from(root.querySelectorAll('button,div[role=button],span'));
                        const el = nodes.find(n => {
                          const t = (n.innerText||n.getAttribute('aria-label')||'').replace(/\\s+/g,' ').trim();
                          return t==='게시' || t==='Publish' || t==='확인' || t==='Confirm';
                        });
                        if (!el) return false;
                        (el.closest('button,[role=button]')||el).click();
                        return true;
                        """
                    )
                    if ok:
                        confirmed = True
                        clicked_confirm = True
                        safe_print("[Blogger] 게시 확인(JS dialog)")
                        time.sleep(1.5)
                except Exception:
                    pass
            cur = (driver.current_url or "").lower()
            if "/posts" in cur and "edit" not in cur and "create" not in cur:
                safe_print("[Blogger] 글 목록 복귀 확인 → 게시 성공")
                return True
            if not clicked_confirm:
                time.sleep(0.7)
            else:
                time.sleep(1.0)

        cur = (driver.current_url or "").lower()
        if "/posts" in cur and "edit" not in cur and "create" not in cur:
            return True
        if confirmed:
            # 확인까지 눌렀으면 게시 처리 중일 수 있음 — 추가 대기
            for _ in range(10):
                time.sleep(0.8)
                cur = (driver.current_url or "").lower()
                if "/posts" in cur and "edit" not in cur and "create" not in cur:
                    safe_print("[Blogger] 글 목록 복귀 확인 → 게시 성공")
                    return True
            safe_print("[Blogger] 확인 클릭 후 목록 미복귀 — 게시 시도로 간주")
            return True
        # 확인 다이얼로그/게시 미완이면 실패 (초안 남김 방지)
        safe_print(f"[Blogger] 게시 미확정 | url={cur[:120]}")
        return False

    def automate_tistory_login(self, driver) -> bool:
        """티스토리 로그인 — 자동 ID/PW·카카오 제출 금지. 사용자 수동 로그인만 대기."""
        wait_sec = 900
        try:
            wait_sec = max(120, int(os.getenv("TISTORY_LOGIN_WAIT_SEC") or "900"))
        except Exception:
            wait_sec = 900

        safe_print("=" * 56)
        safe_print("[티스토리] 자동 로그인 안 함 — 브라우저에서 직접 로그인하세요")
        safe_print(f"[티스토리] 최대 {wait_sec // 60}분 대기 (로그인·2FA 완료 시 계속)")
        safe_print("=" * 56)

        try:
            driver.get("https://www.tistory.com/auth/login")
        except Exception:
            try:
                driver.get("https://www.tistory.com/")
            except Exception:
                pass
        time.sleep(2.0)

        deadline = time.time() + wait_sec
        last = 0.0
        stable = 0
        while time.time() < deadline:
            try:
                url = (driver.current_url or "").lower()
                logged = False
                if "tistory.com" in url and all(
                    x not in url for x in ("auth/login", "kauth.kakao", "accounts.kakao")
                ):
                    if any(x in url for x in ("/manage", "dashboard", "newpost")):
                        logged = True
                    else:
                        for sel in [
                            "a.link_logout",
                            "a[href*='logout']",
                            "a[href*='/manage']",
                        ]:
                            els = driver.find_elements(By.CSS_SELECTOR, sel)
                            if any(e.is_displayed() for e in els):
                                logged = True
                                break
                        if not logged:
                            try:
                                for el in driver.find_elements(By.XPATH, "//a[contains(.,'로그아웃')]"):
                                    if el.is_displayed():
                                        logged = True
                                        break
                            except Exception:
                                pass
                if logged:
                    stable += 1
                    if stable >= 2:
                        safe_print("[티스토리] ✅ 수동 로그인 확인")
                        return True
                else:
                    stable = 0
            except Exception:
                stable = 0
            now = time.time()
            if now - last >= 15:
                safe_print(f"[티스토리] …로그인 대기 중 (남은 {int(deadline - now)}s)")
                last = now
            time.sleep(2.0)

        safe_print("[티스토리] ❌ 수동 로그인 대기 시간 초과")
        return False

    def automate_tistory_editor(self, driver, article: dict, image_paths: list = None) -> bool:
        """티스토리 로그인 → 글쓰기 → 제목/본문/태그 붙여넣기."""
        if not self.automate_tistory_login(driver):
            safe_print("[티스토리] 수동 로그인 미완료 — 글쓰기 중단")
            return False
        try:
            from app.publish.tistory_bridge import resolve_tistory_blog_name

            blog = resolve_tistory_blog_name(
                os.getenv("TISTORY_BLOG_NAME") or getattr(settings, "TISTORY_BLOG_NAME", "") or ""
            )
        except Exception:
            blog = (os.getenv("TISTORY_BLOG_NAME") or getattr(settings, "TISTORY_BLOG_NAME", "") or "").strip()
        if blog:
            target = f"https://{blog}.tistory.com/manage/newpost/"
        else:
            target = "https://www.tistory.com/dashboard"
            safe_print("[티스토리] TISTORY_BLOG_NAME 없음 → 대시보드 진입 후 새 글 탐색")
        return self.automate_external_editor_assist(
            driver, article, "티스토리", target, image_paths=image_paths
        )

    def automate_external_editor_assist(self, driver, article: dict, platform: str, target_url: str, image_paths: list = None) -> bool:
        """티스토리/블로거: 에디터 열고 원고를 클립보드+가능하면 자동 붙여넣기"""
        if platform == "구글 블로그스팟":
            return self.automate_blogger_draft_editor(driver, article, image_paths=image_paths)
        if platform == "티스토리":
            # 로그인 보장 (수동만 — 실패 시 중단)
            try:
                if not self.automate_tistory_login(driver):
                    safe_print("[티스토리] 수동 로그인 미완료 — 에디터 진입 중단")
                    return False
            except Exception as e:
                safe_print(f"[티스토리] 로그인 예외: {e}")
                return False
            try:
                from app.publish.tistory_bridge import resolve_tistory_blog_name

                blog = resolve_tistory_blog_name(os.getenv("TISTORY_BLOG_NAME") or "")
            except Exception:
                blog = (os.getenv("TISTORY_BLOG_NAME") or "").strip()
            if blog and "newpost" not in (target_url or ""):
                target_url = f"https://{blog}.tistory.com/manage/newpost/"
            elif not blog and (not target_url or "tistory.com/auth" in target_url):
                target_url = "https://www.tistory.com/dashboard"
        try:
            package = self._prepare_clipboard_package(article, image_paths)
            safe_print(f"[Chrome 에이전트] {platform} 에디터 열기: {target_url}")
            driver.get(target_url)
            time.sleep(3.5)

            # 가능한 제목/본문 필드에 자동 입력 시도
            title = (article.get("title") or "").strip()
            body = (article.get("content") or "").strip()
            filled = False

            title_sels = [
                "#post-title-inp", "input#title", "input[name='title']",
                "textarea#title", ".title input", "input[aria-label*='Title']",
                "input[placeholder*='제목']", "#blog-title",
            ]
            body_sels = [
                "#editor-tistory", ".mce-content-body", "div.CodeMirror",
                "div[contenteditable='true']", "textarea#content", "textarea[name='content']",
                "iframe.tox-edit-area__iframe", ".editor-content",
            ]

            for sel in title_sels:
                try:
                    for el in driver.find_elements(By.CSS_SELECTOR, sel):
                        if el.is_displayed():
                            self._paste_into_element(driver, el, title, clear_first=True)
                            filled = True
                            safe_print(f"[Chrome 에이전트] {platform} 제목 자동 입력")
                            break
                    if filled:
                        break
                except Exception:
                    continue

            body_ok = False
            for sel in body_sels:
                try:
                    for el in driver.find_elements(By.CSS_SELECTOR, sel):
                        if not el.is_displayed():
                            continue
                        tag = (el.tag_name or "").lower()
                        if tag == "iframe":
                            try:
                                driver.switch_to.frame(el)
                                editable = driver.find_elements(By.CSS_SELECTOR, "body")
                                if editable:
                                    self._paste_into_element(driver, editable[0], body, clear_first=True)
                                    body_ok = True
                                driver.switch_to.default_content()
                            except Exception:
                                try:
                                    driver.switch_to.default_content()
                                except Exception:
                                    pass
                        else:
                            self._paste_into_element(driver, el, body, clear_first=True)
                            body_ok = True
                        if body_ok:
                            safe_print(f"[Chrome 에이전트] {platform} 본문 자동 입력 시도 완료")
                            break
                    if body_ok:
                        break
                except Exception:
                    continue

            # 발행 버튼 베스트에포트 (실패해도 원고는 클립보드에 있음)
            published = False
            for sel in [
                "button#publish-layer-btn", "button.btn-publish", "#publish-btn",
                "button[aria-label*='Publish']", "div.publish button", "button.publish",
            ]:
                try:
                    for btn in driver.find_elements(By.CSS_SELECTOR, sel):
                        if btn.is_displayed() and btn.is_enabled():
                            driver.execute_script("arguments[0].click();", btn)
                            published = True
                            safe_print(f"[Chrome 에이전트] {platform} 발행 버튼 클릭 시도")
                            time.sleep(2.0)
                            break
                    if published:
                        break
                except Exception:
                    continue

            if body_ok or filled:
                safe_print(f"[Chrome 에이전트] {platform} 원고 반영 완료 (자동발행={'Y' if published else '수동확인'})")
                return published or body_ok

            safe_print(f"[Chrome 에이전트] {platform} 자동 입력 필드 미검출 → 클립보드에 원고 준비됨 (Ctrl+V)")
            safe_print(f"[클립보드 미리보기] {package[:80]}...")
            return False
        except Exception as e:
            safe_print(f"[Chrome 에이전트] {platform} 보조 발행 예외: {e}")
            return False

    def launch_chrome_and_post(self, product_name: str, keyword: str, platform: str = "네이버 블로그", target_age: str = "30-40s", naver_id: str = "", naver_pw: str = "", keep_open: bool = True, driver_instance=None) -> dict:
        """지속형 Chrome 프로필 기반 로그인 -> Claude 원고/이미지생성 -> 입력 -> 최종발행"""
        try:
            from app.self_heal_agent import run_self_heal
            run_self_heal("before_post")
        except Exception:
            pass
        try:
            from app.gemini_build import blog_acquire_for_pipeline, status as gemini_quota_status

            lock = blog_acquire_for_pipeline()
            if not lock.get("ok") and not lock.get("skipped"):
                st = gemini_quota_status()
                safe_print(
                    f"[Chrome 에이전트] ⚠ Gemini Build 슬롯 점유 중 "
                    f"(남은 {st.get('remaining_sec')}s) — 블로그는 로컬/OpenAI 폴백"
                )
            else:
                safe_print("[Chrome 에이전트] Gemini 쿼터: blog 슬롯 확보 (Build와 분리)")
        except Exception:
            pass
        safe_print(f"\n[Chrome 에이전트] 🚀 실전 크롬 블로그 글쓰기/발행 자동화 구동 (제품: {product_name}, 플랫폼: {platform})")
        safe_print(f"[Chrome 에이전트] LLM=멀티에이전트 auto | race={getattr(settings, 'AGENT_RACE', True)}")

        user_id = naver_id or settings.NAVER_BLOG_ID or os.getenv("NAVER_ID_1", "")
        user_pw = naver_pw or settings.NAVER_BLOG_PW or os.getenv("NAVER_PW_1", "")

        target_url = "https://blog.naver.com/"
        if platform == "네이버 블로그":
            if user_id and not user_id.startswith("your_naver"):
                target_url = "https://blog.naver.com/GoBlogWrite.naver"
            else:
                target_url = "https://section.blog.naver.com/"
        elif platform == "티스토리":
            tistory_blog = os.getenv("TISTORY_BLOG_NAME", "")
            target_url = f"https://{tistory_blog}.tistory.com/manage/newpost/" if tistory_blog else "https://www.tistory.com/auth/login"
        else:
            # 구글 블로거: draft.blogger.com 글 목록으로만 진입 (www·bpli 금지)
            target_url = canonical_blogger_posts_url()
            safe_print(f"[Blogger] 진입 URL 고정: {target_url}")

        # 1. Claude 원고 및 대표 이미지 생성
        safe_print("[Chrome 에이전트 디버그] 1. Claude 원고 및 대표 이미지 생성 시작...")
        product = {"name": product_name, "type": "디테일링/유리막 코팅제"}
        article = humanized_copywriter.generate_humanized_article(product, keyword, platform, target_age)
        provider = article.get("provider") or ""
        if provider and "Claude" not in provider and "Offline" not in provider and "fallback" not in provider.lower() and "템플릿" not in provider:
            # unique fallback 경로도 허용, 다만 Gemini 등은 더 이상 안 옴
            pass
        safe_print(f"[Chrome 에이전트] 원고 LLM: {provider or '(미표기)'}")
        image_paths = prepare_post_images(
            product_name,
            keyword,
            title=article.get("title") or keyword,
            content=article.get("content") or "",
        )
        image_path = image_paths[0] if image_paths else ""
        safe_print(f"[Chrome 에이전트 디버그] 원고 생성 완료 (제목: {article['title']}, 이미지 {len(image_paths)}장)")

        # 구글 블로거: draft.blogger.com 글목록 직접 진입이 기본 (API는 BLOGGER_API_FIRST=1)
        if platform == "구글 블로그스팟":
            api_first = (os.getenv("BLOGGER_API_FIRST") or "0").strip() in ("1", "true", "True", "yes")
            if api_first:
                api_res = self._try_blogger_api_publish(article, interactive_auth=False)
                if api_res and api_res.get("posted"):
                    return {
                        "status": "success",
                        "posted": True,
                        "message": f"Blogger API 발행 완료: {api_res.get('url') or api_res.get('post_id')}",
                        "article": article,
                        "provider": provider,
                        "blogger": api_res,
                        "engine": "blogger_api",
                    }
                if api_res and api_res.get("message"):
                    safe_print(f"[Blogger] API 실패 → draft.blogger.com 직접 진입: {api_res.get('message')}")
            else:
                safe_print("[Blogger] draft.blogger.com/blog/posts 직접 진입 (브라우저 우선)")

        # 2. Selenium 크롬 드라이버 준비
        driver = driver_instance
        created_driver = False
        if platform == "구글 블로그스팟":
            user_data_dir = getattr(settings, "blogger_chrome_profile", None) or os.path.join(
                str(PROJECT_ROOT), "chrome_user_profile_blogger"
            )
        else:
            user_data_dir = os.path.join(str(PROJECT_ROOT), "chrome_user_profile")
        os.makedirs(user_data_dir, exist_ok=True)

        if driver is None:
            safe_print("[Chrome 에이전트 디버그] 2. 크롬 브라우저 세션 초기화 진행 중...")
            try:
                driver = create_chrome_driver(
                    user_data_dir=user_data_dir,
                    maximized=True,
                    allow_temp_fallback=(platform != "구글 블로그스팟"),
                )
                created_driver = True
            except Exception as err:
                self._prepare_clipboard_package(article, image_paths)
                safe_print(f"[Chrome 드라이버 안내] 🌐 Claude 원고가 클립보드에 생성되었습니다. 에디터 진입 후 Ctrl+V로 붙여넣으실 수 있습니다. ({err})")
                return {
                    "status": "failed",
                    "posted": False,
                    "message": f"크롬 브라우저 실행 실패 (원고 클립보드 준비 완료): {err}",
                    "article": article
                }

        try:
            driver.implicitly_wait(5)

            post_success = False
            if platform == "네이버 블로그":
                if not user_id or user_id.startswith("your_naver"):
                    return {
                        "status": "failed",
                        "posted": False,
                        "message": "NAVER_ID 없음 — 로그인 없이 글쓰기 불가",
                        "article": article,
                    }
                # ①로그인 → ②확인 → ③에디터 후에만 작성
                if not self.ensure_naver_write_ready(driver, user_id, user_pw):
                    return {
                        "status": "failed",
                        "posted": False,
                        "message": "네이버 로그인→글쓰기 진입 실패 (캡차/2FA/.env 확인). 로그인 전 글쓰기 URL은 사용하지 않습니다.",
                        "article": article,
                    }
                for attempt in range(1, 3):
                    post_success = self.automate_naver_editor_post_full(
                        driver, article, image_path=image_path, image_paths=image_paths
                    )
                    if post_success:
                        break
                    safe_print(f"[Chrome 에이전트] 작성 재시도 ({attempt}/2) — 로그인 재확인 후 에디터...")
                    if not self.ensure_naver_write_ready(driver, user_id, user_pw):
                        break

            elif platform == "구글 블로그스팟":
                post_success = self.automate_blogger_draft_editor(driver, article, image_paths=image_paths)
            elif platform == "티스토리":
                post_success = self.automate_tistory_editor(driver, article, image_paths=image_paths)
            else:
                post_success = self.automate_external_editor_assist(
                    driver, article, platform, target_url, image_paths=image_paths
                )

            if post_success:
                return {
                    "status": "success",
                    "posted": True,
                    "message": "Claude 원고 + 이미지 반영 및 발행 처리 완료",
                    "article": article,
                    "provider": provider,
                }
            else:
                return {
                    "status": "failed",
                    "posted": False,
                    "message": f"{platform} 자동 발행 미완 (Claude 원고/이미지는 준비됨 — 브라우저·클립보드 확인)",
                    "article": article,
                    "provider": provider,
                }

        except Exception as e:
            safe_print(f"[Chrome 에이전트 예외 발생] {e}")
            return {"status": "failed", "posted": False, "message": f"브라우저 실행 중 오류: {e}", "article": article}
        finally:
            try:
                from app.gemini_build import release as gemini_quota_release

                gemini_quota_release(owner="blog")
            except Exception:
                pass
            if created_driver and not keep_open:
                try:
                    driver.quit()
                except Exception:
                    pass

    def run_sequential_40_posts(self, do_social: bool = True):
        """하위호환 별칭 — 고유 N글(기본 5=제품3+유입2) × 플랫폼별 개별."""
        from app.draft_archive import DEFAULT_UNIQUE_COUNT

        try:
            n = max(1, min(25, int(os.getenv("BLOG_UNIQUE_COUNT") or DEFAULT_UNIQUE_COUNT or 5)))
        except Exception:
            n = DEFAULT_UNIQUE_COUNT
        return self.run_shared_15_pipeline(do_social=do_social, unique_count=n)

    def run_shared_15_pipeline(self, do_social: bool = True, unique_count: int = None):
        """
        고유 원고 unique_count개(기본 5) 생성 후,
        각 글을 NAVER1/2/3 · TISTORY · BLOGGER 에 같은 내용·이미지로 발행.
        → 플랫폼당 5개 = 총 25카드. Antigravity login2 네이버 연동.
        """
        from app.draft_archive import (
            generate_draft_batch,
            SHARED_PLATFORMS,
            list_unique_groups,
            drafts_in_group,
            list_drafts_balanced,
            DEFAULT_UNIQUE_COUNT,
        )
        from app.circuit_breaker import (
            clear_stop,
            pipeline_breaker,
            platform_breaker,
            platform_fail_isolation,
            stop_requested,
            user_stop_only,
            log_stop,
            request_stop,
        )

        if unique_count is None:
            unique_count = DEFAULT_UNIQUE_COUNT

        clear_stop()
        br = pipeline_breaker()
        isolate = platform_fail_isolation()
        n_plat = len(SHARED_PLATFORMS)
        total_cards = unique_count * n_plat
        safe_print("\n=======================================================")
        safe_print(f"🚀 [일일 파이프라인] 고유 글 {unique_count}개 × {n_plat}플랫폼 균등")
        safe_print("   리빙코트 · 자동차 · 바이크 · 유입글2")
        safe_print(f"   네이버1·2·3 · 티스토리 · 블로거 각 {unique_count}글 (총 {total_cards}카드)")
        if isolate:
            safe_print("   격리모드 ON — 한 플랫폼 실패 ≠ 전체 중단")
        safe_print("   품질 90점+ · 본문 1500~3000자 · Antigravity login2")
        safe_print(f"   안전장치: 연속 실패 {br.max_consecutive}회 → 즉시 중단" if not isolate else "   안전장치: 플랫폼별 연속실패만 해당 플랫폼 스킵")
        safe_print(f"🧠 LLM: 멀티에이전트 auto race={getattr(settings, 'AGENT_RACE', True)}")
        safe_print("=======================================================\n")

        # Antigravity login2 사전 점검 + LOCAL_IF_GOOD(노트북 LLM 품질 좋으면 채택)
        try:
            os.environ.setdefault("LOCAL_IF_GOOD", "1")
            os.environ.setdefault("GEMINI_MODEL", "gemini-2.5-flash")
            # LOCAL_IF_GOOD=1 이면 클라우드 강제하지 않음
            if (os.getenv("LOCAL_IF_GOOD") or "1").strip() not in ("1", "true", "yes"):
                os.environ["AGENT_PREFER_CLOUD"] = "1"
        except Exception:
            pass
        try:
            from app.antigravity_bridge import ensure_antigravity_ready

            ag = ensure_antigravity_ready()
            safe_print(f"   Antigravity: {ag.get('message')}")
        except Exception as e:
            safe_print(f"   Antigravity 점검 스킵: {e}")

        kill_orphaned_chromedrivers()
        try:
            from dotenv import load_dotenv as _ld
            _ld(override=True)
        except Exception:
            pass

        drafts = generate_draft_batch(
            count=unique_count,
            platforms=SHARED_PLATFORMS,
            share_across_platforms=True,
        )
        if stop_requested():
            log_stop("원고 생성 단계에서 중단됨 — 발행 스킵")
            return {"success": 0, "total": 0, "unique": 0, "aborted": True, "reason": "draft_circuit"}

        # 발행 순서: 고유글마다 네이버→티스토리→블로거 (한 플랫폼에 몰리지 않음)
        ordered = list_drafts_balanced(drafts)
        groups = list_unique_groups(ordered)
        success_count = 0
        total = len(ordered)
        post_index = 0
        aborted = False
        abort_reason = ""

        for gi, gid in enumerate(groups, 1):
            if user_stop_only() if isolate else stop_requested():
                aborted = True
                abort_reason = "정지 요청"
                break
            members = [d for d in ordered if (d.group_id or d.id) == gid] or drafts_in_group(gid)
            if not members:
                continue
            sample = members[0]
            safe_print(
                f"\n—— 고유글 {gi}/{len(groups)} «{sample.keyword}» "
                f"→ {len(members)}플랫폼 균등 발행 (네이버→티스토리→블로거) ——"
            )
            for draft in members:
                if user_stop_only() if isolate else stop_requested():
                    aborted = True
                    abort_reason = "정지 요청"
                    break
                plat = (draft.platform or "").upper()
                pbr = platform_breaker(plat)
                if pbr.should_stop():
                    post_index += 1
                    safe_print(f"[{post_index}/{total}] {plat} 스킵 (플랫폼 한도)")
                    continue
                post_index += 1
                safe_print(
                    f"[{post_index}/{total}] {draft.platform} | {draft.title[:36]} "
                    f"| img={len(draft.images)}"
                )
                try:
                    res = self.publish_archive_draft(draft, keep_open=True)
                    if isinstance(res, dict) and res.get("posted"):
                        success_count += 1
                        br.record_ok()
                        pbr.record_ok()
                        safe_print(f"[발행 성공] {draft.platform} (누적성공 {success_count})")
                    else:
                        msg = (res or {}).get("message") if isinstance(res, dict) else "발행 실패"
                        safe_print(f"[발행 실패] {draft.platform}: {msg}")
                        opened = pbr.record_fail(str(msg))
                        if isolate:
                            if opened:
                                safe_print(f"[격리] {pbr.name} 한도 — 이 플랫폼만 스킵, 나머지 계속")
                            continue
                        if br.record_fail(str(msg)):
                            log_stop(br.open_reason)
                            request_stop(br.open_reason)
                            aborted = True
                            abort_reason = br.open_reason
                            break
                except Exception as e:
                    safe_print(f"[발행 실패] {draft.platform}: {e}")
                    opened = pbr.record_fail(str(e))
                    if isolate:
                        if opened:
                            safe_print(f"[격리] {pbr.name} 한도 — 이 플랫폼만 스킵, 나머지 계속")
                        continue
                    if br.record_fail(str(e)):
                        log_stop(br.open_reason)
                        request_stop(br.open_reason)
                        aborted = True
                        abort_reason = br.open_reason
                        break
                time.sleep(1.5)
            if aborted:
                break

        if aborted and not isolate:
            safe_print(f"\n⛔ [파이프라인 중단] 성공 {success_count}/{post_index} 시도 — {abort_reason}")
            safe_print("   → login2 Playwright / 캡차·계정 / Ollama·Gemini 상태를 확인한 뒤 재실행하세요.")
            return {
                "success": success_count,
                "total": total,
                "unique": len(groups),
                "aborted": True,
                "reason": abort_reason,
                "breaker": br.status(),
            }

        safe_print(f"\n🎉 [공유 파이프라인 완료] 성공 {success_count}/{total} (고유 {len(groups)}종 · 균등 15 · 격리={isolate})")

        if do_social:
            try:
                from app.social.seichu import run_auto_seichu_after_write

                sample_kw = ""
                sample_prod = ""
                sample_title = ""
                try:
                    for d in reversed(ordered or []):
                        sample_kw = getattr(d, "keyword", "") or sample_kw
                        sample_prod = getattr(d, "product", "") or sample_prod
                        sample_title = getattr(d, "title", "") or sample_title
                        if sample_kw:
                            break
                except Exception:
                    pass
                if success_count == 0:
                    safe_print("[서이추] 발행 0건이어도 서이추·댓글은 자동 진행")
                run_auto_seichu_after_write(
                    {
                        "keyword": sample_kw,
                        "product": sample_prod,
                        "title": sample_title,
                    }
                )
            except Exception as e:
                safe_print(f"[서이추] 후속 작업 실패: {e}")

        safe_print("\n✅ 일일 파이프라인(포스팅+서이추) 전체 종료")
        return {"success": success_count, "total": total, "unique": len(groups), "aborted": False}

    def publish_archive_drafts_balanced(self, drafts=None, keep_open: bool = True) -> dict:
        """보관함 카드 전체를 균등 순서(네이버→티스토리→블로거)로 한 번에 발행.
        기본: 플랫폼 실패 격리 — 티스토리 실패해도 네이버/블로거는 계속.
        """
        try:
            from app.gemini_build import blog_acquire_for_pipeline

            blog_acquire_for_pipeline(ttl_sec=3600)
        except Exception:
            pass
        try:
            return self._publish_archive_drafts_balanced_body(drafts=drafts, keep_open=keep_open)
        finally:
            try:
                from app.gemini_build import release as gemini_quota_release

                gemini_quota_release(owner="blog")
            except Exception:
                pass

    def _publish_archive_drafts_balanced_body(self, drafts=None, keep_open: bool = True) -> dict:
        from app.draft_archive import list_drafts, list_drafts_balanced, list_unique_groups, latest_publish_batch
        from app.circuit_breaker import (
            clear_stop,
            pipeline_breaker,
            platform_breaker,
            platform_fail_isolation,
            stop_requested,
            user_stop_only,
            log_stop,
            request_stop,
        )

        clear_stop()
        br = pipeline_breaker()
        isolate = platform_fail_isolation()
        if drafts is not None:
            ordered = list_drafts_balanced(list(drafts))
        else:
            ordered = latest_publish_batch()
        if not ordered:
            ordered = list_drafts_balanced(list_drafts())
        if not ordered:
            safe_print("[일괄 글쓰기] 발행할 카드가 없습니다.")
            return {"success": 0, "total": 0, "aborted": False}

        groups = list_unique_groups(ordered)
        safe_print("\n=======================================================")
        safe_print(f"✍️ [일괄 글쓰기] {len(ordered)}장 · 고유 {len(groups)}종")
        safe_print("   순서: 고유글마다 네이버1→2→3 → 티스토리 → 블로거")
        if isolate:
            safe_print("   격리모드 ON — 한 플랫폼 실패해도 다른 플랫폼 계속")
        safe_print("=======================================================\n")

        success = 0
        skipped_plats = set()
        aborted = False
        abort_reason = ""
        results = []
        for i, draft in enumerate(ordered, 1):
            if user_stop_only() if isolate else stop_requested():
                aborted = True
                abort_reason = "정지 요청"
                break
            plat = (getattr(draft, "platform", "") or "").upper()
            pbr = platform_breaker(plat)
            if pbr.should_stop():
                safe_print(f"[{i}/{len(ordered)}] {plat} 스킵 (이 플랫폼 연속실패 한도)")
                skipped_plats.add(pbr.name)
                results.append({"platform": plat, "posted": False, "skipped": True})
                continue
            safe_print(f"[{i}/{len(ordered)}] {draft.platform} | {(draft.title or '')[:40]}")
            try:
                res = self.publish_archive_draft(draft, keep_open=keep_open)
                if isinstance(res, dict) and res.get("posted"):
                    success += 1
                    br.record_ok()
                    pbr.record_ok()
                    safe_print(f"  ✅ 성공 (누적 {success})")
                    results.append({"platform": plat, "posted": True})
                else:
                    msg = (res or {}).get("message") if isinstance(res, dict) else "실패"
                    safe_print(f"  ❌ {msg}")
                    results.append({"platform": plat, "posted": False, "message": msg})
                    opened = pbr.record_fail(str(msg))
                    if isolate:
                        if opened:
                            safe_print(f"  [격리] {pbr.name} 한도 도달 — 이 플랫폼만 이후 스킵")
                        continue
                    if br.record_fail(str(msg)):
                        log_stop(br.open_reason)
                        request_stop(br.open_reason)
                        aborted = True
                        abort_reason = br.open_reason
                        break
            except Exception as e:
                safe_print(f"  ❌ 예외: {e}")
                results.append({"platform": plat, "posted": False, "error": str(e)})
                opened = pbr.record_fail(str(e))
                if isolate:
                    if opened:
                        safe_print(f"  [격리] {pbr.name} 한도 도달 — 이 플랫폼만 이후 스킵")
                    continue
                if br.record_fail(str(e)):
                    log_stop(br.open_reason)
                    request_stop(br.open_reason)
                    aborted = True
                    abort_reason = br.open_reason
                    break
            time.sleep(1.2)

        safe_print(
            f"\n[일괄 글쓰기 종료] 성공 {success}/{len(ordered)}"
            + (f" · 중단:{abort_reason}" if aborted else "")
            + (f" · 스킵플랫폼:{sorted(skipped_plats)}" if skipped_plats else "")
        )
        social = {}
        try:
            from app.social.seichu import run_auto_seichu_after_write

            sample = (ordered or [None])[0]
            social = run_auto_seichu_after_write(
                {
                    "keyword": getattr(sample, "keyword", "") or "",
                    "product": getattr(sample, "product", "") or "",
                    "title": getattr(sample, "title", "") or "",
                    "snippet": (getattr(sample, "content", "") or "")[:220],
                }
            )
        except Exception as e:
            safe_print(f"[일괄 글쓰기·서이추] {e}")
            social = {"error": str(e)}
        return {
            "success": success,
            "total": len(ordered),
            "unique": len(groups),
            "aborted": aborted,
            "reason": abort_reason,
            "isolated": isolate,
            "results": results,
            "social": social,
        }

    def publish_archive_draft(self, draft, keep_open: bool = True) -> dict:
        """아카이브 글쓰기.
        네이버: login2 Playwright 전용(최대 2회). Selenium 폴백은 SELENIUM_FALLBACK=1 일 때만.
        """
        try:
            from app.circuit_breaker import stop_requested, clear_stop

            if stop_requested():
                # 묻지 않고 회로 해제 후 진행 시도
                try:
                    from app.self_heal_agent import heal_write_error

                    heal_write_error("정지/회로차단으로 발행 취소", platform=getattr(draft, "platform", "") or "")
                    clear_stop()
                    safe_print("[발행] 회로차단 Self-Heal 해제 → 글쓰기 계속")
                except Exception:
                    return {"status": "aborted", "posted": False, "message": "정지/회로차단으로 발행 취소", "engine": "-"}
                if stop_requested():
                    return {"status": "aborted", "posted": False, "message": "정지/회로차단으로 발행 취소", "engine": "-"}
        except Exception:
            pass

        plat_raw = (getattr(draft, "platform", "") or "NAVER1").upper()
        # ★ 동일 글 재발행 절대 금지 (같은 계정/플랫폼)
        try:
            from app.content_memory import is_duplicate_publish

            _title0 = (getattr(draft, "title", "") or "").strip()
            _body0 = (getattr(draft, "content", "") or "").strip()
            _did = getattr(draft, "id", "") or ""
            if is_duplicate_publish(
                title=_title0,
                content=_body0,
                platform=plat_raw,
                draft_id=_did,
            ):
                safe_print(
                    f"[발행] ⛔ 중복 차단 — 이미 올린 글과 제목/본문이 같음 "
                    f"({plat_raw} | {_title0[:40]})"
                )
                return {
                    "status": "skipped",
                    "posted": False,
                    "skipped": True,
                    "duplicate": True,
                    "message": f"중복 발행 차단: {_title0[:50]}",
                    "engine": "dedupe",
                }
        except Exception as e:
            safe_print(f"[발행] 중복검사 스킵(오류): {e}")

        try:
            from app.job_progress import report as _job
        except Exception:
            def _job(step, detail=""):
                safe_print(f"[작업] {step} {detail}".strip())
        _job("발행 준비", f"{plat_raw} «{_title0[:36]}»")

        # NAVER* 에 'BLOG'가 없어야 함 — BLOGGER만 블로거로 분류
        if "BLOGGER" in plat_raw or plat_raw in ("BLOG", "BLOGSPOT"):
            platform = "구글 블로그스팟"
            naver_id = ""
            naver_pw = ""
        elif "TIST" in plat_raw:
            platform = "티스토리"
            naver_id = ""
            naver_pw = ""
        else:
            platform = "네이버 블로그"
            slot = "1"
            if "2" in plat_raw:
                slot = "2"
            elif "3" in plat_raw:
                slot = "3"
            elif "4" in plat_raw:
                slot = "4"
            naver_id = os.getenv(f"NAVER_ID_{slot}", "") or settings.NAVER_BLOG_ID
            naver_pw = os.getenv(f"NAVER_PW_{slot}", "") or settings.NAVER_BLOG_PW

        article = {
            "title": getattr(draft, "title", "") or "",
            "content": getattr(draft, "content", "") or "",
            "hashtags": getattr(draft, "hashtags", "") or "",
            "store_link": getattr(draft, "store_link", "") or settings.STORE_LINK or "",
            "comment_funnel": getattr(draft, "comment_funnel", "") or "",
            "html_content": "",
            "provider": getattr(draft, "provider", "") or "archive",
            "youtube_url": getattr(draft, "youtube_url", "") or "",
        }

        def _remember_ok(res_obj=None):
            """발행 성공 시 이력 저장 — 다음번 동일 글 차단."""
            try:
                from app.content_memory import remember_publish

                remember_publish(
                    keyword=getattr(draft, "keyword", "") or "",
                    title=article.get("title") or "",
                    content=article.get("content") or "",
                    platform=plat_raw,
                    product=getattr(draft, "product", "") or "",
                    draft_id=getattr(draft, "id", "") or "",
                    image_paths=list(getattr(draft, "images", None) or []),
                )
                safe_print(f"[발행] 이력 저장(중복방지): {(article.get('title') or '')[:36]}")
            except Exception as e:
                safe_print(f"[발행] 이력 저장 실패: {e}")
            try:
                from app.publish.search_index_ping import ping_after_publish

                ping_after_publish(plat_raw, article.get("title") or "", res_obj if isinstance(res_obj, dict) else {})
            except Exception as e:
                safe_print(f"[색인] 발행 후 핑 스킵: {e}")
            return res_obj
        # 플랫폼별 제품 구매 링크 재부착 (공유 원고도 티스토리/블로거는 URL 본문 포함)
        try:
            from app.product_links import attach_link_to_article, resolve_store_link

            prod = getattr(draft, "product", "") or ""
            kw = getattr(draft, "keyword", "") or article["title"]
            link = article["store_link"] or resolve_store_link(prod, kw)
            yt = (getattr(draft, "youtube_url", "") or article.get("youtube_url") or "").strip()
            if not yt:
                try:
                    from app.media.youtube_url_store import get_latest_youtube_url

                    yt = get_latest_youtube_url(prod, kw) or ""
                except Exception:
                    yt = ""
            linked = attach_link_to_article(
                article["content"],
                product=prod,
                keyword=kw,
                platform=plat_raw,
                store_link=link,
                youtube_url=yt,
            )
            article["content"] = linked["content"]
            article["store_link"] = linked.get("store_link") or link
            article["comment_funnel"] = linked.get("comment_funnel") or article.get("comment_funnel") or ""
            if not (article.get("comment_funnel") or "").strip():
                try:
                    from app.product_links import comment_funnel_text

                    article["comment_funnel"] = comment_funnel_text(prod, kw, link, yt)
                except Exception:
                    pass
            article["youtube_url"] = linked.get("youtube_url") or yt or ""
            if article["store_link"]:
                safe_print(f"[발행] 제품 구매링크 부착 ({plat_raw}): …{article['store_link'][-40:]}")
            if article.get("youtube_url"):
                safe_print(f"[발행] 유튜브 쇼츠 첨부: {article['youtube_url']}")
                try:
                    draft.comment_funnel = article["comment_funnel"]
                    draft.youtube_url = article["youtube_url"]
                except Exception:
                    pass
        except Exception as e:
            safe_print(f"[발행] 구매링크 부착 스킵: {e}")

        content = article["content"]
        tags = article["hashtags"]
        if tags and tags not in content:
            article["content"] = f"{content.rstrip()}\n\n{tags}"

        # 부실 본문: 1500자 미만·offline → 퍼널 폴백으로 보강 후 발행
        from app.content_memory import MIN_CHARS as BODY_MIN

        body_len = len((article.get("content") or "").strip())
        if body_len < BODY_MIN or (article.get("provider") or "") == "offline":
            safe_print(
                f"[발행] 본문 부족(provider={article.get('provider')}, {body_len}자 < {BODY_MIN}) "
                "→ SEO 퍼널 폴백 1500자+ 보강"
            )
            try:
                from app.copywriter import humanized_copywriter

                kw = getattr(draft, "keyword", "") or article["title"]
                prod = getattr(draft, "product", "") or "나눔랩 리빙코트"
                article["content"] = humanized_copywriter.ensure_article_length(
                    article.get("content") or "",
                    prod,
                    kw,
                    "셀프 시공 실사용",
                    abs(hash(kw)) % 997,
                )
                article["provider"] = article.get("provider") or "funnel_fallback"
                if (article.get("provider") or "") == "offline":
                    article["provider"] = "funnel_fallback"
                # 아카이브도 갱신
                try:
                    draft.content = article["content"]
                    draft.provider = "funnel_fallback"
                    from app.draft_archive import save_draft

                    save_draft(draft)
                except Exception:
                    pass
            except Exception as e:
                safe_print(f"[발행] 폴백 보강 실패: {e}")
                return {
                    "status": "failed",
                    "posted": False,
                    "message": f"본문 부실({body_len}자) — 폴백 실패",
                    "article": article,
                    "engine": "-",
                }

        # 네이버: login2 Playwright 전용
        if platform == "네이버 블로그":
            if not naver_id or str(naver_id).startswith("your_naver"):
                return {"status": "failed", "posted": False, "message": "NAVER_ID 없음", "article": article, "engine": "-"}
            if not naver_pw or str(naver_pw).startswith("your_naver"):
                return {"status": "failed", "posted": False, "message": "NAVER_PW 없음", "article": article, "engine": "-"}
            try:
                from app.login2_bridge import login2_available, publish_naver_with_login2

                if not login2_available():
                    root = ""
                    try:
                        from app.publish.login2_paths import resolve_login2_root

                        r = resolve_login2_root(need="naver")
                        root = str(r) if r else ""
                    except Exception:
                        pass
                    safe_print(
                        f"[발행] login2 경로/설정 없음 — LOGIN2_PATH·USE_LOGIN2_WRITER=1 확인 "
                        f"(resolved={root or 'none'})"
                    )
                    return {
                        "status": "failed",
                        "posted": False,
                        "message": f"login2 미가용 ({root or '경로 없음'})",
                        "article": article,
                        "engine": "-",
                    }
                safe_print("[발행] ★ login2 Playwright 글쓰기 (최대 2회, Selenium 사용 안 함)")
                _job("네이버 글쓰기", f"login2 {naver_id or plat_raw}")
                imgs = [p for p in (getattr(draft, "images", None) or []) if p and os.path.exists(p)]
                # 이미지 없으면 글 맞춤 섹션 이미지 즉시 생성
                if not imgs:
                    try:
                        from app.blog_package import ensure_draft_images

                        imgs = ensure_draft_images(
                            getattr(draft, "product", "") or "코팅제",
                            getattr(draft, "keyword", "") or article["title"],
                            article["title"],
                            article["content"],
                            existing=imgs,
                        )
                        if imgs:
                            draft.images = imgs
                            from app.draft_archive import save_draft

                            save_draft(draft)
                    except Exception as e:
                        safe_print(f"[발행] 섹션 이미지 생성 실패: {e}")
                if not imgs:
                    try:
                        imgs = prepare_post_images(
                            getattr(draft, "product", "") or "코팅제",
                            getattr(draft, "keyword", "") or article["title"],
                            title=article["title"],
                            content=article["content"],
                        )
                        if imgs:
                            draft.images = imgs
                            from app.draft_archive import save_draft

                            save_draft(draft)
                    except Exception as e:
                        safe_print(f"[발행] 이미지 즉시생성 실패: {e}")
                if imgs:
                    try:
                        from app.content.image_markers import inject_article_image_markers, count_image_markers

                        article["content"] = inject_article_image_markers(
                            article.get("content") or "", count=len(imgs)
                        )
                        draft.content = article["content"]
                        safe_print(
                            f"[발행] 본문 중간·끝 [IMAGE] 마커 {count_image_markers(article['content'])}개 / 이미지 {len(imgs)}장"
                        )
                    except Exception as e:
                        safe_print(f"[발행] 이미지 마커 스킵: {e}")
                vpath = getattr(draft, "video", "") or ""
                if vpath and not os.path.isfile(vpath):
                    vpath = ""
                vpaths: list = []
                yt_urls: list = []
                # 기본: 로컬 mp4 업로드 금지 — YouTube 링크만 본문/에디터에 삽입
                os.environ.setdefault("LIVINGCOAT_SKIP_LOCAL_VIDEO", "1")
                os.environ.setdefault("HIGGSFIELD_BLOG_VIDEO", "0")
                try:
                    from app.content.livingcoat_brand import (
                        ensure_livingcoat_videos_for_post,
                        livingcoat_youtube_urls,
                    )
                    from app.product_links import resolve_youtube_shorts, normalize_youtube_url

                    primary, all_v = ensure_livingcoat_videos_for_post(
                        getattr(draft, "product", "") or "",
                        "",
                        getattr(draft, "keyword", "") or "",
                        existing=vpath,
                    )
                    if all_v:
                        skip_local = (os.getenv("LIVINGCOAT_SKIP_LOCAL_VIDEO") or "1").strip().lower() in (
                            "1",
                            "true",
                            "yes",
                            "on",
                        )
                        if skip_local:
                            # 네이버 에디터 로컬 mp4 업로드가 계정/UI에서 실패하는 경우가 많아
                            # 기본은 유튜브 URL 삽입 우선 (파일은 풀에 보관)
                            draft.video = primary or all_v[0]
                            vpath = ""
                            vpaths = []
                            safe_print(
                                f"[발행] LivingCoat 로컬mp4 스킵 → 유튜브 URL 삽입 "
                                f"(풀 {len(all_v)}개 보관: assets/products/livingcoat_videos)"
                            )
                        else:
                            vpaths = list(all_v)
                            vpath = primary or vpaths[0]
                            draft.video = vpath
                            safe_print(
                                f"[발행] LivingCoat 영상 {len(vpaths)}개 첨부: "
                                + ", ".join(os.path.basename(x) for x in vpaths)
                            )
                    yt_urls = list(livingcoat_youtube_urls() or [])
                    # 원고에 부착된 제품 쇼츠 URL도 합치기
                    art_yt = normalize_youtube_url(article.get("youtube_url") or "")
                    if not art_yt:
                        art_yt = normalize_youtube_url(
                            resolve_youtube_shorts(
                                getattr(draft, "product", "") or "",
                                getattr(draft, "keyword", "") or "",
                            )
                        )
                    if art_yt and art_yt not in yt_urls:
                        yt_urls.insert(0, art_yt)
                    if yt_urls:
                        safe_print(f"[발행] YouTube {len(yt_urls)}개 URL 삽입 예약 (로컬mp4 비사용)")
                except Exception:
                    try:
                        from app.product_links import resolve_youtube_shorts, normalize_youtube_url

                        art_yt = normalize_youtube_url(article.get("youtube_url") or "") or normalize_youtube_url(
                            resolve_youtube_shorts(
                                getattr(draft, "product", "") or "",
                                getattr(draft, "keyword", "") or "",
                            )
                        )
                        if art_yt:
                            yt_urls = [art_yt]
                    except Exception:
                        pass
                # 로컬 영상 생성/첨부 경로 차단 (YouTube 링크만)
                if (os.getenv("LIVINGCOAT_SKIP_LOCAL_VIDEO") or "1").strip().lower() in ("1", "true", "yes", "on"):
                    vpath = ""
                    vpaths = []
                if not vpath:
                    try:
                        from app.daily_social_ad import already_made_today

                        existing = already_made_today()
                        if existing and existing.get("video") and os.path.isfile(existing["video"]):
                            # YouTube 우선 정책: 로컬 일일광고 영상도 스킵
                            if (os.getenv("LIVINGCOAT_SKIP_LOCAL_VIDEO") or "1").strip().lower() not in (
                                "1",
                                "true",
                                "yes",
                                "on",
                            ):
                                vpath = existing["video"]
                                draft.video = vpath
                    except Exception:
                        pass
                if not vpath and (os.getenv("HIGGSFIELD_BLOG_VIDEO") or "0").strip() in ("1", "true", "yes"):
                    try:
                        from app.higgsfield_media import video_enabled, generate_video_file, account_ready

                        if video_enabled() and account_ready() and imgs:
                            from app.paths import shorts_video_dir
                            import uuid as _uuid

                            _sdir = str(shorts_video_dir())
                            os.makedirs(_sdir, exist_ok=True)
                            vout = os.path.join(
                                _sdir,
                                f"hf_pub_{_uuid.uuid4().hex[:8]}.mp4",
                            )
                            vpath = generate_video_file(
                                getattr(draft, "product", "") or "코팅제",
                                getattr(draft, "keyword", "") or article["title"],
                                vout,
                                title=article["title"],
                                content=article["content"],
                                start_image=imgs[0],
                            ) or ""
                            if vpath:
                                draft.video = vpath
                                try:
                                    from app.draft_archive import save_draft

                                    save_draft(draft)
                                except Exception:
                                    pass
                    except Exception as e:
                        safe_print(f"[발행] 영상 즉시생성 스킵: {e}")
                if vpath and not vpaths:
                    vpaths = [vpath]
                    safe_print(f"[발행] 영상 첨부: {os.path.basename(vpath)}")
                res = publish_naver_with_login2(
                    naver_id=naver_id,
                    naver_pw=naver_pw,
                    title=article["title"],
                    body=article["content"],
                    tags=article.get("hashtags") or "",
                    img_paths=imgs,
                    video_path=vpath or None,
                    video_paths=vpaths or None,
                    youtube_urls=yt_urls or None,
                    first_comment=article.get("comment_funnel") or "",
                )
                if res.get("posted"):
                    return _remember_ok(res)
                # 기본: Selenium 폴백 금지 — login2가 안 되면 중단하고 원인 표시
                allow_selenium = (os.getenv("SELENIUM_FALLBACK") or "0").strip() in ("1", "true", "True", "yes")
                if not allow_selenium:
                    safe_print(
                        f"[발행] login2 실패 → Selenium 폴백 안 함 (SELENIUM_FALLBACK=0). "
                        f"원인: {res.get('message')}"
                    )
                    try:
                        from app.self_heal_agent import heal_write_error

                        h = heal_write_error(str(res.get("message") or "login2 실패"), platform=plat_raw)
                        res["healed"] = True
                        res["heal"] = h
                        safe_print(
                            f"SELF_HEAL: {len(h.get('applied') or [])}건 수정 "
                            f"(write/{h.get('symptom')})"
                        )
                    except Exception:
                        pass
                    return res
                safe_print(f"[발행] login2 실패 → Selenium 폴백 허용: {res.get('message')}")
            except Exception as e:
                allow_selenium = (os.getenv("SELENIUM_FALLBACK") or "0").strip() in ("1", "true", "True", "yes")
                safe_print(f"[발행] login2 예외: {e}")
                if not allow_selenium:
                    return {"status": "failed", "posted": False, "message": f"login2 예외: {e}", "article": article, "engine": "login2"}

        # 티스토리: login2 Playwright 우선 (카카오 로그인)
        if platform == "티스토리":
            try:
                from app.tistory_bridge import tistory_login2_available, publish_tistory_with_login2

                if tistory_login2_available():
                    safe_print("[발행] ★ login2 Playwright 티스토리 (카카오 로그인)")
                    imgs = [p for p in (getattr(draft, "images", None) or []) if p and os.path.exists(p)]
                    if not imgs:
                        try:
                            from app.blog_package import ensure_draft_images

                            imgs = ensure_draft_images(
                                getattr(draft, "product", "") or "코팅제",
                                getattr(draft, "keyword", "") or article["title"],
                                article["title"],
                                article["content"],
                                existing=imgs,
                            )
                            if imgs:
                                draft.images = imgs
                                from app.draft_archive import save_draft

                                save_draft(draft)
                        except Exception as e:
                            safe_print(f"[발행] 티스토리 이미지 생성 스킵: {e}")
                    vpath = getattr(draft, "video", "") or ""
                    if vpath and not os.path.isfile(vpath):
                        vpath = ""
                    # YouTube 링크 우선 — 로컬 mp4 업로드 스킵
                    if (os.getenv("LIVINGCOAT_SKIP_LOCAL_VIDEO") or "1").strip().lower() in (
                        "1",
                        "true",
                        "yes",
                        "on",
                    ):
                        vpath = ""
                    # 본문에 유튜브가 없으면 제품
                    try:
                        from app.product_links import resolve_youtube_shorts, youtube_attach_block, normalize_youtube_url

                        yt = normalize_youtube_url(article.get("youtube_url") or "") or resolve_youtube_shorts(
                            getattr(draft, "product", "") or "",
                            getattr(draft, "keyword", "") or "",
                        )
                        if yt and "youtu" not in (article.get("content") or "").lower():
                            article["content"] = (article.get("content") or "").rstrip() + youtube_attach_block(
                                getattr(draft, "product", "") or "",
                                getattr(draft, "keyword", "") or "",
                                yt,
                            )
                            article["youtube_url"] = yt
                            safe_print(f"[발행] 티스토리 YouTube 링크 본문 부착: {yt}")
                    except Exception:
                        pass
                    res = publish_tistory_with_login2(
                        title=article["title"],
                        body=article["content"],
                        tags=article.get("hashtags") or "",
                        img_paths=imgs,
                        video_path=vpath or None,
                    )
                    if res.get("posted"):
                        return _remember_ok(res)
                    # login2 실패 시 Selenium(수동로그인 대기)로 한 번 더. 끄려면 TISTORY_SELENIUM_FALLBACK=0
                    deny_selenium = (os.getenv("TISTORY_SELENIUM_FALLBACK") or "1").strip().lower() in (
                        "0",
                        "false",
                        "no",
                        "off",
                    )
                    if deny_selenium:
                        safe_print(f"[발행] 티스토리 login2 실패 — Selenium 폴백 안 함: {res.get('message')}")
                        safe_print("[발행] 브라우저에서 수동 로그인 후 다시 시도하세요.")
                        return res
                    safe_print(f"[발행] 티스토리 login2 실패 → Selenium 폴백(수동로그인 대기): {res.get('message')}")
                else:
                    safe_print("[발행] login2 티스토리 미가용 → Selenium 경로")
            except Exception as e:
                safe_print(f"[발행] 티스토리 login2 예외 → Selenium: {e}")

        html_body = article["content"].replace("\n", "<br>")
        article["html_content"] = (
            f"<div><h2>{article['title']}</h2><p>{html_body}</p>"
            f"<p>{tags}</p></div>"
        )

        # 블로거: draft.blogger.com 브라우저 우선 (기본). API는 BLOGGER_API_FIRST=1 일 때만
        if platform == "구글 블로그스팟":
            # YouTube 링크가 본문에 없으면 부착 (로컬 영상 없음)
            try:
                from app.product_links import resolve_youtube_shorts, youtube_attach_block, normalize_youtube_url

                yt = normalize_youtube_url(article.get("youtube_url") or "") or resolve_youtube_shorts(
                    getattr(draft, "product", "") or "",
                    getattr(draft, "keyword", "") or "",
                )
                if yt and "youtu" not in (article.get("content") or "").lower():
                    article["content"] = (article.get("content") or "").rstrip() + youtube_attach_block(
                        getattr(draft, "product", "") or "",
                        getattr(draft, "keyword", "") or "",
                        yt,
                    )
                    article["youtube_url"] = yt
                    html_body = article["content"].replace("\n", "<br>")
                    article["html_content"] = (
                        f"<div><h2>{article['title']}</h2><p>{html_body}</p>"
                        f"<p>{tags}</p></div>"
                    )
                    safe_print(f"[발행] 블로거 YouTube 링크 본문 부착: {yt}")
            except Exception:
                pass
            browser_first = (os.getenv("BLOGGER_BROWSER_FIRST") or "1").strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            )
            api_first = (os.getenv("BLOGGER_API_FIRST") or "0").strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            )
            if api_first and not browser_first:
                api_res = self._try_blogger_api_publish(article, interactive_auth=False)
                if api_res and api_res.get("posted"):
                    return _remember_ok({
                        "status": "success",
                        "posted": True,
                        "message": f"Blogger API 발행 완료: {api_res.get('url') or api_res.get('post_id')}",
                        "article": article,
                        "engine": "blogger_api",
                        "blogger": api_res,
                    })
                if api_res and api_res.get("need_oauth"):
                    safe_print("[발행] Blogger OAuth 1회 인증 필요: python apps/auth_blogger_oauth.py")
                elif api_res and api_res.get("message"):
                    safe_print(f"[발행] Blogger API 실패 → draft.blogger.com: {api_res.get('message')}")
            else:
                safe_print(
                    f"[발행] Blogger = draft.blogger.com 직접 진입 "
                    f"({settings.blogger_posts_url})"
                )

        images = [p for p in (getattr(draft, "images", None) or []) if p and os.path.exists(p)]
        product_name = getattr(draft, "product", "") or "퍼마코트"
        keyword = getattr(draft, "keyword", "") or article["title"]

        safe_print(f"[아카이브 발행] {plat_raw} | {article['title'][:40]} | 이미지 {len(images)}장 | Selenium")

        if platform == "구글 블로그스팟":
            try:
                from app.publish.blogger_guard import acquire_blogger_chrome_lock, compose_blogger_body_html

                acquire_blogger_chrome_lock()
                article["html_content"] = (
                    f"<div><h2>{article['title']}</h2>"
                    f"{compose_blogger_body_html(article.get('content') or '', images)}"
                    f"<p>{tags}</p></div>"
                )
            except Exception:
                pass
        try:
            from app.self_heal_agent import run_self_heal

            # 블로거: orphan_cleanup 이 로그인 창을 죽이지 않게 별도 컨텍스트
            ctx = "archive_publish_blogger" if platform == "구글 블로그스팟" else "archive_publish"
            run_self_heal(ctx)
        except Exception:
            pass

        # Selenium 경로 (티스토리/블로거 또는 SELENIUM_FALLBACK=1)
        if platform == "구글 블로그스팟":
            user_data_dir = getattr(settings, "blogger_chrome_profile", None) or os.path.join(
                str(PROJECT_ROOT), "chrome_user_profile_blogger"
            )
        else:
            user_data_dir = os.path.join(str(PROJECT_ROOT), "chrome_user_profile")
        os.makedirs(user_data_dir, exist_ok=True)
        driver = None
        created = False
        try:
            driver = create_chrome_driver(
                user_data_dir=user_data_dir,
                maximized=True,
                allow_temp_fallback=(platform != "구글 블로그스팟"),
            )
            created = True
            driver.implicitly_wait(5)

            if platform == "네이버 블로그":
                if not naver_id or str(naver_id).startswith("your_naver"):
                    return {"status": "failed", "posted": False, "message": "NAVER_ID 없음 — 로그인 없이 글쓰기 불가", "article": article}
                if not self.ensure_naver_write_ready(driver, naver_id, naver_pw):
                    return {"status": "failed", "posted": False, "message": "네이버 로그인→글쓰기 진입 실패 (순서: 로그인 후 에디터)", "article": article}
                ok = self.automate_naver_editor_post_full(
                    driver, article, image_path=images[0] if images else "", image_paths=images
                )
            elif platform == "구글 블로그스팟":
                _job(
                    "Blogger 글쓰기",
                    "u/1 댓글함 → 글목록 → 새 글",
                    agent="Blogger/Chrome",
                    mode="직렬",
                    stage="publish",
                    framework="draft.blogger.com/u/1/comments",
                )

                def _session_alive(d) -> bool:
                    try:
                        _ = d.current_url
                        return True
                    except Exception:
                        return False

                ok = False
                last_err = ""
                for attempt in range(1, 3):
                    try:
                        if driver is None or not _session_alive(driver):
                            safe_print(f"[Blogger] 세션 재기동 ({attempt}/2) — orphan_cleanup 없이")
                            try:
                                if driver is not None:
                                    driver.quit()
                            except Exception:
                                pass
                            driver = create_chrome_driver(
                                user_data_dir=user_data_dir,
                                maximized=True,
                                allow_temp_fallback=False,
                            )
                            created = True
                            driver.implicitly_wait(5)
                        ok = self.automate_blogger_draft_editor(driver, article, image_paths=images)
                        if ok:
                            break
                    except Exception as be:
                        last_err = str(be)
                        low = last_err.lower()
                        if "invalid session" in low or "no such window" in low or "connection refused" in low:
                            safe_print(f"[Blogger] 세션 사망: {last_err[:160]}")
                            driver = None
                            continue
                        raise
                if not ok:
                    # 브라우저 실패 → 토큰 있으면 API (이미지 HTML 포함)
                    api_res = self._try_blogger_api_publish(article, interactive_auth=False)
                    if api_res and api_res.get("posted"):
                        return _remember_ok({
                            "status": "success",
                            "posted": True,
                            "message": f"Blogger API 발행 완료(브라우저 폴백): {api_res.get('url') or api_res.get('post_id')}",
                            "article": article,
                            "engine": "blogger_api",
                            "blogger": api_res,
                        })
                    if last_err:
                        safe_print(f"[Blogger] 브라우저+API 미완: {last_err[:180]}")
            elif platform == "티스토리":
                _job("티스토리 글쓰기", "에디터 입력")
                ok = self.automate_tistory_editor(driver, article, image_paths=images)
            else:
                tistory_blog = os.getenv("TISTORY_BLOG_NAME", "")
                url = f"https://{tistory_blog}.tistory.com/manage/newpost/" if tistory_blog else "https://www.tistory.com/"
                ok = self.automate_external_editor_assist(driver, article, platform, url, image_paths=images)

            out = {
                "status": "success" if ok else "failed",
                "posted": bool(ok),
                "message": "아카이브 붙여넣기 발행 완료" if ok else "에디터 입력 일부 실패(클립보드/창 확인)",
                "article": article,
                "product": product_name,
                "keyword": keyword,
                "engine": "selenium",
            }
            if ok:
                return _remember_ok(out)
            # 실패 → 즉시 치유 (GUI/상위가 재시도)
            try:
                from app.self_heal_agent import heal_write_error

                h = heal_write_error(out["message"], platform=plat_raw or platform)
                out["healed"] = True
                out["heal"] = h
                safe_print(
                    f"SELF_HEAL: {len(h.get('applied') or [])}건 수정 "
                    f"(write/{h.get('symptom')})"
                )
            except Exception as he:
                safe_print(f"[SelfHeal] 발행 실패 치유 예외: {he}")
            return out
        except Exception as e:
            self._prepare_clipboard_package(article, images)
            try:
                from app.self_heal_agent import heal_write_error

                heal_write_error(str(e), platform=plat_raw or platform)
            except Exception:
                pass
            return {"status": "failed", "posted": False, "message": str(e), "article": article}
        finally:
            if created and driver is not None and not keep_open:
                try:
                    driver.quit()
                except Exception:
                    pass
                try:
                    from app.publish.blogger_guard import release_blogger_chrome_lock

                    if platform == "구글 블로그스팟":
                        release_blogger_chrome_lock()
                except Exception:
                    pass
            elif platform == "구글 블로그스팟" and keep_open:
                safe_print("[Blogger] 창 유지 — 세션 보호 잠금 유지 (45분)")


chrome_automation_engine = ChromeBlogAutomationEngine()
