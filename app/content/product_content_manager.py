# -*- coding: utf-8 -*-
"""제품 ↔ 이미지 1:1 안전 장치.

비동기/인덱스 불일치로 다른 제품 이미지가 붙는 것을 물리적으로 차단한다.
고정 제품명 3종만 허용:
  1. 듀라코트 리빙코트
  2. 퍼마코트 바이크
  3. 퍼마코트 자동차
"""
from __future__ import annotations

import os
import random
from typing import Any, Dict, Iterable, List, Optional

try:
    from app.paths import PROJECT_ROOT
except Exception:
    from pathlib import Path

    PROJECT_ROOT = Path(__file__).resolve().parents[2]

ROOT = str(PROJECT_ROOT)

CANONICAL_PRODUCTS = (
    "듀라코트 리빙코트",
    "퍼마코트 바이크",
    "퍼마코트 자동차",
)

# 옛 표기 → 고정명
_ALIASES = {
    "듀라코트 리빙코트": "듀라코트 리빙코트",
    "리빙코트": "듀라코트 리빙코트",
    "듀라코트": "듀라코트 리빙코트",
    "dura coat": "듀라코트 리빙코트",
    "duracoat": "듀라코트 리빙코트",
    "livingcoat": "듀라코트 리빙코트",
    "living coat": "듀라코트 리빙코트",
    "퍼마코트 바이크": "퍼마코트 바이크",
    "퍼마코트 바이크 코팅제": "퍼마코트 바이크",
    "퍼마코트 바이크코팅제": "퍼마코트 바이크",
    "바이크 코팅제": "퍼마코트 바이크",
    "퍼마코트 자동차": "퍼마코트 자동차",
    "퍼마코트 자동차코팅제": "퍼마코트 자동차",
    "퍼마코트 자동차 코팅제": "퍼마코트 자동차",
    "퍼마코트 자동차 유리막 코팅제": "퍼마코트 자동차",
    "자동차코팅제": "퍼마코트 자동차",
    "자동차 코팅제": "퍼마코트 자동차",
}

_EXT = (".png", ".jpg", ".jpeg", ".webp")

# 슬롯별 금칙(다른 제품 장면) — 키워드/본문이 섞여도 이미지 장면 고정
_FOREIGN = {
    "living": (
        "바이크",
        "오토바이",
        "헬멧",
        "스쿠터",
        "카울",
        "도장면",
        "세차",
        "신차",
        "중고차",
        "퍼마코트 자동차",
        "퍼마코트 바이크",
        "motorcycle",
        "helmet",
    ),
    "bike": (
        "리빙코트",
        "듀라코트",
        "소파",
        "싱크",
        "인덕션",
        "식탁",
        "욕실",
        "가전",
        "가구",
        "전셋집",
        "벽지",
        "퍼마코트 자동차",
        "자동차 발수",
        "신차 도막",
        "dining",
        "sofa",
        "cooktop",
    ),
    "car": (
        "리빙코트",
        "듀라코트",
        "소파",
        "싱크",
        "인덕션",
        "식탁",
        "욕실",
        "가전",
        "가구",
        "바이크",
        "오토바이",
        "헬멧",
        "스쿠터",
        "카울",
        "전셋집",
        "벽지",
        "motorcycle",
        "helmet",
        "dining",
        "sofa",
        "cooktop",
    ),
}

_FOLDER_MARKERS = {
    "living": ("duracoat_living", "living_coat", "livingcoat"),
    "bike": ("permacoat_bike", "bike_coat"),
    "car": ("permacoat_car", "car_coat"),
}


def _norm(s: str) -> str:
    return " ".join((s or "").strip().lower().replace("_", " ").split())


def _join(*parts: str) -> str:
    return os.path.normpath(os.path.join(ROOT, *parts))


def ensure_image_folders() -> List[str]:
    """제품 이미지 폴더 생성. Self-Heal / 매니저 기동 시 호출."""
    made: List[str] = []
    base = _join("images")
    os.makedirs(base, exist_ok=True)
    for rel, readme in (
        (
            os.path.join("images", "duracoat_living"),
            "듀라코트 리빙코트 전용 이미지. PNG/JPG/WEBP만. 다른 제품 사진 넣지 마세요.",
        ),
        (
            os.path.join("images", "permacoat_bike"),
            "퍼마코트 바이크 전용 이미지. PNG/JPG/WEBP만. 다른 제품 사진 넣지 마세요.",
        ),
        (
            os.path.join("images", "permacoat_car"),
            "퍼마코트 자동차 전용 이미지. PNG/JPG/WEBP만. 다른 제품 사진 넣지 마세요.",
        ),
    ):
        p = _join(rel)
        if not os.path.isdir(p):
            os.makedirs(p, exist_ok=True)
            made.append(rel.replace("\\", "/"))
        note = os.path.join(p, "README.txt")
        if not os.path.isfile(note):
            try:
                with open(note, "w", encoding="utf-8") as f:
                    f.write(readme + "\n")
            except Exception:
                pass
        keep = os.path.join(p, ".gitkeep")
        if not os.path.isfile(keep):
            try:
                open(keep, "a", encoding="utf-8").close()
            except Exception:
                pass
    # 리빙 히어로가 있으면 전용 폴더로 복사 (다른 제품으로 새지 않게)
    hero_src = _join("assets", "products", "duracoat_livingcoat_hero.png")
    hero_dst = _join("images", "duracoat_living", "living_coat_main.png")
    if os.path.isfile(hero_src) and not os.path.isfile(hero_dst):
        try:
            import shutil

            shutil.copy2(hero_src, hero_dst)
            made.append("copy:living_coat_main.png")
        except Exception:
            pass
    return made


class ProductContentManager:
    """제품 정보와 이미지를 1:1로 묶어 글·이미지 불일치를 차단."""

    def __init__(self) -> None:
        ensure_image_folders()
        living_dir = _join("images", "duracoat_living")
        bike_dir = _join("images", "permacoat_bike")
        car_dir = _join("images", "permacoat_car")
        self.db: Dict[str, Dict[str, Any]] = {
            "듀라코트 리빙코트": {
                "slot": "living",
                "type": "프리미엄 가정용 코팅제 (욕실/유리/타일/수전/세면대/싱크볼/가전)",
                "keywords": [
                    "욕실 타일 물때 셀프 코팅",
                    "수전 세면대 물때 방지 코팅",
                    "싱크볼 유리 가전 코팅 후기",
                    "욕실 유리문 물때 방지 리빙코트",
                    "아이 있는 집 냄새 없는 코팅",
                    "듀라코트 리빙코트 세면대 코팅 내돈내산",
                    "싱크볼 상판 오염 방지 셀프시공",
                    "가전제품 지문 방지 광택 코팅",
                    "타일 줄눈 오염 방지 코팅 방법",
                    "수전 물때 제거 후 코팅 유지법",
                    "욕실 선반 거울 물때 방지",
                    "주방 유리 가전 셀프 코팅 가이드",
                ],
                "target": "아이 키우는 가정, 욕실·주방 물때 고민, 셀프 홈케어 초보",
                "key_features": "무취/무독성 친환경성, 유해물질 원천 차단, 뛰어난 방수 및 물걸레 세척 기능",
                "pain_titles": [
                    "욕실 타일 물때 셀프 코팅 방법",
                    "수전 세면대 물때 방지 후기",
                    "싱크볼 가전 지문 코팅 vs 샵 비교",
                    "유리 거울 물때 방지 가이드",
                ],
                "image_folder": living_dir,
                "default_image": "living_coat_main.png",
                "scene_en": "bathroom tile faucet sink basin glass appliance coating, no wall wallpaper no car no motorcycle",
            },
            "퍼마코트 바이크": {
                "slot": "bike",
                "type": "오토바이/바이크 전문 유리막 코팅제",
                "keywords": [
                    "오토바이 유리막코팅",
                    "바이크 광택제",
                    "바이크 녹 방지",
                    "오토바이 세차용품",
                    "오토바이 바이크 셀프 유리막 코팅 꿀팁",
                    "바이크 카울 광택 헬멧 쉴드 발수코팅",
                    "오토바이 주말 투어 필수 퍼마코트",
                    "바이크 체인 외장 잔스크래치 보호",
                    "스쿠터 플라스틱 카울 광택 복원",
                    "헬멧 쉴드 빗물 발수 코팅 방법",
                    "오토바이 크롬 부품 부식 방지 팁",
                    "바이크 야외 주차 시 코팅 유지법",
                ],
                "target": "오토바이 동호회원, 배달 라이더, 바이크 관리에 진심인 분들",
                "key_features": "장마철 비바람 방청 효과, 녹슬음 전면 방지, 미세 스크래치 자가 복구 및 진흙 방오",
                "pain_titles": [
                    "바이크 녹슬음 해결 방법",
                    "장마철 오토바이 녹 방지 가이드",
                    "카울 광택 복원 vs 샵 시공 비교",
                    "헬멧 쉴드 발수 코팅 후기",
                ],
                "image_folder": bike_dir,
                "default_image": "bike_coat_main.png",
                "scene_en": "motorcycle fairing helmet visor ceramic coating, no car interior no kitchen furniture",
            },
            "퍼마코트 자동차": {
                "slot": "car",
                "type": "차량 전문 디테일링 유리막 코팅제",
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
                ],
                "target": "셀프 세차 매니아(디테일러), 신차 차주, 세차 시간을 반으로 줄이고 싶은 운전자",
                "key_features": "거울 같은 고광택 구현, 강력한 초발수 비딩(물방울 튕김) 효과, 왁스 작업 시간 단축",
                "pain_titles": [
                    "세차 다음 날 칙칙한 차 해결 방법",
                    "초보 셀프 유리막 코팅 10분 가이드",
                    "장마철 발수코팅 vs 왁스 비교",
                    "샵 견적 대신 집 도장 보호 후기",
                ],
                "image_folder": car_dir,
                "default_image": "car_coat_main.png",
                "scene_en": "car paint ceramic coating hood bumper water beading garage, no motorcycle no kitchen furniture",
            },
        }

    def canonicalize(self, product_name: str, keyword: str = "") -> str:
        raw = (product_name or "").strip()
        key = _norm(raw)
        if key in _ALIASES:
            return _ALIASES[key]
        for alias, canon in _ALIASES.items():
            if alias and alias in key:
                return canon
        blob = f"{raw} {keyword or ''}"
        low = blob.lower()
        if any(x in blob for x in ("리빙코트", "듀라코트", "소파", "싱크", "인덕션", "식탁", "욕실", "가전", "가구", "전셋집")) or any(
            x in low for x in ("duracoat", "livingcoat", "living coat")
        ):
            if not any(x in blob for x in ("바이크", "오토바이", "헬멧", "자동차", "세차", "도장")):
                return "듀라코트 리빙코트"
        if any(x in blob for x in ("바이크", "오토바이", "헬멧", "스쿠터", "카울")):
            return "퍼마코트 바이크"
        if any(x in blob for x in ("자동차", "차량", "세차", "도장", "신차", "중고차", "발수", "범퍼")):
            return "퍼마코트 자동차"
        if raw in self.db:
            return raw
        if not raw:
            return canonicalize_loose("", keyword)
        return canonicalize_loose(raw, keyword)

    def slot_of(self, product_name: str, keyword: str = "") -> str:
        name = self.canonicalize(product_name, keyword)
        return str(self.db.get(name, {}).get("slot") or "living")

    def keyword_fits(self, product_name: str, keyword: str) -> bool:
        slot = self.slot_of(product_name, "")
        blob = keyword or ""
        foreign = _FOREIGN.get(slot) or ()
        return not any(tok and tok.lower() in blob.lower() for tok in foreign)

    def scene_keyword(self, product_name: str, keyword: str = "") -> str:
        """이미지·본문 장면에 쓸 키워드. 다른 제품 단어가 있으면 해당 제품 SEO 키워드로 교체."""
        name = self.canonicalize(product_name, keyword)
        info = self.db[name]
        kw = (keyword or "").strip()
        if kw and self.keyword_fits(name, kw):
            return kw
        kws = list(info.get("keywords") or [])
        return kws[0] if kws else name

    def list_folder_images(self, product_name: str) -> List[str]:
        name = self.canonicalize(product_name)
        folder = str(self.db[name]["image_folder"])
        if not os.path.isdir(folder):
            return []
        out: List[str] = []
        try:
            for fn in os.listdir(folder):
                if fn.lower().endswith(_EXT):
                    out.append(os.path.join(folder, fn))
        except Exception:
            return []
        return out

    def get_secured_resources(self, product_name: str, keyword: str = "") -> dict:
        """선택한 제품에 정확히 매치되는 텍스트 소스와 이미지만 반환."""
        name = self.canonicalize(product_name, keyword)
        if name not in self.db:
            raise ValueError(f"정확한 제품명을 입력하세요: {list(self.db.keys())}")
        info = self.db[name]
        folder_images = self.list_folder_images(name)
        selected = ""
        if folder_images:
            selected = random.choice(folder_images)
        else:
            default = os.path.join(str(info["image_folder"]), str(info["default_image"]))
            if os.path.isfile(default):
                selected = default
            else:
                loose = os.path.join(_join("images"), str(info["default_image"]))
                if os.path.isfile(loose):
                    selected = loose
        scene_kw = self.scene_keyword(name, keyword)
        return {
            "product_name": name,
            "name": name,
            "slot": info["slot"],
            "type": info.get("type") or "",
            "seo_keywords": list(info["keywords"]),
            "keywords": list(info["keywords"]),
            "target_audience": info["target"],
            "target": info["target"],
            "features": info["key_features"],
            "key_features": info["key_features"],
            "pain_titles": list(info.get("pain_titles") or []),
            "image_folder": str(info["image_folder"]),
            "image_path": selected,
            "image_paths": list(folder_images),
            "scene_keyword": scene_kw,
            "scene_en": info.get("scene_en") or "",
            "default_image": str(info["default_image"]),
        }

    def image_belongs(self, path: str, product_name: str) -> bool:
        """경로가 다른 제품 전용 폴더/파일명이면 False."""
        if not path:
            return False
        name = self.canonicalize(product_name)
        slot = self.slot_of(name)
        p = os.path.normpath(str(path)).replace("\\", "/").lower()
        own = _FOLDER_MARKERS.get(slot) or ()
        for other_slot, markers in _FOLDER_MARKERS.items():
            if other_slot == slot:
                continue
            for m in markers:
                if m and m.lower() in p:
                    # 자기 폴더 마커와 겹치면 통과
                    if any(o.lower() in p for o in own):
                        continue
                    return False
        return True

    def merge_locked_images(
        self,
        generated: Optional[Iterable[str]],
        product_name: str,
        *,
        prefer_folder: bool = True,
        max_count: int = 4,
    ) -> List[str]:
        """폴더 고정 이미지 + 생성분. 다른 제품 경로는 버린다."""
        name = self.canonicalize(product_name)
        locked: List[str] = []
        seen = set()

        def _add(p: str) -> None:
            if not p:
                return
            ap = os.path.abspath(p)
            if ap in seen:
                return
            if not os.path.isfile(ap):
                return
            if not self.image_belongs(ap, name):
                return
            seen.add(ap)
            locked.append(ap)

        gen_list = [str(p) for p in (generated or []) if p]
        # 글 맞춤 생성분이 있으면 폴더 히어로를 앞에 넣어 중간·끝 장면을 밀어내지 않음
        if gen_list:
            prefer_folder = False
        if prefer_folder:
            for p in self.list_folder_images(name)[:3]:
                _add(p)
        for p in gen_list:
            _add(p)
        if not locked:
            rec = self.get_secured_resources(name)
            _add(rec.get("image_path") or "")
        # 폴더가 비면 generated_images / ad_videos 스틸에서 슬롯 매칭분 보충
        if len(locked) < max(1, int(max_count or 2)):
            for p in self._fallback_pool_images(name, need=max(2, int(max_count or 2)) - len(locked)):
                _add(p)
                if len(locked) >= max(1, int(max_count or 4)):
                    break
        return locked[: max(1, int(max_count or 4))]

    def _fallback_pool_images(self, product_name: str, need: int = 2) -> List[str]:
        """제품 폴더가 비었을 때 generated_images·ad_videos 스틸에서 안전한 후보."""
        name = self.canonicalize(product_name)
        slot = self.slot_of(name)
        tokens = {
            "living": ("리빙", "듀라", "싱크", "욕실", "가전", "인덕션", "식탁", "living", "duracoat"),
            "car": ("자동차", "도장", "세차", "차량", "신차", "유리막", "운전자", "car", "permacoat"),
            # 바이크 전용 스틸이 없을 때 퍼마코트(자동차) 스틸로 보충
            "bike": ("바이크", "오토바이", "헬멧", "카울", "스쿠터", "bike", "도장", "운전자", "permacoat"),
        }.get(slot, ())
        out: List[str] = []
        seen = set()
        roots = [
            _join("generated_images"),
            _join("ad_videos"),
        ]
        cands: List[tuple] = []
        for root in roots:
            if not os.path.isdir(root):
                continue
            try:
                for dirpath, _dns, fns in os.walk(root):
                    for fn in fns:
                        if not fn.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                            continue
                        # ad_videos는 still/poster 우선
                        low = fn.lower()
                        if "ad_videos" in dirpath.replace("\\", "/") and not any(
                            x in low for x in ("still", "poster", "rough")
                        ):
                            continue
                        full = os.path.join(dirpath, fn)
                        blob = f"{dirpath} {fn}".lower()
                        if tokens and not any(t.lower() in blob for t in tokens):
                            continue
                        if not self.image_belongs(full, name):
                            continue
                        try:
                            mtime = os.path.getmtime(full)
                        except Exception:
                            mtime = 0
                        cands.append((mtime, full))
            except Exception:
                continue
        cands.sort(key=lambda x: x[0], reverse=True)
        for _m, full in cands:
            ap = os.path.abspath(full)
            if ap in seen:
                continue
            seen.add(ap)
            out.append(ap)
            if len(out) >= max(1, int(need or 2)):
                break
        return out

    def seo_prompt_block(self, product_name: str, keyword: str = "") -> str:
        rec = self.get_secured_resources(product_name, keyword)
        pains = "\n".join(f"- {t}" for t in rec["pain_titles"])
        return (
            f"[제품 고정 잠금 — 교차 금지]\n"
            f"- 제품명은 반드시 '{rec['product_name']}'만 사용. 다른 2종 제품명·장면을 끌어오지 말 것.\n"
            f"- 타겟: {rec['target']}\n"
            f"- 핵심 효능: {rec['features']}\n"
            f"- 장면 키워드: {rec['scene_keyword']}\n"
            f"\n[SEO 유입 제목·서론 — 네이버+구글+티스토리]\n"
            f"스펙 나열 금지. 검색창에 칠 법한 질문(방법/비교/후기/가이드)을 제목에 넣을 것.\n"
            f"첫 2~3줄에 결론+수치. 본문은 번호 단계+비교표.\n"
            f"추천 제목 각도:\n{pains}\n"
        )

    def lock_job(self, product_name: str, keyword: str = "") -> Dict[str, Any]:
        """원클릭/배치 루프용 불변 잠금. gather 전 한 번만 만들고 인덱스로 섞지 말 것."""
        rec = self.get_secured_resources(product_name, keyword)
        rec["locked"] = True
        rec["job_id"] = f"{rec['slot']}:{rec['product_name']}:{rec['scene_keyword'][:40]}"
        return rec


_MANAGER: Optional[ProductContentManager] = None


def get_manager() -> ProductContentManager:
    global _MANAGER
    if _MANAGER is None:
        _MANAGER = ProductContentManager()
    return _MANAGER


def canonicalize_loose(product_name: str, keyword: str = "") -> str:
    blob = f"{product_name or ''} {keyword or ''}"
    if any(x in blob for x in ("바이크", "오토바이", "헬멧", "스쿠터", "카울")):
        return "퍼마코트 바이크"
    if any(x in blob for x in ("자동차", "차량", "세차", "도장", "신차", "중고차", "발수", "범퍼", "유리막")) and not any(
        x in blob for x in ("리빙", "듀라", "소파", "싱크")
    ):
        return "퍼마코트 자동차"
    if any(x in blob for x in ("리빙", "듀라", "소파", "싱크", "인덕션", "식탁", "욕실", "가전")):
        return "듀라코트 리빙코트"
    return "퍼마코트 자동차" if any(x in blob for x in ("퍼마",)) else "듀라코트 리빙코트"


def canonicalize(product_name: str, keyword: str = "") -> str:
    return get_manager().canonicalize(product_name, keyword)


def slot_of(product_name: str, keyword: str = "") -> str:
    return get_manager().slot_of(product_name, keyword)


def lock_job_resources(product_name: str, keyword: str = "") -> Dict[str, Any]:
    return get_manager().lock_job(product_name, keyword)


def get_secured_resources(product_name: str, keyword: str = "") -> dict:
    return get_manager().get_secured_resources(product_name, keyword)


def merge_locked_images(
    generated: Optional[Iterable[str]],
    product_name: str,
    *,
    max_count: int = 4,
    prefer_folder: bool = True,
) -> List[str]:
    return get_manager().merge_locked_images(
        generated, product_name, max_count=max_count, prefer_folder=prefer_folder
    )


def scene_keyword(product_name: str, keyword: str = "") -> str:
    return get_manager().scene_keyword(product_name, keyword)


def seo_prompt_block(product_name: str, keyword: str = "") -> str:
    return get_manager().seo_prompt_block(product_name, keyword)


def pain_titles_for(product_name: str, keyword: str = "") -> List[str]:
    rec = get_manager().get_secured_resources(product_name, keyword)
    return list(rec.get("pain_titles") or [])


def hyperreal_scene_lock(product_name: str, keyword: str = "", title: str = "", content: str = "") -> str:
    """이미지 프롬프트용 슬롯 고정 장면. 본문 발췌(중간 시공/끝 결과)를 우선."""
    rec = get_manager().get_secured_resources(product_name, keyword)
    slot = rec["slot"]
    try:
        from app.content.article_flow_images import infer_visual

        vis = infer_visual(
            excerpt=f"{title or ''} {content or ''}",
            product=rec["product_name"],
            keyword=keyword or rec.get("scene_keyword") or "",
            role="end" if any(x in (content or "") for x in ("전후", "결과", "발수", "3개월")) else "mid",
            slot=slot,
        )
        if vis.get("scene_en"):
            return str(vis["scene_en"])
    except Exception:
        pass
    kw = rec["scene_keyword"]
    if slot == "living":
        blob = f"{kw} {title or ''} {content or ''}"
        if any(x in blob for x in ("소파", "가죽")):
            return "leather or fabric sofa nano coating, living room, coating bottle, no car no motorcycle no food"
        if any(x in blob for x in ("인덕션", "쿡탑")):
            return "induction cooktop nano coating, empty kitchen, coating bottle, no food no dishes no car"
        if any(x in blob for x in ("식탁", "원목", "상판", "테이블")):
            return "empty wooden or ceramic tabletop nano coating, applicator pad, coating bottle, no food no car"
        if any(x in blob for x in ("싱크", "욕실", "수전", "물때")):
            return "bathroom faucet or sink nano coating, microfiber, coating bottle, no food no car"
        return "home furniture appliance nano coating, bright apartment, coating bottle, no car no motorcycle no food"
    if slot == "bike":
        return "motorcycle fairing or helmet visor ceramic coating, glossy clear coat, no car interior no kitchen no food"
    return "car hood or bumper ceramic coating in garage, water beading on paint, no motorcycle no kitchen furniture no food"


__all__ = [
    "CANONICAL_PRODUCTS",
    "ProductContentManager",
    "canonicalize",
    "ensure_image_folders",
    "get_manager",
    "get_secured_resources",
    "hyperreal_scene_lock",
    "lock_job_resources",
    "merge_locked_images",
    "pain_titles_for",
    "scene_keyword",
    "seo_prompt_block",
    "slot_of",
]
