# -*- coding: utf-8 -*-
"""글 흐름(중간·끝)에 맞는 이미지 슬롯.

본문을 버킷으로 재배치하지 않고, 실제 문단 순서에서
중간/끝 위치를 고른 뒤 그 주변 문장으로 장면을 추론한다.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

_MARKER_RE = re.compile(r"\[IMAGE\d*\]|\[이미지\d*\]", re.I)

_SURFACE_LIVING = (
    ("sofa", ("소파", "가죽", "패브릭")),
    ("cooktop", ("인덕션", "쿡탑", "가스레인지")),
    ("table", ("식탁", "원목", "상판", "테이블", "세라믹")),
    ("glass", ("유리", "유리창", "강화유리", "유리문", "거울", "샤워부스")),
    ("appliance", ("가전", "냉장고", "세탁기", "전자레인지", "에어컨", "공기청정", "티비", "tv")),
    ("sink", ("싱크", "욕실", "수전", "물때", "세면", "세면대", "수도꼭지")),
    ("wall", ("벽", "벽지", "전셋집", "가구")),
)
_SURFACE_CAR = (
    ("water", ("발수", "물방울", "장마", "비 오", "빗물")),
    ("scratch", ("스크래치", "잔기스", "광택", "스월")),
    ("bumper", ("범퍼", "가니쉬", "플라스틱")),
    ("hood", ("후드", "도장", "본네트", "클리어", "유리막", "세차")),
)
_SURFACE_BIKE = (
    ("helmet", ("헬멧", "쉴드", "바이저")),
    ("rust", ("녹", "방청", "부식", "크롬")),
    ("fairing", ("카울", "페인트", "바이크", "오토바이", "스쿠터")),
)


def normalize_visual_slot(slot: str) -> str:
    """traffic_* 등 슬롯을 living/car/bike로 정규화."""
    s = (slot or "").strip().lower()
    if s in ("living", "car", "bike"):
        return s
    if s.startswith("traffic_home") or s in ("traffic_home", "home", "livingcoat"):
        return "living"
    if s.startswith("traffic_bike"):
        return "bike"
    if s.startswith("traffic_auto") or s in ("traffic_auto", "auto"):
        return "car"
    return s


def paragraph_blocks(text: str) -> List[str]:
    raw = _MARKER_RE.sub("", text or "").strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    return paras or ([raw] if raw else [])


def infer_visual(
    excerpt: str,
    product: str = "",
    keyword: str = "",
    role: str = "mid",
    slot: str = "",
) -> Dict[str, str]:
    blob = f"{keyword or ''} {excerpt or ''} {product or ''}"
    sl = normalize_visual_slot(slot or "")
    if not sl:
        if any(x in blob for x in ("바이크", "헬멧", "오토바이", "스쿠터", "카울")):
            sl = "bike"
        elif any(x in blob for x in ("자동차", "세차", "도장", "유리막", "퍼마코트 자동차")):
            sl = "car"
        else:
            sl = "living"

    surface = "generic"
    if sl == "living":
        for name, keys in _SURFACE_LIVING:
            if any(k in blob for k in keys):
                surface = name
                break
        surface = surface if surface != "generic" else "furniture"
    elif sl == "car":
        for name, keys in _SURFACE_CAR:
            if any(k in blob for k in keys):
                surface = name
                break
        surface = surface if surface != "generic" else "hood"
    else:
        for name, keys in _SURFACE_BIKE:
            if any(k in blob for k in keys):
                surface = name
                break
        surface = surface if surface != "generic" else "fairing"

    howto = any(k in blob for k in ("단계", "시공", "도포", "바르", "어플리", "준비물", "체크"))
    compare = any(k in blob for k in ("비교", "vs", "샵", "견적", "가성비", "업체"))
    result = any(k in blob for k in ("전후", "결과", "발수", "광택", "3개월", "써 본", "체감")) or role == "end"
    if compare and role != "end":
        action = "compare"
        label = "comparison"
    elif howto and role != "end":
        action = "apply"
        label = "howto"
    elif result or role == "end":
        action = "result"
        label = "review" if role != "end" else "summary"
    else:
        action = "apply" if role == "mid" else "result"
        label = "howto" if role == "mid" else "summary"

    scene = _scene_en(sl, surface, action)
    return {
        "slot": sl,
        "surface": surface,
        "action": action,
        "label": label,
        "scene_en": scene,
    }


def _scene_en(slot: str, surface: str, action: str) -> str:
    applying = action == "apply"
    if slot == "living":
        surfaces = {
            "sofa": (
                "hands applying fabric or leather protectant on sofa armrest, coating bottle, living room daylight, no people faces, no food",
                "clean leather or fabric sofa AFTER coating, stain-resistant look, living room, no people, no food",
            ),
            "cooktop": (
                "applying nano coating on EMPTY induction cooktop with microfiber, coating bottle, no food no dishes",
                "fingerprint-free EMPTY induction cooktop AFTER coating, glossy black glass, no food no dishes",
            ),
            "table": (
                "close-up EMPTY wooden or ceramic tabletop being coated with applicator pad and coating bottle, no food no plates",
                "finished ceramic-coated EMPTY tabletop gloss, fingerprint-free, coating bottle corner, no food no dishes",
            ),
            "glass": (
                "applying nano coating on glass shower door or window pane with microfiber, water stains before coating, no people",
                "glass shower door AFTER nano coating, round water beads rolling off, bright bathroom, no people",
            ),
            "appliance": (
                "applying protective coating on refrigerator or washing machine front panel, microfiber, coating bottle, no people",
                "clean coated appliance surface AFTER nano coating, fingerprint-free glossy finish, modern kitchen, no people",
            ),
            "sink": (
                "applying nano coating on bathroom chrome faucet or sink, microfiber, coating bottle, no people",
                "chrome faucet AFTER nano coating, water beading, empty sink, no people",
            ),
            "wall": (
                "applying clear protective coating on interior wall or furniture near wall, apartment, coating bottle, no people",
                "clean protected interior wall or furniture surface AFTER coating, bright apartment, no people",
            ),
            "furniture": (
                "home furniture or appliance nano coating application, coating bottle, bright apartment, no car no motorcycle no food",
                "protected home furniture or appliance AFTER coating, glossy clean surface, apartment, no car no food",
            ),
        }
        a, b = surfaces.get(surface) or surfaces["furniture"]
        if action == "compare":
            return "editorial comparison: DIY home coating bottle on furniture vs implied shop service, no food no people faces"
        return a if applying else b
    if slot == "bike":
        surfaces = {
            "helmet": (
                "applying hydrophobic coating on motorcycle helmet visor with applicator, outdoor daylight, no people faces",
                "motorcycle helmet visor AFTER coating, rain beading off clear shield, no people",
            ),
            "rust": (
                "applying anti-rust clear coat on motorcycle chrome or metal parts, coating bottle, no kitchen",
                "shiny rust-protected motorcycle chrome AFTER coating, outdoor, no kitchen no food",
            ),
            "fairing": (
                "hands applying ceramic coating on motorcycle fairing or cowl with applicator pad, coating bottle, no car interior",
                "glossy motorcycle fairing AFTER ceramic coating, water beading, no car no kitchen",
            ),
        }
        a, b = surfaces.get(surface) or surfaces["fairing"]
        if action == "compare":
            return "DIY motorcycle ceramic coating bottle next to glossy fairing vs shop detail, no kitchen no food"
        return a if applying else b
    # car
    surfaces = {
        "water": (
            "applying ceramic coating on car paint focusing on hydrophobic prep, garage, coating bottle, no people faces",
            "extreme close-up water beading on ceramic-coated car paint after rain, 85mm, no people no kitchen",
        ),
        "scratch": (
            "correcting light swirl marks then applying ceramic coating on car panel, garage, no people faces",
            "mirror-gloss car paint AFTER coating, swirl-free reflection, garage daylight, no people",
        ),
        "bumper": (
            "applying coating on car bumper or plastic trim, applicator pad, coating bottle, garage, no people",
            "restored car bumper plastic AFTER coating, rich black gloss, no kitchen",
        ),
        "hood": (
            "detailing applicator spreading ceramic coating on car hood in garage, coating bottle, no people faces",
            "freshly ceramic-coated car hood with sharp water beads, garage, no motorcycle no kitchen",
        ),
    }
    a, b = surfaces.get(surface) or surfaces["hood"]
    if action == "compare":
        return "editorial: DIY ceramic coating bottle on car hood vs expensive shop detailing, garage, no people faces no kitchen"
    return a if applying else b


def build_flow_slots(
    body: str,
    count: int = 2,
    product: str = "",
    keyword: str = "",
    title: str = "",
    slot: str = "",
) -> List[Dict]:
    """문단 순서 기준 중간·끝 슬롯. count=1 끝만, 2=중간+끝, 3=1/3·2/3·끝."""
    try:
        count = max(1, min(3, int(count or 2)))
    except Exception:
        count = 2
    paras = paragraph_blocks(body or title or keyword)
    if not paras:
        paras = [(title or keyword or product or "코팅").strip() or "코팅"]
    n = len(paras)

    def _pick_mid() -> int:
        lo, hi = max(0, n // 4), max(0, min(n - 2, (3 * n) // 4))
        keys = ("단계", "시공", "도포", "비교", "vs", "비용", "준비물", "체크", "바르")
        for i, p in enumerate(paras):
            if lo <= i <= hi and any(k in p for k in keys):
                return i
        return max(0, min(n - 2 if n >= 2 else 0, n // 2))

    if count == 1 or n == 1:
        idx_roles = [(n - 1, "end")]
    elif count == 2:
        idx_roles = [(_pick_mid(), "mid"), (n - 1, "end")]
    else:
        idx_roles = [
            (max(0, n // 3 - 1), "mid"),
            (max(1, (2 * n) // 3 - 1), "late"),
            (n - 1, "end"),
        ]

    seen = set()
    uniq = []
    for idx, role in idx_roles:
        idx = max(0, min(n - 1, int(idx)))
        if idx in seen and n > 1:
            for alt in (idx - 1, idx + 1, n - 1, 0):
                if 0 <= alt < n and alt not in seen:
                    idx = alt
                    break
        if idx in seen:
            continue
        seen.add(idx)
        uniq.append((idx, role))
    if not uniq:
        uniq = [(n - 1, "end")]

    slots: List[Dict] = []
    for idx, role in uniq:
        nearby = paras[max(0, idx - 1) : min(n, idx + 2)]
        excerpt = "\n".join(nearby)[:700]
        vis = infer_visual(excerpt, product, f"{keyword} {title}", role, slot=slot)
        slots.append(
            {
                "para_index": idx,
                "role": role,
                "excerpt": excerpt,
                "surface": vis["surface"],
                "action": vis["action"],
                "label": vis["label"],
                "scene_en": vis["scene_en"],
                "slot": vis["slot"],
            }
        )
    return slots


def inject_flow_markers(body: str, count: int = 2, slots: Optional[List[Dict]] = None) -> str:
    """슬롯 문단 뒤에 [IMAGE] 삽입. slots 없으면 body로 다시 계산."""
    text = _MARKER_RE.sub("", body or "").strip()
    if not text:
        return (body or "").strip()
    plan = slots if slots else build_flow_slots(text, count=count)
    paras = paragraph_blocks(text)
    if not paras:
        extra = "\n\n[IMAGE]\n" if count <= 1 else "\n\n[IMAGE]\n\n[IMAGE]\n"
        return text + extra
    insert_at = {int(s.get("para_index") or 0) for s in plan}
    out: List[str] = []
    for i, p in enumerate(paras):
        out.append(p)
        if i in insert_at:
            out.append("[IMAGE]")
    # 슬롯이 비었거나 문단 수 부족하면 끝에 보장
    have = sum(1 for x in out if x.strip() == "[IMAGE]")
    need = max(1, min(3, int(count or 2)))
    while have < need:
        out.append("[IMAGE]")
        have += 1
    return "\n\n".join(out).strip()
