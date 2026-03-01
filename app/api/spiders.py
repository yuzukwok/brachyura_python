from __future__ import annotations

import configparser
import os
import re
import shutil
import zipfile
from io import BytesIO
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.idempotency import check_and_store, make_auto_key
from app.core.security import get_current_user
from app.database import get_db
from app.models.spider import Spider
from app.schemas.schemas import (
    ETLConfigSchema,
    FileContent,
    FileNode,
    FileWrite,
    PaginatedResponse,
    SpiderCreate,
    SpiderOut,
    SpiderUpdate,
)

router = APIRouter(prefix="/api/spiders", tags=["spiders"])


def _spider_dir(spider_id: int) -> Path:
    return Path(settings.workspace_dir) / str(spider_id)


def _build_file_tree(base: Path, rel: str = "") -> list[FileNode]:
    nodes: list[FileNode] = []
    try:
        entries = sorted(base.iterdir(), key=lambda e: (not e.is_dir(), e.name))
    except OSError:
        return nodes
    for entry in entries:
        entry_rel = f"{rel}/{entry.name}" if rel else entry.name
        if entry.is_dir():
            children = _build_file_tree(entry, entry_rel)
            nodes.append(FileNode(name=entry.name, path=entry_rel, is_dir=True, children=children))
        else:
            nodes.append(FileNode(name=entry.name, path=entry_rel, is_dir=False))
    return nodes


# ── CRUD ──

@router.get("", response_model=PaginatedResponse)
async def list_spiders(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=1000),
    project_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    q = select(Spider)
    cq = select(func.count(Spider.id))
    if project_id is not None:
        q = q.where(Spider.project_id == project_id)
        cq = cq.where(Spider.project_id == project_id)
    total = (await db.execute(cq)).scalar() or 0
    result = await db.execute(q.offset((page - 1) * size).limit(size).order_by(Spider.id.desc()))
    return PaginatedResponse(total=total, data=[SpiderOut.model_validate(s) for s in result.scalars().all()])


@router.get("/{spider_id}", response_model=SpiderOut)
async def get_spider(spider_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    return spider


@router.post("", response_model=SpiderOut, status_code=status.HTTP_201_CREATED)
async def create_spider(body: SpiderCreate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = Spider(**body.model_dump())
    db.add(spider)
    await db.commit()
    await db.refresh(spider)
    _spider_dir(spider.id).mkdir(parents=True, exist_ok=True)
    return spider


@router.put("/{spider_id}", response_model=SpiderOut)
async def update_spider(spider_id: int, body: SpiderUpdate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(spider, field, value)
    await db.commit()
    await db.refresh(spider)
    return spider


@router.delete("/{spider_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_spider(spider_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    await db.delete(spider)
    await db.commit()
    d = _spider_dir(spider_id)
    if d.exists():
        shutil.rmtree(d)


def _detect_scrapy_spiders(spider_dir: Path) -> list[str]:
    """
    检测目录是否为 Scrapy 项目，返回 spider name 列表。
    识别依据：存在 scrapy.cfg，且 spiders 子目录中有 name = '...' 声明。
    """
    cfg_file = spider_dir / "scrapy.cfg"
    if not cfg_file.exists():
        return []

    # 扫描所有 .py 文件，提取 name = 'xxx' 形式的 spider 名
    spider_names: list[str] = []
    for py_file in spider_dir.rglob("*.py"):
        try:
            text = py_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in re.finditer(r'''^\s*name\s*=\s*['"]([^'"]+)['"]''', text, re.MULTILINE):
            name = match.group(1)
            if name not in spider_names:
                spider_names.append(name)

    return spider_names


# ── File management ──

@router.post("/{spider_id}/upload", response_model=SpiderOut)
async def upload_files(spider_id: int, file: UploadFile, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    dest = _spider_dir(spider_id)
    dest.mkdir(parents=True, exist_ok=True)
    content = await file.read()
    if file.filename and file.filename.endswith(".zip"):
        with zipfile.ZipFile(BytesIO(content)) as zf:
            # 过滤掉 macOS 元数据条目
            entries = [i for i in zf.infolist() if not i.filename.startswith("__MACOSX")]

            # 检测是否只有单个顶层文件夹（无顶层文件）
            top_level = {i.filename.split("/")[0] for i in entries}
            file_entries = [i for i in entries if not i.is_dir()]
            has_root_files = any("/" not in i.filename.rstrip("/") for i in file_entries)
            strip_prefix = ""
            if len(top_level) == 1 and not has_root_files:
                # 所有内容都在同一个顶层文件夹内，解压时去掉该前缀
                strip_prefix = top_level.pop() + "/"

            for info in file_entries:
                rel = info.filename
                if strip_prefix and rel.startswith(strip_prefix):
                    rel = rel[len(strip_prefix):]
                if not rel:
                    continue
                target = dest / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zf.read(info))

        # ── Scrapy 自动检测 ───────────────────────────────────
        scrapy_names = _detect_scrapy_spiders(dest)
        if scrapy_names:
            # 取第一个 spider name 作为默认命令，其余作为参数提示
            spider.cmd = f"scrapy crawl {scrapy_names[0]}"
            if len(scrapy_names) > 1:
                # 多个 spider：在 param 里提示可用名称
                spider.param = " | ".join(scrapy_names)
            await db.commit()
            await db.refresh(spider)
    else:
        fname = file.filename or "uploaded_file"
        (dest / fname).write_bytes(content)
    return spider


@router.get("/{spider_id}/files", response_model=list[FileNode])
async def list_files(spider_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    d = _spider_dir(spider_id)
    if not d.exists():
        return []
    return _build_file_tree(d)


@router.get("/{spider_id}/files/{path:path}", response_model=FileContent)
async def read_file(spider_id: int, path: str, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    fp = _spider_dir(spider_id) / path
    resolved = fp.resolve()
    if not str(resolved).startswith(str(_spider_dir(spider_id).resolve())):
        raise HTTPException(status_code=400, detail="Invalid path")
    if not resolved.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    try:
        text = resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="Binary file cannot be read as text")
    return FileContent(path=path, content=text)


@router.put("/{spider_id}/files/{path:path}", response_model=FileContent)
async def write_file(spider_id: int, path: str, body: FileWrite, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    fp = _spider_dir(spider_id) / path
    resolved = fp.resolve()
    if not str(resolved).startswith(str(_spider_dir(spider_id).resolve())):
        raise HTTPException(status_code=400, detail="Invalid path")
    resolved.parent.mkdir(parents=True, exist_ok=True)
    resolved.write_text(body.content, encoding="utf-8")
    return FileContent(path=path, content=body.content)


# ── ETL Config (per-spider) ──

@router.get("/{spider_id}/etl-config", response_model=ETLConfigSchema)
async def get_etl_config(spider_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    if spider.etl_config:
        return ETLConfigSchema(**spider.etl_config)
    return ETLConfigSchema()


@router.put("/{spider_id}/etl-config", response_model=ETLConfigSchema)
async def update_etl_config(
    spider_id: int, body: ETLConfigSchema, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)
):
    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")
    spider.etl_config = body.model_dump()
    await db.commit()
    return body


# ── Run spider ──

@router.post("/{spider_id}/run", response_model=dict)
async def run_spider(
    spider_id: int,
    db: AsyncSession = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.services.task_service import create_and_enqueue_task

    spider = await db.get(Spider, spider_id)
    if not spider:
        raise HTTPException(status_code=404, detail="Spider not found")

    # Auto idempotency: prevent double-clicking "Run" from creating duplicate tasks
    idem_key = make_auto_key(user_id=current_user.id, spider_id=spider_id, extra="run")
    from app.core.queue import get_redis
    import json
    try:
        r = get_redis()
        redis_key = f"brachyura:idempotency:{idem_key}"
        existing_raw = await r.get(redis_key)
        if existing_raw:
            existing_task_id = int(json.loads(existing_raw))
            return {"task_id": existing_task_id, "status": "pending", "idempotent": True}
    except Exception:
        pass

    task = await create_and_enqueue_task(db, spider)
    await check_and_store(idem_key, task.id)
    return {"task_id": task.id, "status": task.status, "idempotent": False}
