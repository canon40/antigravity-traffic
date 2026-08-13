import re
import os
import json
import time
import random
import uuid
import urllib.parse
import requests
from bs4 import BeautifulSoup
from app.config import settings
from app.llm_router import llm_router


def clean_markdown_and_prohibited_words(text: str) -> str:
    """마크다운 기호(#, *, **, -, >, `) 및 '서론', '본론', '결론' 단어 엄격 제거"""
    if not text:
        return ""
    text = re.sub(r'[#\*`>~\-_]{1,}', '', text)
    text = text.replace("서론", "시작하며").replace("본론", "핵심 내용").replace("결론", "마무리하며")
    return text.strip()


def filter_excluded_urls(text: str) -> str:
    """텍스트 내 블랙리스트 URL 완전 제거"""
    if not text:
        return ""
    for ex in getattr(settings, "EXCLUDED_URLS", []):
        text = text.replace(ex, "")
        text = text.replace(ex.rstrip('/'), "")
    return text.strip()


def safe_print(msg: str):
    try:
        print(msg)
    except Exception:
        try:
            print(msg.encode('ascii', 'ignore').decode('ascii'))
        except Exception:
            pass


class SEOAnalyzerAgent:
    """네이버 1~10위 상위 노출 포스팅 실시간 분석 에이전트"""

    @staticmethod
    def fetch_top_10_naver_posts(keyword: str) -> list:
        """하위 호환: 제목 문자열 리스트"""
        return [x.get("title", "") for x in SEOAnalyzerAgent.fetch_top_10_details(keyword) if x.get("title")]

    @staticmethod
    def fetch_top_10_details(keyword: str) -> list:
        """네이버 1~10위 제목+요약+링크 수집 (세련된 원고용)"""
        safe_print(f"[SEO 분석 에이전트] 네이버 상위 1~10위 '{keyword}' 심화 분석 시작...")
        posts = []

        naver_client_id = os.getenv("NAVER_CLIENT_ID", "")
        naver_client_secret = os.getenv("NAVER_CLIENT_SECRET", "")

        if naver_client_id and naver_client_secret:
            try:
                headers = {
                    "X-Naver-Client-Id": naver_client_id,
                    "X-Naver-Client-Secret": naver_client_secret,
                }
                url = f"https://openapi.naver.com/v1/search/blog.json?query={urllib.parse.quote(keyword)}&display=10&sort=sim"
                res = requests.get(url, headers=headers, timeout=4)
                if res.status_code == 200:
                    for item in res.json().get("items", []):
                        title = re.sub(r"<[^>]+>", "", item.get("title", "")).strip()
                        desc = re.sub(r"<[^>]+>", "", item.get("description", "")).strip()
                        posts.append({
                            "title": title,
                            "description": desc,
                            "link": item.get("link", ""),
                            "blogger": item.get("bloggername", ""),
                        })
            except Exception as e:
                safe_print(f"[SEO 분석 알림] API 조회 예외: {e}")

        if len(posts) < 5:
            try:
                search_url = f"https://search.naver.com/search.naver?where=blog&query={urllib.parse.quote(keyword)}"
                headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0"}
                res = requests.get(search_url, headers=headers, timeout=4)
                if res.status_code == 200:
                    soup = BeautifulSoup(res.text, "html.parser")
                    title_els = soup.select(".title_link, .api_txt_lines.total_tit, a.title_link")
                    desc_els = soup.select(".dsc_link, .api_txt_lines.dsc_txt, .total_dsc")
                    for i, el in enumerate(title_els[:10]):
                        title = el.get_text().strip()
                        desc = desc_els[i].get_text().strip() if i < len(desc_els) else ""
                        if title and not any(p["title"] == title for p in posts):
                            posts.append({"title": title, "description": desc, "link": el.get("href", ""), "blogger": ""})
            except Exception:
                pass

        if not posts:
            posts = [
                {"title": f"{keyword} 내돈내산 1개월 사용 후기 및 장단점 비교", "description": "시공 전후 비교와 유지기간 중심 후기", "link": "", "blogger": ""},
                {"title": f"초보자 셀프 시공 꿀팁 {keyword} 전후 비교", "description": "단계별 시공 실수 방지 팁", "link": "", "blogger": ""},
                {"title": f"가성비 1위 {keyword} 직접 써보고 느낀 솔직 리뷰", "description": "비용 대비 효과와 발수력 체감", "link": "", "blogger": ""},
                {"title": f"전문가 없이 끝내는 {keyword} 시공 노하우", "description": "탈지-도포-버핑 실전 순서", "link": "", "blogger": ""},
                {"title": f"장마철 발수력 극대화 {keyword} 셀프 케어법", "description": "우천 환경에서 관리 포인트", "link": "", "blogger": ""},
                {"title": f"{keyword} 샵 시공 vs 셀프 비용 비교", "description": "비용 절감과 품질 균형", "link": "", "blogger": ""},
                {"title": f"{keyword} 실패하지 않는 체크리스트", "description": "초보자가 놓치기 쉬운 준비물", "link": "", "blogger": ""},
                {"title": f"{keyword} 한 달 관리 루틴 공유", "description": "세차 주기와 재도포 타이밍", "link": "", "blogger": ""},
                {"title": f"{keyword} 광택 유지 비결 Q&A", "description": "자주 묻는 관리 질문 정리", "link": "", "blogger": ""},
                {"title": f"{keyword} 실제 발수 테스트 결과", "description": "물방울 테스트와 슬릭감 후기", "link": "", "blogger": ""},
            ]

        safe_print(f"[SEO 분석 에이전트] 상위 노출 심화 데이터 {len(posts)}개 수집 완료!")
        return posts[:10]


class DynamicProductKeywordManager:
    """퍼마코트(자동차/바이크) · 듀라코트(리빙) + 검색 유입글 슬레이트."""

    # 일일 배치 고정 5슬롯 (플랫폼당 5개 발행용)
    PRODUCT_LIVING = {
        "name": "듀라코트 리빙코트",
        "type": "가정용 생활 코팅제 (수전·식탁·원목·유리·거울·가구·가전 셀프)",
        "slot": "living",
        "brand_en": "DuraCoat",
        "product_en": "LIVINGCOAT",
        "label_ko": "프리미엄 가정용 코팅제",
        "slogan_ko": "하나로 시작해, 집 안 전체로",
        "volume": "3.38oz / 100ml",
        "hero_image": "assets/products/duracoat_livingcoat_hero.png",
        "keywords": [
            "친환경 무취 셀프 코팅 추천",
            "전셋집 벽 가구 오염 셀프 코팅",
            "벽지 오염 방지 리빙코트",
            "아이 있는 집 냄새 없는 코팅",
            "듀라코트 리빙코트 가죽 소파 코팅 내돈내산 후기",
            "식탁 세라믹 원목 상판 셀프 코팅 관리법",
            "싱크대 상판 오염 방지 듀라코트 셀프시공",
            "가전제품 먼지 방지 광택 복원 코팅",
            "인덕션 상판 지문 방지 리빙코트 후기",
            "욕실 선반 물때 방지 리빙코트",
            "아이 있는 집 가구 오염 방지 팁",
            "원목 테이블 스크래치 방지 코팅",
            "냉장고 문짝 지문 덜 묻는 관리법",
            "거실 가구 오일때 방지 셀프 코팅",
            "하나로 시작해 집 안 전체 리빙코트 후기",
            "프리미엄 가정용 코팅제 100ml 셀프시공",
        ],
    }
    PRODUCT_CAR = {
        "name": "퍼마코트 자동차",
        "type": "차량 유리막(퀵/티탄/레진). 유리·휠·플라스틱·차체·엔진룸. 하이브리드 폴리실라잔 15%↑, 발수 기본 6개월",
        "slot": "car",
        "keywords": [
            "자동차 발수코팅제",
            "셀프 유리막코팅",
            "자동차 광택제 추천",
            "장마철 차량 관리",
            "퍼마코트 자동차 셀프 유리막 코팅 후기",
            "자동차 잔스크래치 제거 광택제 추천",
            "신차 도막 보호 셀프 발수 코팅제",
            "검은색 차 광택 유지 퍼마코트 시공법",
            "세차 시간 절약하는 유리막 코팅",
            "비 오는 날 발수코팅 효과 테스트",
            "화이트 차량 황변 방지 셀프 코팅",
            "중고차 도장면 살리는 유리막 시공",
            "셀프 유리막코팅 실패 원인 체크리스트",
            "주차장 먼지 덜 타는 코팅 관리법",
        ],
    }
    PRODUCT_BIKE = {
        "name": "퍼마코트 바이크",
        "type": "바이크 유리막(퀵/티탄/레진). 자동차와 동일 배합·발수 기본 6개월",
        "slot": "bike",
        "keywords": [
            "오토바이 유리막코팅",
            "바이크 광택제",
            "바이크 녹 방지",
            "오토바이 세차용품",
            "오토바이 바이크 셀프 유리막 코팅 꿀팁",
            "바이크 카울 광택 헬멧 쉴드 발수코팅",
            "오토바이 주말 투어 필수 퍼마코트",
            "바이크 체인 외장 잔스크래치 보호",
            "바이크 셀프 세차 후 광택 코팅 후기",
            "스쿠터 플라스틱 카울 광택 복원",
            "헬멧 쉴드 빗물 발수 코팅 방법",
            "바이크 투어링 전 빠른 디테일링",
            "오토바이 크롬 부품 부식 방지 팁",
            "바이크 야외 주차 시 코팅 유지법",
        ],
    }
    # 검색 유입용 — 제품명보다 '문제 해결·궁금증' 키워드로 블로그를 찾게 만듦
    PRODUCT_TRAFFIC_HOME = {
        "name": "듀라코트 리빙코트",
        "type": "라이프·영화·책·드라마·애니·깨알상식 (검색 유입, 홍보 10% 이하)",
        "slot": "traffic_home",
        "brand_en": "DuraCoat",
        "product_en": "LIVINGCOAT",
        "label_ko": "프리미엄 가정용 코팅제",
        "slogan_ko": "하나로 시작해, 집 안 전체로",
        "volume": "3.38oz / 100ml",
        "hero_image": "assets/products/duracoat_livingcoat_hero.png",
        "keywords": [
            "2026 드라마 정주행 전에 알면 좋은 배경 상식",
            "영화 한 편에서 살림 습관으로 가져올 장면",
            "책 한 권 읽고 바로 쓰는 주말 루틴",
            "애니 명장면이 알려주는 정리 습관",
            "직장인 점심 깨알 상식 모음",
            "아이 있는 집 식탁 오염 방지 체크리스트",
            "욕실 물때 안 생기게 하는 현실적인 방법",
        ],
    }
    PRODUCT_TRAFFIC_AUTO = {
        "name": "퍼마코트 자동차",
        "type": "여행·맛집·캠핑·내돈내산 (검색 유입, 홍보 10% 이하)",
        "slot": "traffic_auto",
        "keywords": [
            "내돈내산 근교 산행 코스 하루 일정",
            "바다 드라이브 데이트 코스 실수 노트",
            "캠핑장 첫날 저녁 메뉴 실패담",
            "식도락 여행 줄 서는 집 vs 건너뛴 집",
            "비 오는 날 실내 데이트 코스 체크",
            "장마철 발수 안 되는 차 관리법",
            "초보 운전자 도장면 보호 시작 가이드",
        ],
    }

    PRODUCTS = [
        PRODUCT_LIVING,
        PRODUCT_CAR,
        PRODUCT_BIKE,
        PRODUCT_TRAFFIC_HOME,
        PRODUCT_TRAFFIC_AUTO,
    ]

    # 한 번에 올리는 고유 5글 구성
    DAILY_BATCH_SLOTS = [
        PRODUCT_LIVING,
        PRODUCT_CAR,
        PRODUCT_BIKE,
        PRODUCT_TRAFFIC_HOME,
        PRODUCT_TRAFFIC_AUTO,
    ]

    _CURSOR_FILE = None

    @classmethod
    def _cursor_path(cls):
        if cls._CURSOR_FILE is None:
            try:
                from app.paths import PROJECT_ROOT

                cls._CURSOR_FILE = PROJECT_ROOT / "data" / "product_slot_cursor.json"
            except Exception:
                from pathlib import Path

                cls._CURSOR_FILE = Path(__file__).resolve().parents[2] / "data" / "product_slot_cursor.json"
        return cls._CURSOR_FILE

    @classmethod
    def slot_cursor(cls) -> int:
        try:
            p = cls._cursor_path()
            if p.is_file():
                return int(json.loads(p.read_text(encoding="utf-8")).get("i", 0) or 0) % max(
                    1, len(cls.DAILY_BATCH_SLOTS)
                )
        except Exception:
            pass
        return 0

    @classmethod
    def advance_slot_cursor(cls, n: int = 1) -> int:
        nslots = max(1, len(cls.DAILY_BATCH_SLOTS))
        nxt = (cls.slot_cursor() + max(1, int(n or 1))) % nslots
        try:
            p = cls._cursor_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"i": nxt}, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
        return nxt

    @classmethod
    def infer_product_from_text(cls, text: str) -> dict:
        """키워드/카테고리로 리빙·자동차·바이크·유입 제품을 고른다. 애매하면 커서 슬롯."""
        t = (text or "").strip()
        if not t:
            return dict(cls.DAILY_BATCH_SLOTS[cls.slot_cursor()])
        head = t.split()[0]
        blob = t.lower()
        if head in ("유입",) or t.startswith("유입"):
            if any(x in blob for x in ("바이크", "오토바이", "헬멧", "스쿠터", "카울")):
                return dict(cls.PRODUCT_BIKE)
            if any(x in blob for x in ("자동차", "세차", "도장", "신차", "중고차")):
                return dict(cls.PRODUCT_TRAFFIC_AUTO)
            return dict(cls.PRODUCT_TRAFFIC_HOME)
        if head in ("바이크",) or t.startswith("바이크"):
            return dict(cls.PRODUCT_BIKE)
        if head in ("자동차",) or t.startswith("자동차"):
            return dict(cls.PRODUCT_CAR)
        if head in ("리빙코트", "리빙") or t.startswith("리빙"):
            return dict(cls.PRODUCT_LIVING)
        if any(x in blob for x in ("바이크", "오토바이", "헬멧", "스쿠터", "카울")):
            return dict(cls.PRODUCT_BIKE)
        if re.search(
            r"(자동차|차량|세차|도장|유리막|퍼마코트|신차|중고차|발수|범퍼|검은색\s*차|화이트\s*차)",
            blob,
        ):
            return dict(cls.PRODUCT_CAR)
        if any(
            x in blob
            for x in ("소파", "싱크", "인덕션", "리빙", "가구", "욕실", "가전", "듀라", "식탁", "가죽")
        ):
            return dict(cls.PRODUCT_LIVING)
        if any(x in blob for x in ("물때", "궁금", "왜 ", "언제 ")):
            return dict(cls.PRODUCT_TRAFFIC_HOME)
        return dict(cls.DAILY_BATCH_SLOTS[cls.slot_cursor()])

    @classmethod
    def all_keyword_pairs(cls) -> list:
        pairs = []
        for prod in cls.PRODUCTS:
            for kw in prod["keywords"]:
                pairs.append({"product": prod, "keyword": kw})
        return pairs

    _ANGLE_SUFFIXES = (
        "실사용 후기",
        "체크리스트",
        "비용비교",
        "한달 후기",
        "초보가이드",
        "Q&A",
    )

    @classmethod
    def _keyword_stem(cls, kw: str) -> str:
        s = re.sub(r"\s*\([^)]*\)", " ", kw or "")
        for suf in cls._ANGLE_SUFFIXES:
            s = s.replace(suf, " ")
        return re.sub(r"\s+", " ", s).strip()[:28]

    @classmethod
    def _pick_keyword(cls, prod: dict, exclude: set, index: int = 0) -> str:
        exclude = exclude or set()
        stems = {cls._keyword_stem(x) for x in exclude if x}
        kws = list(prod.get("keywords") or [])
        if not kws:
            return prod.get("name") or "코팅 관리 가이드"
        n = len(kws)
        ordered = kws[index % n :] + kws[: index % n]
        for kw in ordered:
            if kw not in exclude and cls._keyword_stem(kw) not in stems:
                return kw
        for j in range(n):
            cand = kws[(index + j + 3) % n]
            if cls._keyword_stem(cand) not in stems:
                return cand
        alts = ["주말 시공 가이드", "초보 실패 방지", "비용·시간 비교", "한 달 유지 관리", "실전 Q&A"]
        return f"{prod.get('name') or '코팅'} {alts[index % len(alts)]}"

    @classmethod
    def product3_traffic2_batch(cls, exclude: set = None, count: int = 5) -> list:
        """고정 순서: 리빙코트 → 퍼마 자동차 → 퍼마 바이크 → 유입2."""
        exclude = set(exclude or [])
        n = max(1, min(25, int(count or 5)))
        out = []
        for i in range(n):
            item = cls.get_daily_batch_slot(i, exclude=exclude)
            exclude.add(item["keyword"])
            try:
                exclude.add(cls._keyword_stem(item["keyword"]))
            except Exception:
                pass
            out.append(item)
        return out

    @classmethod
    def get_daily_batch_slot(cls, index: int = 0, exclude: set = None) -> dict:
        """일일 5슬롯 고정: 리빙·자동차·바이크 + 유입글 2. 커서는 키워드만 회전."""
        exclude = set(exclude or [])
        try:
            from app.content_memory import recent_keywords

            recent = recent_keywords(40)
            exclude |= {str(x).split(" (")[0].strip() for x in recent if x}
            exclude |= {cls._keyword_stem(str(x)) for x in recent if x}
        except Exception:
            pass
        slots = cls.DAILY_BATCH_SLOTS
        prod = slots[int(index or 0) % len(slots)]
        kw = cls._pick_keyword(prod, exclude, int(index or 0) + cls.slot_cursor())
        return {"product": dict(prod), "keyword": kw, "slot": prod.get("slot") or ""}

    @classmethod
    def get_rotated_product_and_keyword(cls, index: int = 0, exclude: set = None) -> dict:
        exclude = exclude or set()
        # 0~4는 일일 슬레이트 우선
        if index < len(cls.DAILY_BATCH_SLOTS):
            return cls.get_daily_batch_slot(index, exclude=exclude)
        pairs = cls.all_keyword_pairs()
        ordered = pairs[index % len(pairs) :] + pairs[: index % len(pairs)]
        for item in ordered:
            if item["keyword"] not in exclude:
                return item
        base = pairs[index % len(pairs)]
        suffix = ["실사용 후기", "체크리스트", "비용비교", "한달 후기", "초보가이드", "Q&A"][index % 6]
        return {
            "product": base["product"],
            "keyword": f"{base['keyword']} {suffix}",
        }


class HumanizedCopywriter:
    """네이버 1~10위 상위 노출 포스팅 구조 벤치마킹 카피라이팅 엔드투엔드 엔진"""
    
    AGE_PERSONAS = {
        "20s": {
            "tone": "트렌디하고 감성적인 숏폼·인스타 후기 어조",
            "focus": "가성비, 쉬운 셀프 시공, 사진 잘 나오는 광택",
        },
        "30-40s": {
            "tone": "실용적이고 체계적인 비교 리뷰 어조",
            "focus": "가족 안전, 시간 절약, 내구성·유지비",
        },
        "50s+": {
            "tone": "차분하고 명확한 실사용 후기 어조",
            "focus": "쉬운 작업성, 변색·오염 방지, 오래가는 관리",
        },
        "parent": {
            "tone": "육아·살림에 바쁜 부모의 현실 공감 어조",
            "focus": "아이 있는 집 안전, 빠른 청소, 주방·욕실 오염 예방",
        },
        "diy_beginner": {
            "tone": "초보도 따라 하는 친절한 튜토리얼 어조",
            "focus": "준비물, 실패 포인트, 3단계 시공 체크리스트",
        },
        "office": {
            "tone": "퇴근 후 30분 루틴을 찾는 직장인 어조",
            "focus": "짧은 시간 시공, 주말 없이 관리, 가성비 제품 선택",
        },
    }

    PERSONA_ROTATION = ["20s", "30-40s", "50s+", "parent", "diy_beginner", "office"]

    @staticmethod
    def generate_image_url(keyword_en: str, pos_name: str = "middle", index: int = 0) -> str:
        prompt = f"professional detailing {keyword_en} {pos_name} view step {index}"
        encoded_prompt = urllib.parse.quote(prompt)
        seed = int(time.time() * 1000) % 100000 + index * 17
        return f"https://pollinations.ai/p/{encoded_prompt}?width=1200&height=800&seed={seed}&nologo=true"

    @staticmethod
    def generate_hashtags(platform: str, product_name: str, keyword: str) -> str:
        tags = [
            f"#{product_name.replace(' ', '')}",
            f"#{keyword.replace(' ', '')}",
            "#셀프세차", "#유리막코팅", "#광택제추천", "#디테일링", "#자동차용품",
            "#셀프시공", "#발수코팅", "#차량관리", "#셀프디테일링", "#셀프광택",
            "#자동차광택", "#신차관리", "#세차용품", "#셀프유리막", "#광택복원",
            "#내돈내산후기", "#세차스타그램", "#차스타그램", "#퍼마코트", "#듀라코트"
        ]
        try:
            from app.content.livingcoat_brand import is_livingcoat, LIVINGCOAT_BRAND

            if is_livingcoat(product_name, "", keyword):
                tags = [
                    f"#{product_name.replace(' ', '')}",
                    f"#{keyword.replace(' ', '')[:28]}",
                    "#프리미엄가정용코팅제",
                    "#홈케어",
                    "#셀프코팅",
                    "#주방코팅",
                    "#가구코팅",
                    "#가전관리",
                    "#내돈내산후기",
                    "#듀라코트",
                    "#리빙코트",
                    "#LIVINGCOAT",
                    "#하나로시작해집안전체로",
                ] + list(LIVINGCOAT_BRAND.get("hashtags_extra") or [])
        except Exception:
            pass
        seen, out = set(), []
        for t in tags:
            if t and t not in seen:
                seen.add(t)
                out.append(t)
        return " ".join(out[:18])

    def generate_humanized_article(self, product: dict, keyword: str, platform: str = "네이버 블로그", target_age: str = "30-40s") -> dict:
        from app.content_memory import (
            is_duplicate,
            remember_post,
            enforce_char_range,
            length_ok,
            MIN_CHARS,
            MAX_CHARS,
        )
        prod_name = product.get("name", "퍼마코트 코팅제")
        try:
            from app.content.product_content_manager import lock_job_resources

            _locked = lock_job_resources(prod_name, keyword)
            prod_name = _locked["product_name"]
            product = dict(product)
            product["name"] = prod_name
            if not product.get("slot"):
                product["slot"] = _locked.get("slot") or ""
            # 정보성: 검색 키워드를 장면 키워드로 덮지 않음
            if not (keyword or "").strip():
                keyword = _locked.get("scene_keyword") or keyword
        except Exception:
            pass
        prod_type = product.get("type", "디테일링 유리막 코팅제")
        try:
            from app.content.product_truth import product_system_blurb

            prod_type = f"{prod_type}. {product_system_blurb(str(product.get('slot') or ''))}"
        except Exception:
            pass
        try:
            from app.research.notebooklm import research_context

            _nlm = research_context()
            if _nlm:
                prod_type = f"{prod_type}\n\n[NotebookLM 클리퍼 리서치]\n{_nlm[:1800]}"
        except Exception:
            pass
        traffic_mode = str(product.get("slot") or "").startswith("traffic") or ("유입" in prod_type) or ("궁금증" in prod_type) or ("라이프" in prod_type) or ("여행" in prod_type)
        persona = self.AGE_PERSONAS.get(target_age, self.AGE_PERSONAS["30-40s"])
        if target_age not in self.AGE_PERSONAS:
            # 알 수 없는 키면 순환 페르소나에서 선택
            target_age = self.PERSONA_ROTATION[abs(hash(keyword)) % len(self.PERSONA_ROTATION)]
            persona = self.AGE_PERSONAS[target_age]

        top_details = SEOAnalyzerAgent.fetch_top_10_details(keyword)
        top_benchmarks = [p.get("title", "") for p in top_details]
        benchmarks_str = "\n".join(
            [f"{i+1}위 제목: {p.get('title','')}\n   요약: {p.get('description','')[:180]}" for i, p in enumerate(top_details[:10])]
        )

        # 상위글 공통 패턴에서 이번 글만의 차별 각도 선택
        angles = [
            "샵 시공 대비 셀프 비용·시간 비교",
            "초보가 실패하는 포인트와 해결법",
            "시공 전후 발수/광택 체감 중심",
            "계절(장마/자외선) 환경별 관리법",
            "준비물 체크리스트와 실제 소요시간",
            "한 달 유지력과 재시공 타이밍",
            "제품 선택 기준과 대안 비교",
            "자주 묻는 질문(Q&A) 형 정리",
        ]
        plat_key = str(product.get("platform_key") or platform or "")
        unique_seed = abs(hash(f"{keyword}|{plat_key}|{target_age}|{time.time_ns()}|{uuid.uuid4().hex[:8]}")) % 100000
        # 같은 키워드라도 플랫폼·시드마다 다른 각도
        angle = angles[(hash(keyword + plat_key + target_age) + unique_seed) % len(angles)]
        try:
            from app.content.cross_platform_seo import pick_intent

            seo_intent = pick_intent(keyword, unique_seed, prod_name)
        except Exception:
            seo_intent = "guide"
        safe_print(
            f"[카피] 차별각도 «{angle}» intent={seo_intent} seed={unique_seed} plat={plat_key or platform}"
        )

        img_middle_1 = ""
        img_middle_2 = ""
        img_end = ""
        # 이미지는 하이퍼리얼 prepare_post_images()에서 생성·중복검사
        hashtags = self.generate_hashtags(platform, prod_name, keyword)

        from app.product_links import resolve_store_link, comment_funnel_text, attach_link_to_article

        store_link = resolve_store_link(prod_name, keyword, fallback=settings.STORE_LINK or "")
        plat_u = (platform or "").upper()
        is_naver_plat = "NAVER" in plat_u or "네이버" in (platform or "")
        # 네이버: 기본 본문에 구매 URL 포함(+첫댓글) / NAVER_STORE_IN_BODY=0 이면 댓글만
        naver_in_body = (os.getenv("NAVER_STORE_IN_BODY") or "1").strip().lower() not in (
            "0",
            "false",
            "no",
            "off",
        )
        if is_naver_plat and naver_in_body and store_link:
            store_prompt_line = (
                f"마무리에 공식 스토어 구매 안내를 넣고, 아래 구매 링크를 그대로 한 줄로 넣으세요.\n"
                f"구매 링크: {store_link}"
            )
        elif is_naver_plat:
            store_prompt_line = (
                "중요: 본문에 스마트스토어/쿠팡/외부 판매 URL을 넣지 마세요. "
                "구매 안내는 '첫 고정 댓글용 문장'만 별도로 짧게 제안하세요."
            )
        else:
            store_prompt_line = (
                f"마무리에 공식 스토어 구매 안내를 자연스럽게 넣으세요. "
                f"구매 링크(그대로 사용): {store_link or '(설정에서 STORE_LINK_* 확인)'}"
            )

        info_extra = (
            f"[정보성 유입 글 — 광고 금지] 듀라코트 리빙코트·퍼마코트 자동차·퍼마코트 바이크도 "
            f"스펙 홍보가 아니라 검색 궁금증(왜/방법/비교/실패)을 푸는 가이드로 씁니다. "
            f"'{prod_name}'은 실사용 예시·수치 근거로만 1~4회. "
            f"{'이 플랫폼(' + platform + ') 전용 문장·사례.' if traffic_mode else '제품글도 정보성 톤 유지.'} "
            "1~10위 문장 복사 금지. 빠뜨린 원인·오해·비용/시간을 이번 글에서만 채우세요."
        )

        agent_sys = ""
        try:
            from agents_config import get_prompt

            agent_sys = get_prompt("content")
        except Exception:
            agent_sys = ""

        agent_prefix = ""
        if agent_sys:
            agent_prefix = "### 시스템 지침(콘텐츠 에이전트)\n" + agent_sys + "\n\n"

        store_rule = (
            "본문 마무리에 스마트스토어 구매 링크를 그대로 포함"
            if (is_naver_plat and naver_in_body and store_link) or not is_naver_plat
            else "본문에 URL·스마트스토어 링크 금지(구매는 첫 댓글 안내)"
        )

        prompt = f"""
{agent_prefix}당신은 2026 네이버·구글·티스토리 상위 노출용 정보성 가이드 작가입니다.
제품 광고가 아니라, 조회·방문이 많은 '왜/방법/비교/실패' 정보 글로 쓰세요.

제품(예시로만): {prod_name} ({prod_type})
플랫폼: {platform}
핵심 키워드: {keyword}  ← 제목·본문 앞쪽에 자연 배치
타겟: {target_age} / {persona['tone']}
강조: {persona['focus']}
이번 글 차별 각도: {angle}
유니크 시드: {unique_seed}
{store_prompt_line}
{info_extra}

[네이버 검색 1~10위 벤치마킹]
{benchmarks_str}

작성 규칙
1. 마크다운 기호(#, *, **, -, >, `) 사용 금지. 대신 줄바꿈과 '1.' '2.' 번호만 사용
2. '서론','본론','결론' 단어 금지
3. 도입부 2~3문장 안에 검색 질문에 대한 결론+숫자(분·만 원·개월)를 먼저 제시
4. 반드시 포함: 원인/오해, 비용·시간 비교, 3개월 실사용, 3단계, FAQ 2문항, 준비물 체크
5. 상위글보다 구체적 수치/시간/감각 묘사. 중복 템플릿·'추가 메모' 반복 금지
6. 분량 {MIN_CHARS}~{MAX_CHARS}자. '추가 메모:' 문구 절대 사용 금지
7. 키워드 '{keyword}'를 자연스럽게 3~6회 (도배 금지)
8. 문단을 빈 줄로 4~6개 구간 (사진 삽입용)
9. {store_rule}
10. 이전에 쓴 글과 문장·구성이 겹치면 안 됨
11. 페르소나({target_age}): {persona['tone']} / 강조={persona['focus']}
12. 정보성: 공감 훅 + 실패 원인 + 바로 따라 할 행동. '지금 구매/최저가/무조건' 금지
13. 제품 '{prod_name}'은 실사용 예시로만. 스펙 나열·구매 압박 금지
14. 정보성 점수 목표 80~99점(두괄식·FAQ·단계·비교·수치·키워드). 100점 광고글·80점 미만은 발행 안 함
15. 제품이 자동차·퍼마코트·유리막이면 주방·싱크·소파·리빙코트·가정용 이야기를 쓰지 말 것. 도장·세차·범퍼·발수만.
16. 제품이 바이크·헬멧이면 주방·리빙 금지. 카울·헬멧·바이크 페인트만.
17. 제품이 리빙코트·듀라코트이면 자동차 유리막 시공 말투 금지. 키워드 표면(식탁·싱크·소파 등)만.
18. 키워드 '{keyword}'가 가리키는 장면만 쓸 것. 다른 카테고리 제품을 끌어오지 말 것.
19. 제목은 방법/이유/해결/가이드/체크리스트/비교. 페인포인트를 긁는 검색 CTR 제목.
20. 네이버+구글+티스토리 공통: 첫 2~3줄 결론+수치, 본문 1.2.3. 단계와 비교표(구분|샵|셀프).
"""
        try:
            from app.content.product_content_manager import seo_prompt_block

            seo_blk = seo_prompt_block(prod_name, keyword)
            if seo_blk:
                prompt = f"{prompt.rstrip()}\n\n{seo_blk}\n"
        except Exception:
            pass
        try:
            from app.content.cross_platform_seo import cross_platform_seo_prompt

            xp = cross_platform_seo_prompt(keyword, prod_name, seo_intent, platform)
            if xp:
                prompt = f"{prompt.rstrip()}\n\n{xp}\n"
        except Exception:
            pass
        try:
            from app.content.livingcoat_brand import brand_prompt_block

            brand_blk = brand_prompt_block(prod_name, str(product.get("slot") or ""), keyword)
            if brand_blk:
                prompt = f"{prompt.rstrip()}\n\n{brand_blk}\n"
        except Exception:
            pass
        # 매장/로컬 유입형 (Gems 시연 구조) — STORE_BLOG_MODE=1
        if (os.getenv("STORE_BLOG_MODE") or "").strip().lower() in ("1", "true", "yes", "on"):
            try:
                from app.content.store_blog_template import store_blog_skeleton

                sk = store_blog_skeleton(keyword, store_name=prod_name)
                prompt = (
                    prompt.rstrip()
                    + "\n\n[매장형 구조 강제]\n"
                    + sk["gem_prompt"]
                    + "\n본문에 '[GIF 넣을 위치]' '[사진 넣을 위치]' 문구를 그대로 남겨 두세요.\n"
                )
            except Exception:
                pass
        try:
            from app.deep_research import enrich_blog_prompt

            prompt = enrich_blog_prompt(prompt, keyword, prod_name)
        except Exception:
            pass

        try:
            from app.obsidian_memory import load_prompt_context, search_context

            obs_ctx = load_prompt_context(keyword, prod_name)
            if obs_ctx:
                prompt = f"{prompt.rstrip()}\n\n{obs_ctx}\n"
            extra = search_context(keyword, max_files=4, max_chars=3000)
            if extra:
                prompt = f"{prompt.rstrip()}\n\n[관련 Vault 노트]\n{extra}\n"
        except Exception:
            pass

        # 1) Open WebUI / Obsidian / MarkText 원고 폴더 — 품질 통과 시 즉시 사용
        inbox_path = ""
        cleaned_text = ""
        try:
            from app.writer_inbox import pick_inbox_article, mark_inbox_used, ensure_inbox

            inbox_off = (os.getenv("WRITER_INBOX_DISABLE") or "0").strip().lower() in (
                "1",
                "true",
                "yes",
                "on",
            )
            if inbox_off:
                raise RuntimeError("WRITER_INBOX_DISABLE")
            ensure_inbox()
            picked = pick_inbox_article(product=prod_name, keyword=keyword, min_chars=MIN_CHARS, min_score=80)
            if picked and (picked.get("content") or "").strip():
                if is_duplicate(
                    keyword="",
                    title=str(picked.get("title") or ""),
                    content=str(picked.get("content") or ""),
                ):
                    safe_print(
                        f"[카피] inbox 제목/본문 중복 → 폐기 «{(picked.get('title') or '')[:36]}»"
                    )
                    picked = None
                    cleaned_text = ""
                    inbox_path = ""
            if picked and (picked.get("content") or "").strip():
                safe_print(
                    f"[카피] ★ writer_inbox 원고 채택 (로컬 작성) "
                    f"q={picked.get('quality_score')} «{picked.get('title','')[:36]}»"
                )
                cleaned_text = filter_excluded_urls(
                    clean_markdown_and_prohibited_words(picked["content"])
                )
                cleaned_text = re.sub(r"https?://smartstore\.naver\.com\S+", "", cleaned_text, flags=re.I)
                inbox_path = picked.get("path") or ""
                if picked.get("title"):
                    # 아래에서 제목 재생성 대신 inbox 제목 사용하도록 시드
                    keyword = picked.get("keyword") or keyword
                llm_router.active_provider = "writer_inbox"
        except Exception as e:
            safe_print(f"[카피] inbox 스킵: {e}")
            cleaned_text = ""
            inbox_path = ""

        if not cleaned_text:
            safe_print(f"[카피] 멀티에이전트 원고 생성 (task=blog_copy, {MIN_CHARS}~{MAX_CHARS}자, 중복금지)...")
            cleaned_text = ""
            # 2) 노트북 LLM 먼저 → 품질 좋으면 채택, 아니면 클라우드
            import os as _os

            _os.environ["LOCAL_IF_GOOD"] = _os.getenv("LOCAL_IF_GOOD") or "1"
            for attempt in range(1, 5):
                # 1차는 로컬 기회, 이후·실패 시 클라우드
                if attempt == 1 and (_os.getenv("LOCAL_IF_GOOD") or "1").strip() not in ("0", "false"):
                    _os.environ.pop("AGENT_PREFER_CLOUD", None)
                elif attempt >= 2:
                    _os.environ["AGENT_PREFER_CLOUD"] = "1"
                raw_text = llm_router.generate_text(
                    prompt
                    if attempt == 1
                    else (
                        prompt
                        + f"\n추가: {attempt}차 재작성. 분량 {MIN_CHARS}~{MAX_CHARS}자. '추가 메모' 금지. 각도={angles[(unique_seed+attempt)%len(angles)]}"
                    ),
                    task="blog_copy",
                    min_chars=MIN_CHARS - 200,
                )
                cleaned_text = filter_excluded_urls(clean_markdown_and_prohibited_words(raw_text))
                cleaned_text = re.sub(r"(?:\n*추가 메모:.*)+", "", cleaned_text)
                cleaned_text = re.sub(r"https?://smartstore\.naver\.com\S+", "", cleaned_text, flags=re.I)
                provider = getattr(llm_router, "active_provider", "") or ""
                if raw_text:
                    safe_print(f"[카피] 제공자: {provider} / {len(cleaned_text)}자 (시도 {attempt})")
                # 로컬이 길면 품질 선검사 — 통과 시 즉시 채택
                if provider.startswith("ollama:") and len(cleaned_text) >= MIN_CHARS - 100:
                    from app.quality_gate import score_blog_article as _score

                    _q = _score(cleaned_text, keyword=keyword, product=prod_name, title="")
                    if int(_q.get("score") or 0) >= 90:
                        safe_print(f"[카피] ★ 노트북 LLM 품질 통과 q={_q.get('score')} — 이 글 사용")
                        break
                    safe_print(f"[카피] 노트북 LLM 품질 {_q.get('score')}/90 → 클라우드/재시도")
                    cleaned_text = ""
                    _os.environ["AGENT_PREFER_CLOUD"] = "1"
                    continue
                if provider == "offline" or len(cleaned_text) < 400:
                    safe_print("[카피] offline/단문 감지 → Self-Heal 자동 복구")
                    try:
                        from app.self_heal_agent import heal_for_symptom

                        heal_for_symptom("offline", f"provider={provider} chars={len(cleaned_text)}")
                        _os.environ["AGENT_PREFER_CLOUD"] = "1"
                    except Exception as e:
                        safe_print(f"[카피] Self-Heal 예외: {e}")
                    cleaned_text = ""
                    continue
                # 본문 해시/전문만 중복 검사 (키워드 재사용은 허용)
                if cleaned_text and is_duplicate(keyword="", title="", content=cleaned_text):
                    safe_print("[카피] 본문 중복 → 재작성")
                    cleaned_text = ""
                    continue
                if cleaned_text and len(cleaned_text) >= MIN_CHARS - 100:
                    break

        if not cleaned_text or len(cleaned_text) < MIN_CHARS - 100:
            safe_print("[카피라이팅 에이전트] 에이전트 응답 미흡 → SEO 퍼널 템플릿 생성")
            cleaned_text = self._unique_fallback_article(prod_name, keyword, angle, unique_seed)

        cleaned_text = self.ensure_article_length(
            cleaned_text, prod_name, keyword, angle, unique_seed, MIN_CHARS, MAX_CHARS
        )
        safe_print(f"[카피] 최종 분량 {len(cleaned_text)}자 (목표 {MIN_CHARS}~{MAX_CHARS})")

        # 정보성 게이트 — 80~99만 발행
        from app.quality_gate import (
            score_blog_article,
            info_band_ok,
            INFO_SCORE_MIN,
            INFO_SCORE_MAX,
            ensure_informational_body,
            base_keyword,
        )

        score_kw = base_keyword(keyword)
        q = score_blog_article(cleaned_text, keyword=score_kw, product=prod_name, title="")
        if not info_band_ok(q.get("score")):
            safe_print(
                f"[카피] 정보성 {q['score']}점 (목표 {INFO_SCORE_MIN}~{INFO_SCORE_MAX}) "
                f"→ 보강 ({', '.join(q.get('reasons') or [])})"
            )
            cleaned_text = ensure_informational_body(
                cleaned_text, keyword=score_kw or keyword, product=prod_name
            )
            if score_kw and cleaned_text.count(score_kw) < 2:
                cleaned_text = (
                    f"{score_kw}, 결론부터 말하면 원인 파악 후 15~30분 셀프가 현실적입니다.\n\n"
                    + cleaned_text
                )
            cleaned_text = self.ensure_article_length(
                cleaned_text, prod_name, keyword, angle, unique_seed + 7, MIN_CHARS, MAX_CHARS
            )
            if "FAQ" not in cleaned_text:
                cleaned_text = self.ensure_article_length(
                    cleaned_text + "\n\n" + self._unique_fallback_article(prod_name, keyword, angle, unique_seed + 3),
                    prod_name, keyword, angle, unique_seed + 3, MIN_CHARS, MAX_CHARS,
                )
            q = score_blog_article(cleaned_text, keyword=score_kw, product=prod_name, title="")
            safe_print(f"[카피] 정보성 재평가 {q['score']}점 band={q.get('band')}")

        # 제목: 자연스러운 CTR 패턴만 (숫자·시드 붙이지 않음)
        title = ""
        for ti in range(24):
            candidate = clean_markdown_and_prohibited_words(
                self._craft_title(
                    keyword, top_benchmarks, unique_seed + ti * 17, angle=angle, product_name=prod_name
                )
            )
            candidate = re.sub(r"\s*\d{2,6}\s*", " ", candidate).strip()
            candidate = re.sub(r"\s+", " ", candidate)
            if candidate and not is_duplicate(keyword="", title=candidate, content=""):
                title = candidate
                break
        if not title:
            # 숫자 없이 각도만 바꿔 자연 제목
            alts = [
                f"{keyword} 솔직 후기",
                f"{keyword} 실사용 정리",
                f"{keyword} 초보 시공 팁",
                f"{keyword} 전후 비교",
                f"{keyword} 가성비 체크",
                f"{angle}로 본 {keyword}" if angle else f"{keyword} 관리 가이드",
            ]
            for cand in alts:
                cand = clean_markdown_and_prohibited_words(cand)[:40].strip()
                if cand and not is_duplicate(keyword="", title=cand, content=""):
                    title = cand
                    break
            if not title:
                title = alts[unique_seed % len(alts)][:40]

        final_keyword = keyword
        # 키워드 이력 중복이어도 본문 각도로 차별 — 키워드에 숫자 붙이지 않음
        if is_duplicate(keyword=keyword, title="", content=""):
            final_keyword = f"{keyword} ({angle})" if angle else keyword
            safe_print(f"[카피] 키워드 이력 중복 → 각도 차별 '{final_keyword}'")

        if is_duplicate(keyword="", title=title, content=cleaned_text):
            safe_print("[카피] 최종 제목/본문 중복 → 본문 재패치 (제목에 숫자 금지)")
            title_alts = [
                f"{keyword} 일주일 써보니",
                f"{keyword} 실패 막은 방법",
                f"{keyword} 비용·시간 정리",
                f"{keyword} 집에서 바로 하는 법",
            ]
            for cand in title_alts:
                if not is_duplicate(keyword="", title=cand, content=""):
                    title = cand
                    break
            cleaned_text = enforce_char_range(
                cleaned_text + "\n\n" + self._unique_pad(prod_name, final_keyword, unique_seed + 99, angle=angle),
                MIN_CHARS,
                MAX_CHARS,
            )

        try:
            from app.content.cross_platform_seo import apply_structure_guards

            cleaned_text = apply_structure_guards(
                cleaned_text, final_keyword or keyword, prod_name, seo_intent
            )
            cleaned_text = enforce_char_range(cleaned_text, MIN_CHARS, MAX_CHARS)
        except Exception:
            pass

        remember_post(keyword=final_keyword, title=title, content=cleaned_text, platform=platform, product=prod_name)
        try:
            if inbox_path:
                from app.writer_inbox import mark_inbox_used

                mark_inbox_used(inbox_path)
        except Exception:
            pass

        q = score_blog_article(cleaned_text, keyword=base_keyword(final_keyword), product=prod_name, title=title)
        if not info_band_ok(q.get("score")):
            cleaned_text = ensure_informational_body(
                cleaned_text, keyword=base_keyword(final_keyword) or keyword, product=prod_name
            )
            cleaned_text = enforce_char_range(cleaned_text, MIN_CHARS, MAX_CHARS)
            q = score_blog_article(
                cleaned_text, keyword=base_keyword(final_keyword), product=prod_name, title=title
            )
        safe_print(
            f"[카피] 정보성 {q['score']}점 (80~99) persona={target_age} ({', '.join(q.get('reasons') or [])})"
        )

        # 섹션별 하이퍼리얼 이미지 (원고 확정 후 생성)
        post_images: list = []
        try:
            from app.blog_package import generate_section_images

            post_images = generate_section_images(prod_name, final_keyword, title, cleaned_text)
            if post_images:
                try:
                    from app.content.image_markers import inject_article_image_markers

                    cleaned_text = inject_article_image_markers(
                        cleaned_text, count=max(2, len(post_images))
                    )
                except Exception:
                    pass
                safe_print(f"[카피] 섹션 이미지 {len(post_images)}장 생성 완료 (본문 중간·끝 마커)")
        except Exception as e:
            safe_print(f"[카피] 이미지 생성 스킵: {e}")

        try:
            from app.obsidian_memory import record_post_memory

            record_post_memory(
                title=title,
                content=cleaned_text,
                keyword=final_keyword,
                product=prod_name,
                provider=getattr(llm_router, "active_provider", "") or "",
                platform=platform,
            )
        except Exception:
            pass

        linked = attach_link_to_article(
            cleaned_text,
            product=prod_name,
            keyword=final_keyword,
            platform=platform,
            store_link=store_link,
        )
        cleaned_text = linked["content"]
        try:
            from app.content.image_markers import inject_article_image_markers

            cleaned_text = inject_article_image_markers(
                cleaned_text, count=max(2, len(post_images) or 2)
            )
        except Exception:
            pass
        store_link = linked.get("store_link") or store_link
        comment_funnel = linked.get("comment_funnel") or comment_funnel_text(prod_name, final_keyword, store_link)
        formatted_body = cleaned_text.replace("\n", "<br>")
        funnel_note = (
            f"본문+첫댓글에 구매 링크: {store_link or '설정 필요'}"
            if is_naver_plat and naver_in_body
            else (
                "구매 링크는 본문 대신 첫 고정 댓글에 안내합니다 (네이버 상업성 우회)."
                if is_naver_plat
                else f"본문 하단 공식 스토어: {store_link or '설정 필요'}"
            )
        )
        html_content = f"""<div style="font-family: sans-serif; line-height: 1.8; color: #333;">
<h2>{title}</h2>
<p>{formatted_body}</p>
<p style="color: #6366f1; font-weight: bold;">{hashtags}</p>
<p style="background:#f8fafc;padding:10px;font-size:0.9em;">{funnel_note}</p>
</div>"""

        return {
            "title": title,
            "content": cleaned_text,
            "html_content": html_content,
            "target_age": target_age,
            "platform": platform,
            "product_name": prod_name,
            "hashtags": hashtags,
            "images": post_images,
            "top_benchmarks": top_benchmarks[:10],
            "seo_details": top_details[:10],
            "unique_angle": angle,
            "store_link": store_link,
            "comment_funnel": comment_funnel,
            "char_count": len(cleaned_text),
            "quality_score": q.get("score", 0),
            "info_score": q.get("info_score", q.get("score", 0)),
            "seo_intent": seo_intent,
            "persona": target_age,
            "video_prompt": f"Create a 15-second vertical Shorts for {prod_name}. Keyword: {keyword}. Angle: {angle}.",
            "vcat_keyword": f"{prod_name} {keyword}",
            "provider": (
                "seo_funnel"
                if (getattr(llm_router, "active_provider", "") or "") in ("offline", "offline_stub", "")
                and len(cleaned_text) >= MIN_CHARS
                else (getattr(llm_router, "active_provider", "") or "seo_funnel")
            ),
        }

    @staticmethod
    def _craft_title(keyword: str, top_titles: list, seed: int, angle: str = "", product_name: str = "") -> str:
        from app.content.korean_text import heal_title, truncate_at_word

        kw = (keyword or "").strip()
        # 단어 중간 절단 금지 (기존 kw[:18] → '코팅'이 '코'로 깨짐)
        short_kw = truncate_at_word(kw, 22) if len(kw) > 22 else kw
        pain_patterns: list[str] = []
        try:
            from app.content.product_content_manager import pain_titles_for

            pain_patterns = [t for t in pain_titles_for(product_name or kw, kw) if t]
        except Exception:
            pain_patterns = []
        intent_titles: list[str] = []
        try:
            from app.content.cross_platform_seo import intent_title_candidates, pick_intent

            intent_titles = intent_title_candidates(
                kw, product_name or "", pick_intent(kw, seed, product_name or "")
            )
        except Exception:
            intent_titles = []
        patterns = intent_titles + pain_patterns + [
            f"{short_kw} 안 되는 이유와 해결법",
            f"{short_kw} 초보가 꼭 알아야 할 것",
            f"{short_kw} 집에서 하는 현실적인 방법",
            f"{short_kw} 실패가 많은 원인",
            f"{short_kw} 셀프 시공 후기 가이드",
            f"{short_kw} 얼마? 비용 비교 정리",
            f"{short_kw} vs 업체시공 가성비",
            f"{short_kw} 3개월 써본 결과",
            f"{short_kw} 완전 정리 가이드",
            f"{short_kw} 실패 줄이는 3단계",
            f"{short_kw} 전후 비교 실사용",
            f"{short_kw} Q&A로 끝내는 관리",
        ]
        if top_titles:
            tip = truncate_at_word(re.sub(r"[^\w가-힣 ]", "", top_titles[seed % len(top_titles)]), 10)
            if tip and tip not in short_kw:
                patterns.append(f"{short_kw} {tip} 다르게")
        mix = abs(hash(f"{keyword}|{seed}|{angle}"))
        title = patterns[mix % len(patterns)]
        limit = 48 if pain_patterns and title in pain_patterns else 42
        return heal_title(truncate_at_word(title, limit), kw, max_len=limit)

    @staticmethod
    def ensure_article_length(
        text: str,
        prod_name: str,
        keyword: str,
        angle: str,
        seed: int,
        min_chars: int | None = None,
        max_chars: int | None = None,
    ) -> str:
        """본문을 1500~3000자 범위로 맞춤 (퍼널·폴백·발행 전 공통)."""
        from app.content_memory import MIN_CHARS as _MIN, MAX_CHARS as _MAX, enforce_char_range, length_ok

        lo = min_chars if min_chars is not None else _MIN
        hi = max_chars if max_chars is not None else _MAX
        body = (text or "").strip()
        if len(body) < lo:
            if len(body) < 500:
                body = HumanizedCopywriter._unique_fallback_article(prod_name, keyword, angle, seed)
            guard = 0
            while len(body) < lo and guard < 16:
                pad = HumanizedCopywriter._unique_pad(prod_name, keyword, seed + guard * 17, angle=angle)
                if pad.strip() and pad.strip() not in body:
                    body = (body.rstrip() + "\n\n" + pad).strip()
                guard += 1
        body = enforce_char_range(body, lo, hi)
        if not length_ok(body, lo, hi) and len(body) < lo:
            extra_blocks = HumanizedCopywriter._extra_sections(prod_name, keyword, angle, seed)
            for block in extra_blocks:
                if len(body) >= lo:
                    break
                if block.strip() not in body:
                    body = (body.rstrip() + "\n\n" + block).strip()
            body = enforce_char_range(body, lo, hi)
        return body

    @staticmethod
    def _fallback_slot(prod_name: str, keyword: str) -> str:
        try:
            from app.content.product_content_manager import slot_of

            return slot_of(prod_name, keyword)
        except Exception:
            pass
        try:
            inferred = DynamicProductKeywordManager.infer_product_from_text(
                f"{prod_name} {keyword}"
            )
            slot = str(inferred.get("slot") or "").lower()
            if slot:
                return slot
        except Exception:
            pass
        blob = f"{prod_name} {keyword}".lower()
        if any(x in blob for x in ("바이크", "오토바이", "헬멧", "스쿠터", "카울")):
            return "bike"
        if any(x in blob for x in ("자동차", "퍼마", "도장", "세차", "유리막", "신차", "범퍼", "광택")):
            return "car"
        if any(x in blob for x in ("리빙", "듀라", "소파", "싱크", "인덕션", "식탁", "욕실", "가전")):
            return "living"
        return "living"

    @staticmethod
    def _extra_sections(prod_name: str, keyword: str, angle: str, seed: int) -> list:
        """분량 부족 시 의미 있는 추가 섹션 (제품 카테고리별)."""
        slot = HumanizedCopywriter._fallback_slot(prod_name, keyword)
        common = [
            f"시공 전 체크: 표면에 왁스·실리콘 잔여물이 있으면 {prod_name} 밀착이 떨어짐. 전용 클리너 또는 IPA로 한 번 더 닦아 두는 편이 안전함.",
            f"{keyword} 관련 검색에서 자주 나오는 '업체 시공 vs 셀프' 비교 기준은 유지 기간·초기 비용·재시공 편의성 세 가지임. 셀프는 3~6개월마다 얇게 재도포하는 루틴이 현실적임.",
            f"버핑 단계에서 원을 그리듯 균일하게 마무리하면 얼룩이 줄어듦. {angle or '실전'} 기준으로 전후 사진을 같은 조명에서 찍어 두면 만족도 판단에 도움이 됨.",
            f"코팅 직후 24시간은 강한 세제·연마제 사용을 피함. 평소에는 미지근한 물과 부드러운 천으로 닦는 방식이 {prod_name} 보호막을 오래 유지시킴.",
            f"FAQ: 기존 코팅 위에 덧발라도 되나? 유막·오염이 없고 매트하게 말린 표면이면 얇게 재도포 가능함. 들뜸·벗겨짐이 있으면 해당 구역만 재클리닝 후 진행함.",
        ]
        if slot in ("car", "traffic_auto"):
            extra = [
                f"FAQ: 세차 직후 바로 발라도 되나? 물기가 완전히 마른 뒤에만 {prod_name}{eul_reul(prod_name)} 도포함. 트렁크·도어 틈 물기는 에어건으로 빼는 편이 안전함.",
            ]
        elif slot == "bike":
            extra = [
                f"FAQ: 헬멧 실드에도 되나? 폴리카보네이트 실드는 소량 테스트 후 진행. 카울·도장면은 {prod_name} 본 시공 대상임.",
            ]
        else:
            extra = [
                f"FAQ: 아이 있는 집에서도 가능한가? 환기 후 시공하고 완전 건조 전 접촉만 피하면 됨. 냄새는 대부분 1~2시간 내 소멸하는 편임.",
            ]
        tips = common + extra
        n = seed % len(tips)
        return [tips[(n + i) % len(tips)] for i in range(4)]

    @staticmethod
    def _unique_fallback_article(prod_name: str, keyword: str, angle: str, seed: int) -> str:
        from app.content.korean_text import eul_reul, josa_euro, polish_korean_copy

        slot = HumanizedCopywriter._fallback_slot(prod_name, keyword)
        if slot in ("car", "traffic_auto"):
            scenes = ["주말 오전 주차장에서", "세차 직후 그늘에서", "퇴근 후 단지 주차장에서", "출고 다음 날 오후에"]
            pains = ["세차 다음 날 바로 다시 칙칙해지는 문제", "잔스크래치·워터스팟이 눈에 띄는 문제", "샵 유리막 견적이 부담되는 문제"]
            scene, pain = scenes[seed % len(scenes)], pains[seed % len(pains)]
            return f"""{keyword}{eul_reul(keyword)} 검색하는 분들 대부분이 {pain}부터 겪습니다. 결론부터 말하면, {scene} {prod_name}{josa_euro(prod_name)} 15~20분 셀프 코팅을 해 두면 발수·광택 유지 부담을 줄일 수 있습니다. 이번 글은 '{angle}' 관점에서 도장면 시공 순서·비용·3개월 체감을 정리했습니다.

전문 샵 유리막은 차종·패키지에 따라 20~80만 원대이고 반나절 예약이 필요합니다. 반면 {prod_name} 셀프는 제품비만 들고, 세차·탈지 후 당일 마감이 가능합니다. 초기 발수·슬릭감은 샵 대비 70~80% 수준이지만, 3~6개월 재도포 루틴을 잡으면 가성비가 좋습니다.

준비물은 IPA 또는 전용 탈지제, 마이크로파이버 3장, 어플리케이터, 그늘진 공간. {scene} 후드·도어·범퍼 순으로 유막을 지운 뒤 완전히 말렸습니다. 물기가 남으면 밀착이 떨어집니다.

시공은 세 단계입니다. 1단계 Clean: 세차 후 탈지로 왁스·실리콘을 제거합니다. 2단계 Apply: {prod_name}{eul_reul(prod_name)} 소량씩 도포하고 30초 내 펴 바릅니다. 3단계 Buffing: 마른 타월로 잔여 액을 닦으며 광택을 정돈합니다. 중형차 기준 15~20분이면 충분합니다. 직후 24시간은 세차·비를 피하세요.

3개월 체감 장점은 세 가지입니다. 첫째, 물방울이 구슬처럼 맺혀 세차가 쉬워졌습니다. 둘째, 워터스팟이 덜 남았습니다. 셋째, 전후 사진이 관리 동기부여가 됐습니다. 아쉬운 점은 강한 연마제·자동세차 브러시가 막을 깎을 수 있어 손세차 습관을 같이 바꿔야 한다는 점입니다.

비용은 샵 1회 40만 원, {prod_name} 1회 3~5만 원대로 잡을 수 있습니다. 셀프는 재도포 전제가 붙지만 연간 합산은 낮습니다. 시간은 첫 시공 20분 + 이후 세차 후 가벼운 닦기입니다.

FAQ — 신차에도 바로 되나? 출고 유분·수송 왁스를 탈지한 뒤 가능합니다. 비 오기 전날보다 맑고 그늘진 날이 안전합니다.

FAQ — 실패하는 경우는? 젖은 도장면 도포, 한 번에 너무 많은 양, 직사광선 버핑입니다. 패널당 콩알 2~3알을 기준으로 늘리면 안정적입니다.

FAQ — 기존 유리막 위에 덧발라도 되나? 유막이 없고 매트하게 마른 표면이면 얇게 재도포 가능합니다. 들뜸이 있으면 해당 패널만 재클리닝하세요.

마무리하면, {keyword}의 핵심은 '세차+탈지+얇은 반복 도포'입니다. {prod_name}{josa_euro(prod_name)} 예방 관리를 해 두면 세차 주기를 늘릴 수 있습니다. 구매·혜택 안내는 본문이 아닌 블로그 첫 고정 댓글을 확인해 주세요."""

        if slot == "bike":
            scenes = ["주말 투어 전 베란다에서", "세차 후 그늘 주차장에서", "퇴근 후 바이크 시트 옆에서", "비 온 다음날 오전에"]
            pains = ["투어 후 벌레·물때 제거가 힘든 문제", "카울 광택이 빨리 죽는 문제", "샵 코팅 견적이 부담되는 문제"]
            scene, pain = scenes[seed % len(scenes)], pains[seed % len(pains)]
            return f"""{keyword}{eul_reul(keyword)} 검색하는 분들 대부분이 {pain}부터 겪습니다. 결론부터 말하면, {scene} {prod_name}{josa_euro(prod_name)} 10~15분 셀프 코팅을 해 두면 카울·헬멧 실드 관리가 한결 쉬워집니다. 이번 글은 '{angle}' 관점에서 바이크 시공 순서·비용·3개월 체감을 정리했습니다.

샵 바이크 코팅은 10~40만 원대이고 예약 대기가 있습니다. {prod_name} 셀프는 제품비만 들고 당일 마감이 가능합니다. 초기 발수는 샵 대비 70~80%지만 재도포가 쉬워 가성비가 좋습니다.

준비물은 IPA, 마이크로파이버 2~3장, 어플리케이터, 그늘. {scene} 카울·헬멧 실드·머드가드 순으로 유막을 지운 뒤 완전히 말렸습니다. 습기가 남으면 밀착이 떨어집니다.

시공은 세 단계입니다. 1단계 Clean: 벌레·로드필름·왁스를 제거합니다. 2단계 Apply: {prod_name}{eul_reul(prod_name)} 소량 도포하고 30초 내 펴 바릅니다. 3단계 Buffing: 마른 타월로 잔여 액을 닦습니다. 전체 10~15분이면 충분합니다. 직후 12시간은 빗물·세차를 피하세요.

3개월 장점은 벌레 제거가 쉬워진 점, 카울 광택 유지, 전후 사진 동기부여입니다. 아쉬운 점은 체인·브레이크 디스크에는 쓰면 안 되고, 헬멧 실드는 소량 테스트가 필요하다는 점입니다.

비용은 샵 1회 20만 원, {prod_name} 1회 3~5만 원대. 시간은 첫 시공 15분 + 투어 후 가벼운 닦기입니다.

FAQ — 헬멧 실드에도 되나? 폴리카보네이트는 모서리만 테스트 후 진행하세요. 카울·도장면이 본 시공 대상입니다.

FAQ — 실패하는 경우는? 뜨거운 카울에 바로 바르거나 양을 많이 쓰면 얼룩이 납니다. 손등 크기당 한 방울이 안전합니다.

FAQ — 기존 코팅 위 덧발라? 유막 없이 마른 표면이면 얇게 재도포 가능합니다.

마무리하면, {keyword}의 핵심은 '클리닝 + 얇은 도포 + 투어 후 관리'입니다. {prod_name}{josa_euro(prod_name)} 카울을 지켜 두면 세차 시간이 줄어듭니다. 구매·혜택 안내는 블로그 첫 고정 댓글을 확인해 주세요."""

        scenes = [
            "입주 청소가 끝난 당일 오후",
            "주말 오전 주방에서",
            "이사 박스 정리 직후",
            "퇴근 후 30분 남는 시간에",
        ]
        pains = [
            "물때·기름때가 하루 만에 다시 보이는 문제",
            "수세미 자국과 지문이 눈에 띄는 문제",
            "업체 견적이 부담돼 망설이는 문제",
        ]
        scene = scenes[seed % len(scenes)]
        pain = pains[seed % len(pains)]
        surface = "식탁 상판" if any(x in f"{keyword}" for x in ("식탁", "원목", "상판", "테이블")) else (
            "인덕션" if "인덕션" in keyword else (
                "가죽 소파" if "소파" in keyword else (
                    "욕실 수전" if any(x in keyword for x in ("욕실", "물때", "수전")) else "싱크대 상판·수전·인덕션"
                )
            )
        )
        return f"""{keyword}{eul_reul(keyword)} 검색하는 분들 대부분이 {pain}부터 겪습니다. 결론부터 말하면, {scene} {prod_name}{josa_euro(prod_name)} {surface}에 10~15분 셀프 나노코팅을 해 두면 청소 시간과 스트레스를 동시에 줄일 수 있습니다. 이번 글은 '{angle}' 관점에서 실제 시공 순서·비용·3개월 체감을 정리했습니다.

전문 업체 코팅은 구역·평수에 따라 30~80만 원대이고 반나절 이상 예약이 필요합니다. 반면 {prod_name} 셀프 시공은 제품비만 들고, 준비물만 갖추면 당일 마감이 가능합니다. 초기 발수·슬릭감은 업체 시공 대비 70~80% 수준으로 느껴지지만, 유지 관리 루틴을 잡으면 가성비는 훨씬 좋습니다.

준비물은 간단합니다. 이소프로필 알코올 또는 전용 클리너, 마이크로파이버 타월 2~3장, 장갑, 환기 가능한 공간. {scene} {surface}{eul_reul(surface.split(chr(183))[-1] if chr(183) in surface else surface)} 먼저 클리닝했습니다. 묵은 기름때·지문은 딥클리너로 유막을 제거한 뒤 완전히 건조시키는 것이 핵심입니다. 습기가 남으면 밀착이 떨어집니다.

시공은 세 단계로 나눕니다. 1단계 Clean: 표면 오염·지문·잔여 세제를 제거합니다. 2단계 Apply: {prod_name}{eul_reul(prod_name)} 소량씩 도포하고 30초 내 균일하게 펴 바릅니다. 3단계 Buffing: 마른 타월로 남은 액을 닦아내며 광택과 발수층을 정돈합니다. 전체 면적 기준 10분 안팎이면 충분합니다. 직후 1시간은 물 접촉을 피하고 통풍을 유지하세요.

3개월 가까이 써 본 장점은 세 가지입니다. 첫째, 물방울이 둥글게 맺혀 닦기 쉬워졌습니다. 둘째, 수세미 횟수가 눈에 띄게 줄었습니다. 셋째, 사진으로 남긴 전후 비교가 관리 동기부여가 됐습니다. 아쉬운 점도 있습니다. 날카로운 칼자국·강한 연마제는 보호막을 긁을 수 있어, 평소 도마·냄비 받침 사용 습관을 함께 바꿔야 합니다.

비용을 숫자로 비교하면, 업체 1회 시공을 40만 원, {prod_name} 1회 분량을 3~5만 원대로 잡을 수 있습니다. 셀프는 3~6개월마다 얇게 재도포하는 전제가 붙지만, 연간 합산 비용은 여전히 낮은 편입니다. 시간 비용은 첫 시공 15분 + 이후 주 1회 가벼운 닦기 정도로 수렴합니다.

FAQ — {surface} 외에 다른 곳에도 써도 되나요? 스테인리스·세라믹·인조대리석·가죽 등 매끈한 표면이면 가능합니다. 다공성 돌·미끄럼 코팅 바닥은 테스트 패치를 권합니다. 냄새는요? 환기 후 시공하면 대부분 1~2시간 내 사라집니다. 아이·반려동물이 있는 집은 완전 건조 전 접촉만 피하면 됩니다.

FAQ — 실패하는 경우는? 표면이 젖은 상태에서 도포하거나, 도포량을 한 번에 많이 쓰면 얼룩이 남습니다. 반대로 너무 적게 바르면 발수가 약합니다. 손등 크기 면적당 한 방울을 기준으로 늘리면 안정적입니다.

FAQ — 기존 코팅 위에 덧발라도 되나요? 유막·오염이 없고 매트하게 말린 표면이면 얇게 재도포 가능합니다. 들뜸이 보이면 해당 구역만 재클리닝 후 진행하세요.

마무리하면, {keyword}의 핵심은 '타이밍 + 클리닝 + 얇은 반복 도포'입니다. {prod_name}{josa_euro(prod_name)} {surface} 예방 관리를 해 두면 매일 반복되던 닦기 스트레스를 줄일 수 있습니다. 구매·혜택 안내는 본문이 아닌 블로그 첫 고정 댓글을 확인해 주세요."""

    @staticmethod
    def _unique_pad(prod_name: str, keyword: str, seed: int, angle: str = "") -> str:
        blocks = [
            f"{keyword} 작업 시 장갑을 끼면 손자국이 줄고, {prod_name}은 소량일수록 균일하게 마르는 편입니다.",
            f"버핑 타월은 면이 포화되기 전에 갈아 끼우세요. {angle or '실전'} 기준으로 전후 사진을 남기면 유지력 비교에 도움이 됩니다.",
            f"시공 직후 24시간은 물 접촉을 피하고, 첫 일주일은 물걸레 위주로 관리하면 보호막이 안정됩니다.",
            f"{keyword} 재도포 시점은 발수·슬릭감이 눈에 띄게 줄 때입니다. 체감을 기준으로 잡으면 됩니다.",
        ]
        return blocks[seed % len(blocks)]


humanized_copywriter = HumanizedCopywriter()
