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


# ── Anti-fingerprinting helpers (x-crawl style dynamic fingerprint) ──────────
#
# Version numbers in UA template strings are randomised on every call so that
# each request carries a unique but plausible UA string.  The approach mirrors
# x-crawl's DetailTargetFingerprintCommon: define a base UA + per-token version
# ranges, then substitute random values at generation time.

import random as _random


def _rand_chrome_pc_ua(platform: str) -> str:
    major = _random.randint(110, 131)
    return (
        f"Mozilla/5.0 ({platform}) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36"
    )


def _rand_edge_ua() -> str:
    major = _random.randint(110, 131)
    return (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36 Edg/{major}.0.0.0"
    )


def _rand_firefox_ua() -> str:
    major = _random.randint(110, 133)
    return (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:{major}.0) "
        f"Gecko/20100101 Firefox/{major}.0"
    )


def _rand_safari_mac_ua() -> str:
    sv_major = _random.randint(16, 17)
    sv_minor = _random.randint(0, 4)
    sv_patch = _random.randint(0, 3)
    sv = f"{sv_major}.{sv_minor}.{sv_patch}"
    return (
        f"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        f"AppleWebKit/605.1.15 (KHTML, like Gecko) "
        f"Version/{sv} Safari/605.1.15"
    )


def _rand_android_ua() -> str:
    android_ver = _random.choice((12, 13, 13, 14, 14, 14))
    device = _random.choice((
        "Pixel 8", "Pixel 7", "SM-S908B", "SM-G998B",
        "Redmi Note 12", "OPPO Find X6",
    ))
    major = _random.randint(110, 131)
    build = _random.randint(6000, 6490)
    sub   = _random.randint(50, 120)
    return (
        f"Mozilla/5.0 (Linux; Android {android_ver}; {device}) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.{build}.{sub} Mobile Safari/537.36"
    )


def _rand_iphone_ua() -> str:
    ios = _random.choice(("16_6", "17_0", "17_1", "17_2", "17_3", "17_3_1", "17_4"))
    major = _random.randint(16, 17)
    minor = _random.randint(0, 4)
    patch = _random.randint(0, 2)
    sv = f"{major}.{minor}" + (f".{patch}" if patch else "")
    return (
        f"Mozilla/5.0 (iPhone; CPU iPhone OS {ios} like Mac OS X) "
        f"AppleWebKit/605.1.15 (KHTML, like Gecko) "
        f"Version/{sv} Mobile/15E148 Safari/604.1"
    )


_PC_GENERATORS = (
    (lambda: _rand_chrome_pc_ua("Windows NT 10.0; Win64; x64"), 40),
    (lambda: _rand_chrome_pc_ua("Macintosh; Intel Mac OS X 10_15_7"), 20),
    (_rand_edge_ua, 15),
    (_rand_firefox_ua, 10),
    (_rand_safari_mac_ua, 10),
    (lambda: _rand_chrome_pc_ua("X11; Linux x86_64"), 5),
)
_MOBILE_GENERATORS = (
    (_rand_android_ua, 60),
    (_rand_iphone_ua, 40),
)


def _pick(generators: tuple) -> str:
    funcs, weights = zip(*generators)
    return _random.choices(funcs, weights=list(weights), k=1)[0]()


def get_user_agent(mobile: bool = False) -> str:
    """Return a User-Agent string.

    Priority: BRACHYURA_USER_AGENT env var (injected by runner) → dynamically
    generated UA with randomised version numbers.
    """
    ua = os.environ.get("BRACHYURA_USER_AGENT")
    if ua:
        return ua
    return _pick(_MOBILE_GENERATORS if mobile else _PC_GENERATORS)


def get_mobile_user_agent() -> str:
    """Return a random mobile User-Agent string."""
    return get_user_agent(mobile=True)


# ── Cookie helpers ────────────────────────────────────────────────────────────

def get_cookie_str() -> str | None:
    """Return raw cookie string from BRACHYURA_COOKIES env var (injected by runner)."""
    return os.environ.get("BRACHYURA_COOKIES") or None


def get_cookies() -> dict:
    """Parse BRACHYURA_COOKIES env var into a dict.

    Cookie string format: "key1=val1; key2=val2"
    Returns empty dict if env var is not set.
    """
    raw = os.environ.get("BRACHYURA_COOKIES", "")
    if not raw:
        return {}
    result: dict = {}
    for part in raw.split(";"):
        part = part.strip()
        if "=" in part:
            key, _, value = part.partition("=")
            result[key.strip()] = value.strip()
    return result


# ── Rate-limit helpers ────────────────────────────────────────────────────────

async def random_sleep(min_s: float = 1.0, max_s: float = 3.0) -> None:
    """Async sleep for a random duration to avoid triggering rate limits.

    Usage in async spider:
        await random_sleep(1, 3)
    """
    import asyncio
    import random
    await asyncio.sleep(min_s + random.random() * (max_s - min_s))


def random_sleep_sync(min_s: float = 1.0, max_s: float = 3.0) -> None:
    """Synchronous version of random_sleep for non-async spiders."""
    import random
    import time
    time.sleep(min_s + random.random() * (max_s - min_s))


# ── Slider captcha helper ─────────────────────────────────────────────────────

async def solve_slider_captcha(
    page: object,
    bg_selector: str,
    slider_handle_selector: str,
    **kwargs,
) -> bool:
    """Playwright helper: solve a slider captcha.

    Wraps app.utils.captcha.solve_slider.
    Requires: pip install Pillow opencv-python

    Usage:
        from brachyura_sdk import solve_slider_captcha
        solved = await solve_slider_captcha(page, '.captcha-bg', '.captcha-slider')
    """
    from app.utils.captcha import solve_slider  # type: ignore[import]
    return await solve_slider(page, bg_selector, slider_handle_selector, **kwargs)  # type: ignore[arg-type]
