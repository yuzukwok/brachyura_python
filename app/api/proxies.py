from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.proxy import Proxy
from app.schemas.schemas import PaginatedResponse, ProxyCreate, ProxyImport, ProxyOut, ProxyUpdate

router = APIRouter(prefix="/api/proxies", tags=["proxies"])

_PROXY_RE = re.compile(r"^(?P<proto>https?|socks5)://(?:(?P<user>[^:]+):(?P<pass>[^@]+)@)?(?P<host>[^:]+):(?P<port>\d+)$")


@router.get("", response_model=PaginatedResponse)
async def list_proxies(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=1000),
    proxy_status: str | None = Query(None, alias="status"),
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    q = select(Proxy)
    cq = select(func.count(Proxy.id))
    if proxy_status:
        q = q.where(Proxy.status == proxy_status)
        cq = cq.where(Proxy.status == proxy_status)
    total = (await db.execute(cq)).scalar() or 0
    result = await db.execute(q.offset((page - 1) * size).limit(size).order_by(Proxy.id.desc()))
    return PaginatedResponse(total=total, data=[ProxyOut.model_validate(p) for p in result.scalars().all()])


@router.get("/random", response_model=ProxyOut | None)
async def random_proxy(db: AsyncSession = Depends(get_db)):
    """Get a random active proxy (no auth required, used by spiders)."""
    result = await db.execute(
        select(Proxy).where(Proxy.status == "active").order_by(func.random()).limit(1)
    )
    proxy = result.scalar_one_or_none()
    if not proxy:
        return None
    return proxy


@router.get("/{proxy_id}", response_model=ProxyOut)
async def get_proxy(proxy_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    proxy = await db.get(Proxy, proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail="Proxy not found")
    return proxy


@router.post("", response_model=ProxyOut, status_code=status.HTTP_201_CREATED)
async def create_proxy(body: ProxyCreate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    proxy = Proxy(**body.model_dump())
    db.add(proxy)
    await db.commit()
    await db.refresh(proxy)
    return proxy


@router.put("/{proxy_id}", response_model=ProxyOut)
async def update_proxy(proxy_id: int, body: ProxyUpdate, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    proxy = await db.get(Proxy, proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail="Proxy not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(proxy, field, value)
    await db.commit()
    await db.refresh(proxy)
    return proxy


@router.delete("/{proxy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_proxy(proxy_id: int, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    proxy = await db.get(Proxy, proxy_id)
    if not proxy:
        raise HTTPException(status_code=404, detail="Proxy not found")
    await db.delete(proxy)
    await db.commit()


@router.post("/import", response_model=dict)
async def import_proxies(body: ProxyImport, db: AsyncSession = Depends(get_db), _=Depends(get_current_user)):
    """Bulk import proxies from URL strings like 'http://host:port' or 'socks5://user:pass@host:port'."""
    imported = 0
    errors: list[str] = []
    for line in body.proxies:
        line = line.strip()
        if not line:
            continue
        m = _PROXY_RE.match(line)
        if not m:
            errors.append(f"Invalid format: {line}")
            continue
        proxy = Proxy(
            protocol=m.group("proto"),
            host=m.group("host"),
            port=int(m.group("port")),
            username=m.group("user"),
            password=m.group("pass"),
        )
        db.add(proxy)
        imported += 1
    await db.commit()
    return {"imported": imported, "errors": errors}


@router.post("/check", response_model=dict)
async def trigger_check(_=Depends(get_current_user)):
    """Manually trigger proxy health check."""
    from app.core.proxy_pool import start_proxy_checker

    start_proxy_checker()
    return {"ok": True, "message": "Proxy check triggered"}


@router.post("/fetch", response_model=dict)
async def trigger_fetch(_=Depends(get_current_user)):
    """Manually trigger fetching new proxies from free sources."""
    from app.core.proxy_pool import start_proxy_fetcher

    start_proxy_fetcher()
    return {"ok": True, "message": "Proxy fetch triggered"}
