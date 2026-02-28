"""
Brachyura Spider SDK — lightweight helpers for spider scripts.

Usage in your spider:
    from brachyura_sdk import save_item, get_task_id, get_proxy

    save_item({"title": "Hello", "url": "https://example.com"})
    proxy = get_proxy()
"""
from __future__ import annotations

import json
import os

import httpx


def get_task_id() -> str | None:
    return os.environ.get("BRACHYURA_TASK_ID")


def get_spider_id() -> str | None:
    return os.environ.get("BRACHYURA_SPIDER_ID")


def save_item(data: dict) -> None:
    """Output a result item — picked up by the Brachyura runner via stdout."""
    print(f"##BRACHYURA_RESULT##{json.dumps(data, ensure_ascii=False)}", flush=True)


def get_proxy() -> str | None:
    """Get proxy URL from environment or fetch from API.

    Returns full proxy URL like 'http://1.2.3.4:8080'.
    Priority: env var BRACHYURA_PROXY_URL > API /api/proxies/random
    """
    proxy = os.environ.get("BRACHYURA_PROXY_URL")
    if proxy:
        return proxy
    try:
        resp = httpx.get("http://localhost:8000/api/proxies/random", timeout=5)
        if resp.status_code == 200 and resp.json():
            p = resp.json()
            auth = f"{p['username']}:{p['password']}@" if p.get("username") else ""
            return f"{p['protocol']}://{auth}{p['host']}:{p['port']}"
    except Exception:
        pass
    return None


def get_proxy_dict() -> dict | None:
    """Get proxy info as dict from API.

    Returns dict with keys: protocol, host, port, https, region, source, etc.
    Useful when you need structured proxy information.
    """
    try:
        resp = httpx.get("http://localhost:8000/api/proxies/random", timeout=5)
        if resp.status_code == 200 and resp.json():
            return resp.json()
    except Exception:
        pass
    return None


def get_proxies_for_requests(proxy_url: str | None = None) -> dict | None:
    """Get proxy dict formatted for requests/httpx library.

    Usage:
        proxies = get_proxies_for_requests()
        requests.get('http://example.com', proxies=proxies)
    """
    url = proxy_url or get_proxy()
    if not url:
        return None
    return {"http": url, "https": url}
