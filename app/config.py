import os
import re
from dotenv import load_dotenv

load_dotenv()

# 블랙리스트 (트래픽 작업 도메인 및 크롤링/링크 제외 대상)
EXCLUDED_URLS = [
    "https://www.permacoat.shop/",
    "http://www.permacoat.shop/",
    "permacoat.shop"
]

def is_url_allowed(url: str) -> bool:
    """도메인이 블랙리스트에 포함되어 있는지 검증"""
    if not url:
        return False
    url_lower = url.lower()
    return not any(excluded.lower() in url_lower for excluded in EXCLUDED_URLS)

def sanitize_url(url: str) -> str:
    """블랙리스트 URL 감지 시 빈 문자열 반환"""
    return url if is_url_allowed(url) else ""


def _env_bool(name: str, default: bool = False) -> bool:
    raw = (os.getenv(name) or "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "y", "on")


def _env_str(name: str, default: str = "") -> str:
    """빈 문자열 env는 미설정으로 보고 default 사용 (.env KEY= 덮어쓰기 방지)."""
    raw = os.getenv(name)
    if raw is None:
        return default
    raw = raw.strip()
    return raw if raw else default


def live_post_image_count() -> int:
    """블로그 이미지 장수. 중간+끝 배치를 위해 최소 2장. Nano 쿨다운이어도 2장 유지."""
    import json
    import time
    from pathlib import Path

    flag = Path(__file__).resolve().parent.parent / "data" / "nano_quota_cooldown.json"
    restore = (os.getenv("POST_IMAGE_COUNT_RESTORE") or "2").strip() or "2"
    try:
        if flag.exists():
            data = json.loads(flag.read_text(encoding="utf-8"))
            if data.get("restore"):
                restore = str(data.get("restore")).strip() or restore
            # until 은 백엔드 우선순위만 바꾸고, 장수는 줄이지 않음
            _ = float(data.get("until") or 0)
            _ = time.time()
    except Exception:
        pass
    try:
        n = int((os.getenv("POST_IMAGE_COUNT") or restore or "2").strip() or "2")
    except Exception:
        n = 2
    if n <= 1:
        try:
            n = int(restore or "2")
        except Exception:
            n = 2
    return max(2, min(4, n))


BLOGGER_DEFAULT_BLOG_ID = "80488746860695244"
BLOGGER_DEFAULT_USER_INDEX = 1
BLOGGER_COMMENTS_CANONICAL = (
    f"https://draft.blogger.com/u/{BLOGGER_DEFAULT_USER_INDEX}"
    f"/blog/comments/{BLOGGER_DEFAULT_BLOG_ID}"
)
BLOGGER_POSTS_CANONICAL = (
    f"https://draft.blogger.com/u/{BLOGGER_DEFAULT_USER_INDEX}"
    f"/blog/posts/{BLOGGER_DEFAULT_BLOG_ID}"
)


def blogger_user_index(src: str = "") -> int:
    """Google 계정 슬롯 /u/N/ — 기본 1 (멀티계정)."""
    blob = " ".join(
        [
            src or "",
            os.getenv("BLOGGER_COMMENTS_URL") or "",
            os.getenv("BLOGGER_POSTS_URL") or "",
            os.getenv("BLOGGER_USER_INDEX") or "",
        ]
    )
    m = re.search(r"/u/(\d+)/", blob)
    if m:
        try:
            return max(0, min(9, int(m.group(1))))
        except Exception:
            pass
    try:
        return max(0, min(9, int((os.getenv("BLOGGER_USER_INDEX") or str(BLOGGER_DEFAULT_USER_INDEX)).strip())))
    except Exception:
        return BLOGGER_DEFAULT_USER_INDEX


def _blogger_blog_id(posts_url: str = "", blog_id: str = "") -> str:
    src = " ".join(
        [
            posts_url or "",
            os.getenv("BLOGGER_COMMENTS_URL") or "",
            os.getenv("BLOGGER_POSTS_URL") or "",
        ]
    )
    m = re.search(r"/blog/(?:posts|comments)/(\d+)", src, re.I)
    if m:
        return m.group(1)
    bid = (blog_id or os.getenv("BLOGGER_BLOG_ID") or "").strip()
    if bid.isdigit():
        return bid
    return BLOGGER_DEFAULT_BLOG_ID


def canonical_blogger_comments_url(posts_url: str = "", blog_id: str = "") -> str:
    """필수 진입: draft.blogger.com/u/1/blog/comments/{id} (www·bpli 금지)."""
    bid = _blogger_blog_id(posts_url, blog_id)
    u = blogger_user_index(posts_url)
    return f"https://draft.blogger.com/u/{u}/blog/comments/{bid}"


def canonical_blogger_posts_url(posts_url: str = "", blog_id: str = "") -> str:
    """글목록도 같은 Google 계정 /u/N/ 유지."""
    bid = _blogger_blog_id(posts_url, blog_id)
    u = blogger_user_index(posts_url)
    return f"https://draft.blogger.com/u/{u}/blog/posts/{bid}"


class Settings:
    EXCLUDED_URLS: list = EXCLUDED_URLS

    # LLM — auto = 멀티에이전트(Ollama Hermes/Qwen/Gemma + Claude 등) AI 선택
    LLM_PROVIDER: str = (os.getenv("LLM_PROVIDER") or "auto").strip().lower()
    CLAUDE_MODEL: str = (
        os.getenv("CLAUDE_MODEL")
        or os.getenv("NGHIMMO_MODEL")
        or os.getenv("OPENAI_COMPAT_MODEL")
        or "claude-3-5-sonnet-20241022"
    )
    CLAUDE_ALLOW_OFFLINE: bool = _env_bool("CLAUDE_ALLOW_OFFLINE", True)
    AGENT_RACE: bool = _env_bool("AGENT_RACE", True)
    AGENT_RACE_COUNT: int = int(os.getenv("AGENT_RACE_COUNT", "4") or "4")
    AGENT_DEFAULT_TASK: str = (os.getenv("AGENT_DEFAULT_TASK") or "blog_copy").strip().lower()
    AGENT_ALLOW_HEAVY: bool = _env_bool("AGENT_ALLOW_HEAVY", False)
    # 속도 우선: 원격 Claude 대기 없이 로컬 Ollama만 레이스
    AGENT_FAST_LOCAL: bool = _env_bool("AGENT_FAST_LOCAL", True)
    FAST_MODE: bool = _env_bool("FAST_MODE", True)
    # 본문 중간 이미지 장수 (CPU면 2가 현실적, 3은 분 단위 지연)
    POST_IMAGE_COUNT: int = max(1, min(4, int(os.getenv("POST_IMAGE_COUNT", "2") or "2")))
    # higgsfield|auto = Higgsfield CLI 우선 / FREE_ONLY=1 이면 comfyui
    IMAGE_BACKEND: str = (
        os.getenv("IMAGE_BACKEND")
        or ("comfyui" if _env_bool("FREE_ONLY", False) else "higgsfield")
    ).strip().lower()
    FREE_ONLY: bool = _env_bool("FREE_ONLY", False)
    HIGGSFIELD_DISABLED: bool = _env_bool("HIGGSFIELD_DISABLED", False) or _env_bool("FREE_ONLY", False)
    HIGGSFIELD_VIDEO: bool = _env_bool("HIGGSFIELD_VIDEO", False)
    HIGGSFIELD_BLOG_VIDEO: bool = _env_bool("HIGGSFIELD_BLOG_VIDEO", False)
    HIGGSFIELD_PREFERRED: bool = _env_bool("HIGGSFIELD_PREFERRED", not _env_bool("FREE_ONLY", False))
    HIGGSFIELD_IMAGE_MODEL: str = (os.getenv("HIGGSFIELD_IMAGE_MODEL") or "gpt_image_2").strip()
    HIGGSFIELD_VIDEO_MODEL: str = (os.getenv("HIGGSFIELD_VIDEO_MODEL") or "seedance_2_0").strip()
    HIGGSFIELD_VIDEO_DURATION: int = max(4, min(15, int(os.getenv("HIGGSFIELD_VIDEO_DURATION", "10") or "10")))
    HIGGSFIELD_VOICEOVER: bool = _env_bool("HIGGSFIELD_VOICEOVER", True)
    COMFYUI_ROOT: str = os.getenv("COMFYUI_ROOT", "")
    COMFYUI_URL: str = (os.getenv("COMFYUI_URL") or "http://127.0.0.1:8188").strip()
    COMFYUI_RATIO: str = (os.getenv("COMFYUI_RATIO") or "9:16").strip()
    COMFYUI_UPSCALE: bool = _env_bool("COMFYUI_UPSCALE", False)
    COMFYUI_LOW_RAM: bool = _env_bool("COMFYUI_LOW_RAM", True)
    NANO_BANANA_MODEL: str = (
        os.getenv("NANO_BANANA_MODEL")
        or os.getenv("GEMINI_IMAGE_MODEL")
        or "gemini-2.5-flash-image"
    )
    VERTEX_PROJECT_ID: str = os.getenv("VERTEX_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT", "")
    VERTEX_LOCATION: str = os.getenv("VERTEX_LOCATION", "us-central1")
    VERTEX_IMAGE_MODEL: str = os.getenv("VERTEX_IMAGE_MODEL", "imagen-3.0-generate-002")
    AGENT_RACE_TIMEOUT: int = int(os.getenv("AGENT_RACE_TIMEOUT", "18") or "18")

    ANTHROPIC_API_KEY: str = os.getenv("ANTHROPIC_API_KEY") or os.getenv("CLAUDE_API_KEY", "")
    CLAUDE_API_KEY: str = ANTHROPIC_API_KEY
    ANTHROPIC_AUTH_TOKEN: str = (
        os.getenv("ANTHROPIC_AUTH_TOKEN") or os.getenv("ANTHROPIC_API_KEY") or os.getenv("CLAUDE_API_KEY", "")
    )
    ANTHROPIC_BASE_URL: str = (os.getenv("ANTHROPIC_BASE_URL") or "https://api.anthropic.com").strip().strip('"')

    # Nghimmo = Claude OpenAI 호환 게이트웨이
    NGHIMMO_API_KEY: str = os.getenv("NGHIMMO_API_KEY") or os.getenv("OPENAI_COMPAT_API_KEY", "")
    NGHIMMO_BASE_URL: str = os.getenv("NGHIMMO_BASE_URL") or os.getenv("OPENAI_COMPAT_BASE_URL", "https://api.nghimmo.com/v1")
    NGHIMMO_MODEL: str = os.getenv("NGHIMMO_MODEL") or CLAUDE_MODEL

    # Kimi K3 (nghimmo/OpenAI 호환 — Agent OS Brain)
    KIMI_API_KEY: str = os.getenv("KIMI_API_KEY") or os.getenv("NGHIMMO_API_KEY", "")
    KIMI_BASE_URL: str = os.getenv("KIMI_BASE_URL") or os.getenv("NGHIMMO_BASE_URL", "https://api.nghimmo.com/v1")
    KIMI_MODEL: str = os.getenv("KIMI_MODEL") or "moonshot-v1-128k"

    # Obsidian Vault (장기 메모리)
    OBSIDIAN_VAULT_PATH: str = os.getenv("OBSIDIAN_VAULT_PATH") or ""

    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY", "")
    GEMINI_API_KEY_2: str = os.getenv("GEMINI_API_KEY_2") or os.getenv("GEMINI_FALLBACK_KEY", "")
    OLLAMA_HOST: str = os.getenv("OLLAMA_HOST", "http://localhost:11434")
    OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "qwen3:8b")
    
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_SERVICE_KEY: str = os.getenv("SUPABASE_SERVICE_KEY", "") or os.getenv("SUPABASE_KEY", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "") or os.getenv("SUPABASE_KEY", "")
    STORE_KEYWORDS_TABLE: str = os.getenv("STORE_KEYWORDS_TABLE", "keywords")
    JARVIS_ROOT: str = os.getenv("JARVIS_ROOT", "")
    
    NAVER_CLIENT_ID: str = os.getenv("NAVER_CLIENT_ID", "")
    NAVER_CLIENT_SECRET: str = os.getenv("NAVER_CLIENT_SECRET", "")
    
    NAVER_BLOG_ID: str = os.getenv("NAVER_BLOG_ID") or os.getenv("NAVER_ID_1", "")
    NAVER_BLOG_PW: str = os.getenv("NAVER_BLOG_PW") or os.getenv("NAVER_PW_1", "")
    
    NAVER_ACCOUNTS: list = [
        {"id": NAVER_BLOG_ID, "pw": NAVER_BLOG_PW},
        {"id": os.getenv("NAVER_ID_2", ""), "pw": os.getenv("NAVER_PW_2", "")},
        {"id": os.getenv("NAVER_ID_3", ""), "pw": os.getenv("NAVER_PW_3", "")},
    ]
    
    BLOGGER_EMAIL: str = _env_str("BLOGGER_ACCOUNT_EMAIL", "")
    BLOGGER_PASSWORD: str = _env_str("BLOGGER_PASSWORD", "")
    BLOGGER_BLOG_ID: str = _env_str("BLOGGER_BLOG_ID", "")
    TISTORY_ID: str = os.getenv("TISTORY_ID") or os.getenv("TISTORY_EMAIL", "")
    TISTORY_PW: str = os.getenv("TISTORY_PW", "")
    TISTORY_BLOG_NAME: str = os.getenv("TISTORY_BLOG_NAME", "")
    # draft.blogger.com — 댓글함 직접 진입이 필수 (/u/1 Google 계정)
    BLOGGER_USER_INDEX: str = _env_str("BLOGGER_USER_INDEX", "1")
    BLOGGER_COMMENTS_URL: str = _env_str(
        "BLOGGER_COMMENTS_URL",
        BLOGGER_COMMENTS_CANONICAL,
    )
    BLOGGER_POSTS_URL: str = _env_str(
        "BLOGGER_POSTS_URL",
        BLOGGER_POSTS_CANONICAL,
    )

    @property
    def blogger_comments_url(self) -> str:
        return canonical_blogger_comments_url(self.BLOGGER_COMMENTS_URL or self.BLOGGER_POSTS_URL, self.BLOGGER_BLOG_ID)

    @property
    def blogger_posts_url(self) -> str:
        return canonical_blogger_posts_url(self.BLOGGER_POSTS_URL or self.BLOGGER_COMMENTS_URL, self.BLOGGER_BLOG_ID)

    @property
    def blogger_create_url(self) -> str:
        bid = _blogger_blog_id(self.BLOGGER_POSTS_URL or self.BLOGGER_COMMENTS_URL, self.BLOGGER_BLOG_ID)
        u = blogger_user_index(self.BLOGGER_COMMENTS_URL or self.BLOGGER_POSTS_URL)
        return f"https://draft.blogger.com/u/{u}/blog/post/edit/create/{bid}?hl=ko"

    @property
    def blogger_chrome_profile(self) -> str:
        """Google 로그인 세션 유지용 전용 프로필 (임시 프로필 금지)."""
        return os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "chrome_user_profile_blogger",
        )

    GOOGLE_OAUTH_CLIENT_SECRETS: str = _env_str(
        "GOOGLE_OAUTH_CLIENT_SECRETS",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "credentials", "google_oauth_client.json"),
    )
    BLOGGER_TOKEN_PATH: str = _env_str(
        "BLOGGER_TOKEN_PATH",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "credentials", "blogger_token.json"),
    )
    # 서비스 계정용(레거시) — OAuth Desktop 과 별개
    GOOGLE_APPLICATION_CREDENTIALS: str = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    
    _raw_store_link: str = os.getenv("STORE_LINK", "")
    
    @property
    def STORE_LINK(self) -> str:
        """STORE_LINK가 블랙리스트 도메인이면 빈 문자열 반환"""
        return sanitize_url(self._raw_store_link)

settings = Settings()
