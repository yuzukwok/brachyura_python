from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_current_user
from app.database import get_db
from app.models.account import Account
from app.schemas.schemas import AccountCreate, AccountOut, AccountUpdate, PaginatedResponse

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("", response_model=PaginatedResponse)
async def list_accounts(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=200),
    platform: str | None = None,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    q = select(Account)
    cq = select(func.count(Account.id))
    if platform:
        q = q.where(Account.platform == platform)
        cq = cq.where(Account.platform == platform)
    total = (await db.execute(cq)).scalar() or 0
    result = await db.execute(q.offset((page - 1) * size).limit(size).order_by(Account.id.desc()))
    return PaginatedResponse(total=total, data=[AccountOut.model_validate(a) for a in result.scalars().all()])


@router.get("/{account_id}", response_model=AccountOut)
async def get_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    return account


@router.post("", response_model=AccountOut, status_code=status.HTTP_201_CREATED)
async def create_account(
    body: AccountCreate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    account = Account(**body.model_dump())
    db.add(account)
    await db.commit()
    await db.refresh(account)
    return account


@router.put("/{account_id}", response_model=AccountOut)
async def update_account(
    account_id: int,
    body: AccountUpdate,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(account, field, value)
    await db.commit()
    await db.refresh(account)
    return account


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    await db.delete(account)
    await db.commit()


@router.post("/{account_id}/mark-expired", response_model=AccountOut)
async def mark_account_expired(
    account_id: int,
    db: AsyncSession = Depends(get_db),
    _=Depends(get_current_user),
):
    """Mark an account as expired (cookies are no longer valid)."""
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(status_code=404, detail="Account not found")
    account.status = "expired"
    await db.commit()
    await db.refresh(account)
    return account
