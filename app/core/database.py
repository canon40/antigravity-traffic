import time
from app.config import settings

try:
    from supabase import create_client, Client
except ImportError:
    create_client, Client = None, None


class DatabaseManager:
    """Supabase Cloud DB & fallback local keyword/tracking manager"""
    def __init__(self):
        self.client = None
        if create_client and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_KEY:
            try:
                self.client: Client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
                print("[DB] Supabase Cloud DB 연동 성공")
            except Exception as e:
                print(f"[DB 경고] Supabase 연동 실패, 로컬 메모리 DB 모드로 구동: {e}")
        else:
            print("[DB] 로컬 메모리 키워드/추적 DB 모드로 구동")
            
        self.local_keywords = []
        self.local_logs = []

    def save_keyword_data(self, keyword: str, category: str = "detailing"):
        data = {
            "keyword": keyword,
            "category": category,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": "active"
        }
        if self.client:
            try:
                self.client.table(settings.STORE_KEYWORDS_TABLE).insert(data).execute()
                return True
            except Exception as e:
                print(f"[DB 경고] Supabase 저장 중 예외: {e}")
                
        self.local_keywords.append(data)
        return True

    def get_keywords(self, limit=40):
        if self.client:
            try:
                res = self.client.table(settings.STORE_KEYWORDS_TABLE).select("*").limit(limit).execute()
                if res.data:
                    return [item["keyword"] for item in res.data]
            except Exception:
                pass
        return [item["keyword"] for item in self.local_keywords[:limit]]

    def save_blog_post(self, payload: dict) -> bool:
        """완성 원고 메타를 Supabase(또는 로컬 로그)에 저장."""
        data = {
            "title": (payload.get("title") or "")[:200],
            "keyword": payload.get("keyword") or "",
            "product": payload.get("product") or "",
            "platform": payload.get("platform") or "",
            "youtube_url": payload.get("youtube_url") or "",
            "image_count": len(payload.get("images") or []),
            "char_count": len(payload.get("content") or ""),
            "provider": payload.get("provider") or "one_click",
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "status": payload.get("status") or "ready",
        }
        table = getattr(settings, "STORE_POSTS_TABLE", None) or "blog_posts"
        if self.client:
            try:
                self.client.table(table).insert(data).execute()
                return True
            except Exception as e:
                # 테이블 없으면 키워드 테이블에 요약만
                try:
                    self.save_keyword_data(data["keyword"] or data["title"], category="blog_post")
                except Exception:
                    pass
                print(f"[DB 경고] blog_posts 저장 스킵: {e}")
        self.local_logs.append(data)
        return True


db_manager = DatabaseManager()
