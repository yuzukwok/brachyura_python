"""User-Agent pool with dynamic fingerprint generation.

Technique learned from x-crawl (TypeScript crawl framework):
  Version numbers inside UA template strings are randomised within realistic
  bounds on every call — producing unique but plausible UA strings that are
  harder for bot-detection systems to pattern-match against a fixed list.

  ``get_fingerprint_headers()`` goes further and returns a full set of matching
  Client Hints headers (``sec-ch-ua``, ``sec-ch-ua-mobile``,
  ``sec-ch-ua-platform``, …) consistent with the generated UA, closing the
  gap that bot-detection systems exploit when these headers contradict each
  other.
"""
from __future__ import annotations

import random
from dataclasses import dataclass


# ── Version-rule (core concept from x-crawl) ──────────────────────────────────

@dataclass(frozen=True)
class _VersionRule:
    """Randomise one ``Name/X.Y.Z[.W]`` token inside a UA template string.

    Mirrors x-crawl's ``versions`` array inside ``DetailTargetFingerprintCommon``:
      { name, maxMajorVersion, minMajorVersion, maxMinorVersion, … }
    """
    name: str
    major_min: int = 0
    major_max: int | None = None   # None → leave unchanged
    minor_min: int = 0
    minor_max: int | None = None
    patch_min: int = 0
    patch_max: int | None = None
    build_min: int = 0
    build_max: int | None = None   # 4th component, e.g. Chrome mobile "122.0.6261.90"


def _apply_rules(ua: str, rules: tuple[_VersionRule, ...]) -> str:
    """Return *ua* with version tokens replaced according to *rules*.

    For each rule, locate ``Name/X.Y.Z`` in the UA string, split the version
    into components, apply clamped-random replacement, then re-join — exactly
    the logic in x-crawl's ``loaderCommonFingerprintToDetailTarget``.
    """
    for rule in rules:
        prefix = f"{rule.name}/"
        if prefix not in ua:
            continue
        after = ua.split(prefix, 1)[1]
        # version string ends at the first space or ')' (or end of string)
        end = len(after)
        for ch in (" ", ")"):
            pos = after.find(ch)
            if 0 <= pos < end:
                end = pos
        ver_str = after[:end]
        parts = list(ver_str.split("."))

        if rule.major_max is not None and len(parts) > 0:
            parts[0] = str(random.randint(rule.major_min, rule.major_max))
        if rule.minor_max is not None and len(parts) > 1:
            parts[1] = str(random.randint(rule.minor_min, rule.minor_max))
        if rule.patch_max is not None and len(parts) > 2:
            parts[2] = str(random.randint(rule.patch_min, rule.patch_max))
        if rule.build_max is not None and len(parts) > 3:
            parts[3] = str(random.randint(rule.build_min, rule.build_max))

        ua = ua.replace(f"{prefix}{ver_str}", f"{prefix}{'.'.join(parts)}", 1)
    return ua


# ── Fingerprint template ───────────────────────────────────────────────────────

@dataclass(frozen=True)
class _FingerprintTemplate:
    """UA template + version-randomisation rules, with a sampling weight."""
    ua: str
    rules: tuple[_VersionRule, ...]
    weight: int = 10


# ── PC templates (weights ≈ real desktop browser market share) ────────────────

_PC_TEMPLATES: tuple[_FingerprintTemplate, ...] = (
    _FingerprintTemplate(  # Chrome / Windows  ~40 %
        ua="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        rules=(_VersionRule("Chrome", major_min=110, major_max=131),),
        weight=40,
    ),
    _FingerprintTemplate(  # Chrome / macOS  ~20 %
        ua="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        rules=(_VersionRule("Chrome", major_min=110, major_max=131),),
        weight=20,
    ),
    _FingerprintTemplate(  # Firefox / Windows  ~10 %
        ua="Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0",
        rules=(_VersionRule("Firefox", major_min=110, major_max=133),),
        weight=10,
    ),
    _FingerprintTemplate(  # Safari / macOS  ~10 %
        ua="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2.1 Safari/605.1.15",
        rules=(_VersionRule("Version", major_min=16, major_max=17, minor_min=0, minor_max=4, patch_min=0, patch_max=3),),
        weight=10,
    ),
    _FingerprintTemplate(  # Chrome / Linux  ~5 %
        ua="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
        rules=(_VersionRule("Chrome", major_min=110, major_max=131),),
        weight=5,
    ),
)

# Edge keeps Chrome and Edg version numbers in sync, so use a dedicated
# generator instead of two independent rules.
def _gen_edge_windows() -> str:
    major = random.randint(110, 131)
    return (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36 Edg/{major}.0.0.0"
    )

_PC_WEIGHTED_FUNCS: tuple[tuple[object, int], ...] = (
    # (callable, weight) — templates resolved via _apply_rules, functions called directly
    *((t, t.weight) for t in _PC_TEMPLATES),
    (_gen_edge_windows, 15),  # Edge / Windows  ~15 %
)


# ── Mobile templates ───────────────────────────────────────────────────────────

_ANDROID_VERSIONS = (12, 13, 13, 14, 14, 14)
_ANDROID_DEVICES = (
    "Pixel 8", "Pixel 7", "Pixel 6",
    "SM-S908B", "SM-G998B", "SM-A546B",
    "Redmi Note 12", "Poco X5 Pro",
    "OPPO Find X6",
)
_IOS_VERSIONS = (
    "16_6", "16_7",
    "17_0", "17_1", "17_2", "17_3", "17_3_1", "17_4",
)


def _gen_android_chrome() -> str:
    android_ver = random.choice(_ANDROID_VERSIONS)
    device = random.choice(_ANDROID_DEVICES)
    major = random.randint(110, 131)
    build = random.randint(6000, 6490)
    sub = random.randint(50, 120)
    return (
        f"Mozilla/5.0 (Linux; Android {android_ver}; {device}) "
        f"AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.{build}.{sub} Mobile Safari/537.36"
    )


def _gen_iphone_safari() -> str:
    ios = random.choice(_IOS_VERSIONS)
    major = random.randint(16, 17)
    minor = random.randint(0, 4)
    patch = random.randint(0, 2)
    sv = f"{major}.{minor}" + (f".{patch}" if patch else "")
    return (
        f"Mozilla/5.0 (iPhone; CPU iPhone OS {ios} like Mac OS X) "
        f"AppleWebKit/605.1.15 (KHTML, like Gecko) "
        f"Version/{sv} Mobile/15E148 Safari/604.1"
    )


_MOBILE_WEIGHTED_FUNCS: tuple[tuple[object, int], ...] = (
    (_gen_android_chrome, 60),
    (_gen_iphone_safari, 40),
)


# ── Internal generators ────────────────────────────────────────────────────────

def _weighted_pick(weighted_funcs: tuple[tuple[object, int], ...]) -> str:
    funcs, weights = zip(*weighted_funcs)
    chosen = random.choices(funcs, weights=list(weights), k=1)[0]
    if isinstance(chosen, _FingerprintTemplate):
        return _apply_rules(chosen.ua, chosen.rules)
    return chosen()  # type: ignore[operator]


# ── Public API ─────────────────────────────────────────────────────────────────

def get_user_agent(mobile: bool = False) -> str:
    """Return a dynamically generated User-Agent string.

    Version numbers are randomised within realistic bounds on every call
    (x-crawl-style fingerprint randomisation), so each request carries a
    unique but plausible UA that is harder to pattern-match as a bot.

    Args:
        mobile: ``True`` → mobile UA (Android Chrome or iPhone Safari).
    """
    return _weighted_pick(_MOBILE_WEIGHTED_FUNCS if mobile else _PC_WEIGHTED_FUNCS)


def get_mobile_user_agent() -> str:
    """Convenience wrapper returning a random mobile UA."""
    return get_user_agent(mobile=True)


def get_fingerprint_headers(mobile: bool = False) -> dict[str, str]:
    """Return a full set of browser-consistent request headers.

    Beyond the ``User-Agent``, real browsers also send Client Hints headers
    (``sec-ch-ua``, ``sec-ch-ua-mobile``, ``sec-ch-ua-platform``) that must
    match the UA.  Bot-detection systems flag requests where these contradict
    each other.  This function generates all of them in sync.

    Returns a dict ready to merge into ``requests.Session.headers`` or the
    equivalent for any HTTP client.
    """
    ua = get_user_agent(mobile=mobile)
    headers: dict[str, str] = {"user-agent": ua}

    if "Chrome/" in ua:
        major = ua.split("Chrome/")[1].split(".")[0]
        if "Edg/" in ua:
            edg_major = ua.split("Edg/")[1].split(".")[0]
            headers["sec-ch-ua"] = (
                f'"Microsoft Edge";v="{edg_major}", '
                f'"Chromium";v="{major}", '
                f'"Not(A:Brand";v="24"'
            )
            headers["sec-ch-ua-platform"] = '"Windows"'
        else:
            headers["sec-ch-ua"] = (
                f'"Chromium";v="{major}", '
                f'"Not(A:Brand";v="24", '
                f'"Google Chrome";v="{major}"'
            )
            if "Windows" in ua:
                headers["sec-ch-ua-platform"] = '"Windows"'
            elif "Macintosh" in ua:
                headers["sec-ch-ua-platform"] = '"macOS"'
            elif "Android" in ua:
                headers["sec-ch-ua-platform"] = '"Android"'
            else:
                headers["sec-ch-ua-platform"] = '"Linux"'
        headers["sec-ch-ua-mobile"] = "?1" if mobile else "?0"

    headers["accept-language"] = random.choice([
        "en-US,en;q=0.9",
        "zh-CN,zh;q=0.9,en;q=0.8",
        "en-GB,en;q=0.9",
        "ja-JP,ja;q=0.9,en;q=0.8",
        "ko-KR,ko;q=0.9,en;q=0.8",
    ])
    return headers
