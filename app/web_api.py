"""AUTO BLOG Web API — React 대시보드용 REST (드래프트·파이프라인·에이전트)."""
from __future__ import annotations

import asyncio
import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v2", tags=["web"])

# 공유 작업 상태 (main.task_status_db 와 동기화)
_tasks: Dict[str, dict] = {}


def bind_task_db(db: Dict[str, dict]):
    global _tasks
    _tasks = db


def _stamp(task_id: str, **kwargs):
    row = _tasks.get(task_id) or {"task_id": task_id}
    row.update(kwargs)
    row["updated_at"] = datetime.now().isoformat()
    _tasks[task_id] = row
    return row


class DraftGenRequest(BaseModel):
    count: int = Field(15, ge=1, le=30)
    share_across_platforms: bool = True


class PublishDraftRequest(BaseModel):
    draft_id: str
    keep_open: bool = True


class PipelineRequest(BaseModel):
    unique_count: int = Field(15, ge=1, le=30)
    do_social: bool = True


class GenerateRequest(BaseModel):
    keyword: str
    product: str = ""
    platform: str = "BLOGGER"
    with_images: bool = True
    save_draft: bool = True
    async_mode: bool = True


class AgentStatusOut(BaseModel):
    ok: bool = True
    agents: dict = {}


@router.get("/health")
def health():
    from app.kst import kst_stamp

    return {"ok": True, "service": "AUTO BLOG", "kst": kst_stamp(), "version": "2.6-web"}


@router.get("/agents/status")
def agents_status():
    from app.llm_router import llm_router
    from app.hyperreal_images import diagnose_image_backends
    from app.self_heal_agent import diagnose

    st = llm_router.status()
    return {
        "ok": True,
        "llm": st,
        "images": diagnose_image_backends(),
        "env": diagnose(),
        "fable": os.path.exists(os.path.expandvars(r"%USERPROFILE%\.claude\fable\bin\fable.ps1")),
        "hermes": os.path.isdir(os.path.expandvars(r"%LOCALAPPDATA%\hermes")),
    }


@router.post("/self-heal")
def self_heal(context: str = "web"):
    from app.self_heal_agent import run_self_heal

    return run_self_heal(context)


@router.get("/drafts")
def list_drafts_api(platform: str = "", limit: int = 60):
    from app.draft_archive import list_drafts, list_unique_groups

    drafts = list_drafts()
    groups = list_unique_groups(drafts)
    plat_counts: Dict[str, int] = {}
    for d in drafts:
        p = (d.platform or "?").upper()
        plat_counts[p] = plat_counts.get(p, 0) + 1
    filt = (platform or "").strip().upper()
    shown = drafts
    if filt and filt not in ("ALL", "*", "전체"):
        shown = [d for d in drafts if (d.platform or "").upper() == filt]
    lim = max(1, min(200, int(limit or 60)))
    return {
        "count": len(drafts),
        "unique_groups": len(groups),
        "platforms": plat_counts,
        "filter": filt or "ALL",
        "items": [
            {
                "id": d.id,
                "group_id": d.group_id,
                "title": d.title,
                "platform": d.platform,
                "keyword": d.keyword,
                "product": d.product,
                "char_count": d.char_count,
                "images": d.images,
                "provider": d.provider,
            }
            for d in shown[:lim]
        ],
    }


def _bg_generate_drafts(task_id: str, count: int, share: bool):
    try:
        _stamp(task_id, status="processing", step="고유 원고 생성 중…", progress=10)
        from app.draft_archive import generate_draft_batch

        drafts = generate_draft_batch(count=count, share_across_platforms=share)
        groups = len({d.group_id for d in drafts if d.group_id})
        _stamp(
            task_id,
            status="completed",
            step=f"고유 {groups}종 · 카드 {len(drafts)}장 완료",
            progress=100,
            result={"cards": len(drafts), "unique": groups},
        )
    except Exception as e:
        _stamp(task_id, status="failed", step=str(e), progress=0)


@router.post("/drafts/generate")
def generate_drafts(req: DraftGenRequest, background_tasks: BackgroundTasks):
    task_id = str(uuid.uuid4())
    _stamp(task_id, status="pending", step="대기", progress=0)
    background_tasks.add_task(_bg_generate_drafts, task_id, req.count, req.share_across_platforms)
    return {"task_id": task_id, "status": "started", "message": f"고유 {req.count}글 생성 시작"}


def _bg_publish_draft(task_id: str, draft_id: str, keep_open: bool):
    try:
        from app.draft_archive import list_drafts
        from app.chrome_automation import chrome_automation_engine

        draft = next((d for d in list_drafts() if d.id == draft_id), None)
        if not draft:
            _stamp(task_id, status="failed", step="draft not found", progress=0)
            return
        _stamp(task_id, status="processing", step=f"{draft.platform} 발행 중…", progress=30)
        res = chrome_automation_engine.publish_archive_draft(draft, keep_open=keep_open)
        ok = bool(isinstance(res, dict) and res.get("posted"))
        _stamp(
            task_id,
            status="completed" if ok else "failed",
            step=res.get("message", "") if isinstance(res, dict) else str(res),
            progress=100 if ok else 0,
            result=res,
        )
    except Exception as e:
        _stamp(task_id, status="failed", step=str(e), progress=0)


@router.post("/drafts/publish")
def publish_draft(req: PublishDraftRequest, background_tasks: BackgroundTasks):
    task_id = str(uuid.uuid4())
    _stamp(task_id, status="pending", step="대기", progress=0)
    background_tasks.add_task(_bg_publish_draft, task_id, req.draft_id, req.keep_open)
    return {"task_id": task_id, "status": "started"}


def _bg_pipeline(task_id: str, unique_count: int, do_social: bool):
    try:
        from app.chrome_automation import chrome_automation_engine

        _stamp(task_id, status="processing", step=f"고유 {unique_count}글 공유 파이프라인…", progress=5)
        res = chrome_automation_engine.run_shared_15_pipeline(
            do_social=do_social, unique_count=unique_count
        )
        _stamp(task_id, status="completed", step="파이프라인 완료", progress=100, result=res)
    except Exception as e:
        _stamp(task_id, status="failed", step=str(e), progress=0)


@router.post("/pipeline/shared-15")
def pipeline_shared_15(req: PipelineRequest, background_tasks: BackgroundTasks):
    task_id = str(uuid.uuid4())
    _stamp(task_id, status="pending", step="대기", progress=0)
    background_tasks.add_task(_bg_pipeline, task_id, req.unique_count, req.do_social)
    return {
        "task_id": task_id,
        "status": "started",
        "message": f"고유 {req.unique_count}글 × 전플랫폼 공유 발행",
    }


@router.get("/tasks/{task_id}")
def get_task(task_id: str):
    row = _tasks.get(task_id)
    if not row:
        raise HTTPException(404, "task not found")
    return row


@router.get("/tasks")
def list_tasks(limit: int = 30):
    items = list(_tasks.values())
    items.sort(key=lambda x: x.get("updated_at") or "", reverse=True)
    return {"items": items[: max(1, min(100, limit))]}


@router.get("/products")
def list_products():
    from app.content.product_content_manager import CANONICAL_PRODUCTS, get_manager

    mgr = get_manager()
    items = []
    for name in CANONICAL_PRODUCTS:
        rec = mgr.get_secured_resources(name)
        items.append(
            {
                "name": name,
                "slot": rec.get("slot"),
                "keywords": rec.get("seo_keywords") or rec.get("keywords") or [],
                "target": rec.get("target"),
                "features": rec.get("features"),
                "pain_titles": rec.get("pain_titles") or [],
                "image_folder": rec.get("image_folder"),
            }
        )
    return {"items": items}


@router.get("/live")
def live_status():
    """실시간 파이프라인·이미지 렌더 상태 (대시보드 폴링)."""
    out: Dict[str, Any] = {"ok": True, "step": "", "detail": "", "stages": [], "heals": []}
    try:
        from app.pipeline_trace import snapshot

        out.update(snapshot() or {})
    except Exception:
        pass
    try:
        from app.job_progress import current

        out["job"] = current()
    except Exception:
        out["job"] = ""
    return out


def _bg_generate(task_id: str, keyword: str, product: str, platform: str, with_images: bool, save_draft: bool):
    def report(step: str, progress: int, extra: Optional[Dict[str, Any]] = None):
        extra = extra or {}
        _stamp(
            task_id,
            status="processing",
            step=step,
            progress=int(progress or 0),
            stage=extra.get("stage") or "",
            detail=extra.get("detail") or "",
            product=extra.get("product") or product,
            keyword=keyword,
        )

    try:
        _stamp(task_id, status="processing", step="생성 시작", progress=3, keyword=keyword, product=product)
        from app.services.generator import BlogGenerator

        data = BlogGenerator.generate_post(
            keyword,
            product=product,
            platform=platform,
            with_images=with_images,
            save_draft=save_draft,
            report=report,
        )
        _stamp(
            task_id,
            status="completed",
            step="생성 완료",
            progress=100,
            result=data,
            product=data.get("product") or product,
            keyword=data.get("keyword") or keyword,
            title=data.get("title") or "",
        )
    except Exception as e:
        try:
            from app.self_heal_agent import note_runtime_error, heal_write_error

            note_runtime_error(str(e))
            heal_write_error(str(e), platform=platform)
        except Exception:
            pass
        _stamp(task_id, status="failed", step=str(e), progress=0)


@router.post("/generate")
def generate_post_api(req: GenerateRequest, background_tasks: BackgroundTasks):
    keyword = (req.keyword or "").strip()
    if not keyword:
        raise HTTPException(status_code=400, detail="키워드를 입력해주세요.")
    if not req.async_mode:
        try:
            from app.services.generator import BlogGenerator

            data = BlogGenerator.generate_post(
                keyword,
                product=req.product,
                platform=req.platform,
                with_images=req.with_images,
                save_draft=req.save_draft,
            )
            return {"success": True, "data": data}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e)) from e
    task_id = str(uuid.uuid4())
    _stamp(task_id, status="pending", step="대기", progress=0, keyword=keyword, product=req.product)
    background_tasks.add_task(
        _bg_generate,
        task_id,
        keyword,
        req.product,
        req.platform,
        req.with_images,
        req.save_draft,
    )
    return {
        "success": True,
        "task_id": task_id,
        "status": "started",
        "message": f"«{keyword}» 글·이미지 생성 시작",
    }


@router.get("/generate/stream/{task_id}")
async def generate_stream(task_id: str):
    """SSE: 글 작성·이미지 렌더 진행률."""

    async def events():
        last = ""
        for _ in range(900):
            row = _tasks.get(task_id) or {}
            payload = json.dumps(row, ensure_ascii=False, default=str)
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            if row.get("status") in ("completed", "failed"):
                break
            await asyncio.sleep(0.4)

    return StreamingResponse(events(), media_type="text/event-stream")
