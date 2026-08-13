"""발행 이력 저장 — 키워드/제목/본문/이미지 해시 중복 절대 방지"""
from app.paths import PROJECT_ROOT
import os
import re
import json
import hashlib
from datetime import datetime

HISTORY_PATH = os.path.join(str(PROJECT_ROOT), "data", "post_history.json")

MIN_CHARS = 1500
MAX_CHARS = 3000


def _load() -> dict:
    try:
        if os.path.exists(HISTORY_PATH):
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return {
        "keywords": [],
        "titles": [],
        "content_hashes": [],
        "image_hashes": [],
        "posts": [],
    }


def _save(data: dict):
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    data["keywords"] = list(dict.fromkeys(data.get("keywords", [])))[-800:]
    data["titles"] = list(dict.fromkeys(data.get("titles", [])))[-800:]
    data["content_hashes"] = list(dict.fromkeys(data.get("content_hashes", [])))[-800:]
    data["image_hashes"] = list(dict.fromkeys(data.get("image_hashes", [])))[-2000:]
    data["posts"] = data.get("posts", [])[-400:]
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def content_hash(text: str) -> str:
    norm = " ".join((text or "").split())
    # 앞·중·뒤 샘플로 유사 복제 탐지 강화
    if len(norm) > 900:
        sample = norm[:400] + norm[len(norm) // 2 : len(norm) // 2 + 400] + norm[-400:]
    else:
        sample = norm
    return hashlib.sha256(sample.encode("utf-8")).hexdigest()[:32]


def image_file_hash(path: str = "", data: bytes = None) -> str:
    h = hashlib.sha256()
    if data:
        h.update(data)
    elif path and os.path.exists(path):
        with open(path, "rb") as f:
            while True:
                chunk = f.read(1024 * 64)
                if not chunk:
                    break
                h.update(chunk)
    else:
        return ""
    return h.hexdigest()[:32]


def _norm_title(title: str) -> str:
    t = re.sub(r"\s+", "", (title or "").strip().lower())
    t = re.sub(r"[^\w가-힣]", "", t)
    return t


def _title_tail(title: str) -> str:
    """키워드 접두를 뺀 제목 꼬리 — 패턴 반복 탐지용."""
    t = _norm_title(title)
    # 흔한 패턴 꼬리만 추출
    for pat in (
        "직접해보니달랐던점",
        "초보도가능한실전가이드",
        "한달써본솔직기록",
        "비용아끼고효과챙긴방법",
        "실패줄이는체크포인트",
        "전후비교솔직후기",
        "준비물부터마감까지",
    ):
        if t.endswith(pat) or pat in t:
            return pat
    return t[-16:] if len(t) >= 16 else t


def is_duplicate(keyword: str = "", title: str = "", content: str = "") -> bool:
    """중복 여부.

    - keyword만 넘기면: 키워드 이력 조회 (각도 차별용)
    - title/content가 있으면: 제목·본문만 검사 (키워드 재사용은 허용)
      ※ 동일 키워드로 새 각도 글을 쓸 때 재작성 루프에 빠지지 않게 함
    """
    data = _load()
    has_title = bool((title or "").strip())
    has_content = bool((content or "").strip()) and len((content or "").strip()) > 80

    # 키워드 단독 조회일 때만 키워드 이력으로 중복 판정
    if keyword and keyword.strip() and not has_title and not has_content:
        if keyword.strip() in data.get("keywords", []):
            return True

    if has_title:
        t = title.strip()
        titles = data.get("titles", [])
        if t in titles:
            return True
        nt = _norm_title(t)
        tail = _title_tail(t)
        if nt and len(nt) >= 8:
            for old in titles[-400:]:
                no = _norm_title(old)
                if not no:
                    continue
                if nt == no or (len(nt) > 12 and (nt in no or no in nt)):
                    return True
                # 같은 템플릿 꼬리 반복 (키워드만 다른 동일 패턴)
                if tail and len(tail) >= 8 and _title_tail(old) == tail:
                    return True
                # 정규화 제목 유사도(앞 28자 동일 + 길이 비슷)
                if len(nt) >= 28 and len(no) >= 28 and nt[:28] == no[:28] and abs(len(nt) - len(no)) <= 8:
                    return True

    if has_content:
        h = content_hash(content)
        if h in data.get("content_hashes", []):
            return True
        prefix = " ".join(content.split())[:180]
        for old in data.get("posts", [])[-80:]:
            old_c = (old.get("content_prefix") or "").strip()
            if old_c and prefix and (prefix in old_c or old_c in prefix):
                return True
    return False


def _plat_key(platform: str = "") -> str:
    p = (platform or "").strip().upper()
    if not p:
        return ""
    if "BLOGGER" in p or p in ("BLOG", "BLOGSPOT"):
        return "BLOGGER"
    if "TIST" in p:
        return "TISTORY"
    if "NAVER" in p or "네이버" in (platform or ""):
        # NAVER1/2/3 계정별 분리 — 같은 계정에만 중복 금지
        for n in ("1", "2", "3", "4"):
            if n in p.replace("NAVER", ""):
                return f"NAVER{n}"
        return "NAVER1"
    return p[:24]


def is_duplicate_publish(
    title: str = "",
    content: str = "",
    platform: str = "",
    draft_id: str = "",
) -> bool:
    """실제 발행 직전 중복 검사 — 같은 플랫폼(계정)에 동일 제목/본문 재발행 금지."""
    data = _load()
    plat = _plat_key(platform)
    if draft_id:
        for old in data.get("posts", [])[-200:]:
            if (old.get("draft_id") or "") == draft_id and old.get("posted"):
                if not plat or _plat_key(old.get("platform") or "") == plat:
                    return True
    # 플랫폼별 발행 키
    pub_keys = data.get("publish_keys", [])
    if title:
        nt = _norm_title(title)
        if nt and len(nt) >= 8:
            key = f"{plat}|{nt[:28]}" if plat else nt[:28]
            if key in pub_keys:
                return True
            # 제목 동일·포함·거의 동일만 차단 (슬로건만 같은 다른 각도는 허용)
            for pk in pub_keys[-400:]:
                if not isinstance(pk, str):
                    continue
                if plat and not pk.startswith(f"{plat}|"):
                    continue
                old_nt = pk.split("|", 1)[-1] if "|" in pk else pk
                if nt == old_nt or (len(nt) > 12 and (nt in old_nt or old_nt in nt)):
                    return True
                if len(nt) >= 28 and len(old_nt) >= 28 and nt[:28] == old_nt[:28] and abs(len(nt) - len(old_nt)) <= 8:
                    return True
    if content and len(content.strip()) > 80:
        h = content_hash(content)
        # 같은 플랫폼에 같은 본문이면 중복
        for old in data.get("posts", [])[-120:]:
            if not old.get("posted"):
                continue
            if plat and _plat_key(old.get("platform") or "") != plat:
                continue
            if (old.get("content_hash") or "") == h:
                return True
            old_c = (old.get("content_prefix") or "").strip()
            prefix = " ".join(content.split())[:180]
            if old_c and prefix and (prefix in old_c or old_c in prefix):
                return True
    return False


def remember_publish(
    keyword: str = "",
    title: str = "",
    content: str = "",
    platform: str = "",
    product: str = "",
    draft_id: str = "",
    image_paths: list = None,
):
    """발행 성공 후 호출 — 같은 계정에 재발행 절대 금지용."""
    data = _load()
    plat = _plat_key(platform)
    if keyword:
        data.setdefault("keywords", []).append(keyword.strip())
    if title:
        data.setdefault("titles", []).append(title.strip())
        nt = _norm_title(title)
        if nt:
            data.setdefault("publish_keys", []).append(f"{plat}|{nt[:28]}" if plat else nt[:28])
    ch = ""
    if content:
        ch = content_hash(content)
        data.setdefault("content_hashes", []).append(ch)
        if plat:
            data.setdefault("publish_content_keys", []).append(f"{plat}|{ch}")
    for p in image_paths or []:
        ih = image_file_hash(path=p)
        if ih:
            data.setdefault("image_hashes", []).append(ih)
    data.setdefault("posts", []).append({
        "at": datetime.now().isoformat(timespec="seconds"),
        "keyword": keyword,
        "title": title,
        "platform": platform or plat,
        "product": product,
        "draft_id": draft_id or "",
        "posted": True,
        "content_hash": ch,
        "content_prefix": " ".join((content or "").split())[:180],
        "char_count": len(content or ""),
        "images": [os.path.basename(x) for x in (image_paths or [])],
    })
    data["publish_keys"] = list(dict.fromkeys(data.get("publish_keys", [])))[-800:]
    data["publish_content_keys"] = list(dict.fromkeys(data.get("publish_content_keys", [])))[-800:]
    _save(data)


def is_duplicate_image(path: str = "", data: bytes = None) -> bool:
    h = image_file_hash(path=path, data=data)
    if not h:
        return False
    return h in _load().get("image_hashes", [])


def remember_image(path: str = "", data: bytes = None):
    h = image_file_hash(path=path, data=data)
    if not h:
        return
    data_obj = _load()
    data_obj.setdefault("image_hashes", []).append(h)
    _save(data_obj)


def remember_post(keyword: str, title: str, content: str, platform: str = "", product: str = "", image_paths: list = None):
    data = _load()
    if keyword:
        data.setdefault("keywords", []).append(keyword.strip())
    if title:
        data.setdefault("titles", []).append(title.strip())
    if content:
        data.setdefault("content_hashes", []).append(content_hash(content))
    for p in image_paths or []:
        ih = image_file_hash(path=p)
        if ih:
            data.setdefault("image_hashes", []).append(ih)
    data.setdefault("posts", []).append({
        "at": datetime.now().isoformat(timespec="seconds"),
        "keyword": keyword,
        "title": title,
        "platform": platform,
        "product": product,
        "content_prefix": " ".join((content or "").split())[:180],
        "char_count": len(content or ""),
        "images": [os.path.basename(x) for x in (image_paths or [])],
    })
    _save(data)


def used_keywords() -> set:
    return set(_load().get("keywords", []))


def recent_keywords(limit: int = 40) -> set:
    """최근 발행/작성 키워드만 (전체 이력은 키워드 고갈·같은 접미사 도배 유발)."""
    data = _load()
    out = set()
    for p in (data.get("posts") or [])[-max(5, int(limit)) :]:
        k = (p.get("keyword") or "").strip()
        if k:
            out.add(k)
    for k in (data.get("keywords") or [])[-max(5, int(limit)) :]:
        if k:
            out.add(str(k).strip())
    return out


def enforce_char_range(text: str, min_chars: int = MIN_CHARS, max_chars: int = MAX_CHARS) -> str:
    """본문을 1500~3000자 범위로 맞춤."""
    t = (text or "").strip()
    if len(t) > max_chars:
        # 문장 경계에서 자르기
        cut = t[:max_chars]
        for sep in ["다.", "요.", "죠.", "니다.", ".", "!", "?"]:
            idx = cut.rfind(sep)
            if idx > min_chars:
                t = cut[: idx + len(sep)].strip()
                break
        else:
            t = cut.strip()
    return t


def length_ok(text: str, min_chars: int = MIN_CHARS, max_chars: int = MAX_CHARS) -> bool:
    n = len((text or "").strip())
    return min_chars <= n <= max_chars
