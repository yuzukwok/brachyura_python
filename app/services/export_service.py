"""Export (Excel) and ETL (PostgreSQL upsert) service for spider results."""

from __future__ import annotations

import io
import json
import logging
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.result import Result

logger = logging.getLogger(__name__)


# ── Excel Export ──

async def export_results_excel(db: AsyncSession, task_id: int) -> bytes:
    """Export task results to an Excel file (xlsx bytes)."""
    import openpyxl

    result = await db.execute(select(Result).where(Result.task_id == task_id).order_by(Result.id))
    rows = result.scalars().all()
    if not rows:
        raise ValueError("No results to export")

    # Collect all keys preserving order
    all_keys: list[str] = []
    seen: set[str] = set()
    for r in rows:
        for k in r.data.keys():
            if k not in seen:
                all_keys.append(k)
                seen.add(k)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"Task {task_id}"

    # Header
    for col, key in enumerate(all_keys, 1):
        ws.cell(row=1, column=col, value=key)

    # Data
    for row_idx, r in enumerate(rows, 2):
        for col_idx, key in enumerate(all_keys, 1):
            val = r.data.get(key, "")
            if isinstance(val, (dict, list)):
                val = json.dumps(val, ensure_ascii=False)
            ws.cell(row=row_idx, column=col_idx, value=val)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return buf.getvalue()


# ── ETL to PostgreSQL ──

async def etl_to_postgres(
    db: AsyncSession,
    task_id: int,
    dsn: str,
    target_table: str,
    unique_keys: list[str],
    column_mapping: dict[str, str] | None = None,
) -> dict[str, Any]:
    """
    ETL spider results into an external PostgreSQL table using UPSERT (INSERT ON CONFLICT UPDATE).

    Args:
        db: async session to read results from
        task_id: the task whose results to ETL
        dsn: PostgreSQL connection string (sync, e.g. postgresql://user:pass@host/db)
        target_table: destination table name (must already exist or will be auto-created)
        unique_keys: columns used for dedup (ON CONFLICT)
        column_mapping: optional mapping {result_field -> target_column}

    Returns:
        dict with upserted/total counts
    """
    import sqlalchemy
    from sqlalchemy import inspect as sa_inspect

    result = await db.execute(select(Result).where(Result.task_id == task_id).order_by(Result.id))
    rows = result.scalars().all()
    if not rows:
        return {"total": 0, "upserted": 0, "message": "No results to ETL"}

    # Collect all data keys
    all_keys: list[str] = []
    seen: set[str] = set()
    for r in rows:
        for k in r.data.keys():
            if k not in seen:
                all_keys.append(k)
                seen.add(k)

    # Apply column mapping
    mapping = column_mapping or {}
    target_cols = [mapping.get(k, k) for k in all_keys]
    target_unique = [mapping.get(k, k) for k in unique_keys]

    # Validate table name to prevent SQL injection
    if not _is_valid_identifier(target_table):
        raise ValueError(f"Invalid table name: {target_table}")
    for col in target_cols + target_unique:
        if not _is_valid_identifier(col):
            raise ValueError(f"Invalid column name: {col}")

    # Use synchronous engine for external db
    sync_engine = sqlalchemy.create_engine(dsn, pool_pre_ping=True)
    try:
        with sync_engine.connect() as conn:
            # Auto-create table if it doesn't exist
            inspector = sa_inspect(sync_engine)
            if not inspector.has_table(target_table):
                col_defs = ", ".join(f'"{c}" TEXT' for c in target_cols)
                unique_def = ", ".join(f'"{c}"' for c in target_unique)
                create_sql = f'CREATE TABLE "{target_table}" ({col_defs}, UNIQUE({unique_def}))'
                conn.execute(sqlalchemy.text(create_sql))
                conn.commit()

            # Build UPSERT statement
            col_list = ", ".join(f'"{c}"' for c in target_cols)
            param_list = ", ".join(f":{c}" for c in target_cols)
            conflict_cols = ", ".join(f'"{c}"' for c in target_unique)
            update_set = ", ".join(
                f'"{c}" = EXCLUDED."{c}"' for c in target_cols if c not in target_unique
            )

            if update_set:
                upsert_sql = (
                    f'INSERT INTO "{target_table}" ({col_list}) VALUES ({param_list}) '
                    f"ON CONFLICT ({conflict_cols}) DO UPDATE SET {update_set}"
                )
            else:
                upsert_sql = (
                    f'INSERT INTO "{target_table}" ({col_list}) VALUES ({param_list}) '
                    f"ON CONFLICT ({conflict_cols}) DO NOTHING"
                )

            upserted = 0
            for r in rows:
                params = {}
                for orig_key, target_col in zip(all_keys, target_cols):
                    val = r.data.get(orig_key, None)
                    if isinstance(val, (dict, list)):
                        val = json.dumps(val, ensure_ascii=False)
                    params[target_col] = val if val is not None else ""
                result = conn.execute(sqlalchemy.text(upsert_sql), params)
                upserted += result.rowcount

            conn.commit()

        return {"total": len(rows), "upserted": upserted, "message": "ETL completed successfully"}
    finally:
        sync_engine.dispose()


def _is_valid_identifier(name: str) -> bool:
    """Validate SQL identifier to prevent injection."""
    import re
    return bool(re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', name)) and len(name) <= 128


# ── ETL config helpers ──

async def get_spider_etl_config(spider_id: int) -> dict[str, Any] | None:
    """Load ETL config from Spider model."""
    from app.database import async_session
    from app.models.spider import Spider

    async with async_session() as db:
        spider = await db.get(Spider, spider_id)
        if spider and spider.etl_config:
            return spider.etl_config
    return None


async def run_auto_etl(task_id: int, spider_id: int) -> dict[str, Any] | None:
    """Run ETL automatically after task completes if configured on the spider."""
    config = await get_spider_etl_config(spider_id)
    if not config or not config.get("enabled"):
        return None

    dsn = config.get("dsn", "")
    target_table = config.get("target_table", "")
    unique_keys = config.get("unique_keys", [])

    if not dsn or not target_table or not unique_keys:
        logger.warning("ETL config incomplete for spider %d, skipping auto ETL for task %d", spider_id, task_id)
        return None

    column_mapping = config.get("column_mapping") or None

    from app.database import async_session
    async with async_session() as db:
        try:
            result = await etl_to_postgres(db, task_id, dsn, target_table, unique_keys, column_mapping)
            logger.info("Auto ETL for task %d (spider %d): %s", task_id, spider_id, result)
            return result
        except Exception as exc:
            logger.error("Auto ETL failed for task %d: %s", task_id, exc)
            return {"error": str(exc)}
