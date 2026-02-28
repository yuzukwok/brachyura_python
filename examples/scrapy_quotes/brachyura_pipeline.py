"""
Brachyura Pipeline for Scrapy
将 Scrapy Item 通过 ##BRACHYURA_RESULT## 前缀输出到 stdout，
Brachyura runner 自动采集并存入数据库。

用法：在 settings.py 中加入：
    ITEM_PIPELINES = {
        'brachyura_pipeline.BrachyuraPipeline': 300,
    }
"""
from __future__ import annotations

import json


def _save_item(data: dict) -> None:
    """输出结果到 stdout（Brachyura 识别 ##BRACHYURA_RESULT## 前缀）。"""
    print(f"##BRACHYURA_RESULT##{json.dumps(data, ensure_ascii=False)}", flush=True)


# 若 PYTHONPATH 含项目根目录，优先使用 SDK（行为一致）
try:
    from app.sdk.brachyura_sdk import save_item as _save_item  # type: ignore  # noqa
except ImportError:
    pass  # 降级到内联实现


class BrachyuraPipeline:
    """把每个 Scrapy Item 保存到 Brachyura。"""

    def process_item(self, item, spider):
        _save_item(dict(item))
        return item
