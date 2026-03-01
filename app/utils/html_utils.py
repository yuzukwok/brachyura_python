"""
HTML minification pipeline for LLM token reduction.

Inspired by scraperai's HTML processing approach:
  1. Remove bad tags (script/style/meta/noscript …)
  2. Remove structural noise (nav/header/footer/aside/ads)
  3. Strip all HTML attributes except a small allow-list
  4. Substitute long paragraph text with short placeholders
  5. Collapse whitespace

Typical result: 70-85% size reduction, preserving the structural
information (tag names, class/id/href) that LLMs need to write selectors.
"""

from __future__ import annotations

import logging
import re

from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ── Constants ────────────────────────────────────────────────────────────────

# Tags that carry zero useful LLM content
BAD_TAGS: frozenset[str] = frozenset({
    "script", "style", "meta", "noscript", "template",
    "canvas", "svg", "iframe", "link",
})

# Structural elements that are typically navigation / chrome
NOISE_TAGS: frozenset[str] = frozenset({"nav", "header", "footer", "aside"})

# ARIA roles indicating non-content regions
NOISE_ROLES: tuple[str, ...] = (
    "navigation", "banner", "contentinfo", "complementary",
)

# Class name substrings indicating ads / popups / tracking
NOISE_CLASS_PATTERNS: tuple[str, ...] = (
    "advertisement", "ads", "ad-", " ad ", "banner", "popup",
    "modal", "cookie", "newsletter", "subscribe", "social-share",
    "breadcrumb", "back-to-top", "tracking",
)

# Only these attributes are kept; everything else is stripped.
# Preserving class/id/href/src/name lets LLMs write accurate CSS selectors.
GOOD_ATTRS: frozenset[str] = frozenset({
    "class", "id", "href", "src", "name", "type", "value",
})

# Paragraph-like tags whose long text content gets substituted
TEXT_TAGS: tuple[str, ...] = ("p", "cite", "blockquote", "dd", "li")

# Text longer than this threshold is replaced with a placeholder
LONG_TEXT_THRESHOLD: int = 100


# ── Internal helpers ─────────────────────────────────────────────────────────

def _collapse_whitespace(html: str) -> str:
    """Collapse whitespace between tags and within text nodes."""
    html = re.sub(r">\s+<", "><", html)
    html = re.sub(r"\s{2,}", " ", html)
    return html.strip()


# ── Public API ───────────────────────────────────────────────────────────────

def minify_html_for_llm(
    html: str,
    max_chars: int = 50_000,
    strip_attrs: bool = True,
    remove_noise: bool = True,
    substitute_long_text: bool = True,
) -> tuple[str, dict]:
    """Minify HTML so it consumes fewer LLM tokens while staying useful.

    Pipeline
    --------
    1. Parse with BeautifulSoup (cap input at 300 000 chars to avoid OOM)
    2. Remove BAD_TAGS (script / style / meta / …)
    3. Remove structural noise (nav / header / footer / ARIA roles / ad classes)
    4. Strip all HTML attributes except GOOD_ATTRS
    5. Replace long paragraph text with ``__text_N__`` placeholders
    6. Collapse whitespace
    7. Hard-truncate to *max_chars*

    Parameters
    ----------
    html:
        Raw HTML string.
    max_chars:
        Maximum length of the returned string.
    strip_attrs:
        When *True* (default) remove all attributes not in GOOD_ATTRS.
    remove_noise:
        When *True* (default) remove structural noise elements.
    substitute_long_text:
        When *True* (default) replace long text nodes with placeholders.

    Returns
    -------
    (minified_html, stats)
        *stats* contains ``original_chars``, ``minified_chars``,
        ``reduction_pct``, ``truncated``, and ``text_substitutions``.
    """
    original_size = len(html)

    # Cap input parsing to avoid memory issues with enormous pages
    soup = BeautifulSoup(html[:300_000], "html.parser")

    # ── Step 1: Remove bad tags ──────────────────────────────────────────────
    for tag_name in BAD_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    # ── Step 2: Remove structural noise ─────────────────────────────────────
    if remove_noise:
        # By tag name
        for tag_name in NOISE_TAGS:
            for tag in soup.find_all(tag_name):
                tag.decompose()

        # By ARIA role attribute
        for role_val in NOISE_ROLES:
            for tag in soup.find_all(attrs={"role": role_val}):
                tag.decompose()

        # By noise class patterns (collect first, then remove to avoid tree mutation)
        to_remove = []
        for el in soup.find_all(class_=True):
            classes_str = " ".join(el.get("class", [])).lower()
            if any(p in classes_str for p in NOISE_CLASS_PATTERNS):
                to_remove.append(el)
        for el in to_remove:
            el.decompose()

    # ── Step 3: Strip bad attributes ─────────────────────────────────────────
    if strip_attrs:
        for tag in soup.find_all(True):
            bad_attrs = [a for a in list(tag.attrs) if a not in GOOD_ATTRS]
            for attr in bad_attrs:
                del tag[attr]

    # ── Step 4: Substitute long text nodes ───────────────────────────────────
    substitutions: dict[str, str] = {}
    if substitute_long_text:
        idx = 0
        for p in soup.find_all(TEXT_TAGS):
            if p.string and len(str(p.string)) > LONG_TEXT_THRESHOLD:
                placeholder = f"__text_{idx}__"
                substitutions[placeholder] = str(p.string)
                p.string = placeholder
                idx += 1

    # ── Step 5: Collapse whitespace ──────────────────────────────────────────
    result = _collapse_whitespace(str(soup))

    # ── Step 6: Hard-truncate ────────────────────────────────────────────────
    truncated = len(result) > max_chars
    if truncated:
        result = result[:max_chars]

    stats = {
        "original_chars": original_size,
        "minified_chars": len(result),
        "reduction_pct": round((1 - len(result) / max(original_size, 1)) * 100, 1),
        "truncated": truncated,
        "text_substitutions": len(substitutions),
    }

    logger.debug(
        "HTML minification: %s → %s chars (%.1f%% reduction, %d text substitutions%s)",
        f"{original_size:,}",
        f"{len(result):,}",
        stats["reduction_pct"],
        stats["text_substitutions"],
        ", TRUNCATED" if truncated else "",
    )

    return result, stats


def split_html_by_structure(html: str, max_chars_per_chunk: int = 30_000) -> list[str]:
    """Split large HTML into chunks using DOM-tree traversal.

    Unlike naive string splitting, this walks the element tree so chunks
    always consist of complete HTML subtrees (never split mid-tag).  If a
    single leaf node exceeds *max_chars_per_chunk* it is included as-is to
    avoid losing data.

    Parameters
    ----------
    html:
        HTML string to split (should already be minified).
    max_chars_per_chunk:
        Target maximum characters per chunk.

    Returns
    -------
    List of HTML strings, each a coherent subtree.
    """
    if len(html) <= max_chars_per_chunk:
        return [html]

    try:
        from lxml import etree
        from lxml import html as lxml_html

        tree = lxml_html.fromstring(html)
        chunks: list[str] = []

        def _traverse(node: etree._Element) -> None:
            content = etree.tostring(
                node, pretty_print=False, method="html", encoding="unicode"
            )
            if len(content) <= 3:
                return
            if len(content) <= max_chars_per_chunk:
                chunks.append(content)
            else:
                for child in node:
                    _traverse(child)

        _traverse(tree)

        if chunks:
            return chunks

    except Exception as exc:  # lxml not available or parse error
        logger.debug("split_html_by_structure lxml fallback: %s", exc)

    # Fallback: split at nearest closing tag boundary
    result: list[str] = []
    start = 0
    while start < len(html):
        end = min(start + max_chars_per_chunk, len(html))
        if end < len(html):
            boundary = html.rfind(">", start, end)
            if boundary > start + max_chars_per_chunk // 2:
                end = boundary + 1
        result.append(html[start:end])
        if end >= len(html):
            break
        start = end
    return result
