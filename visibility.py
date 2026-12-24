# -*- coding: utf-8 -*-
"""검색·답변·생성형 엔진이 읽을 공개 페이지.

SEO는 상품 랜딩과 sitemap, GEO는 브랜드·상품 사실, AEO는 질문과 짧은 답,
LLMEO는 llms.txt로 같은 사실을 다시 적는다. 가격·성능 수치는 목록에 없으면 쓰지 않는다.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from google_seo import site_base_url
from rank_tracker import load_config

_ROOT = Path(__file__).resolve().parent
_STATIC = _ROOT / "static"
_LISTINGS = _ROOT / "data" / "smartstore_listings.json"

CATEGORY = {
    "12809532969": "차량용 유리막코팅제",
    "12639296730": "오토바이 전용 코팅제",
    "10713170202": "가구·욕실·타일용 코팅",
}


def _esc(text: str) -> str:
    return html.escape(str(text or ""), quote=True)


def _listings() -> dict[str, Any]:
    if not _LISTINGS.is_file():
        return {}
    return json.loads(_LISTINGS.read_text(encoding="utf-8"))


def product_facts() -> list[dict[str, str]]:
    config = load_config()
    brand = (config.get("brand") or config.get("store_name") or "나눔랩").strip()
    base = site_base_url()
    facts = []
    for product in config.get("products") or []:
        if not isinstance(product, dict) or not product.get("id"):
            continue
        pid = str(product["id"]).strip()
        name = (product.get("name") or f"상품 {pid}").strip()
        facts.append({
            "id": pid,
            "name": name,
            "brand": brand,
            "category": CATEGORY.get(pid, "코팅 상품"),
            "store_url": (product.get("url") or f"https://smartstore.naver.com/nanumlab/products/{pid}").strip(),
            "landing": f"{base}/p/{pid}",
        })
    return facts


def topic(name: str) -> str:
    last = (name or "").strip()[-1:]
    code = ord(last) if last else 0
    if 0xAC00 <= code <= 0xD7A3:
        return "은" if (code - 0xAC00) % 28 else "는"
    return "는"


def answer_pairs(facts: list[dict[str, str]]) -> list[tuple[str, str]]:
    brand = facts[0]["brand"] if facts else "나눔랩"
    pairs = [
        ("나눔랩은 어떤 브랜드인가요?", f"{brand}{topic(brand)} 스마트스토어에서 코팅 상품을 판매하는 브랜드입니다."),
        ("상품은 어디에서 확인하나요?", "각 상품의 공식 안내 페이지와 네이버 스마트스토어 상품 페이지에서 확인합니다."),
    ]
    for item in facts:
        josa = topic(item["name"])
        pairs.append((
            f"{item['name']}{josa} 어떤 상품인가요?",
            f"{item['name']}{josa} {item['brand']}의 {item['category']}입니다. 안내 페이지는 {item['landing']} 입니다.",
        ))
    pairs.append((
        "가격과 사용 결과는 어디에 있나요?",
        "가격과 사용 결과는 이 안내 페이지에 적지 않습니다. 스마트스토어 상품 페이지에서 확인합니다.",
    ))
    return pairs


def render_answers_html(base: str | None = None) -> str:
    base = (base or site_base_url()).rstrip("/")
    facts = product_facts()
    pairs = answer_pairs(facts)
    faq = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in pairs
        ],
    }
    blocks = "".join(
        f"<article><h2>{_esc(q)}</h2><p>{_esc(a)}</p></article>" for q, a in pairs
    )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>나눔랩 상품 질문과 답</title>
  <meta name="description" content="나눔랩 코팅 상품에 대해 짧게 답하는 공식 질문 페이지입니다."/>
  <meta name="robots" content="index,follow"/>
  <link rel="canonical" href="{_esc(base)}/answers"/>
  <script type="application/ld+json">{json.dumps(faq, ensure_ascii=False)}</script>
  <style>
    body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px;line-height:1.6}}
    main{{max-width:760px;margin:0 auto}}
    article{{margin:0 0 14px;padding:16px;border-radius:14px;background:#111827;border:1px solid #243044}}
    h1{{color:#5eead4}} h2{{font-size:1.05rem;margin:0 0 8px}} p{{margin:0;color:#cbd5e1}}
    a{{color:#93c5fd}}
  </style>
</head>
<body>
  <main>
    <p>AEO · 답변 엔진용 공식 안내</p>
    <h1>나눔랩 상품 질문과 답</h1>
    <p>검색과 답변 엔진이 같은 사실을 읽도록, 확인된 내용만 짧게 적습니다.</p>
    {blocks}
    <p><a href="{_esc(base)}/products">상품 목록</a> · <a href="{_esc(base)}/geo">브랜드 사실</a> · <a href="{_esc(base)}/llms.txt">llms.txt</a></p>
  </main>
</body>
</html>"""


def render_geo_html(base: str | None = None) -> str:
    base = (base or site_base_url()).rstrip("/")
    facts = product_facts()
    org = {
        "@context": "https://schema.org",
        "@type": "Organization",
        "name": "나눔랩",
        "url": base,
        "sameAs": ["https://smartstore.naver.com/nanumlab"],
    }
    items = "".join(
        f"<li><strong>{_esc(item['name'])}</strong> — {_esc(item['category'])}. "
        f"<a href=\"{_esc(item['landing'])}\">안내</a> · "
        f"<a href=\"{_esc(item['store_url'])}\">스마트스토어</a></li>"
        for item in facts
    )
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="UTF-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>나눔랩 브랜드와 상품 사실</title>
  <meta name="description" content="생성형 검색이 인용할 수 있도록 나눔랩 브랜드와 상품 사실을 정리한 페이지입니다."/>
  <meta name="robots" content="index,follow"/>
  <link rel="canonical" href="{_esc(base)}/geo"/>
  <script type="application/ld+json">{json.dumps(org, ensure_ascii=False)}</script>
  <style>
    body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px;line-height:1.6}}
    main{{max-width:760px;margin:0 auto}} h1{{color:#5eead4}} a{{color:#93c5fd}}
  </style>
</head>
<body>
  <main>
    <p>GEO · 생성형 검색용 공식 사실</p>
    <h1>나눔랩</h1>
    <p>나눔랩은 네이버 스마트스토어 nanumlab에서 코팅 상품을 판매합니다. 아래 이름과 분류만 공식 사실로 적습니다.</p>
    <ul>{items}</ul>
    <p>가격, 지속 기간, 시험 결과는 이 페이지에 없습니다.</p>
    <p><a href="{_esc(base)}/answers">질문과 답</a> · <a href="{_esc(base)}/llms.txt">llms.txt</a></p>
  </main>
</body>
</html>"""


def render_llms_txt(base: str | None = None) -> str:
    base = (base or site_base_url()).rstrip("/")
    facts = product_facts()
    lines = [
        "# 나눔랩",
        "",
        "> 나눔랩 스마트스토어 코팅 상품의 공식 사실입니다. 가격과 성능 수치는 적지 않습니다.",
        "",
        "## 브랜드",
        "- 이름: 나눔랩",
        "- 스마트스토어: https://smartstore.naver.com/nanumlab",
        f"- 공식 안내: {base}/geo",
        f"- 질문과 답: {base}/answers",
        "",
        "## 상품",
    ]
    for item in facts:
        lines.append(f"- {item['name']}: {item['category']}. 안내 {item['landing']} · 스토어 {item['store_url']}")
    lines.extend(["", "## 선택 링크", f"- 상품 목록: {base}/products", f"- sitemap: {base}/sitemap.xml", ""])
    return "\n".join(lines)


def build_visibility(*, base_url: str | None = None) -> dict[str, Any]:
    base = (base_url or site_base_url()).rstrip("/")
    _STATIC.mkdir(parents=True, exist_ok=True)
    (_STATIC / "answers.html").write_text(render_answers_html(base), encoding="utf-8")
    (_STATIC / "geo.html").write_text(render_geo_html(base), encoding="utf-8")
    (_STATIC / "llms.txt").write_text(render_llms_txt(base), encoding="utf-8")

    robots = _STATIC / "robots.txt"
    robots_text = robots.read_text(encoding="utf-8") if robots.is_file() else f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n"
    for path in ("/answers", "/geo", "/llms.txt"):
        line = f"Allow: {path}"
        if line not in robots_text:
            if "Allow: /products" in robots_text:
                robots_text = robots_text.replace("Allow: /products", f"Allow: /products\n{line}", 1)
            if line not in robots_text:
                robots_text += line + "\n"
    robots.write_text(robots_text, encoding="utf-8")

    sitemap = _STATIC / "sitemap.xml"
    if sitemap.is_file():
        xml = sitemap.read_text(encoding="utf-8")
        for loc in (f"{base}/answers", f"{base}/geo", f"{base}/llms.txt"):
            if loc not in xml:
                xml = xml.replace("</urlset>", f"  <url><loc>{html.escape(loc)}</loc><changefreq>weekly</changefreq><priority>0.7</priority></url>\n</urlset>")
        sitemap.write_text(xml, encoding="utf-8")

    return {
        "ok": True,
        "answers": f"{base}/answers",
        "geo": f"{base}/geo",
        "llms": f"{base}/llms.txt",
        "products": len(product_facts()),
    }
