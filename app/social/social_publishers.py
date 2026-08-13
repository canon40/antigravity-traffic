# -*- coding: utf-8 -*-
"""YouTube / Instagram / TikTok 숏폼 업로드.

- YouTube: Data API v3 (OAuth) — 우선
- Instagram / TikTok: 공식 토큰이 있으면 API, 없으면 브라우저 업로드 어시스트
  (로그인된 Chrome 프로필에서 업로드 페이지 열고 파일·캡션 주입)
"""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

ROOT = PROJECT_ROOT
DATA = ROOT / "data"
SOCIAL_PROFILE = ROOT / "chrome_user_profile_social"


def youtube_chrome_profile() -> Path:
    """YouTube Studio용 크롬 프로필. 기본은 blogger(구글 세션), YOUTUBE_CHROME_PROFILE 로 덮어쓰기."""
    raw = _env("YOUTUBE_CHROME_PROFILE")
    if raw:
        return Path(raw)
    blogger = ROOT / "chrome_user_profile_blogger"
    if blogger.is_dir():
        return blogger
    return SOCIAL_PROFILE


Emit = Optional[Callable[[str], None]]


def _emit(fn: Emit, msg: str) -> None:
    try:
        (fn or print)(msg)
    except Exception:
        print(msg, flush=True)


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


# ---------- YouTube ----------
def youtube_configured() -> bool:
    if _env("YOUTUBE_REFRESH_TOKEN") and _env("YOUTUBE_CLIENT_ID"):
        return True
    for p in (
        _env("YOUTUBE_TOKEN_FILE"),
        _env("YOUTUBE_CLIENT_SECRETS_FILE"),
        str(DATA / "youtube_token.json"),
        str(DATA / "youtube_client_secrets.json"),
        r"D:\@code\antigravity\blogauto\login2\data\youtube_token.json",
        r"D:\@code\antigravity\blogauto\login2\data\youtube_client_secrets.json",
    ):
        if p and Path(p).is_file():
            return True
    return False


def _youtube_paths():
    token = Path(_env("YOUTUBE_TOKEN_FILE") or (DATA / "youtube_token.json"))
    secrets = Path(_env("YOUTUBE_CLIENT_SECRETS_FILE") or (DATA / "youtube_client_secrets.json"))
    alt_token = Path(r"D:\@code\antigravity\blogauto\login2\data\youtube_token.json")
    alt_secrets = Path(r"D:\@code\antigravity\blogauto\login2\data\youtube_client_secrets.json")
    if not secrets.is_file() and alt_secrets.is_file():
        secrets = alt_secrets
    if not token.is_file() and alt_token.is_file():
        token = alt_token
    return token, secrets


def upload_youtube_short(
    video_path: str,
    title: str,
    description: str,
    tags: Optional[List[str]] = None,
    privacy: str = "public",
    on_status: Emit = None,
) -> Dict[str, Any]:
    path = Path(video_path)
    if not path.is_file():
        return {"ok": False, "platform": "youtube", "error": f"영상 없음: {path}"}

    # login2 업로더 재사용 시도
    try:
        login2 = Path(r"D:\@code\antigravity\blogauto\login2\javis")
        if login2.is_dir():
            import sys

            s = str(login2)
            if s not in sys.path:
                sys.path.insert(0, s)
            from integrations.youtube_uploader import upload_youtube_short as _up

            return {
                "platform": "youtube",
                **_up(
                    path,
                    title=title,
                    description=description,
                    tags=tags,
                    privacy=privacy,
                    on_status=on_status or print,
                ),
            }
    except Exception as e:
        _emit(on_status, f"[YouTube] login2 업로더 스킵: {e}")

    try:
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError:
        return {
            "ok": False,
            "platform": "youtube",
            "error": "pip install google-api-python-client google-auth-oauthlib",
        }

    scopes = ["https://www.googleapis.com/auth/youtube.upload"]
    token_file, secrets_file = _youtube_paths()
    creds = None
    try:
        if token_file.is_file():
            creds = Credentials.from_authorized_user_file(str(token_file), scopes)
            if creds and creds.expired and creds.refresh_token:
                creds.refresh(Request())
                token_file.parent.mkdir(parents=True, exist_ok=True)
                token_file.write_text(creds.to_json(), encoding="utf-8")
        if not (creds and creds.valid):
            cid, secret, refresh = _env("YOUTUBE_CLIENT_ID"), _env("YOUTUBE_CLIENT_SECRET"), _env("YOUTUBE_REFRESH_TOKEN")
            if cid and secret and refresh:
                creds = Credentials(
                    token=None,
                    refresh_token=refresh,
                    token_uri="https://oauth2.googleapis.com/token",
                    client_id=cid,
                    client_secret=secret,
                    scopes=scopes,
                )
                creds.refresh(Request())
            elif secrets_file.is_file():
                from google_auth_oauthlib.flow import InstalledAppFlow

                flow = InstalledAppFlow.from_client_secrets_file(str(secrets_file), scopes)
                creds = flow.run_local_server(port=0)
                token_file.parent.mkdir(parents=True, exist_ok=True)
                token_file.write_text(creds.to_json(), encoding="utf-8")
            else:
                return {
                    "ok": False,
                    "platform": "youtube",
                    "error": "YouTube OAuth 없음 — data/youtube_client_secrets.json 또는 YOUTUBE_* 환경변수",
                    "assist": "browser",
                }
    except Exception as e:
        return {"ok": False, "platform": "youtube", "error": str(e), "assist": "browser"}

    title = (title or path.stem)[:95]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    desc = (description or "").strip()
    if "#Shorts" not in desc:
        desc = f"{desc}\n\n#Shorts".strip()
    tag_list = list(tags or [])
    for t in ("Shorts", "숏츠", "코팅", "나눔랩"):
        if t not in tag_list:
            tag_list.append(t)

    _emit(on_status, f"[YouTube] API 업로드: {path.name}")
    try:
        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {
                "title": title,
                "description": desc[:4900],
                "tags": tag_list[:30],
                "categoryId": "22",
            },
            "status": {
                "privacyStatus": privacy if privacy in ("public", "unlisted", "private") else "public",
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(str(path), mimetype="video/mp4", resumable=True, chunksize=1024 * 1024)
        req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        response = None
        while response is None:
            status, response = req.next_chunk()
            if status:
                _emit(on_status, f"[YouTube] {int(status.progress() * 100)}%")
        vid = response.get("id") or ""
        url = f"https://www.youtube.com/watch?v={vid}" if vid else ""
        _emit(on_status, f"[YouTube] 완료 {url}")
        return {"ok": bool(vid), "platform": "youtube", "video_id": vid, "url": url}
    except Exception as e:
        return {"ok": False, "platform": "youtube", "error": str(e), "assist": "browser"}


# ---------- Instagram (Graph 또는 브라우저) ----------
def instagram_configured() -> bool:
    return bool(_env("INSTAGRAM_ACCESS_TOKEN") and _env("INSTAGRAM_USER_ID"))


def upload_instagram_reel(
    video_path: str,
    caption: str,
    on_status: Emit = None,
) -> Dict[str, Any]:
    path = Path(video_path)
    if not path.is_file():
        return {"ok": False, "platform": "instagram", "error": f"영상 없음: {path}"}

    token = _env("INSTAGRAM_ACCESS_TOKEN")
    user_id = _env("INSTAGRAM_USER_ID")
    if token and user_id:
        # Reels는 보통 공개 URL 컨테이너 방식이 필요 — 로컬 파일은 브라우저 어시스트로
        _emit(on_status, "[Instagram] Graph API는 공개 미디어 URL 필요 → 브라우저 어시스트로 전환")
    return {
        "ok": False,
        "platform": "instagram",
        "error": "브라우저 업로드 어시스트 사용",
        "assist": "browser",
        "caption": caption,
        "video": str(path),
    }


# ---------- TikTok ----------
def tiktok_configured() -> bool:
    return bool(_env("TIKTOK_ACCESS_TOKEN"))


def upload_tiktok(
    video_path: str,
    caption: str,
    on_status: Emit = None,
) -> Dict[str, Any]:
    path = Path(video_path)
    if not path.is_file():
        return {"ok": False, "platform": "tiktok", "error": f"영상 없음: {path}"}
    if not tiktok_configured():
        return {
            "ok": False,
            "platform": "tiktok",
            "error": "TIKTOK_ACCESS_TOKEN 없음 → 브라우저 어시스트",
            "assist": "browser",
            "caption": caption,
            "video": str(path),
        }
    # 정식 Content Posting API는 앱 심사 필요 — 토큰만으로는 브라우저 권장
    _emit(on_status, "[TikTok] API 앱 심사 전 → 브라우저 어시스트")
    return {
        "ok": False,
        "platform": "tiktok",
        "error": "브라우저 업로드 어시스트 사용",
        "assist": "browser",
        "caption": caption,
        "video": str(path),
    }


# ---------- 브라우저 어시스트 (공통) ----------
def _copy_text(text: str) -> None:
    try:
        import pyperclip

        pyperclip.copy(text or "")
        return
    except Exception:
        pass
    try:
        # PowerShell fallback
        import subprocess

        subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Value @'\n{text}\n'@"],
            check=False,
            timeout=15,
        )
    except Exception:
        pass


def browser_upload_assist(
    platform: str,
    video_path: str,
    caption: str,
    on_status: Emit = None,
    *,
    title: str = "",
) -> Dict[str, Any]:
    """업로드 페이지를 열고 파일 input에 영상 경로 주입 + 캡션 클립보드."""
    path = Path(video_path).resolve()
    if not path.is_file():
        return {"ok": False, "platform": platform, "error": "영상 없음"}

    if platform == "youtube":
        return upload_youtube_browser(str(path), title=title or "", description=caption, on_status=on_status)

    urls = {
        "youtube": "https://www.youtube.com/upload",
        "instagram": "https://www.instagram.com/",
        "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
    }
    url = urls.get(platform, "")
    _copy_text(caption)
    _emit(on_status, f"[{platform}] 캡션 클립보드 복사됨 · 업로드 페이지 오픈")

    # Selenium 시도
    try:
        from app.chrome_automation import create_chrome_driver

        SOCIAL_PROFILE.mkdir(parents=True, exist_ok=True)
        driver = create_chrome_driver(user_data_dir=str(SOCIAL_PROFILE), maximized=True)
        driver.get(url)
        time.sleep(3)
        # file input
        uploaded = False
        for sel in (
            "input[type=file]",
            "input[type=file][accept*='video']",
            "input[type=file][accept*='mp4']",
        ):
            try:
                els = driver.find_elements("css selector", sel)
                for el in els:
                    try:
                        driver.execute_script(
                            "arguments[0].style.display='block'; arguments[0].style.opacity=1;",
                            el,
                        )
                        el.send_keys(str(path))
                        uploaded = True
                        _emit(on_status, f"[{platform}] 파일 선택 주입 완료")
                        break
                    except Exception:
                        continue
                if uploaded:
                    break
            except Exception:
                continue
        # 캡션 필드 시도
        time.sleep(2)
        for sel in (
            "#textbox",
            "div[contenteditable=true]",
            "textarea",
            "div[aria-label*='설명']",
            "div[aria-label*='Caption']",
            "div[aria-label*='제목']",
        ):
            try:
                els = driver.find_elements("css selector", sel)
                if not els:
                    continue
                el = els[0]
                el.click()
                time.sleep(0.3)
                try:
                    el.send_keys(caption[:2000])
                    _emit(on_status, f"[{platform}] 캡션 입력 시도 완료 (구매링크 포함)")
                    break
                except Exception:
                    from selenium.webdriver.common.keys import Keys
                    from selenium.webdriver.common.action_chains import ActionChains

                    ActionChains(driver).key_down(Keys.CONTROL).send_keys("v").key_up(Keys.CONTROL).perform()
                    break
            except Exception:
                continue

        _emit(
            on_status,
            f"[{platform}] 브라우저 어시스트 완료 — 화면에서 게시 버튼만 확인하세요 (창 유지)",
        )
        return {
            "ok": uploaded,
            "platform": platform,
            "mode": "browser_assist",
            "url": url,
            "message": "파일/캡션 주입 후 수동 게시 확인",
            "keep_open": True,
        }
    except Exception as e:
        _emit(on_status, f"[{platform}] Selenium 실패 → 기본 브라우저: {e}")
        try:
            webbrowser.open(url)
        except Exception:
            pass
        return {
            "ok": False,
            "platform": platform,
            "mode": "manual",
            "url": url,
            "error": str(e),
            "message": f"수동 업로드: {path} + 클립보드 캡션",
        }


def upload_youtube_browser(
    video_path: str,
    *,
    title: str = "",
    description: str = "",
    on_status: Emit = None,
) -> Dict[str, Any]:
    """YouTube Studio 업로드 UI로 파일·제목·설명 주입 후 게시 시도."""
    if _env("YOUTUBE_SKIP_STUDIO", "1").lower() in ("1", "true", "yes", "on"):
        return {
            "ok": False,
            "platform": "youtube",
            "skipped": True,
            "error": "YOUTUBE_SKIP_STUDIO — Studio 브라우저 생략 (네이버 글쓰기 보호)",
        }
    path = Path(video_path).resolve()
    if not path.is_file():
        return {"ok": False, "platform": "youtube", "error": f"영상 없음: {path}"}

    title = (title or path.stem)[:95]
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"
    description = (description or "").strip()
    _copy_text(description)
    url = "https://studio.youtube.com/"

    try:
        from app.chrome_automation import create_chrome_driver
        from selenium.webdriver.common.by import By
        from selenium.webdriver.common.keys import Keys
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
    except Exception as e:
        return {"ok": False, "platform": "youtube", "error": str(e)}

    yt_profile = youtube_chrome_profile()
    yt_profile.mkdir(parents=True, exist_ok=True)
    driver = create_chrome_driver(user_data_dir=str(yt_profile), maximized=True)
    wait = WebDriverWait(driver, 45)

    def _inject_file() -> bool:
        inputs = driver.find_elements(By.CSS_SELECTOR, "input[type=file]")
        for el in inputs:
            try:
                driver.execute_script(
                    "arguments[0].style.display='block';arguments[0].style.opacity=1;"
                    "arguments[0].style.visibility='visible';arguments[0].removeAttribute('hidden');",
                    el,
                )
                el.send_keys(str(path))
                return True
            except Exception:
                continue
        return False

    try:
        _emit(on_status, f"[YouTube] Studio 접속… (profile={yt_profile.name})")
        driver.get(url)
        time.sleep(4)
        # 구글 로그인 벽이면 3분 대기하지 않음 — 네이버 글쓰기 창을 가로챔
        cur = (driver.current_url or "").lower()
        if "accounts.google.com" in cur or "/signin" in cur:
            _emit(on_status, "[YouTube] Google 로그인 벽 — Studio 창 즉시 종료 (네이버 글쓰기 보호)")
            try:
                driver.quit()
            except Exception:
                pass
            try:
                from app.chrome_automation import kill_orphaned_chromedrivers

                kill_orphaned_chromedrivers(user_data_dir=str(yt_profile))
            except Exception:
                pass
            return {
                "ok": False,
                "platform": "youtube",
                "mode": "login_wall",
                "url": cur[:120],
                "message": "Google 로그인 필요 — Studio 생략, 기존 YouTube URL만 본문 부착",
                "keep_open": False,
                "video": str(path),
            }

        # 만들기 → 동영상 업로드 버튼
        clicked = False
        for sel in (
            "#create-icon",
            "ytcp-button#create-icon",
            "button[aria-label*='만들기']",
            "button[aria-label*='Create']",
            "#create-icon-button",
        ):
            try:
                btns = driver.find_elements(By.CSS_SELECTOR, sel)
                if btns:
                    btns[0].click()
                    time.sleep(1)
                    clicked = True
                    break
            except Exception:
                continue
        if clicked:
            for sel in (
                "tp-yt-paper-item#text-item-0",
                "tp-yt-paper-item[test-id='upload-beta']",
                "//yt-formatted-string[contains(., '동영상 업로드')]",
                "//yt-formatted-string[contains(., 'Upload video')]",
            ):
                try:
                    if sel.startswith("//"):
                        els = driver.find_elements(By.XPATH, sel)
                    else:
                        els = driver.find_elements(By.CSS_SELECTOR, sel)
                    if els:
                        els[0].click()
                        time.sleep(2)
                        break
                except Exception:
                    continue
        else:
            driver.get("https://www.youtube.com/upload")
            time.sleep(3)

        uploaded = False
        for _ in range(15):
            if _inject_file():
                uploaded = True
                _emit(on_status, "[YouTube] 파일 선택 완료")
                break
            time.sleep(1)
        if not uploaded:
            # 직접 upload URL
            driver.get("https://www.youtube.com/upload")
            time.sleep(4)
            uploaded = _inject_file()
            if uploaded:
                _emit(on_status, "[YouTube] /upload 로 파일 주입")

        if not uploaded:
            _emit(on_status, f"[YouTube] 파일 자동선택 실패 — 수동으로 선택: {path}")
            return {
                "ok": False,
                "platform": "youtube",
                "mode": "browser_assist",
                "url": driver.current_url,
                "message": f"파일 수동 선택 필요: {path}",
                "keep_open": True,
            }

        time.sleep(6)
        # 제목
        try:
            boxes = driver.find_elements(By.CSS_SELECTOR, "#textbox")
            if boxes:
                boxes[0].click()
                time.sleep(0.2)
                boxes[0].send_keys(Keys.CONTROL, "a")
                boxes[0].send_keys(title)
                _emit(on_status, "[YouTube] 제목 입력")
            if len(boxes) > 1:
                boxes[1].click()
                time.sleep(0.2)
                boxes[1].send_keys(Keys.CONTROL, "a")
                boxes[1].send_keys(description[:4900])
                _emit(on_status, "[YouTube] 설명(구매링크) 입력")
        except Exception as e:
            _emit(on_status, f"[YouTube] 메타 입력 부분 실패: {e}")

        # 아동용이 아님
        try:
            for xp in (
                "//tp-yt-paper-radio-button[@name='VIDEO_MADE_FOR_KIDS_NOT_MFK']",
                "//div[@id='radioLabel' and contains(., '아니요')]",
                "//tp-yt-paper-radio-button[@name='NOT_MADE_FOR_KIDS']",
            ):
                els = driver.find_elements(By.XPATH, xp)
                if els:
                    els[0].click()
                    break
        except Exception:
            pass

        # 다음 → 다음 → 다음 → 게시
        for step in range(4):
            time.sleep(1.5)
            advanced = False
            for sel in (
                "#next-button",
                "ytcp-button#next-button",
                "//ytcp-button[@id='next-button']",
                "//button[contains(., '다음')]",
                "//button[contains(., 'Next')]",
            ):
                try:
                    if sel.startswith("//"):
                        els = driver.find_elements(By.XPATH, sel)
                    else:
                        els = driver.find_elements(By.CSS_SELECTOR, sel)
                    for el in els:
                        if el.is_displayed():
                            el.click()
                            advanced = True
                            _emit(on_status, f"[YouTube] 다음 단계 ({step+1})")
                            break
                    if advanced:
                        break
                except Exception:
                    continue
            if not advanced:
                break

        # 공개 + 게시
        try:
            for xp in (
                "//tp-yt-paper-radio-button[@name='PUBLIC']",
                "//div[@id='radioLabel' and contains(., '공개')]",
            ):
                els = driver.find_elements(By.XPATH, xp)
                if els:
                    els[0].click()
                    time.sleep(0.5)
                    break
        except Exception:
            pass

        published = False
        for sel in (
            "#done-button",
            "ytcp-button#done-button",
            "//ytcp-button[@id='done-button']",
            "//button[contains(., '게시')]",
            "//button[contains(., 'Publish')]",
        ):
            try:
                if sel.startswith("//"):
                    els = driver.find_elements(By.XPATH, sel)
                else:
                    els = driver.find_elements(By.CSS_SELECTOR, sel)
                for el in els:
                    if el.is_displayed():
                        el.click()
                        published = True
                        _emit(on_status, "[YouTube] 게시 클릭")
                        break
                if published:
                    break
            except Exception:
                continue

        time.sleep(3)
        share_url = ""
        try:
            links = driver.find_elements(By.CSS_SELECTOR, "a.ytcp-video-info, a[href*='youtu']")
            for a in links:
                href = a.get_attribute("href") or ""
                if "watch?v=" in href or "youtu.be/" in href:
                    share_url = href
                    break
        except Exception:
            pass

        _emit(
            on_status,
            "[YouTube] 업로드 흐름 완료"
            + (f" · {share_url}" if share_url else " — 화면에서 게시 확인"),
        )
        return {
            "ok": bool(uploaded),
            "platform": "youtube",
            "mode": "browser_assist",
            "published_clicked": published,
            "url": share_url or driver.current_url,
            "keep_open": True,
            "message": "브라우저 창 유지 — 게시 완료 여부 확인",
        }
    except Exception as e:
        _emit(on_status, f"[YouTube] 브라우저 업로드 예외: {e}")
        try:
            driver.quit()
        except Exception:
            pass
        return {"ok": False, "platform": "youtube", "error": str(e), "keep_open": False}


def publish_all_platforms(
    video_path: str,
    *,
    youtube_title: str,
    youtube_description: str,
    instagram_caption: str,
    tiktok_caption: str,
    tags: Optional[List[str]] = None,
    platforms: Optional[List[str]] = None,
    on_status: Emit = None,
) -> Dict[str, Any]:
    want = [p.lower() for p in (platforms or ["youtube", "instagram", "tiktok"])]
    results: Dict[str, Any] = {}

    if "youtube" in want:
        yt = upload_youtube_short(
            video_path,
            title=youtube_title,
            description=youtube_description,
            tags=tags,
            on_status=on_status,
        )
        if not yt.get("ok"):
            _emit(on_status, "[YouTube] API 실패 → Studio 브라우저 업로드")
            yt = upload_youtube_browser(
                video_path,
                title=youtube_title,
                description=youtube_description,
                on_status=on_status,
            )
        results["youtube"] = yt

    if "instagram" in want:
        ig = upload_instagram_reel(video_path, instagram_caption, on_status)
        if ig.get("assist") == "browser" or not ig.get("ok"):
            ig = browser_upload_assist("instagram", video_path, instagram_caption, on_status)
        results["instagram"] = ig

    if "tiktok" in want:
        tk = upload_tiktok(video_path, tiktok_caption, on_status)
        if tk.get("assist") == "browser" or not tk.get("ok"):
            tk = browser_upload_assist("tiktok", video_path, tiktok_caption, on_status)
        results["tiktok"] = tk

    ok_any = any(bool(r.get("ok")) for r in results.values())
    return {"ok": ok_any, "results": results}
