"""Google Blogger API — OAuth(Desktop) 기반 글 발행."""
from __future__ import annotations
from app.paths import PROJECT_ROOT

import os
import json
from typing import Optional

from app.config import settings


BLOGGER_SCOPE = ["https://www.googleapis.com/auth/blogger"]


def _safe_print(msg: str):
    try:
        print(msg)
    except Exception:
        pass


def _client_secrets_path() -> str:
    path = (settings.GOOGLE_OAUTH_CLIENT_SECRETS or "").strip()
    if path and os.path.exists(path):
        return os.path.abspath(path)
    # 프로젝트 기본 위치
    root = str(PROJECT_ROOT)
    fallback = os.path.join(root, "credentials", "google_oauth_client.json")
    return fallback if os.path.exists(fallback) else path


def _token_path() -> str:
    path = (settings.BLOGGER_TOKEN_PATH or "").strip()
    if path:
        return os.path.abspath(path)
    root = str(PROJECT_ROOT)
    return os.path.join(root, "credentials", "blogger_token.json")


def _ensure_google_libs():
    try:
        import google.oauth2.credentials  # noqa: F401
        import google_auth_oauthlib.flow  # noqa: F401
        from googleapiclient.discovery import build  # noqa: F401
        return True
    except ImportError:
        import subprocess
        import sys
        _safe_print("[Blogger API] google 패키지 설치 중...")
        subprocess.check_call(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "google-api-python-client",
                "google-auth-httplib2",
                "google-auth-oauthlib",
                "--quiet",
            ]
        )
        return True


def get_blogger_credentials(interactive: bool = True):
    """저장된 토큰 로드, 없거나 만료 시 OAuth 브라우저 로그인."""
    _ensure_google_libs()
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request

    secrets = _client_secrets_path()
    token_file = _token_path()
    if not secrets or not os.path.exists(secrets):
        raise FileNotFoundError(
            f"Google OAuth client JSON 없음: {secrets or '(미설정)'} "
            "credentials/google_oauth_client.json 또는 GOOGLE_OAUTH_CLIENT_SECRETS 를 확인하세요."
        )

    creds = None
    if os.path.exists(token_file):
        try:
            creds = Credentials.from_authorized_user_file(token_file, BLOGGER_SCOPE)
        except Exception as e:
            _safe_print(f"[Blogger API] 기존 토큰 로드 실패: {e}")
            creds = None

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as e:
            _safe_print(f"[Blogger API] 토큰 갱신 실패 → 재로그인: {e}")
            creds = None

    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("Blogger OAuth 토큰 없음 (interactive=False)")
        _safe_print("[Blogger API] 브라우저에서 Google 로그인/권한 승인 진행...")
        _safe_print("[Blogger API] Google Cloud에서 Blogger API 사용 설정 + 테스트 사용자에 계정 추가 필요")
        flow = InstalledAppFlow.from_client_secrets_file(secrets, BLOGGER_SCOPE)
        # installed 앱: localhost redirect — 브라우저 자동 오픈
        try:
            creds = flow.run_local_server(
                port=0,
                prompt="consent",
                access_type="offline",
                open_browser=True,
            )
        except TypeError:
            # 구버전 google-auth-oauthlib
            creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")

    os.makedirs(os.path.dirname(token_file), exist_ok=True)
    with open(token_file, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    _safe_print(f"[Blogger API] 토큰 저장: {token_file}")
    return creds


def get_blogger_service(interactive: bool = True):
    _ensure_google_libs()
    from googleapiclient.discovery import build

    creds = get_blogger_credentials(interactive=interactive)
    return build("blogger", "v3", credentials=creds, cache_discovery=False)


def resolve_blog_id(service=None, blog_id: str = "") -> str:
    bid = (blog_id or settings.BLOGGER_BLOG_ID or os.getenv("BLOGGER_BLOG_ID", "")).strip()
    if bid:
        return bid
    if service is None:
        service = get_blogger_service(interactive=True)
    # 사용자 블로그 목록에서 첫 번째
    result = service.blogs().listByUser(userId="self").execute()
    items = result.get("items") or []
    if not items:
        raise RuntimeError("연결된 Blogger 블로그가 없습니다.")
    return items[0]["id"]


def publish_blogger_post(
    title: str,
    html_content: str,
    blog_id: str = "",
    labels: Optional[list] = None,
    is_draft: bool = False,
    interactive_auth: bool = True,
) -> dict:
    """Blogger API로 글 발행. 성공 시 API 응답 dict."""
    service = get_blogger_service(interactive=interactive_auth)
    bid = resolve_blog_id(service, blog_id)
    body = {
        "kind": "blogger#post",
        "blog": {"id": bid},
        "title": title,
        "content": html_content,
    }
    if labels:
        body["labels"] = [str(x) for x in labels if x][:20]

    _safe_print(f"[Blogger API] 발행 시도 blogId={bid} title='{title[:40]}' draft={is_draft}")
    request = service.posts().insert(blogId=bid, body=body, isDraft=is_draft)
    result = request.execute()
    url = result.get("url") or ""
    _safe_print(f"[Blogger API] ✅ 발행 성공: {url or result.get('id')}")
    return {
        "status": "success",
        "posted": True,
        "blog_id": bid,
        "post_id": result.get("id"),
        "url": url,
        "raw": result,
    }


def publish_html(title: str, html: str, is_draft: bool = True, blog_id: str = "") -> dict:
    """nanumlab_auto_poster 호환 래퍼."""
    res = publish_blogger_post(
        title=title,
        html_content=html,
        blog_id=blog_id,
        is_draft=is_draft,
        interactive_auth=True,
    )
    return {
        "id": res.get("post_id"),
        "url": res.get("url"),
        "status": "draft" if is_draft else "live",
        **res,
    }


def publish_from_article(article: dict, blog_id: str = "", interactive_auth: bool = True) -> dict:
    title = (article.get("title") or "").strip() or "제목 없음"
    html = (article.get("html_content") or "").strip()
    if not html:
        content = (article.get("content") or "").strip().replace("\n", "<br>")
        store = article.get("store_link") or ""
        tags = article.get("hashtags") or ""
        html = f"<div><p>{content}</p><p>{store}</p><p>{tags}</p></div>"
    labels = []
    raw_tags = (article.get("hashtags") or "").replace(",", " ")
    for t in raw_tags.split():
        t = t.strip().lstrip("#")
        if t:
            labels.append(t)
    labels = labels[:10]
    try:
        return publish_blogger_post(
            title=title,
            html_content=html,
            blog_id=blog_id,
            labels=labels,
            is_draft=False,
            interactive_auth=interactive_auth,
        )
    except Exception as e:
        _safe_print(f"[Blogger API] 발행 실패: {e}")
        return {"status": "failed", "posted": False, "message": str(e)}
