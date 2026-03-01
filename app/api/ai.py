from __future__ import annotations

import ipaddress
import logging
import socket
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.security import get_current_user
from app.database import get_db
from app.models.spider import Spider
from app.schemas.schemas import (
    AIAnalyzeRequest,
    AIAnalyzeResponse,
    AIExtractRequest,
    AIGenerateRequest,
    AISaveRequest,
    AITestRequest,
    AITestResponse,
    SpiderOut,
)
from app.services.ai_service import agent_generate_stream, analyze_target_page, extract_data_stream, test_spider_code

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
            page_html=body.page_html,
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


@router.post("/extract")
async def ai_extract(
    body: AIExtractRequest,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """SSE stream: 直接从 HTML 中按字段 Schema 提取结构化数据，无需生成爬虫代码。
    适合简单提取场景，返回 JSON 记录列表。"""
    return StreamingResponse(
        extract_data_stream(
            db=db,
            target_url=body.target_url,
            page_html=body.page_html,
            fields=[f.model_dump() for f in body.fields],
            instruction=body.instruction,
        ),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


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


# ── Resource proxy for iframe preview ──

_PROXY_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}


def _is_private_ip(hostname: str) -> bool:
    """Resolve hostname and check if any resulting IP is private/loopback/reserved."""
    try:
        addr_infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return True  # cannot resolve → block
    for _, _, _, _, addr in addr_infos:
        ip = ipaddress.ip_address(addr[0])
        if ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local:
            return True
    return False


@router.get("/proxy")
async def ai_proxy(
    url: str = Query(..., description="Resource URL to proxy"),
):
    """Proxy external resources (CSS/images/fonts) for iframe preview."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise HTTPException(400, "Only HTTP/HTTPS URLs are allowed")

    if not parsed.hostname:
        raise HTTPException(400, "Invalid URL")

    if _is_private_ip(parsed.hostname):
        raise HTTPException(403, "Access to private network addresses is forbidden")

    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=True, max_redirects=5) as client:
            resp = await client.get(
                url,
                headers={
                    **_PROXY_HEADERS,
                    "Referer": f"{parsed.scheme}://{parsed.netloc}/",
                },
            )
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"Failed to fetch resource: {exc}")

    content_type = resp.headers.get("content-type", "application/octet-stream")

    return Response(
        content=resp.content,
        media_type=content_type.split(";")[0].strip(),
        headers={
            "Cache-Control": "public, max-age=3600",
        },
    )
