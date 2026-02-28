from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.security import get_current_user
from app.database import get_db
from app.models.spider import Spider
from app.schemas.schemas import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIGenerateRequest,
    AISaveRequest,
    AITestRequest,
    AITestResponse,
    SpiderOut,
)
from app.services.ai_service import agent_generate_stream, analyze_target_page, test_spider_code

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.post("/analyze", response_model=AIAnalyzeResponse)
async def ai_analyze(
    body: AIAnalyzeRequest,
    _=Depends(get_current_user),
):
    """Fetch and analyze target page: detect dynamic loading, extract structure hints."""
    result = await analyze_target_page(body.target_url)
    return AIAnalyzeResponse(**result)


@router.post("/generate")
async def ai_generate(
    body: AIGenerateRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """SSE stream: Agent explores target site and generates spider code."""
    return StreamingResponse(
        agent_generate_stream(
            db=db,
            target_url=body.target_url,
            requirement=body.requirement,
            spider_type=body.spider_type,
            marks=body.marks,
            is_dynamic=body.is_dynamic,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/test", response_model=AITestResponse)
async def ai_test(
    body: AITestRequest,
    _=Depends(get_current_user),
):
    """Test generated spider code in a sandbox."""
    result = test_spider_code(code=body.code, target_url=body.target_url)
    return AITestResponse(**result)


@router.post("/save", response_model=SpiderOut)
async def ai_save(
    body: AISaveRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Save AI-generated spider code as a new spider."""
    spider = Spider(
        name=body.name,
        project_id=body.project_id,
        cmd="python spider.py",
        spider_type="script",
        description=body.description or "AI 生成的爬虫",
    )
    db.add(spider)
    await db.commit()
    await db.refresh(spider)

    # Write spider code to workspace
    spider_dir = Path(settings.workspace_dir) / str(spider.id)
    spider_dir.mkdir(parents=True, exist_ok=True)
    (spider_dir / "spider.py").write_text(body.code, encoding="utf-8")

    return spider
