# -*- coding: utf-8 -*-
"""발행 후 구글·네이버 수집 가속 (티스토리 기준).

1회 설정: `.agents/workflows/search_index_tistory.md`
  - 구글 서치콘솔 플러그인 + sitemap.xml / rss
  - 네이버 서치어드바이저 HTML 태그 + RSS/사이트맵

글 발행 직후:
  - Google: sitemap ping (+ Indexing API 있으면 URL 통지)
  - Naver: 웹마스터 submit/url (NAVER_WEBMASTER_KEY)
"""
from __future__ import annotations

import os
import urllib.parse
from typing import Any, Dict, List, Optional

from app.content.cross_platform_seo import tistory_base_url


def _on() -> bool:
    return (os.getenv("SEARCH_INDEX_AFTER_PUBLISH") or "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )


def _print(msg: str) -> None:
    try:
        print(msg, flush=True)
    except Exception:
        pass


def _http_get(url: str, timeout: float = 12.0, headers: Optional[dict] = None) -> tuple[int, str]:
    try:
        import requests

        r = requests.get(url, timeout=timeout, headers=headers or {}, allow_redirects=True)
        return int(r.status_code), (r.text or "")[:200]
    except Exception as e:
        return 0, str(e)[:200]


def ping_google_sitemap(sitemap_url: str) -> Dict[str, Any]:
    sm = (sitemap_url or "").strip()
    if not sm:
        return {"ok": False, "error": "sitemap 없음"}
    ping = "https://www.google.com/ping?sitemap=" + urllib.parse.quote(sm, safe="")
    code, body = _http_get(ping)
    ok = 200 <= code < 400
    _print(f"[색인] Google sitemap ping {code} {sm}")
    return {"ok": ok, "status": code, "url": ping, "detail": body}


def ping_naver_url(page_url: str, site_url: str = "") -> Dict[str, Any]:
    """네이버 서치어드바이저 URL 수집 요청. 키 없으면 안내만."""
    page = (page_url or "").strip()
    site = (site_url or "").strip().rstrip("/")
    key = (os.getenv("NAVER_WEBMASTER_KEY") or os.getenv("NAVER_SEARCHADVISOR_KEY") or "").strip()
    if not page:
        return {"ok": False, "error": "page url 없음"}
    if not key or key.startswith("your_"):
        _print(
            "[색인] 네이버 서치어드바이저 키 없음 — "
            "searchadvisor.naver.com → 요청 → 웹 페이지 수집을 수동하거나 "
            "NAVER_WEBMASTER_KEY 를 .env에 넣으세요."
        )
        return {"ok": False, "need_key": True, "page": page}
    # OpenAPI (사이트 인증키)
    qs = urllib.parse.urlencode({"url": page})
    endpoints = [
        f"https://apis.naver.com/webmaster/submit/url?{qs}",
        f"https://openapi.naver.com/webmaster/submit/url.json?{qs}",
    ]
    headers = {"Authorization": key, "X-Naver-Client-Id": os.getenv("NAVER_CLIENT_ID") or ""}
    last: Dict[str, Any] = {"ok": False}
    for ep in endpoints:
        code, body = _http_get(ep, headers=headers)
        last = {"ok": 200 <= code < 400, "status": code, "endpoint": ep, "detail": body, "site": site}
        if last["ok"]:
            _print(f"[색인] Naver URL 수집 OK {code} {page[:80]}")
            return last
    _print(f"[색인] Naver URL 수집 실패 {last.get('status')} {page[:80]}")
    return last


def ping_google_indexing_api(page_url: str) -> Dict[str, Any]:
    """Indexing API (자격 있으면). 실패해도 본흐름 중단 안 함."""
    if (os.getenv("GOOGLE_INDEXING") or "0").strip() not in ("1", "true", "yes", "on"):
        return {"ok": False, "skipped": True}
    page = (page_url or "").strip()
    if not page:
        return {"ok": False, "error": "url 없음"}
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds_path = (
            os.getenv("GOOGLE_INDEXING_CREDENTIALS")
            or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
            or ""
        ).strip()
        if not creds_path or not os.path.isfile(creds_path):
            return {"ok": False, "error": "indexing credentials 없음"}
        scopes = ["https://www.googleapis.com/auth/indexing"]
        creds = service_account.Credentials.from_service_account_file(creds_path, scopes=scopes)
        svc = build("indexing", "v3", credentials=creds, cache_discovery=False)
        body = {"url": page, "type": "URL_UPDATED"}
        res = svc.urlNotifications().publish(body=body).execute()
        _print(f"[색인] Google Indexing API OK {page[:80]}")
        return {"ok": True, "raw": res}
    except Exception as e:
        _print(f"[색인] Google Indexing API 스킵: {e}")
        return {"ok": False, "error": str(e)[:200]}


def tistory_index_targets(post_url: str = "", blog_name: str = "") -> Dict[str, str]:
    base = tistory_base_url(blog_name)
    post = (post_url or "").strip()
    if post and "tistory.com" in post and "/manage" not in post:
        page = post.split("?")[0]
    else:
        page = base
    return {
        "base": base,
        "page": page,
        "sitemap": f"{base}/sitemap.xml" if base else "",
        "rss": f"{base}/rss" if base else "",
    }


def ping_after_publish(platform: str, title: str = "", result: Optional[dict] = None) -> Dict[str, Any]:
    """발행 성공 직후 호출. 티스토리 우선, 실패해도 발행 결과는 유지."""
    if not _on():
        return {"ok": False, "skipped": True}
    plat = (platform or "").upper()
    res = result or {}
    post_url = str(
        res.get("url")
        or res.get("post_url")
        or (res.get("blogger") or {}).get("url")
        or ""
    ).strip()
    applied: List[str] = []
    out: Dict[str, Any] = {"platform": plat, "title": (title or "")[:80], "pings": []}

    if "TIST" in plat:
        targets = tistory_index_targets(post_url)
        if not targets.get("base"):
            _print("[색인] TISTORY_BLOG_NAME / TISTORY_BLOG_URL 없음 — sitemap ping 스킵")
            out["ok"] = False
            out["error"] = "tistory base url 없음"
            return out
        if targets["sitemap"]:
            g = ping_google_sitemap(targets["sitemap"])
            out["pings"].append(g)
            if g.get("ok"):
                applied.append("google:sitemap")
        if targets["rss"]:
            g2 = ping_google_sitemap(targets["rss"])
            out["pings"].append(g2)
            if g2.get("ok"):
                applied.append("google:rss")
        page = targets.get("page") or targets["base"]
        n = ping_naver_url(page, targets["base"])
        out["pings"].append(n)
        if n.get("ok"):
            applied.append("naver:url")
        elif n.get("need_key"):
            applied.append("naver:manual_hint")
        gi = ping_google_indexing_api(page)
        out["pings"].append(gi)
        if gi.get("ok"):
            applied.append("google:indexing_api")
        _print(
            f"[색인] 티스토리 수집 요청 완료 applied={applied} "
            f"sitemap={targets['sitemap']} rss={targets['rss']}"
        )
        out["ok"] = bool(applied)
        out["applied"] = applied
        out["targets"] = targets
        return out

    if "BLOG" in plat and post_url:
        gi = ping_google_indexing_api(post_url)
        out["pings"].append(gi)
        if gi.get("ok"):
            applied.append("google:indexing_api")
        out["ok"] = bool(applied)
        out["applied"] = applied
        return out

    out["ok"] = True
    out["applied"] = ["skip_non_tistory"]
    return out
