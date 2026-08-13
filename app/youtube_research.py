# -*- coding: utf-8 -*-
"""YouTube Data API v3 검색 — SEO/키워드 리서치용 CLI.

영상(5JRnjvg71Qg) 흐름을 AUTO BLOG에 이식.
키: YOUTUBE_DATA_API_KEY 또는 GOOGLE_API_KEY / GEMINI_API_KEY
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

from app.paths import PROJECT_ROOT

load_dotenv(PROJECT_ROOT / ".env", override=True)

OUT_DIR = PROJECT_ROOT / "data" / "youtube_research"


def _api_key() -> str:
    for k in ("YOUTUBE_DATA_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
        v = (os.getenv(k) or "").strip()
        if v and not v.startswith("your_"):
            return v
    return ""


def _get(path: str, params: dict[str, Any]) -> dict[str, Any]:
    key = _api_key()
    if not key:
        raise RuntimeError("YOUTUBE_DATA_API_KEY / GOOGLE_API_KEY 없음 — YouTube Data API v3 키 필요")
    url = f"https://www.googleapis.com/youtube/v3/{path}"
    r = requests.get(url, params={**params, "key": key}, timeout=45)
    data = r.json() if r.content else {}
    if r.status_code != 200:
        msg = (data.get("error") or {}).get("message") or r.text[:200]
        hint = ""
        if r.status_code in (401, 403) and "OAuth2" in msg:
            hint = (
                " → .env에 YouTube Data API v3용 일반 API 키(AIza…)를 "
                "YOUTUBE_DATA_API_KEY로 넣으세요. (Gemini Express AQ. 키는 불가)"
            )
        raise RuntimeError(f"YouTube API {r.status_code}: {msg}{hint}")
    return data


def _parse_duration(iso: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def search_videos(
    query: str,
    *,
    max_results: int = 20,
    form: str = "any",
    days: int | None = None,
    min_perf: float = 0.0,
) -> list[dict[str, Any]]:
    params: dict[str, Any] = {
        "part": "snippet",
        "type": "video",
        "q": query,
        "maxResults": max(1, min(int(max_results), 50)),
        "order": "relevance",
        "regionCode": "KR",
        "relevanceLanguage": "ko",
    }
    if days and days > 0:
        published = datetime.now(timezone.utc) - timedelta(days=days)
        params["publishedAfter"] = published.isoformat().replace("+00:00", "Z")

    s = _get("search", params)
    ids = [i.get("id", {}).get("videoId") for i in (s.get("items") or [])]
    ids = [x for x in ids if x]
    if not ids:
        return []

    v = _get("videos", {"part": "snippet,contentDetails,statistics", "id": ",".join(ids)})
    channel_ids = list({it["snippet"]["channelId"] for it in (v.get("items") or [])})
    ch = _get("channels", {"part": "statistics", "id": ",".join(channel_ids)}) if channel_ids else {"items": []}
    sub_map = {
        c["id"]: int((c.get("statistics") or {}).get("subscriberCount") or 0)
        for c in (ch.get("items") or [])
    }

    rows: list[dict[str, Any]] = []
    for item in v.get("items") or []:
        sn = item.get("snippet") or {}
        st = item.get("statistics") or {}
        sec = _parse_duration((item.get("contentDetails") or {}).get("duration") or "")
        views = int(st.get("viewCount") or 0)
        subs = sub_map.get(sn.get("channelId") or "", 0)
        perf = (views / subs) if subs > 0 else (99.0 if views else 0.0)
        if form == "short" and sec > 60:
            continue
        if form == "long" and sec <= 60:
            continue
        if min_perf and perf < min_perf:
            continue
        rows.append(
            {
                "id": item.get("id"),
                "title": sn.get("title") or "",
                "description": (sn.get("description") or "")[:500],
                "channel": sn.get("channelTitle") or "",
                "tags": (sn.get("tags") or [])[:15],
                "views": views,
                "subs": subs,
                "perf": round(perf, 3),
                "sec": sec,
                "published": (sn.get("publishedAt") or "")[:10],
                "url": f"https://www.youtube.com/watch?v={item.get('id')}",
            }
        )
    rows.sort(key=lambda x: x["perf"], reverse=True)
    return rows


def save_results(query: str, rows: list[dict[str, Any]]) -> dict[str, str]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = re.sub(r"[^\w가-힣-]+", "_", query)[:40] or "q"
    json_path = OUT_DIR / f"{stamp}_{safe}.json"
    csv_path = OUT_DIR / f"{stamp}_{safe}.csv"
    json_path.write_text(json.dumps({"query": query, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(
            f,
            fieldnames=["title", "channel", "views", "subs", "perf", "sec", "published", "url", "tags"],
        )
        w.writeheader()
        for r in rows:
            w.writerow({**r, "tags": ", ".join(r.get("tags") or [])})
    return {"json": str(json_path), "csv": str(csv_path)}


def keyword_hints(rows: list[dict[str, Any]], limit: int = 25) -> list[str]:
    bag: dict[str, int] = {}
    for r in rows:
        for t in r.get("tags") or []:
            t = str(t).strip()
            if len(t) < 2:
                continue
            bag[t] = bag.get(t, 0) + 1
        for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", r.get("title") or ""):
            bag[w] = bag.get(w, 0) + 1
    return [k for k, _ in sorted(bag.items(), key=lambda x: -x[1])[:limit]]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="YouTube research for AUTO BLOG")
    p.add_argument("query", nargs="?", default="")
    p.add_argument("--max", type=int, default=20)
    p.add_argument("--form", choices=["any", "short", "long"], default="any")
    p.add_argument("--days", type=int, default=0)
    p.add_argument("--min-perf", type=float, default=0.0)
    p.add_argument("--html", action="store_true", help="브라우저 HTML 도구 열기")
    args = p.parse_args(argv)

    if args.html or not args.query:
        html = PROJECT_ROOT / "tools" / "youtube_search.html"
        if html.is_file():
            import webbrowser

            webbrowser.open(html.resolve().as_uri())
            print(f"opened {html}")
            if not args.query:
                return 0
        elif not args.query:
            print("tools/youtube_search.html 없음")
            return 1

    rows = search_videos(
        args.query,
        max_results=args.max,
        form=args.form,
        days=args.days or None,
        min_perf=args.min_perf,
    )
    paths = save_results(args.query, rows)
    hints = keyword_hints(rows)
    print(json.dumps({"count": len(rows), "paths": paths, "keyword_hints": hints, "top": rows[:5]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        raise SystemExit(2)
