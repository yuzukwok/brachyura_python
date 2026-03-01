"""
Brachyura SDK — alias module.

AI-generated spider scripts use `from brachyura import save_item`.
This file re-exports everything from brachyura_sdk so both import styles work:
    from brachyura import save_item
    from brachyura_sdk import save_item
"""
from brachyura_sdk import get_proxy, get_spider_id, get_task_id, save_item

__all__ = ["save_item", "get_task_id", "get_spider_id", "get_proxy"]
