import csv
import json
import os
import re
from datetime import datetime
from urllib.parse import quote

import requests

from app_resources import get_storage_dir
from hub_runtime import is_cloud_hub, is_cron_mode, uses_ephemeral_disk

HISTORY_HEADERS = ["날짜", "키워드", "스토어명", "순위", "이전순위", "변동", "작업유형", "상세"]

_BUNDLE_DIR = os.path.dirname(os.path.abspath(__file__))
try:
    from hub_paths import resource_root

    _BUNDLE_DIR = str(resource_root())
except Exception:
    pass
_DEFAULT_CONFIG_PATH = os.path.join(_BUNDLE_DIR, "config.defaults.json")

# Android Chrome UA — 모바일 앱·실기기에서 네이버 응답 안정화
MOBILE_UA = (
    "Mozilla/5.0 (Linux; Android 14; SM-S918N) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Mobile Safari/537.36"
)

RANKS_PER_PAGE = 40
NAVER_API_MAX_START = 1000
MAX_SCAN_DEPTH = 10000
NOT_FOUND_RANK = 10001
_OVERVIEW_PATH = os.path.join(_BUNDLE_DIR, "data", "rank_latest_summary.json")

_NAVER_OPENAPI_URL = "https://openapi.naver.com/v1/search/shop.json"
_SHOPPING_SESSION: requests.Session | None = None


def _naver_api_credentials() -> tuple[str | None, str | None]:
    try:
        import config as _hub_config  # noqa: F401 — .env 로드
    except Exception:
        pass
    cid = (
        os.environ.get("NAVER_CLIENT_ID", "").strip()
        or os.environ.get("NAVER_SEARCH_CLIENT_ID", "").strip()
    )
    secret = (
        os.environ.get("NAVER_CLIENT_SECRET", "").strip()
        or os.environ.get("NAVER_SEARCH_CLIENT_SECRET", "").strip()
    )
    if cid and secret:
        return cid, secret
    return None, None


def _shopping_session() -> requests.Session:
    global _SHOPPING_SESSION
    if _SHOPPING_SESSION is None:
        _SHOPPING_SESSION = requests.Session()
    return _SHOPPING_SESSION


def _shopping_headers(keyword: str) -> dict[str, str]:
    return {
        "User-Agent": MOBILE_UA,
        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Referer": "https://m.naver.com/",
        "Cache-Control": "no-cache",
    }


def _warmup_shopping_session(session: requests.Session) -> None:
    try:
        session.get("https://m.naver.com/", headers=_shopping_headers(""), timeout=12)
    except Exception:
        pass


def _openapi_product_ids(keyword: str, start: int = 1, display: int = 40) -> tuple[list[str] | None, str | None]:
    cid, secret = _naver_api_credentials()
    if not cid or not secret:
        return None, "no_api"
    params = {
        "query": keyword.strip(),
        "display": min(max(display, 1), 100),
        "start": max(start, 1),
        "sort": "sim",
    }
    headers = {
        "X-Naver-Client-Id": cid,
        "X-Naver-Client-Secret": secret,
        "User-Agent": MOBILE_UA,
    }
    try:
        res = requests.get(_NAVER_OPENAPI_URL, params=params, headers=headers, timeout=20)
        if res.status_code != 200:
            return None, f"api_http_{res.status_code}"
        ids: list[str] = []
        for item in res.json().get("items") or []:
            link = item.get("link") or ""
            match = re.search(r"/products/(\d+)", link)
            if match:
                ids.append(match.group(1))
                continue
            pid = str(item.get("productId") or item.get("product_id") or "").strip()
            if pid.isdigit():
                ids.append(pid)
        return ids, None
    except Exception as exc:
        return None, str(exc)


def _fetch_shopping_html(keyword: str, start: int = 1, logger=None) -> tuple[str | None, str | None]:
    """모바일 쇼핑 HTML. 오류: blocked|timeout|connection|error|empty"""
    import time

    def log(msg: str) -> None:
        if logger:
            logger(msg)

    on_cloud = is_cloud_hub()
    session = _shopping_session()
    url = _shopping_search_url(keyword, start=start)
    headers = _shopping_headers(keyword)
    delays = (0.4, 1.2, 2.5) if on_cloud else (0.2, 0.7)
    last_status = 0

    for attempt, delay in enumerate(delays, 1):
        if attempt == 1:
            _warmup_shopping_session(session)
        try:
            res = session.get(url, headers=headers, timeout=25)
            last_status = res.status_code
            if res.status_code == 200:
                if res.text.strip():
                    return res.text, None
                return None, "empty"
            if res.status_code in (403, 418, 429):
                if attempt < len(delays):
                    log(f"   ⚠️ HTTP {res.status_code} — {delay:.1f}초 후 재시도 ({attempt}/{len(delays)})")
                    time.sleep(delay)
                    continue
                return None, "blocked"
        except requests.exceptions.Timeout:
            if attempt >= len(delays):
                return None, "timeout"
            time.sleep(delay)
        except requests.exceptions.ConnectionError:
            if attempt >= len(delays):
                return None, "connection"
            time.sleep(delay)

    if last_status in (403, 418, 429):
        return None, "blocked"
    return None, "error"


def _fetch_shopping_page_ids(
    keyword: str,
    start: int = 1,
    logger=None,
) -> tuple[list[str], str | None, str]:
    """(상품 ID 목록, 오류코드, 소스) — 오류: blocked|empty|timeout|connection|error"""
    def log(msg: str) -> None:
        if logger:
            logger(msg)

    cid, _secret = _naver_api_credentials()
    if cid:
        ids, api_err = _openapi_product_ids(keyword, start=start)
        if ids is not None:
            return ids, None if ids else "empty", "openapi"
        if api_err and api_err != "no_api":
            log(f"   ⚠️ 네이버 검색 API 실패: {api_err}")

    html, err = _fetch_shopping_html(keyword, start=start, logger=logger)
    if err == "blocked":
        if not cid:
            ids, _api_err = _openapi_product_ids(keyword, start=start)
            if ids is not None:
                if ids:
                    log("   ☁️ 공식 검색 API로 대체 조회")
                return ids, None if ids else "empty", "openapi"
        return [], "blocked", "html"
    if err:
        return [], err, "html"
    ids = _extract_ordered_product_ids(html or "")
    return ids, None if ids else "empty", "html"


def _config_path():
    return os.path.join(get_storage_dir(), "config.json")


def _history_path():
    return os.path.join(get_storage_dir(), "rank_history.csv")


def _shopping_search_url(keyword, start=1):
    """네이버 모바일 쇼핑 검색 URL. start: 결과 시작 번호 (1, 41, 81, ...)"""
    return (
        f"https://m.search.naver.com/search.naver?"
        f"query={quote(keyword.strip())}&where=m_shop&start={start}"
    )


def _extract_ordered_product_ids(html):
    """스마트스토어 상품 ID 우선, 중복 제거 순서 유지."""
    ordered = []
    seen = set()

    def add(pid):
        if pid and pid not in seen:
            seen.add(pid)
            ordered.append(pid)

    # 1. smartstore URL matches (support both / and escaped \u002F)
    for pid in re.findall(r'smartstore\.naver\.com(?:/|\\u002F)[^\s"\'\\/]+(?:/|\\u002F)products(?:/|\\u002F)(\d+)', html):
        add(pid)
    # 2. Generic /products/ or \u002Fproducts\u002F matches
    for pid in re.findall(r'(?:/|\\u002F)products(?:/|\\u002F)(\d+)', html):
        add(pid)
    # 3. JSON channelProductId matches
    for pid in re.findall(r'["\']channelProductId["\']?\s*:\s*["\']?(\d+)["\']?', html):
        add(pid)
    # 4. nv_mid / nvMid fallback
    for pid in re.findall(r'[?&]nv_mid=(\d+)', html):
        add(pid)
    for pid in re.findall(r'nvMid["\']?\s*:\s*["\']?(\d+)', html):
        add(pid)
    return ordered



def test_naver_connection():
    """네이버 모바일 검색 연결 테스트."""
    try:
        ids, err, _source = _fetch_shopping_page_ids("퍼마코트")
        if err == "blocked":
            cid, _ = _naver_api_credentials()
            if cid:
                return False, "HTTP 403 — NAVER_CLIENT_ID가 설정되어 있으나 API 조회도 실패했습니다."
            return (
                False,
                "HTTP 403 — 클라우드 IP 차단. Cloudtype에 NAVER_CLIENT_ID·NAVER_CLIENT_SECRET 설정 또는 PC 로컬 허브 사용",
            )
        if err and err not in ("empty",):
            return False, f"조회 실패 ({err})"
        if not ids:
            return False, "검색 페이지는 열렸으나 상품 목록을 파싱하지 못했습니다."
        return True, f"연결 정상 (샘플 상품 {len(ids)}건 인식)"
    except Exception as e:
        return False, str(e)


def _load_defaults_config():
    for path in (
        _DEFAULT_CONFIG_PATH,
        os.path.join(os.getcwd(), "config.defaults.json"),
    ):
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
    return None


def load_config():
    defaults = _load_defaults_config()
    path = _config_path()
    user = None
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                user = json.load(f)
        except (json.JSONDecodeError, OSError):
            user = None

    if user and defaults:
        cfg = {**defaults, **user}
        for key in ("keywords", "products", "product_urls", "blog_urls", "priority_keywords"):
            if not cfg.get(key):
                cfg[key] = defaults.get(key) or []
        return cfg
    if user:
        if user.get("keywords"):
            return user
        if defaults:
            return {**defaults, **user, "keywords": defaults.get("keywords") or []}
        return user
    if defaults:
        return defaults
    return {
        "store_name": "나눔랩",
        "track_interval_minutes": 60,
        "priority_track_limit": 10,
        "keywords": [],
        "product_urls": [],
        "blog_urls": [],
    }


def save_config(config):
    path = _config_path()
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    except OSError:
        if not uses_ephemeral_disk():
            raise


def ensure_history_file():
    path = _history_path()
    if os.path.exists(path):
        return
    parent = os.path.dirname(path)
    if parent:
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError:
            if not uses_ephemeral_disk():
                raise
            return
    try:
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(HISTORY_HEADERS)
    except OSError:
        if not uses_ephemeral_disk():
            raise


def get_history(limit=None):
    try:
        from rank_persistence import fetch_history

        rows = fetch_history(limit=limit)
        if rows:
            return rows
    except Exception:
        pass
    ensure_history_file()
    rows = []
    try:
        with open(_history_path(), "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append(row)
    except Exception:
        pass
    if limit:
        return rows[-limit:]
    return rows


def get_last_rank(keyword, store_name):
    for row in reversed(get_history()):
        if row.get("키워드") == keyword and row.get("스토어명") == store_name:
            try:
                return int(row.get("순위", 100))
            except (TypeError, ValueError):
                return 100
    return None


def normalize_rank(rank):
    if rank is None or rank == "" or rank == "-":
        return None
    try:
        value = int(rank)
    except (TypeError, ValueError):
        return None
    if value >= NOT_FOUND_RANK or value == 999:
        return None
    if value < 1:
        return None
    return value


def is_not_found_rank(rank) -> bool:
    if rank is None:
        return True
    try:
        value = int(rank)
    except (TypeError, ValueError):
        return True
    return value >= NOT_FOUND_RANK or value == 999


def is_ranked(rank, threshold: int = 100) -> bool:
    real = normalize_rank(rank)
    return real is not None and real <= int(threshold or 100)


def format_rank_label(rank, threshold: int = 100, scan_depth: int | None = None) -> str:
    real = normalize_rank(rank)
    depth = int(scan_depth or NAVER_API_MAX_START)
    if real is None:
        if scan_depth and depth > NAVER_API_MAX_START:
            return f"{depth}위까지 탐색·미노출"
        return f"{depth}위까지 탐색·미노출 (API 한계)" if depth >= NAVER_API_MAX_START else "미노출"
    if 1 <= real <= int(threshold or 100):
        return f"{real}위"
    return f"{real}위 (100위 밖)"


def api_scan_max_pages(config=None) -> int:
    config = config or {}
    return max(1, int(config.get("rank_scan_max_pages") or config.get("serverless_max_pages") or 25))


def rank_scan_max_pages(config=None) -> int:
    return api_scan_max_pages(config)


def deep_scan_max_pages(config=None) -> int:
    config = config or {}
    return max(api_scan_max_pages(config), int(config.get("deep_scan_max_pages") or 250))


def rank_depth_limit(max_pages, config=None, *, api_only: bool = False) -> int:
    pages = int(max_pages or 0) or api_scan_max_pages(config if isinstance(config, dict) else {})
    cap = NAVER_API_MAX_START if api_only else MAX_SCAN_DEPTH
    return min(max(pages, 1) * RANKS_PER_PAGE, cap)


def rank_scan_limits(config=None) -> dict:
    config = config or {}
    on_cloud = is_cloud_hub()
    deep_on = bool(config.get("deep_scan_enabled", True)) and not on_cloud
    api_depth = NAVER_API_MAX_START
    return {
        "api_max_rank": api_depth,
        "deep_max_rank": MAX_SCAN_DEPTH,
        "api_depth": api_depth,
        "on_cloud": on_cloud,
        "deep_available": deep_on,
    }


def auto_deep_after_api(config=None, *, unlimited: bool = False) -> bool:
    config = config or {}
    if not config.get("auto_deep_after_api", True):
        return False
    if unlimited:
        return True
    return not is_cloud_hub() and bool(config.get("deep_scan_enabled", True))


def _keyword_entries(config) -> list[dict]:
    store = (config or {}).get("store_name") or "나눔랩"
    seen: set[str] = set()
    out: list[dict] = []
    for src in list((config or {}).get("priority_keywords") or []) + list((config or {}).get("keywords") or []):
        if isinstance(src, str):
            kw, pid, st = src.strip(), "", store
        else:
            kw = str(src.get("keyword") or "").strip()
            pid = str(src.get("product_id") or "").strip()
            st = src.get("store_name") or store
        if not kw or kw in seen:
            continue
        seen.add(kw)
        out.append({"keyword": kw, "store_name": st, "product_id": pid})
    return out


def _product_name_for(config, product_id) -> str:
    pid = str(product_id or "").strip()
    for product in (config or {}).get("products") or []:
        if str(product.get("id") or "") == pid:
            return product.get("name") or pid
    return pid


def get_keyword_rank_summary(config=None) -> list[dict]:
    config = config or load_config()
    threshold = int(config.get("traffic_rank_threshold") or 100)
    items = []
    for entry in _keyword_entries(config):
        last = get_last_rank(entry["keyword"], entry["store_name"])
        ranked = is_ranked(last, threshold)
        real = normalize_rank(last)
        if real is None:
            bucket, label = "unranked", "미진입"
        elif ranked:
            bucket, label = "ranked", f"{real}위"
        else:
            bucket, label = "unranked", f"{real}위 (100위 밖)"
        items.append({
            "keyword": entry["keyword"],
            "store_name": entry["store_name"],
            "product_id": entry.get("product_id"),
            "product_name": _product_name_for(config, entry.get("product_id")),
            "last_rank": last,
            "bucket": bucket,
            "status_label": label,
        })
    return items


def split_keywords_by_rank(config=None) -> tuple[list[dict], list[dict]]:
    """미진입(boost) / 100위 이내(maintain) 키워드 분리."""
    config = config or load_config()
    summary = get_keyword_rank_summary(config)
    unranked = [s for s in summary if s.get("bucket") != "ranked"]
    ranked = [s for s in summary if s.get("bucket") == "ranked"]
    return unranked, ranked


def _product_url_for(config, product_id) -> str:
    pid = str(product_id or "").strip()
    if not pid:
        return ""
    for product in (config or {}).get("products") or []:
        if not isinstance(product, dict):
            continue
        if str(product.get("id") or "").strip() == pid:
            return str(product.get("url") or "").strip()
    for row in (config or {}).get("product_listings") or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("id") or row.get("product_id") or "").strip() == pid:
            url = str(row.get("url") or "").strip()
            if url:
                return url
    for item in (config or {}).get("priority_keywords") or []:
        if isinstance(item, dict) and str(item.get("product_id") or "").strip() == pid:
            url = str(item.get("url") or "").strip()
            if url:
                return url
    return ""


def focus_pool(config=None, summary=None) -> list[dict]:
    """``config["focus_keywords"]`` 순서대로 정렬된 키워드 요약.

    목표 순위 근처의 키워드를 집중 공략할 때 쓴다. 미진입 키워드를 새로 띄우는
    것보다 이미 상위인 키워드를 몇 계단 올리는 편이 훨씬 값싸다.
    """
    config = config or {}
    names = [str(k).strip() for k in (config.get("focus_keywords") or []) if str(k).strip()]
    if not names:
        return []
    summary = summary if summary is not None else get_keyword_rank_summary(config)
    by_keyword = {str(s.get("keyword") or "").strip(): s for s in summary}
    return [by_keyword[name] for name in names if name in by_keyword]


def pick_traffic_target(config=None, state=None) -> dict:
    """집중 공략 목록 우선, 다음 미진입, 마지막이 순위 유지. referer는 쇼핑 검색."""
    config = config or load_config()
    state = state or {}
    summary = get_keyword_rank_summary(config)
    unranked = [s for s in summary if s.get("bucket") != "ranked"]
    ranked = [s for s in summary if s.get("bucket") == "ranked"]
    focus = focus_pool(config, summary)
    if focus:
        pool, mode = focus, "focus"
    else:
        pool = unranked or ranked
        mode = "boost" if unranked else "maintain"
    n = len(pool)
    idx = int(state.get("traffic_target_index") or 0) % n if n else 0
    item = pool[idx] if n else {}
    url = _product_url_for(config, item.get("product_id"))
    if not url:
        for product in config.get("products") or []:
            if isinstance(product, dict) and (product.get("url") or "").strip():
                url = str(product.get("url")).strip()
                break
    if not url:
        store = str(config.get("store_name") or "nanumlab").replace(" ", "")
        url = f"https://smartstore.naver.com/{store}"
    keyword = str(item.get("keyword") or "").strip()
    referer = _shopping_search_url(keyword) if keyword else "https://m.naver.com/"
    return {
        "url": url,
        "keyword": keyword,
        "product_name": item.get("product_name") or _product_name_for(config, item.get("product_id")),
        "product_id": item.get("product_id"),
        "mode": mode,
        "referer_url": referer,
        "unranked_count": len(unranked),
        "ranked_count": len(ranked),
        "focus_count": len(focus),
        "next_index": (idx + 1) % n if n else 0,
    }


def build_rank_overview(results: list[dict] | None, *, threshold: int = 100) -> dict:
    rows = results or []
    total = len(rows)
    ranked_top100 = ranked_top50 = ranked_top10 = outside = not_found = api_errors = 0
    top100_keywords = []
    work_queue = []
    scan_depth = NAVER_API_MAX_START
    for row in rows:
        scan_depth = max(scan_depth, int(row.get("scan_depth") or NAVER_API_MAX_START))
        status = row.get("status") or ""
        real = normalize_rank(row.get("rank"))
        if status in ("error", "timeout", "connection", "api_error"):
            api_errors += 1
        if real is None:
            not_found += 1
            work_queue.append({**row, "bucket": "boost"})
            continue
        if real <= 10:
            ranked_top10 += 1
        if real <= 50:
            ranked_top50 += 1
        if real <= threshold:
            ranked_top100 += 1
            top100_keywords.append({
                "keyword": row.get("keyword"),
                "rank": real,
                "product_name": row.get("product_name"),
                "product_id": row.get("product_id"),
            })
        else:
            outside += 1
            work_queue.append({**row, "bucket": "boost"})
    unranked = total - ranked_top100
    return {
        "total": total,
        "scanned": total,
        "ranked_top100": ranked_top100,
        "ranked_top50": ranked_top50,
        "ranked_top10": ranked_top10,
        "outside_top100": outside,
        "not_found": not_found,
        "api_errors": api_errors,
        "unranked": unranked,
        "progress_pct": round(100 * ranked_top100 / total, 1) if total else 0,
        "threshold": threshold,
        "scan_depth": scan_depth,
        "scanned_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "top100_keywords": sorted(top100_keywords, key=lambda x: x["rank"] or 9999),
        "work_queue": work_queue,
    }


def save_rank_overview(results: list[dict], report_paths: dict | None = None) -> dict:
    overview = build_rank_overview(results)
    if report_paths:
        overview["report_csv"] = str(report_paths.get("csv") or "")
        overview["report_txt"] = str(report_paths.get("txt") or "")
    parent = os.path.dirname(_OVERVIEW_PATH)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(_OVERVIEW_PATH, "w", encoding="utf-8") as f:
        json.dump(overview, f, ensure_ascii=False, indent=2)
    return overview


def load_rank_overview() -> dict:
    if not os.path.isfile(_OVERVIEW_PATH):
        return {}
    try:
        with open(_OVERVIEW_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def build_workflow_status(config=None, hub_state=None, kw_summary=None, rank_overview=None) -> dict:
    config = config or load_config()
    limits = rank_scan_limits(config)
    summary = kw_summary if kw_summary is not None else get_keyword_rank_summary(config)
    overview = rank_overview if rank_overview is not None else load_rank_overview()
    ranked = sum(1 for s in summary if s.get("bucket") == "ranked")
    unranked = max(0, len(summary) - ranked)
    scanned = bool(overview.get("scanned_at"))
    steps = [
        {
            "title": "순위 조회",
            "detail": f"네이버 API 최대 {limits['api_max_rank']}위",
            "status": "done" if scanned else "idle",
        },
        {
            "title": "분류",
            "detail": f"진입 {ranked} · 미진입 {unranked}",
            "status": "done" if summary else "idle",
        },
        {
            "title": "미진입 boost",
            "detail": "24h 트래픽·SEO 집중" if unranked else "대상 없음",
            "status": "active" if unranked else "done",
        },
        {
            "title": "진입 maintain",
            "detail": f"{ranked}개 키워드 유지" if ranked else "아직 진입 키워드 없음",
            "status": "active" if ranked else "idle",
        },
    ]
    hint = ""
    if unranked:
        hint = f"미진입 {unranked}개 — 로컬은 run_rank_boost.bat, 클라우드는 24h 트래픽"
    return {
        "steps": steps,
        "scan_depth": overview.get("scan_depth") or limits["api_max_rank"],
        "boost_hint": hint,
        "rank_limits": limits,
    }


def append_history(keyword, store_name, rank, prev_rank, task_type, detail):
    if prev_rank is None:
        change = "-"
    elif rank is None:
        change = "-"
    elif rank < prev_rank:
        change = f"+{prev_rank - rank}"
    elif rank > prev_rank:
        change = f"-{rank - prev_rank}"
    else:
        change = "0"

    row = {
        "날짜": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "키워드": keyword,
        "스토어명": store_name,
        "순위": rank,
        "이전순위": prev_rank if prev_rank is not None else "-",
        "변동": change,
        "작업유형": task_type,
        "상세": detail,
    }
    try:
        from rank_persistence import append_history_row

        append_history_row(row)
        return
    except Exception:
        pass
    ensure_history_file()
    try:
        with open(_history_path(), "a", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([row[h] for h in HISTORY_HEADERS])
    except OSError:
        if not uses_ephemeral_disk():
            raise


def get_all_product_rankings(keyword, product_map, logger=None, max_pages=13):
    """
    여러 페이지를 순회하며 product_map에 등록된 모든 상품의 노출 순위를 반환.
    product_map: { "상품ID": "상품명", ... }
    max_pages: 탐색할 최대 페이지 수 (기본 13 ≒ 520위)
    """
    import time

    def log(msg):
        if logger:
            logger(msg)

    keyword = keyword.strip()
    if not keyword:
        return [], "키워드를 입력하세요."
    if not product_map:
        return [], "등록 상품 DB가 비어 있습니다. 앱을 재설치하거나 products.json을 확인하세요."

    remaining = set(product_map.keys())  # 아직 못 찾은 상품
    results = []
    cumulative_rank = 0
    blocked = False

    try:
        for page in range(1, max_pages + 1):
            if not remaining:
                break  # 모든 상품 발견

            start = (page - 1) * 40 + 1
            log(f"   📄 {page}페이지 조회 중... (start={start}, 미발견 상품 {len(remaining)}건)")

            page_ids, err, _source = _fetch_shopping_page_ids(keyword, start=start, logger=logger)
            if err == "blocked":
                log("   ⚠️ HTTP 403 — 네이버 접근 차단 (클라우드 IP 또는 NAVER_CLIENT_ID 필요)")
                blocked = True
                break
            if err in ("timeout", "connection", "error"):
                log(f"   ⚠️ {page}페이지 {err} — 중단")
                break
            if not page_ids:
                log(f"   ⚠️ {page}페이지에서 상품 미발견 — 탐색 종료")
                break

            for pid in page_ids:
                cumulative_rank += 1
                if pid in remaining:
                    remaining.discard(pid)
                    results.append({
                        "id": pid,
                        "name": product_map[pid],
                        "rank": cumulative_rank,
                        "page": (cumulative_rank - 1) // 40 + 1,
                        "rank_in_page": ((cumulative_rank - 1) % 40) + 1,
                        "display": (
                            f"{cumulative_rank}위 "
                            f"({(cumulative_rank - 1) // 40 + 1}페이지 "
                            f"{((cumulative_rank - 1) % 40) + 1}번째)"
                        ),
                    })
                    append_history(
                        keyword,
                        product_map[pid],
                        cumulative_rank,
                        get_last_rank(keyword, product_map[pid]),
                        "순위진단",
                        f"{product_map[pid]} {cumulative_rank}위",
                    )
                    log(f"   ✅ {product_map[pid]}: {cumulative_rank}위")

            if page < max_pages and remaining:
                time.sleep(1.0 if is_cloud_hub() else 0.5)  # 네이버 요청 간격 준수

        if blocked:
            return results, "blocked"

        # 탐색 범위 내 미발견 상품 처리
        for pid in remaining:
            log(f"   ❌ {product_map[pid]}: {cumulative_rank}위 이후 미발견")

        log(f"✅ '{keyword}' — 나눔랩 상품 {len(results)}건 매칭 (총 {cumulative_rank}위까지 탐색)")
        return results, None
    except Exception as e:
        return results, str(e)


def check_product_rank(keyword, product_id, logger=None, max_pages=13, config=None, use_deep=False):
    """
    특정 스마트스토어 상품 ID의 쇼핑 검색 노출 순위.
    반환: (순위 또는 None, 상태) — 상태는 None|blocked|not_found|error
    """
    def log(msg):
        if logger:
            logger(msg)

    product_id = str(product_id).strip()
    log(f"🔍 '{keyword}' 검색 결과에서 상품 {product_id} 순위 조회 (최대 {max_pages}페이지)...")

    cumulative_rank = 0

    try:
        for page in range(1, max_pages + 1):
            start = (page - 1) * 40 + 1
            log(f"   📄 {page}페이지 조회 중... (start={start})")

            page_ids, err, _source = _fetch_shopping_page_ids(keyword, start=start, logger=logger)
            if err == "blocked":
                log("   ⚠️ HTTP 403 — 중단")
                return None, "blocked"
            if err in ("timeout", "connection", "error"):
                log(f"   ⚠️ 조회 실패 ({err}) — 중단")
                return None, err
            if not page_ids:
                log(f"   ⚠️ {page}페이지에서 상품 미발견 — 탐색 종료")
                break

            for pid in page_ids:
                cumulative_rank += 1
                if pid == product_id:
                    log(f"✅ 상품 {product_id}: {cumulative_rank}위 ({page}페이지)")
                    return cumulative_rank, None

            import time
            time.sleep(1.0 if is_cloud_hub() else 0.5)

        log(f"⚠️ 상품 {product_id} {cumulative_rank}위 이후에도 미발견")
        if use_deep and not is_cloud_hub():
            try:
                from rank_scan_deep import check_product_rank_deep

                api_pages = api_scan_max_pages(config or {})
                deep_rank = check_product_rank_deep(
                    keyword,
                    product_id,
                    max_pages=max_pages,
                    start_page=api_pages + 1,
                    rank_offset=api_pages * RANKS_PER_PAGE,
                    logger=logger,
                )
                if deep_rank:
                    return deep_rank, None
            except Exception as exc:
                log(f"   ⚠️ 딥스캔 생략: {exc}")
        return None, "not_found"
    except Exception as e:
        log(f"❌ 상품 순위 조회 실패: {e}")
        return None, "error"


def check_naver_shopping_rank(keyword, store_name, logger=None):
    def log(msg):
        if logger:
            logger(msg)

    log(f"🔍 '{keyword}' 키워드로 '{store_name}' 순위 조회 중...")

    try:
        text, err = _fetch_shopping_html(keyword, logger=logger)
        if err == "blocked":
            log("❌ 순위 조회 실패: 네이버 HTTP 403 (클라우드 IP 차단)")
            return None
        if err or not text:
            log("⚠️ 1페이지(약 100위) 내 미노출")
            return 100

        try:
            from bs4 import BeautifulSoup

            soup = BeautifulSoup(text, "html.parser")
            items = soup.select(".lst_item") or soup.select("div[class*='product_item']")
            for idx, item in enumerate(items, 1):
                if store_name in item.get_text():
                    log(f"✅ {idx}위에서 '{store_name}' 발견")
                    return idx
        except Exception:
            matches = re.findall(
                r'<a[^>]*class="[^"]*product_link[^"]*"[^>]*>(.*?)</a>',
                text,
                re.DOTALL,
            )
            for idx, match in enumerate(matches, 1):
                if store_name in match:
                    log(f"✅ 정규식 파싱: {idx}위에서 '{store_name}' 발견")
                    return idx

        log("⚠️ 1페이지(약 100위) 내 미노출")
        return 100
    except Exception as e:
        log(f"❌ 순위 조회 실패: {e}")
        return None


def _keywords_for_run(config=None, *, serverless=False):
    """클라우드·Cron에서는 우선 키워드만 추적 (403·할당량 방지)."""
    config = config or load_config()
    if serverless or is_cron_mode() or is_cloud_hub():
        priority = config.get("priority_keywords") or []
        if priority:
            return priority
        limit = int(config.get("priority_track_limit") or 10)
        return (config.get("keywords") or [])[:limit]
    return config.get("keywords") or []


def _rotate_keywords(keywords, offset: int, batch_size: int):
    if not keywords or batch_size <= 0:
        return keywords
    n = len(keywords)
    size = min(batch_size, n)
    start = offset % n
    picked = [keywords[(start + i) % n] for i in range(size)]
    return picked


def track_all_keywords(logger=None, *, serverless=None, keyword_offset=0, keyword_batch_size=None):
    config = load_config()
    if serverless is None:
        serverless = is_cron_mode()
    keywords = _keywords_for_run(config, serverless=serverless)
    if keyword_batch_size:
        keywords = _rotate_keywords(keywords, int(keyword_offset or 0), int(keyword_batch_size))
        if logger:
            logger(f"📌 Cron 배치: {len(keywords)}개 키워드 (offset={keyword_offset})")
    if not keywords:
        kw = config.get("default_keyword")
        if kw:
            keywords = [{"keyword": kw, "store_name": config.get("store_name", "")}]
    if not keywords:
        if logger:
            logger("⚠️ 추적할 키워드가 없습니다. config.json을 설정하세요.")
        return []
    if logger and serverless:
        logger(f"📌 서버리스 우선 추적: {len(keywords)}개 키워드")

    max_pages = int(config.get("serverless_max_pages") or 5) if serverless else 13

    results = []
    blocked_abort = False
    for item in keywords:
        if blocked_abort:
            break
        keyword = item.get("keyword", "")
        store_name = item.get("store_name") or config.get("store_name", "")
        if not keyword or not store_name:
            continue

        prev = get_last_rank(keyword, store_name)
        product_id = item.get("product_id")
        rank_status = None
        if product_id:
            rank, rank_status = check_product_rank(keyword, product_id, logger=logger, max_pages=max_pages)
        else:
            rank = check_naver_shopping_rank(keyword, store_name, logger=logger)
            if rank is None:
                rank_status = "blocked"

        if rank_status == "blocked":
            detail = "네이버 HTTP 403 — NAVER_CLIENT_ID·SECRET 설정 필요 (developers.naver.com 검색 API)"
            results.append({
                "keyword": keyword,
                "store_name": store_name,
                "product_id": product_id,
                "rank": None,
                "prev_rank": prev,
                "change": None,
                "detail": detail,
                "success": False,
                "blocked": True,
            })
            if logger:
                logger(f"📊 [{keyword}] {detail}")
                rest = len(keywords) - len(results)
                if rest > 0:
                    logger(f"⏭️ 네이버 403 — 나머지 {rest}개 키워드 스킵 (.env 또는 Cloudtype에 API 키 설정)")
                blocked_abort = True
            continue

        if rank_status in ("timeout", "connection", "error"):
            detail = f"순위 조회 실패 ({rank_status})"
            results.append({
                "keyword": keyword,
                "store_name": store_name,
                "product_id": product_id,
                "rank": None,
                "prev_rank": prev,
                "change": None,
                "detail": detail,
                "success": False,
            })
            if logger:
                logger(f"📊 [{keyword}] {detail}")
            continue

        if rank is None:
            # 탐색 범위 초과 — 미발견으로 기록
            detail = f"미발견 (520위 초과)" if prev is None else (
                f"{prev}위 → 미발견 (520위 초과)"
            )
            append_history(keyword, store_name, 999, prev, "순위추적", detail)
            results.append({
                "keyword": keyword,
                "store_name": store_name,
                "product_id": product_id,
                "rank": None,
                "prev_rank": prev,
                "change": None,
                "detail": detail,
                "success": True,
                "not_found": True,
            })
            if logger:
                logger(f"📊 [{keyword}] {detail}")
            continue

        if prev is None:
            detail = f"첫 기록: {rank}위"
        elif rank < prev:
            detail = f"{prev}위 → {rank}위 ({prev - rank}단계 상승)"
        elif rank > prev:
            detail = f"{prev}위 → {rank}위 ({rank - prev}단계 하락)"
        else:
            detail = f"순위 유지 ({rank}위)"

        append_history(keyword, store_name, rank, prev, "순위추적", detail)
        results.append({
            "keyword": keyword,
            "store_name": store_name,
            "product_id": product_id,
            "rank": rank,
            "prev_rank": prev,
            "change": prev - rank if prev is not None else 0,
            "detail": detail,
            "success": True,
            "not_found": False,
        })
        if logger:
            logger(f"📊 [{keyword}] {detail}")

    return results


def build_completion_report(results):
    if not results:
        return {
            "summary": "추적할 키워드가 없습니다.",
            "items": [],
            "improved": 0,
            "declined": 0,
            "unchanged": 0,
        }

    items = []
    improved = declined = unchanged = 0

    for r in results:
        if r.get("blocked"):
            items.append({
                "keyword": r["keyword"],
                "status": "차단",
                "message": r.get("detail") or "네이버 접근 차단 (HTTP 403)",
            })
            continue
        if not r.get("success"):
            items.append({
                "keyword": r["keyword"],
                "status": "실패",
                "message": "순위 조회에 실패했습니다.",
            })
            continue

        prev = r.get("prev_rank")
        rank = r["rank"]
        if rank is None:
            if prev is None:
                status = "미발견"
                unchanged += 1
            else:
                status = "하락"
                declined += 1
        elif prev is None:
            status = "신규기록"
            unchanged += 1
        elif rank < prev:
            status = "상승"
            improved += 1
        elif rank > prev:
            status = "하락"
            declined += 1
        else:
            status = "유지"
            unchanged += 1

        rank_text = f"{rank}위" if rank is not None else "미발견"
        prev_text = f"{prev}위" if prev else "기록 없음"

        items.append({
            "keyword": r["keyword"],
            "store_name": r["store_name"],
            "product_id": r.get("product_id"),
            "status": status,
            "prev_rank": prev,
            "current_rank": rank,
            "prev_text": prev_text,
            "rank_text": rank_text,
            "detail": r.get("detail", ""),
            "tasks": ["네이버 쇼핑 모바일 검색 순위 조회"],
        })

    lines = []
    for item in items:
        if "prev_text" not in item:
            lines.append(f"• {item['keyword']}: {item.get('message', '조회 실패')}")
        else:
            lines.append(f"• {item['keyword']}: {item['prev_text']} → {item['rank_text']} ({item['status']})")

    failures = sum(1 for i in items if i["status"] in ("실패", "차단"))
    summary = (
        f"작업 완료 — 상승 {improved}건, 하락 {declined}건, "
        f"유지/신규 {unchanged}건"
    )
    if failures > 0:
        summary += f", 실패/차단 {failures}건"

    return {
        "summary": summary,
        "items": items,
        "improved": improved,
        "declined": declined,
        "unchanged": unchanged,
        "completed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
