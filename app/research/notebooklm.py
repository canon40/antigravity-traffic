# -*- coding: utf-8 -*-
"""NotebookLM 클리퍼 허브 — AI놀자 웹클리퍼 워크플로를 AUTO BLOG에 연결.

  python -m app.research.notebooklm serve     # 확장 프로그램 수신 :8791
  python -m app.research.notebooklm open
  python -m app.research.notebooklm push
  python -m app.research.notebooklm install-ext
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.paths import PROJECT_ROOT

ROOT = Path(PROJECT_ROOT)
CLIP_PATH = ROOT / "data" / "notebooklm" / "clips.json"
EXT_DIR = ROOT / "extensions" / "ainolja_nlm_clipper"
NLM_HOME = "https://notebooklm.google.com/"
PORT = int(os.getenv("NOTEBOOKLM_CLIP_PORT") or "8791")


def _print(msg: str) -> None:
    print(f"[NotebookLM] {msg}", flush=True)


def load_clips() -> Dict[str, Any]:
    if CLIP_PATH.is_file():
        try:
            return json.loads(CLIP_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"urls": [], "notes": [], "updated": ""}


def save_clips(data: Dict[str, Any]) -> None:
    CLIP_PATH.parent.mkdir(parents=True, exist_ok=True)
    data["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
    CLIP_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def merge_clips(incoming: Dict[str, Any]) -> Dict[str, Any]:
    cur = load_clips()
    urls = list(cur.get("urls") or [])
    for u in incoming.get("urls") or []:
        u = str(u).strip()
        if u and u not in urls:
            urls.append(u)
    notes = list(cur.get("notes") or [])
    notes.extend(incoming.get("notes") or [])
    cur["urls"] = urls
    cur["notes"] = notes[-40:]
    save_clips(cur)
    return cur


def research_context(limit_notes: int = 3, limit_urls: int = 12) -> str:
    """원고 프롬프트에 넣을 클리퍼 리서치 블록."""
    data = load_clips()
    parts: List[str] = []
    urls = list(data.get("urls") or [])[:limit_urls]
    if urls:
        parts.append("NotebookLM/클리퍼 수집 유튜브:\n" + "\n".join(f"- {u}" for u in urls))
    for n in list(data.get("notes") or [])[-limit_notes:]:
        title = (n.get("title") or n.get("url") or "웹본문")[:80]
        body = (n.get("text") or "").strip()[:900]
        if body:
            parts.append(f"[{title}]\n{body}")
    return "\n\n".join(parts).strip()


def notebook_url() -> str:
    return (os.getenv("NOTEBOOKLM_URL") or NLM_HOME).strip() or NLM_HOME


def open_notebooklm(*, with_clips: bool = True) -> str:
    url = notebook_url()
    if with_clips:
        data = load_clips()
        blob = "\n".join(data.get("urls") or [])
        if blob:
            try:
                import pyperclip

                pyperclip.copy(blob)
                _print(f"유튜브 {len(data.get('urls') or [])}개 클립보드 복사 → NotebookLM 소스에 붙여넣기")
            except Exception:
                pass
    webbrowser.open(url)
    return url


def _chrome_exe() -> str:
    for p in (
        os.getenv("CHROME_PATH") or "",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        str(Path.home() / r"AppData\Local\Google\Chrome\Application\chrome.exe"),
    ):
        if p and Path(p).is_file():
            return p
    return ""


def install_extension() -> Dict[str, Any]:
    """언팩 확장 로드용 Chrome 프로필을 연다. 크롬 웹스토어 AI놀자도 함께 연다."""
    chrome = _chrome_exe()
    profile = ROOT / "chrome_user_profile_notebooklm"
    profile.mkdir(parents=True, exist_ok=True)
    store = "https://chromewebstore.google.com/search/AI%EB%86%80%EC%9E%90"
    if chrome:
        subprocess.Popen(
            [
                chrome,
                f"--user-data-dir={profile}",
                f"--load-extension={EXT_DIR}",
                "chrome://extensions/",
                store,
                NLM_HOME,
            ]
        )
    else:
        webbrowser.open("chrome://extensions/")
        webbrowser.open(store)
        webbrowser.open(NLM_HOME)
    return {
        "ok": True,
        "extension": str(EXT_DIR),
        "profile": str(profile),
        "store": store,
        "hint": "개발자 모드 ON → 압축해제된 확장 프로그램을 로드 (이미 --load-extension 시도)",
    }


def push_sources_playwright(urls: Optional[List[str]] = None) -> Dict[str, Any]:
    """로그인된 Chrome에서 NotebookLM에 웹/유튜브 URL을 소스 추가 시도."""
    urls = [u for u in (urls or load_clips().get("urls") or []) if str(u).startswith("http")]
    if not urls:
        return {"ok": False, "error": "수집된 URL 없음"}
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        open_notebooklm(with_clips=True)
        return {"ok": False, "error": f"playwright 없음: {e}", "opened": True}

    added = 0
    errors: List[str] = []
    profile = ROOT / "chrome_user_profile_notebooklm"
    profile.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            str(profile),
            headless=False,
            channel="chrome",
            args=["--disable-blink-features=AutomationControlled"],
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(notebook_url(), wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2500)
        for u in urls[:20]:
            try:
                for label in ("소스 추가", "Add source", "Add", "추가"):
                    loc = page.get_by_role("button", name=label)
                    if loc.count():
                        loc.first.click(timeout=4000)
                        break
                page.wait_for_timeout(800)
                for label in ("웹사이트", "Website", "YouTube", "유튜브"):
                    loc = page.get_by_text(label, exact=False)
                    if loc.count():
                        loc.first.click(timeout=3000)
                        break
                page.wait_for_timeout(500)
                box = page.locator("input[type='url'], input[type='text'], textarea").last
                box.fill(u, timeout=5000)
                for label in ("삽입", "Insert", "추가", "Add", "가져오기"):
                    btn = page.get_by_role("button", name=label)
                    if btn.count():
                        btn.first.click(timeout=4000)
                        break
                else:
                    page.keyboard.press("Enter")
                added += 1
                page.wait_for_timeout(1200)
            except Exception as e:
                errors.append(f"{u}: {e}")
        ctx.close()
    return {"ok": added > 0, "added": added, "errors": errors[:8], "total": len(urls)}


class _ClipHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/clips"):
            body = json.dumps(load_clips(), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/context"):
            body = research_context().encode("utf-8")
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write(b"AUTO BLOG NotebookLM clip server")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            payload = {}
        data = merge_clips(payload if isinstance(payload, dict) else {})
        body = json.dumps({"ok": True, "urls": len(data.get("urls") or []), "notes": len(data.get("notes") or [])}, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self._cors()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(body)


def serve(port: int = PORT) -> None:
    httpd = ThreadingHTTPServer(("127.0.0.1", port), _ClipHandler)
    _print(f"클리퍼 수신 http://127.0.0.1:{port}/clips")
    httpd.serve_forever()


def main(argv: Optional[List[str]] = None) -> int:
    args = list(argv or sys.argv[1:])
    cmd = (args[0] if args else "status").strip().lower()
    if cmd == "serve":
        serve()
        return 0
    if cmd == "open":
        print(open_notebooklm(with_clips=True))
        return 0
    if cmd in ("install-ext", "install"):
        print(json.dumps(install_extension(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "push":
        print(json.dumps(push_sources_playwright(), ensure_ascii=False, indent=2))
        return 0
    if cmd == "context":
        print(research_context())
        return 0
    data = load_clips()
    print(json.dumps({"urls": len(data.get("urls") or []), "notes": len(data.get("notes") or []), "path": str(CLIP_PATH)}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
