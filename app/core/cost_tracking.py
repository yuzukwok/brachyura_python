"""LLM cost tracking.

借鉴 Firecrawl CostTracking 模式：每次 LLM 调用后记录
{ model, prompt_tokens, completion_tokens, cost_usd }，
汇总存入 Setting KV（key = llm_usage:{YYYY-MM-DD}），供 dashboard 展示。

价格表基于 2025 年末公开价格（USD / 1K tokens）。
管理员可在设置中通过 llm_custom_pricing 键覆盖。
"""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timezone

logger = logging.getLogger(__name__)

# ── 模型定价表（USD / 1K tokens） ─────────────────────────────────────────────
# Format: model_prefix → (input_price_per_1k, output_price_per_1k)
# 以 startswith 匹配，顺序从更具体到更通用
_PRICING: list[tuple[str, float, float]] = [
    # OpenAI
    ("gpt-4o-mini",          0.00015,  0.0006),
    ("gpt-4o",               0.005,    0.015),
    ("gpt-4-turbo",          0.01,     0.03),
    ("gpt-4",                0.03,     0.06),
    ("gpt-3.5-turbo",        0.0005,   0.0015),
    ("o1-mini",              0.003,    0.012),
    ("o1",                   0.015,    0.060),
    ("o3-mini",              0.0011,   0.0044),
    # Anthropic
    ("claude-3-5-haiku",     0.0008,   0.004),
    ("claude-3-5-sonnet",    0.003,    0.015),
    ("claude-3-opus",        0.015,    0.075),
    ("claude-3-haiku",       0.00025,  0.00125),
    ("claude-3-sonnet",      0.003,    0.015),
    ("claude-sonnet-4",      0.003,    0.015),
    ("claude-opus-4",        0.015,    0.075),
    # DeepSeek
    ("deepseek-chat",        0.00014,  0.00028),
    ("deepseek-reasoner",    0.00055,  0.00219),
    # Qwen
    ("qwen-long",            0.0005,   0.0015),
    ("qwen-max",             0.0016,   0.0048),
    ("qwen-plus",            0.00040,  0.0012),
    ("qwen-turbo",           0.00015,  0.0006),
    # Gemini
    ("gemini-2.0-flash",     0.00010,  0.0004),
    ("gemini-1.5-pro",       0.00125,  0.005),
    ("gemini-1.5-flash",     0.000075, 0.0003),
    # Fallback
    ("",                     0.001,    0.002),
]

_custom_pricing: dict[str, tuple[float, float]] = {}  # overrides set at runtime


def set_custom_pricing(pricing_dict: dict) -> None:
    """Allow admin to override per-model pricing via settings UI."""
    _custom_pricing.clear()
    for model, prices in pricing_dict.items():
        if isinstance(prices, (list, tuple)) and len(prices) == 2:
            _custom_pricing[model.lower()] = (float(prices[0]), float(prices[1]))


def _get_price(model: str) -> tuple[float, float]:
    model_lower = model.lower()
    if model_lower in _custom_pricing:
        return _custom_pricing[model_lower]
    for prefix, inp, out in _PRICING:
        if model_lower.startswith(prefix):
            return inp, out
    return 0.001, 0.002  # fallback


def calculate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    """Return estimated cost in USD."""
    inp_price, out_price = _get_price(model)
    return round(
        (prompt_tokens / 1000) * inp_price + (completion_tokens / 1000) * out_price,
        8,
    )


# ── CostTracking session object ───────────────────────────────────────────────

class CostTracking:
    """Accumulate LLM call costs within a single generate/analyze session.

    Usage:
        ct = CostTracking(model="gpt-4o")
        ct.add_usage(usage_dict)   # usage_dict from LLM response
        summary = ct.to_summary()
    """

    def __init__(self, model: str) -> None:
        self.model = model
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.total_tokens = 0

    def add_usage(self, usage: dict) -> None:
        """Merge a token-usage dict from one LLM response chunk."""
        self.prompt_tokens += usage.get("prompt_tokens", 0)
        self.completion_tokens += usage.get("completion_tokens", 0)
        self.total_tokens += usage.get("total_tokens", 0) or (
            self.prompt_tokens + self.completion_tokens
        )

    def estimated_cost_usd(self) -> float:
        return calculate_cost(self.model, self.prompt_tokens, self.completion_tokens)

    def to_summary(self) -> dict:
        return {
            "model": self.model,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": self.estimated_cost_usd(),
        }


# ── Persist daily usage to Setting KV ─────────────────────────────────────────

LLM_USAGE_KEY_PREFIX = "llm_usage:"  # e.g. llm_usage:2026-03-01


async def persist_daily_usage(db, summary: dict) -> None:
    """Add this session's cost to today's cumulative setting entry.

    Silently ignores errors so cost tracking never blocks the main flow.
    """
    try:
        from sqlalchemy import select
        from app.models.setting import Setting

        today = date.today().isoformat()
        key = f"{LLM_USAGE_KEY_PREFIX}{today}"

        async with db.begin_nested() if db.in_transaction() else _noop_ctx():
            result = await db.execute(select(Setting).where(Setting.key == key))
            setting = result.scalar_one_or_none()

            existing: dict = setting.value if setting else {}
            merged = {
                "prompt_tokens": existing.get("prompt_tokens", 0) + summary["prompt_tokens"],
                "completion_tokens": existing.get("completion_tokens", 0) + summary["completion_tokens"],
                "total_tokens": existing.get("total_tokens", 0) + summary["total_tokens"],
                "estimated_cost_usd": round(
                    existing.get("estimated_cost_usd", 0.0) + summary["estimated_cost_usd"], 8
                ),
                "calls": existing.get("calls", 0) + 1,
                "last_model": summary["model"],
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

            if setting:
                setting.value = merged
            else:
                db.add(Setting(key=key, value=merged))

            await db.commit()
    except Exception as exc:
        logger.debug("Failed to persist LLM usage: %s", exc)


from contextlib import asynccontextmanager

@asynccontextmanager
async def _noop_ctx():
    yield
