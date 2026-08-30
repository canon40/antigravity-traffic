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
import random
from dataclasses import dataclass, field

from PIL import Image, ImageDraw, ImageFilter, ImageFont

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
    # 이미지 위에 글자를 올릴 때 쓰는 색. 배경이 어두워지므로 반전시킨다.
    ink_on_image: str = "#FFFFFF"
    muted_on_image: str = "#E5E7EB"
    # 사진이 없을 때 대신 깔 그라디언트.
    grad_from: str = "#1E3A8A"
    grad_to: str = "#2563EB"


THEMES = {
    "living": Theme(
        accent="#0F9488", accent_soft="#ECFDF5", grad_from="#0F766E", grad_to="#14B8A6"
    ),
    "car": Theme(
        accent="#1D4ED8", accent_soft="#EFF6FF", grad_from="#1E3A8A", grad_to="#3B82F6"
    ),
    "bike": Theme(
        accent="#B91C1C", accent_soft="#FEF2F2", grad_from="#7F1D1D", grad_to="#DC2626"
    ),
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


def _rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _gradient(size: tuple[int, int], start: str, end: str) -> Image.Image:
    """대각선 그라디언트. 작게 그려 확대하면 빠르고 결과도 같다."""
    r1, g1, b1 = _rgb(start)
    r2, g2, b2 = _rgb(end)
    small = Image.new("RGB", (64, 64))
    pixels = small.load()
    for y in range(64):
        for x in range(64):
            t = (x + y) / 126
            pixels[x, y] = (
                int(r1 + (r2 - r1) * t),
                int(g1 + (g2 - g1) * t),
                int(b1 + (b2 - b1) * t),
            )
    return small.resize(size, Image.LANCZOS)


def _beading(image: Image.Image, seed: int = 0) -> Image.Image:
    """물방울이 맺힌 듯한 모티프.

    코팅제의 핵심 효용이 비딩이라 배경 장식으로 그대로 쓸 수 있다. 사진을
    구하지 못한 상태에서도 제품 성격이 드러난다.
    """
    width, height = image.size
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    rng = random.Random(seed or 7)
    for _ in range(int(width * height / 5200)):
        radius = rng.randint(6, 34)
        x = rng.randint(-radius, width + radius)
        y = rng.randint(-radius, height + radius)
        # 방울 몸체는 아주 옅게, 위쪽 하이라이트로 볼륨을 만든다.
        draw.ellipse(
            [x - radius, y - radius, x + radius, y + radius],
            fill=(255, 255, 255, rng.randint(16, 40)),
        )
        hi = max(2, radius // 3)
        draw.ellipse(
            [
                x - radius * 0.45 - hi,
                y - radius * 0.5 - hi,
                x - radius * 0.45 + hi,
                y - radius * 0.5 + hi,
            ],
            fill=(255, 255, 255, rng.randint(70, 120)),
        )
    layer = layer.filter(ImageFilter.GaussianBlur(0.6))
    base = image.convert("RGBA")
    base.alpha_composite(layer)
    return base.convert("RGB")


def _scrim(image: Image.Image, *, strength: int = 150, top_down: bool = False) -> Image.Image:
    """글자 가독성용 어두운 덮개. 이미지 위 텍스트에는 반드시 필요하다."""
    width, height = image.size
    overlay = Image.new("L", (1, height))
    pixels = overlay.load()
    for y in range(height):
        t = (y / max(1, height - 1)) if not top_down else 1 - (y / max(1, height - 1))
        # 아래쪽(또는 위쪽)으로 갈수록 짙게 — 텍스트가 놓이는 쪽을 덮는다.
        pixels[0, y] = int(strength * (0.35 + 0.65 * t))
    mask = overlay.resize((width, height))
    dark = Image.new("RGB", (width, height), (0, 0, 0))
    return Image.composite(dark, image.convert("RGB"), mask)


def _adaptive_strength(image: Image.Image, *, floor: int = 150) -> int:
    """사진 밝기에 맞춘 덮개 세기.

    상품 사진은 흰 배경 스튜디오 컷이 많다. 고정 세기로 덮으면 흰 글자가
    밝은 사진에 묻히므로, 평균 밝기가 높을수록 더 짙게 덮는다.
    """
    histogram = image.convert("L").resize((32, 32)).histogram()
    total = sum(histogram) or 1
    mean = sum(level * count for level, count in enumerate(histogram)) / total
    # 밝기 0 → floor, 255 → 225 로 선형 증가.
    return int(min(225, floor + (225 - floor) * (mean / 255)))


def _resolve_image_path(source: str) -> str | None:
    if not source:
        return None
    if os.path.isabs(source) and os.path.exists(source):
        return source
    for base in (get_storage_dir(), os.path.dirname(os.path.abspath(__file__))):
        path = os.path.join(base, source)
        if os.path.exists(path):
            return path
    return None


def _cover(source: str, size: tuple[int, int]) -> Image.Image | None:
    """비율 유지하며 채우고 중앙 크롭. CSS object-fit: cover 와 같다."""
    path = _resolve_image_path(source)
    if not path:
        return None
    try:
        with Image.open(path) as handle:
            photo = handle.convert("RGB")
    except OSError:
        return None
    target_w, target_h = size
    scale = max(target_w / photo.width, target_h / photo.height)
    resized = photo.resize(
        (max(1, round(photo.width * scale)), max(1, round(photo.height * scale))),
        Image.LANCZOS,
    )
    left = (resized.width - target_w) // 2
    top = (resized.height - target_h) // 2
    return resized.crop((left, top, left + target_w, top + target_h))


def _visual(
    size: tuple[int, int], theme: Theme, *, source: str = "", seed: int = 0
) -> Image.Image:
    """카드용 시각 요소. 사진이 있으면 사진, 없으면 그라디언트 + 비딩."""
    photo = _cover(source, size) if source else None
    if photo is not None:
        return photo
    return _beading(_gradient(size, theme.grad_from, theme.grad_to), seed=seed)


@dataclass
class Card:
    """카드 한 장의 내용."""

    eyebrow: str = ""
    title: str = ""
    body: str = ""
    bullets: list[str] = field(default_factory=list)
    note: str = ""
    # plain: 기존 흰 배경 / hero: 위쪽 이미지 띠 / overlay: 이미지 위 텍스트
    layout: str = "plain"
    image: str = ""
    image_height: int = 0


def _fonts() -> dict:
    return {
        "eyebrow": _font(24, bold=True),
        "title": _font(46, bold=True),
        "body": _font(28),
        "bullet": _font(28),
        "note": _font(22),
    }


def _text_height(draw, card: Card, fonts: dict, inner: int) -> int:
    """본문 영역이 차지할 높이. 카드 높이를 미리 정하는 데 쓴다."""
    height = 0
    if card.eyebrow:
        height += 40
    if card.title:
        height += len(_wrap(draw, card.title, fonts["title"], inner)) * 62 + 18
    if card.body:
        height += len(_wrap(draw, card.body, fonts["body"], inner)) * 44 + 12
    if card.bullets:
        height += 14
        for bullet in card.bullets:
            height += len(_wrap(draw, bullet, fonts["bullet"], inner - 46)) * 42 + 20
    if card.note:
        height += 24 + len(_wrap(draw, card.note, fonts["note"], inner - 40)) * 34 + 32
    return height


def _draw_text(
    draw, card: Card, theme: Theme, fonts: dict, inner: int, y: int, *, on_image: bool
) -> int:
    ink = theme.ink_on_image if on_image else theme.ink
    muted = theme.muted_on_image if on_image else theme.muted
    # 이미지 위에서는 accent 가 배경에 묻히므로 흰색으로 대체한다.
    mark = theme.ink_on_image if on_image else theme.accent

    if card.eyebrow:
        draw.text((MARGIN, y), card.eyebrow, font=fonts["eyebrow"], fill=mark)
        y += 40
    if card.title:
        y = _text_block(draw, (MARGIN, y), card.title, fonts["title"], ink, inner, 62) + 18
    if card.body:
        y = _text_block(draw, (MARGIN, y), card.body, fonts["body"], muted, inner, 44) + 12

    if card.bullets:
        y += 14
        for bullet in card.bullets:
            cy = y + 14
            draw.ellipse([MARGIN, cy, MARGIN + 12, cy + 12], fill=mark)
            y = (
                _text_block(
                    draw, (MARGIN + 46, y), bullet, fonts["bullet"], ink, inner - 46, 42
                )
                + 20
            )

    if card.note:
        y += 24
        lines = _wrap(draw, card.note, fonts["note"], inner - 40)
        box_h = len(lines) * 34 + 36
        box = [MARGIN, y, WIDTH - MARGIN, y + box_h]
        if on_image:
            draw.rounded_rectangle(box, radius=12, outline=theme.ink_on_image, width=2)
        else:
            draw.rounded_rectangle(box, radius=12, fill=theme.accent_soft)
        ny = y + 18
        for line in lines:
            draw.text((MARGIN + 20, ny), line, font=fonts["note"], fill=ink)
            ny += 34
        y += box_h

    return y


def render_card(card: Card, theme: Theme, *, seed: int = 0) -> Image.Image:
    """내용 길이에 맞춰 높이를 계산해 카드를 그린다."""
    inner = WIDTH - MARGIN * 2
    fonts = _fonts()
    probe = ImageDraw.Draw(Image.new("RGB", (WIDTH, 10), theme.bg))
    text_h = _text_height(probe, card, fonts, inner)
    layout = (card.layout or "plain").lower()

    if layout == "overlay":
        # 카드 전체가 이미지. 여백을 넉넉히 줘야 사진 위에서 글자가 읽힌다.
        height = text_h + MARGIN * 2 + 40
        image = _visual((WIDTH, height), theme, source=card.image, seed=seed)
        image = _scrim(image, strength=_adaptive_strength(image))
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, 0, 6, height], fill=theme.accent)
        _draw_text(draw, card, theme, fonts, inner, MARGIN + 20, on_image=True)
        return image

    if layout == "hero":
        # 세로 사진이 원본인 경우가 많다. 띠가 너무 납작하면 중앙 크롭에서
        # 피사체가 잘려 무엇을 찍었는지 알 수 없게 된다.
        band = card.image_height or 420
        height = band + text_h + MARGIN
        image = Image.new("RGB", (WIDTH, int(height)), theme.bg)
        visual = _visual((WIDTH, band), theme, source=card.image, seed=seed)
        image.paste(visual, (0, 0))
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, 0, 6, image.height], fill=theme.accent)
        _draw_text(draw, card, theme, fonts, inner, band + 40, on_image=False)
        return image

    height = text_h + MARGIN * 2
    image = Image.new("RGB", (WIDTH, int(height)), theme.bg)
    draw = ImageDraw.Draw(image)
    # 왼쪽 강조 바 — 카드가 여러 장 이어질 때 시각적 리듬을 만든다.
    draw.rectangle([0, 0, 6, image.height], fill=theme.accent)
    _draw_text(draw, card, theme, fonts, inner, MARGIN, on_image=False)
    return image


def render_section(cards: list[Card], theme: Theme, *, gap: int = 24) -> Image.Image:
    """카드를 세로로 이어 붙인 한 장의 섹션 이미지."""
    rendered = [render_card(card, theme, seed=index + 1) for index, card in enumerate(cards)]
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


def available_photos(key: str) -> list[str]:
    """photos/ 에 놓인 해당 상품 사진. `living_1.jpg` 처럼 상품키로 시작해야 한다.

    사진을 넣기만 하면 잡히도록 해서, 정의 파일을 매번 고치지 않아도 되게 한다.
    """
    folder = os.path.join(get_storage_dir(), "photos")
    if not os.path.isdir(folder):
        return []
    names = [
        name
        for name in sorted(os.listdir(folder))
        if name.lower().startswith(f"{key}_")
        and name.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
    ]
    return [os.path.join(folder, name) for name in names]


def build_from_spec(spec: dict | None = None, *, auto_photos: bool = True) -> list[str]:
    """정의 파일에 있는 모든 상품의 카드 섹션을 뽑는다."""
    spec = spec or load_spec()
    written: list[str] = []
    for key, block in (spec.get("products") or {}).items():
        theme = THEMES.get(key, Theme())
        pool = available_photos(key) if auto_photos else []
        cards = [
            Card(
                eyebrow=item.get("eyebrow", ""),
                title=item.get("title", ""),
                body=item.get("body", ""),
                bullets=item.get("bullets") or [],
                note=item.get("note", ""),
                layout=item.get("layout", "plain"),
                image=item.get("image", ""),
                image_height=int(item.get("image_height") or 0),
            )
            for item in block.get("cards") or []
        ]
        if not cards:
            continue

        # 사진은 시각 요소를 쓰는 카드에만, 놓인 순서대로 배분한다.
        for card in cards:
            if card.image or card.layout not in ("overlay", "hero") or not pool:
                continue
            card.image = pool.pop(0)
        written.append(save(render_section(cards, theme), f"{key}_section.jpg"))
        for index, card in enumerate(cards, 1):
            written.append(save(render_card(card, theme, seed=index), f"{key}_card{index}.jpg"))
    return written


def main(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="상세페이지 카드 섹션 생성")
    parser.add_argument("--product", action="append", help="특정 상품만 (living/car/bike)")
    parser.add_argument(
        "--no-photos",
        action="store_true",
        help="photos/ 사진을 무시하고 그라디언트 배경으로만 뽑는다",
    )
    args = parser.parse_args(argv)

    spec = load_spec()
    if args.product:
        wanted = set(args.product)
        spec = {
            "products": {k: v for k, v in (spec.get("products") or {}).items() if k in wanted}
        }

    for key in (spec.get("products") or {}):
        count = 0 if args.no_photos else len(available_photos(key))
        print(f"{key:8} photos/ 사진 {count}장")

    paths = build_from_spec(spec, auto_photos=not args.no_photos)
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
