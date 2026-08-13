# -*- coding: utf-8 -*-
"""로컬 글쓰기 받은편지함 — Open WebUI / Obsidian / MarkText 원고 우선 사용."""
from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Dict, List, Optional

from app.paths import PROJECT_ROOT

# 기본: D:\writer_inbox (D 드라이브 고정). .env WRITER_INBOX_PATH 로 변경 가능.
_DEFAULT_INBOX = Path(r"D:\writer_inbox")


def inbox_dir() -> Path:
    env = (os.getenv("WRITER_INBOX_PATH") or "").strip()
    if env:
        return Path(env).expanduser().resolve()
    return _DEFAULT_INBOX


INBOX_DIR = _DEFAULT_INBOX  # 하위호환 — ensure_inbox() 가 최신 경로 반환
VAULT_DRAFTS = PROJECT_ROOT / "data" / "obsidian_vault" / "04_Outputs" / "Drafts"
USED_MARK = ".used"


def ensure_inbox() -> Path:
    root = inbox_dir()
    root.mkdir(parents=True, exist_ok=True)
    try:
        VAULT_DRAFTS.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    readme = root / "README.md"
    if not readme.exists():
        readme.write_text(
            "# writer_inbox — 로컬 LLM 원고 넣는 곳 (D:\\writer_inbox)\n\n"
            "1. **Open WebUI**(Ollama) 또는 **MarkText/Obsidian**에서 블로그 글을 씁니다.\n"
            "2. 완성 마크다운을 **이 폴더(D:\\writer_inbox)** 에 `.md`로 저장합니다.\n"
            "3. AUTO BLOG가 품질 90점·1500자 이상이면 **이 글을 우선 발행**합니다.\n"
            "4. 사용된 파일은 `.used` 접미사가 붙습니다.\n\n"
            "파일 형식 예:\n"
            "```\n"
            "---\n"
            "title: 욕실 물때 방지 리빙코트 후기\n"
            "product: 듀라코트 리빙코트\n"
            "keyword: 욕실 물때 방지\n"
            "---\n\n"
            "본문...\n"
            "```\n",
            encoding="utf-8",
        )
    return root


def _parse_md(path: Path) -> Dict[str, str]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    meta: Dict[str, str] = {}
    body = raw
    if raw.lstrip().startswith("---"):
        parts = re.split(r"^---\s*$", raw, maxsplit=2, flags=re.M)
        if len(parts) >= 3:
            for line in parts[1].splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip().lower()] = v.strip().strip('"').strip("'")
            body = parts[2].lstrip("\n")
    title = meta.get("title") or ""
    if not title:
        for line in body.splitlines():
            s = line.strip()
            if s.startswith("#"):
                title = s.lstrip("#").strip()
                break
            if s:
                title = s[:40]
                break
    return {
        "title": title or path.stem,
        "content": body.strip(),
        "product": meta.get("product") or meta.get("product_name") or "",
        "keyword": meta.get("keyword") or meta.get("kw") or title or path.stem,
        "path": str(path),
        "provider": "writer_inbox",
    }


def list_inbox_candidates() -> List[Dict[str, str]]:
    root = ensure_inbox()
    out: List[Dict[str, str]] = []
    for folder in (root, VAULT_DRAFTS):
        if not folder.is_dir():
            continue
        for p in sorted(folder.glob("*.md"), key=lambda x: -x.stat().st_mtime):
            if p.name.upper() == "README.MD" or p.name.endswith(USED_MARK + ".md"):
                continue
            if p.stem.endswith(USED_MARK):
                continue
            try:
                item = _parse_md(p)
                if len(item.get("content") or "") >= 800:
                    out.append(item)
            except Exception:
                continue
    return out


def pick_inbox_article(
    *,
    product: str = "",
    keyword: str = "",
    min_chars: int = 1500,
    min_score: int = 80,
) -> Optional[Dict[str, str]]:
    """정보성 80~99 통과 inbox 원고 1건. 없으면 None."""
    from app.quality_gate import score_blog_article, INFO_SCORE_MAX, info_band_ok

    prod = (product or "").strip()
    kw = (keyword or "").strip()
    for item in list_inbox_candidates():
        body = item.get("content") or ""
        if len(body) < min_chars:
            continue
        # 제품/키워드 느슨한 매칭 (없으면 아무거나 품질만)
        blob = f"{item.get('title')} {item.get('product')} {item.get('keyword')} {body[:400]}"
        if prod and prod[:4] not in blob and not any(x in blob for x in ("리빙", "듀라", "퍼마", "바이크", "코팅")):
            # 완전 무관하면 스킵하되, 키워드 비어있으면 허용
            if kw and kw[:4] not in blob:
                continue
        q = score_blog_article(
            body,
            keyword=item.get("keyword") or kw,
            product=item.get("product") or prod,
            title=item.get("title") or "",
        )
        sc = int(q.get("score") or 0)
        if sc >= min_score and info_band_ok(sc) and sc <= int(INFO_SCORE_MAX or 99):
            item["quality_score"] = sc
            item["info_score"] = sc
            return item
    return None


def mark_inbox_used(path: str) -> None:
    p = Path(path)
    if not p.exists():
        return
    dest = p.with_name(p.stem + USED_MARK + p.suffix)
    try:
        if dest.exists():
            dest = p.with_name(f"{p.stem}{USED_MARK}_{int(time.time())}{p.suffix}")
        p.rename(dest)
    except Exception:
        pass
