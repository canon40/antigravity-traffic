# -*- coding: utf-8 -*-
"""상품 상세페이지 카드 섹션 생성.

미리캔버스 같은 편집기는 공개 API 가 없어 자동화할 수 없다. 카드 섹션은
문구만 바꿔 반복 생산하는 성격이라 템플릿을 코드로 두는 편이 낫다. 편집기
UI 변경에 깨지지 않고, 상품·키워드가 늘어도 한 번에 다시 뽑을 수 있다.

폭은 860px 로 고정한다. 스마트스토어 상세페이지 권장 폭이고, 이보다 넓으면
모바일에서 축소되어 글자가 뭉갠다.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFont

from app_resources import get_storage_dir

WIDTH = 860
MARGIN = 64

# 맑은고딕은 윈도우 기본 탑재라 별도 설치 없이 쓸 수 있다.
_FONT_DIR = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
_FONT_REGULAR = os.path.join(_FONT_DIR, "malgun.ttf")
_FONT_BOLD = os.path.join(_FONT_DIR, "malgunbd.ttf")


@dataclass
class Theme:
    """색 구성. 상품 라인별로 다르게 준다."""

    bg: str = "#FFFFFF"
    ink: str = "#111827"
    muted: str = "#6B7280"
    accent: str = "#2563EB"
    accent_soft: str = "#EFF6FF"
    line: str = "#E5E7EB"


THEMES = {
    "living": Theme(accent="#0F9488", accent_soft="#ECFDF5"),
    "car": Theme(accent="#1D4ED8", accent_soft="#EFF6FF"),
    "bike": Theme(accent="#B91C1C", accent_soft="#FEF2F2"),
}


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = _FONT_BOLD if bold else _FONT_REGULAR
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default(size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    """어절 단위 줄바꿈. 한 어절이 폭을 넘으면 글자 단위로 자른다."""
    lines: list[str] = []
    for paragraph in str(text).split("\n"):
        if not paragraph.strip():
            lines.append("")
            continue
        line = ""
        for word in paragraph.split(" "):
            trial = f"{line} {word}".strip()
            if draw.textlength(trial, font=font) <= max_width or not line:
                line = trial
                continue
            lines.append(line)
            line = word
            while draw.textlength(line, font=font) > max_width and len(line) > 1:
                cut = len(line) - 1
                while cut > 1 and draw.textlength(line[:cut], font=font) > max_width:
                    cut -= 1
                lines.append(line[:cut])
                line = line[cut:]
        if line:
            lines.append(line)
    return lines


def _text_block(draw, xy, text, font, fill, max_width, leading) -> int:
    """줄바꿈 렌더 후 다음 y 좌표를 돌려준다."""
    x, y = xy
    for line in _wrap(draw, text, font, max_width):
        if line:
            draw.text((x, y), line, font=font, fill=fill)
        y += leading
    return y


@dataclass
class Card:
    """카드 한 장의 내용."""

    eyebrow: str = ""
    title: str = ""
    body: str = ""
    bullets: list[str] = field(default_factory=list)
    note: str = ""


def render_card(card: Card, theme: Theme) -> Image.Image:
    """내용 길이에 맞춰 높이를 계산해 카드를 그린다."""
    inner = WIDTH - MARGIN * 2
    probe = Image.new("RGB", (WIDTH, 10), theme.bg)
    draw = ImageDraw.Draw(probe)

    f_eyebrow = _font(24, bold=True)
    f_title = _font(46, bold=True)
    f_body = _font(28)
    f_bullet = _font(28)
    f_note = _font(22)

    height = MARGIN
    if card.eyebrow:
        height += 40
    if card.title:
        height += len(_wrap(draw, card.title, f_title, inner)) * 62 + 18
    if card.body:
        height += len(_wrap(draw, card.body, f_body, inner)) * 44 + 12
    if card.bullets:
        height += 14
        for bullet in card.bullets:
            height += len(_wrap(draw, bullet, f_bullet, inner - 46)) * 42 + 20
    if card.note:
        height += 24 + len(_wrap(draw, card.note, f_note, inner - 40)) * 34 + 32
    height += MARGIN

    image = Image.new("RGB", (WIDTH, int(height)), theme.bg)
    draw = ImageDraw.Draw(image)

    # 왼쪽 강조 바 — 카드가 여러 장 이어질 때 시각적 리듬을 만든다.
    draw.rectangle([0, 0, 6, image.height], fill=theme.accent)

    y = MARGIN
    if card.eyebrow:
        draw.text((MARGIN, y), card.eyebrow, font=f_eyebrow, fill=theme.accent)
        y += 40
    if card.title:
        y = _text_block(draw, (MARGIN, y), card.title, f_title, theme.ink, inner, 62) + 18
    if card.body:
        y = _text_block(draw, (MARGIN, y), card.body, f_body, theme.muted, inner, 44) + 12

    if card.bullets:
        y += 14
        for bullet in card.bullets:
            cy = y + 14
            draw.ellipse([MARGIN, cy, MARGIN + 12, cy + 12], fill=theme.accent)
            y = _text_block(
                draw, (MARGIN + 46, y), bullet, f_bullet, theme.ink, inner - 46, 42
            ) + 20

    if card.note:
        y += 24
        lines = _wrap(draw, card.note, f_note, inner - 40)
        box_h = len(lines) * 34 + 36
        draw.rounded_rectangle(
            [MARGIN, y, WIDTH - MARGIN, y + box_h], radius=12, fill=theme.accent_soft
        )
        ny = y + 18
        for line in lines:
            draw.text((MARGIN + 20, ny), line, font=f_note, fill=theme.ink)
            ny += 34

    return image


def render_section(cards: list[Card], theme: Theme, *, gap: int = 24) -> Image.Image:
    """카드를 세로로 이어 붙인 한 장의 섹션 이미지."""
    rendered = [render_card(card, theme) for card in cards]
    total = sum(image.height for image in rendered) + gap * (len(rendered) - 1)
    canvas = Image.new("RGB", (WIDTH, total), theme.line)
    y = 0
    for image in rendered:
        canvas.paste(image, (0, y))
        y += image.height + gap
    return canvas


def output_dir() -> str:
    path = os.path.join(get_storage_dir(), "generated_cards")
    os.makedirs(path, exist_ok=True)
    return path


def save(image: Image.Image, name: str) -> str:
    path = os.path.join(output_dir(), name)
    # 상세페이지는 JPEG 로 올리는 편이 용량이 작고 로딩이 빠르다.
    image.convert("RGB").save(path, "JPEG", quality=88, optimize=True)
    return path


def _spec_path() -> str:
    return os.path.join(get_storage_dir(), "data", "card_sections.json")


def load_spec() -> dict:
    with open(_spec_path(), encoding="utf-8") as handle:
        return json.load(handle)


def build_from_spec(spec: dict | None = None) -> list[str]:
    """정의 파일에 있는 모든 상품의 카드 섹션을 뽑는다."""
    spec = spec or load_spec()
    written: list[str] = []
    for key, block in (spec.get("products") or {}).items():
        theme = THEMES.get(key, Theme())
        cards = [
            Card(
                eyebrow=item.get("eyebrow", ""),
                title=item.get("title", ""),
                body=item.get("body", ""),
                bullets=item.get("bullets") or [],
                note=item.get("note", ""),
            )
            for item in block.get("cards") or []
        ]
        if not cards:
            continue
        written.append(save(render_section(cards, theme), f"{key}_section.jpg"))
        for index, card in enumerate(cards, 1):
            written.append(save(render_card(card, theme), f"{key}_card{index}.jpg"))
    return written


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="상세페이지 카드 섹션 생성")
    parser.add_argument("--product", action="append", help="특정 상품만 (living/car/bike)")
    args = parser.parse_args(argv)

    spec = load_spec()
    if args.product:
        wanted = set(args.product)
        spec = {
            "products": {k: v for k, v in (spec.get("products") or {}).items() if k in wanted}
        }

    paths = build_from_spec(spec)
    if not paths:
        print("생성할 카드가 없다. data/card_sections.json 을 확인한다.")
        return 1
    print(f"{len(paths)}개 생성 → {output_dir()}")
    for path in paths:
        with Image.open(path) as image:
            size = os.path.getsize(path) // 1024
            print(f"  {os.path.basename(path):28} {image.width}x{image.height}  {size}KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
