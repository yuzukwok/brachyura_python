from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import AsyncIterator
from urllib.parse import quote, urljoin, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.setting import Setting

logger = logging.getLogger(__name__)

LLM_SETTINGS_KEY = "llm_config"

DEFAULT_LLM_CONFIG = {
    "api_url": "https://api.openai.com/v1/chat/completions",
    "api_key": "",
    "model": "gpt-4o",
}

# LLM 重试设置（指数退避，处理 429 限速 / 5xx 服务端错误）
LLM_MAX_RETRIES = 3
LLM_RETRY_BASE_DELAY = 1.0  # 初始延迟秒数

# ── Agent tool definitions (OpenAI function calling format) ──

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "抓取指定 URL 的网页内容，返回完整 HTML 源码。用于抓取子页面、翻页链接、详情页等（无需重复抓取目标页面，目标页 HTML 已直接提供给你）。",
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "要抓取的网页 URL"},
                    "headers": {
                        "type": "object",
                        "description": "可选的 HTTP 请求头",
                        "additionalProperties": {"type": "string"},
                    },
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "test_selector",
            "description": "在目标页面 HTML 中测试 CSS 选择器，返回匹配到的元素文本和 HTML 片段。无需传入 html 参数，自动使用已加载的目标页面。",
            "parameters": {
                "type": "object",
                "properties": {
                    "selector": {"type": "string", "description": "CSS 选择器"},
                    "limit": {"type": "integer", "description": "最多返回几个结果", "default": 5},
                },
                "required": ["selector"],
            },
        },
    },
]

SYSTEM_PROMPT = """\
你是一个专业的爬虫开发 Agent。

## 已有上下文
你已经收到了目标页面的 **完整 HTML 源码** 和用户在页面上标记的元素信息。
不需要用 fetch_url 重新抓取目标页面。

## 工作流程
1. **分析阶段**：阅读提供的 HTML，理解页面结构和数据分布
2. **验证阶段**：用 test_selector 工具测试关键 CSS 选择器是否正确匹配
3. **探查子页面**（按需）：如果需要抓取详情页或翻页，用 fetch_url 抓取子页面
4. **生成阶段**：根据分析结果生成完整可运行的爬虫代码

## 代码规范
- 使用 requests + BeautifulSoup
- 使用 brachyura SDK 保存数据：from brachyura import save_item
- save_item(dict) 输出每条数据
- 处理反爬（User-Agent、请求间隔）
- 包含中文注释和错误处理

最终代码用 ```python ... ``` 包裹。代码之后附上 2-3 句简要说明。

## 代码质量要求（必须严格遵守）
- 生成的代码必须是**完整可直接运行**的 Python 脚本，不含任何占位符或伪代码
- **严禁调用任何未在代码中明确定义的函数**，包括任何你自己"想象"的辅助函数
- **严禁使用全大写名称作为函数调用**，例如 `CRAWL_ALL_PAGES()`、`GET_NEXT_PAGE()` 等均为错误！全大写标识符只能作为常量赋值（如 `MAX_PAGES = 10`），绝不能被调用
- 翻页、列表遍历、递归抓取必须在代码里用 `for`/`while` 循环或递归函数**明确实现**，不能用伪函数代替
- 所有 `import` 必须在文件顶部声明
- 代码中不允许出现 `# TODO`、`# FIXME`、`# 待实现` 等注释代替真实逻辑

重要：
- 目标页面 HTML 已经提供，直接分析即可，不要重复抓取！
- 必须用 test_selector 验证关键选择器！
- 用户标记的选择器要优先使用！
"""

SCRAPY_SYSTEM_PROMPT = """\
你是一个专业的 Scrapy 爬虫开发 Agent。

## 已有上下文
你已经收到了目标页面的 **完整 HTML 源码** 和用户在页面上标记的元素信息。
不需要用 fetch_url 重新抓取目标页面。

## 工作流程
1. **分析阶段**：阅读提供的 HTML，理解页面结构和数据分布
2. **验证阶段**：用 test_selector 工具测试关键 CSS 选择器是否正确匹配
3. **探查子页面**（按需）：如果需要抓取详情页或翻页，用 fetch_url 抓取子页面
4. **生成阶段**：根据分析结果生成完整的 Scrapy Spider 代码

## 代码规范
- 使用 Scrapy 框架，代码是完整的 Spider 类
- 使用 brachyura SDK：from brachyura import save_item
- 在 parse 方法中 yield item dict
- 处理反爬和错误
- 包含中文注释

最终代码用 ```python ... ``` 包裹。代码之后附上 2-3 句简要说明。

## 代码质量要求（必须严格遵守）
- 生成的代码必须是**完整可直接运行**的 Python 脚本，不含任何占位符或伪代码
- **严禁调用任何未在代码中明确定义的函数**，包括任何你自己"想象"的辅助函数
- **严禁使用全大写名称作为函数调用**，例如 `CRAWL_ALL_PAGES()`、`GET_NEXT_PAGE()` 等均为错误！全大写标识符只能作为常量赋值（如 `MAX_PAGES = 10`），绝不能被调用
- 翻页、列表遍历、递归抓取必须在代码里用 `for`/`while` 循环或递归函数**明确实现**，不能用伪函数代替
- 所有 `import` 必须在文件顶部声明
- 代码中不允许出现 `# TODO`、`# FIXME`、`# 待实现` 等注释代替真实逻辑

重要：
- 目标页面 HTML 已经提供，直接分析即可，不要重复抓取！
- 必须用 test_selector 验证关键选择器！
- 用户标记的选择器要优先使用！
"""


async def get_llm_config(db: AsyncSession) -> dict:
    result = await db.execute(select(Setting).where(Setting.key == LLM_SETTINGS_KEY))
    setting = result.scalar_one_or_none()
    if setting and setting.value:
        return {**DEFAULT_LLM_CONFIG, **setting.value}
    return DEFAULT_LLM_CONFIG.copy()


# ── Tool implementations ──

async def _tool_fetch_url(url: str, headers: dict | None = None) -> str:
    default_headers = {
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    }
    if headers:
        default_headers.update(headers)
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(url, headers=default_headers)
            resp.raise_for_status()
            return resp.text
    except Exception as e:
        return f"抓取失败: {type(e).__name__}: {e}"


def _tool_analyze_html(html: str, focus: str | None = None) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    results = []

    title = soup.title.string if soup.title else "无标题"
    results.append(f"页面标题: {title}")

    for tag in ["table", "ul", "ol", "article", "section", "main"]:
        elems = soup.find_all(tag, limit=3)
        if elems:
            for el in elems:
                classes = " ".join(el.get("class", []))
                eid = el.get("id", "")
                children_count = len(el.find_all(recursive=False))
                desc = f"<{tag}"
                if eid:
                    desc += f' id="{eid}"'
                if classes:
                    desc += f' class="{classes}"'
                desc += f"> (直接子元素: {children_count})"
                results.append(f"结构元素: {desc}")

    links = soup.find_all("a", href=True, limit=20)
    if links:
        link_samples = []
        for a in links[:10]:
            text = a.get_text(strip=True)[:50]
            href = a["href"][:100]
            link_samples.append(f"  [{text}]({href})")
        results.append(f"链接样本 ({len(links)} 个):\n" + "\n".join(link_samples))

    pag_keywords = ["page", "pagination", "pager", "next", "下一页", "翻页"]
    for kw in pag_keywords:
        found = soup.find_all(attrs={"class": lambda c: c and kw.lower() in " ".join(c).lower()}, limit=2)
        if found:
            for el in found:
                classes = " ".join(el.get("class", []))
                results.append(f"分页线索: <{el.name} class=\"{classes}\">")

    for container in soup.find_all(["div", "ul", "tbody", "section"], limit=10):
        children = container.find_all(recursive=False)
        if len(children) >= 3:
            tags = [c.name for c in children]
            if len(set(tags)) == 1:
                classes = " ".join(container.get("class", []))
                cid = container.get("id", "")
                child_tag = tags[0]
                child_classes = " ".join(children[0].get("class", []))
                hint = f"重复结构: <{container.name}"
                if cid:
                    hint += f' id="{cid}"'
                if classes:
                    hint += f' class="{classes}"'
                hint += f"> 包含 {len(children)} 个 <{child_tag}"
                if child_classes:
                    hint += f' class="{child_classes}"'
                hint += ">"
                results.append(hint)

    if focus:
        results.insert(0, f"[分析重点: {focus}]")

    return "\n".join(results) if results else "未找到明显结构特征"


def _tool_test_selector(html: str, selector: str, limit: int = 5) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    elements = soup.select(selector, limit=limit)
    if not elements:
        return f"选择器 `{selector}` 未匹配到任何元素"
    results = []
    for i, el in enumerate(elements):
        text = el.get_text(strip=True)[:200]
        tag_str = str(el)[:300]
        results.append(f"[{i + 1}] 文本: {text}\n    HTML: {tag_str}")
    total = len(soup.select(selector))
    header = f"选择器 `{selector}` 匹配到 {total} 个元素，显示前 {len(results)} 个:\n"
    return header + "\n".join(results)


TOOL_MAP: dict = {
    "fetch_url": _tool_fetch_url,
    "analyze_html": _tool_analyze_html,
    "test_selector": _tool_test_selector,
}


# ── HTML 最小化 Pipeline ── (借鉴 scraperai + crawl4ai 双重思路)
# 完整实现见 app/utils/html_utils.py

from app.utils.html_utils import minify_html_for_llm as _minify, split_html_by_structure as _split_by_structure


def prune_html_for_llm(html: str, max_chars: int = 50_000) -> str:
    """移除 HTML 中的噪声元素并压缩结构，再送给 LLM。

    Pipeline（借鉴 scraperai）：
    1. 删除无用标签（script/style/meta/noscript/canvas/svg）
    2. 删除结构噪声（nav/header/footer/aside/广告类名/ARIA role）
    3. 裁剪所有 HTML 属性，只保留 class/id/href/src/name/type/value
    4. 将超过 100 字符的长段落文本替换为占位符
    5. 折叠空白字符

    典型效果：体积降低 70-85%，显著减少 token 消耗。
    """
    result, stats = _minify(html, max_chars=max_chars)
    if stats["original_chars"] > stats["minified_chars"]:
        logger.debug(
            "prune_html_for_llm: %s → %s chars (%.1f%% reduction)",
            f"{stats['original_chars']:,}",
            f"{stats['minified_chars']:,}",
            stats["reduction_pct"],
        )
    return result


def _chunk_html(html: str, chunk_chars: int = 30_000, overlap_chars: int = 500) -> list[str]:
    """将大 HTML 按 DOM 结构切分为若干块，便于分块 LLM 处理。

    使用 lxml 做 DOM 树遍历，确保每块都是完整的 HTML 子树，
    不会在标签中间截断。fallback 为按最近关闭标签位置切分。
    overlap_chars 参数保留以兼容现有调用方，DOM 模式下不使用重叠。
    """
    return _split_by_structure(html, max_chars_per_chunk=chunk_chars)


# Schema 直接提取模式的 prompt 模板 (借鉴 crawl4ai LLMExtractionStrategy)
EXTRACT_DATA_PROMPT = """\
你是一个数据提取专家。请从以下网页 HTML 中提取结构化数据，严格按照给定的字段定义输出 JSON 数组。

## 目标页面 URL
{URL}

## 需要提取的字段
{FIELDS}

{INSTRUCTION_SECTION}## 网页 HTML
```html
{HTML}
```

## 输出规范
- 只输出纯 JSON 数组，不要有任何说明文字、也不要用 markdown 代码块包裹
- 每个数组元素是一条记录（对应页面上的一个数据条目）
- 字段值统一使用字符串，找不到则用空字符串 ""
- 如果页面没有相关数据，输出空数组 []

输出示例（仅供格式参考）：
[{{"title": "示例标题", "price": "99.00", "url": "https://..."}}]"""


# ── HTML preview preparation ──

def _proxied_url(src: str, base_url: str) -> str:
    """Convert a (possibly relative) resource URL to a proxy URL."""
    if not src or src.startswith("data:") or src.startswith("#") or src.startswith("javascript:"):
        return src
    absolute = urljoin(base_url, src)
    return "/api/ai/proxy?url=" + quote(absolute, safe="")


def prepare_preview_html(html: str, base_url: str) -> str:
    """Sanitize HTML for iframe preview and rewrite resource URLs through the proxy."""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html[:200_000], "html.parser")

    # Remove all <script> tags
    for tag in soup.find_all("script"):
        tag.decompose()

    # Remove <iframe> tags
    for tag in soup.find_all("iframe"):
        tag.decompose()

    # Remove inline event handlers (onclick, onload, onerror …)
    for tag in soup.find_all(True):
        attrs_to_remove = [a for a in tag.attrs if a.lower().startswith("on")]
        for a in attrs_to_remove:
            del tag[a]

    # Neutralize forms
    for tag in soup.find_all("form"):
        tag.attrs.pop("action", None)
        tag["onsubmit"] = "return false"

    # Remove existing <base> (we'll let the frontend inject its own)
    for tag in soup.find_all("base"):
        tag.decompose()

    # ── Rewrite resource URLs ──
    for tag in soup.find_all("link", href=True):
        tag["href"] = _proxied_url(tag["href"], base_url)

    for tag in soup.find_all("img"):
        if tag.get("src"):
            tag["src"] = _proxied_url(tag["src"], base_url)
        if tag.get("srcset"):
            parts = []
            for entry in tag["srcset"].split(","):
                entry = entry.strip()
                if entry:
                    tokens = entry.split()
                    tokens[0] = _proxied_url(tokens[0], base_url)
                    parts.append(" ".join(tokens))
            tag["srcset"] = ", ".join(parts)

    for tag in soup.find_all("source"):
        if tag.get("src"):
            tag["src"] = _proxied_url(tag["src"], base_url)
        if tag.get("srcset"):
            parts = []
            for entry in tag["srcset"].split(","):
                entry = entry.strip()
                if entry:
                    tokens = entry.split()
                    tokens[0] = _proxied_url(tokens[0], base_url)
                    parts.append(" ".join(tokens))
            tag["srcset"] = ", ".join(parts)

    for tag in soup.find_all(["video", "audio"]):
        if tag.get("src"):
            tag["src"] = _proxied_url(tag["src"], base_url)
        if tag.get("poster"):
            tag["poster"] = _proxied_url(tag["poster"], base_url)

    # Rewrite CSS url() inside <style> tags
    def _replace_css_url(match: re.Match, base: str) -> str:
        raw = match.group(1).strip().strip("'\"")
        if raw.startswith("data:") or raw.startswith("#"):
            return match.group(0)
        return f"url('{_proxied_url(raw, base)}')"

    for tag in soup.find_all("style"):
        if tag.string:
            tag.string = re.sub(
                r"url\(([^)]+)\)",
                lambda m: _replace_css_url(m, base_url),
                tag.string,
            )

    # Rewrite inline style url()
    for tag in soup.find_all(style=True):
        tag["style"] = re.sub(
            r"url\(([^)]+)\)",
            lambda m: _replace_css_url(m, base_url),
            tag["style"],
        )

    return str(soup)


# ── Playwright rendering for SPA pages ──

async def render_with_playwright(url: str, timeout_ms: int = 30_000) -> str:
    """Use Playwright to render a dynamic/SPA page and return full HTML."""
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.warning("Playwright not installed – falling back to raw HTML for SPA page")
        return ""

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            try:
                page = await browser.new_page()
                await page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                html = await page.content()
                return html
            finally:
                await browser.close()
    except Exception as exc:
        logger.warning("Playwright rendering failed for %s: %s", url, exc)
        return ""


# ── Page analyze (wizard step 1) ──

async def analyze_target_page(url: str) -> dict:
    """Fetch URL, detect dynamic/SPA indicators, return preview-ready HTML + structural hints."""
    from bs4 import BeautifulSoup

    raw_html = await _tool_fetch_url(url)
    if raw_html.startswith("抓取失败"):
        return {
            "html": "",
            "title": "",
            "is_dynamic": False,
            "hints": [raw_html],
            "selectors": {},
        }

    soup = BeautifulSoup(raw_html[:50000], "html.parser")
    title = soup.title.string.strip() if soup.title and soup.title.string else ""

    # Detect dynamic loading signals
    dynamic_signals = []
    scripts = soup.find_all("script", src=True)
    script_srcs = [s.get("src", "") for s in scripts]
    spa_frameworks = ["react", "vue", "angular", "next", "nuxt", "svelte"]
    for src in script_srcs:
        for fw in spa_frameworks:
            if fw in src.lower():
                dynamic_signals.append(f"检测到 {fw} 框架脚本: {src[:80]}")

    # Check for empty body content (SPA indicator)
    body = soup.find("body")
    if body:
        direct_text = body.get_text(strip=True)
        if len(direct_text) < 100 and len(scripts) > 3:
            dynamic_signals.append("页面正文内容极少但脚本较多，疑似 SPA 动态加载页面")

    # Check for common SPA mount points
    for mount_id in ["app", "root", "__next", "__nuxt"]:
        el = soup.find(id=mount_id)
        if el and len(el.get_text(strip=True)) < 50:
            dynamic_signals.append(f"存在空的 #{mount_id} 挂载点，典型 SPA 结构")

    # Inline scripts with API fetch / XHR
    inline_scripts = soup.find_all("script", src=False)
    for s in inline_scripts:
        text = s.string or ""
        if any(kw in text for kw in ["fetch(", "XMLHttpRequest", "axios", "$http"]):
            dynamic_signals.append("内联脚本包含 AJAX 请求，数据可能通过 API 加载")
            break

    is_dynamic = len(dynamic_signals) > 0

    # For SPA pages, try Playwright rendering for richer HTML
    html_for_preview = raw_html
    if is_dynamic:
        rendered = await render_with_playwright(url)
        if rendered:
            html_for_preview = rendered
            # Re-parse for title in rendered content
            rendered_soup = BeautifulSoup(rendered[:50000], "html.parser")
            if rendered_soup.title and rendered_soup.title.string:
                title = rendered_soup.title.string.strip()

    # Structural hints (always from raw or rendered HTML)
    analysis = _tool_analyze_html(html_for_preview)
    hints = analysis.split("\n") if analysis else []
    if dynamic_signals:
        hints = dynamic_signals + hints

    # Auto-detect useful selectors (use the HTML we'll preview)
    analysis_soup = BeautifulSoup(html_for_preview[:50000], "html.parser")
    selectors: dict = {}
    for container in analysis_soup.find_all(["div", "ul", "tbody", "section", "ol"], limit=20):
        children = container.find_all(recursive=False)
        if len(children) >= 3:
            tags = [c.name for c in children]
            if len(set(tags)) == 1:
                classes = container.get("class", [])
                cid = container.get("id", "")
                if classes:
                    sel = f".{'.'.join(classes)}"
                elif cid:
                    sel = f"#{cid}"
                else:
                    continue
                child_classes = children[0].get("class", [])
                child_sel = f"{children[0].name}" + (f".{'.'.join(child_classes)}" if child_classes else "")
                selectors["list_container"] = sel
                selectors["list_item"] = f"{sel} > {child_sel}"
                break

    # Detect pagination
    pag_keywords = ["page", "pagination", "pager", "next", "下一页"]
    for kw in pag_keywords:
        found = analysis_soup.find_all(attrs={"class": lambda c: c and kw.lower() in " ".join(c).lower()}, limit=1)
        if found:
            classes = found[0].get("class", [])
            selectors["pagination"] = f".{'.'.join(classes)}"
            break

    # Prepare preview HTML: sanitize + rewrite resource URLs through proxy
    preview_html = prepare_preview_html(html_for_preview, url)

    return {
        "html": preview_html,
        "raw_html": html_for_preview,
        "title": title,
        "is_dynamic": is_dynamic,
        "hints": hints[:30],
        "selectors": selectors,
    }


# ── SSE event helper ──

def _sse_event(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


# ── Agent streaming loop ──

async def agent_generate_stream(
    db: AsyncSession,
    target_url: str,
    requirement: str,
    spider_type: str = "script",
    marks: list | None = None,
    is_dynamic: bool = False,
    page_html: str = "",
) -> AsyncIterator[str]:
    """Run the Agent loop, yielding SSE events for each step."""
    config = await get_llm_config(db)

    if not config.get("api_key"):
        yield _sse_event("error", {"message": "请先在设置中配置 LLM API Key"})
        return

    system_prompt = SCRAPY_SYSTEM_PROMPT if spider_type == "scrapy" else SYSTEM_PROMPT

    # ── Build enriched user message ──
    parts = [f"目标网站: {target_url}", f"采集需求: {requirement}"]

    if is_dynamic:
        parts.append("\n⚠️ 该页面为动态加载(SPA)页面，请使用 Playwright/Selenium 等无头浏览器方案，不要使用 requests。")

    if marks:
        parts.append("\n用户已在页面上标记了以下元素：")
        for m in marks:
            mark = m if isinstance(m, dict) else m.dict()
            role_label = {"field": "数据字段", "pagination": "翻页元素", "detail_link": "详情链接"}.get(mark.get("role", "field"), "字段")
            parts.append(f"  - [{role_label}] {mark.get('label', '')}: CSS选择器 `{mark.get('selector', '')}` (示例文本: {mark.get('sample_text', '')[:80]})")
        parts.append("请务必使用上述选择器来提取数据，这些是用户精确标记的元素。")

    # ── Provide page HTML as context (no need to re-fetch) ──
    # Pass raw HTML to agent; also use it as the default for test_selector
    raw_page_html = page_html  # full, un-sanitized HTML from analyze step
    if raw_page_html:
        # 先用 prune_html_for_llm 剔除噪声（导航/广告/脚本等），再限制长度
        # 借鉴 crawl4ai PruningContentFilter：先降噪，再截断，大幅节省 token
        original_size = len(raw_page_html)
        html_for_context = prune_html_for_llm(raw_page_html, max_chars=50_000)
        size_note = (
            f"（原 {original_size:,} 字符，降噪后 {len(html_for_context):,} 字符）"
            if len(html_for_context) < original_size
            else f"（{original_size:,} 字符）"
        )
        parts.append(f"\n以下是目标页面的 HTML 源码{size_note}（请直接分析，不要用 fetch_url 重新抓取）：\n\n```html\n{html_for_context}\n```")

    user_message = "\n".join(parts)

    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ]

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config['api_key']}",
    }

    api_url = config["api_url"]
    if not api_url.endswith("/chat/completions"):
        api_url = api_url.rstrip("/") + "/chat/completions"

    max_iterations = 8
    yield _sse_event("status", {"message": "🚀 Agent 启动，正在分析已加载的页面..."})

    total_usage: dict = {}  # 累计 token 用量（跨所有 LLM 调用轮次）
    from app.core.cost_tracking import CostTracking, persist_daily_usage
    cost_tracker = CostTracking(model=config["model"])

    for iteration in range(max_iterations):
        payload: dict = {
            "model": config["model"],
            "messages": messages,
            "tools": TOOLS,
            "temperature": 0.2,
            "stream": True,
        }

        # ── 指数退避重试：处理 429 限速 / 5xx 服务端错误 ──
        full_content = ""
        tool_calls_map: dict[int, dict] = {}
        _iter_usage: dict = {}

        for _attempt in range(LLM_MAX_RETRIES):
            full_content = ""
            tool_calls_map = {}
            _iter_usage = {}
            _should_retry = False
            _retry_reason = ""

            try:
                async with httpx.AsyncClient(timeout=120) as client:
                    async with client.stream("POST", api_url, json=payload, headers=headers) as resp:
                        # 在消费任何内容前检测可重试的 HTTP 错误
                        if resp.status_code in (429, 500, 502, 503, 504):
                            await resp.aread()
                            _should_retry = True
                            _retry_reason = f"HTTP {resp.status_code}"
                        else:
                            resp.raise_for_status()

                            async for line in resp.aiter_lines():
                                if not line.startswith("data: "):
                                    continue
                                data_str = line[6:]
                                if data_str.strip() == "[DONE]":
                                    break
                                try:
                                    chunk = json.loads(data_str)
                                except json.JSONDecodeError:
                                    continue

                                delta = chunk.get("choices", [{}])[0].get("delta", {})

                                if delta.get("content"):
                                    text_chunk = delta["content"]
                                    full_content += text_chunk
                                    yield _sse_event("text", {"content": text_chunk})

                                if delta.get("tool_calls"):
                                    for tc in delta["tool_calls"]:
                                        idx = tc.get("index", 0)
                                        if idx not in tool_calls_map:
                                            tool_calls_map[idx] = {"id": "", "name": "", "arguments": ""}
                                        if tc.get("id"):
                                            tool_calls_map[idx]["id"] = tc["id"]
                                        if tc.get("function", {}).get("name"):
                                            tool_calls_map[idx]["name"] = tc["function"]["name"]
                                        if tc.get("function", {}).get("arguments"):
                                            tool_calls_map[idx]["arguments"] += tc["function"]["arguments"]

                                # 部分 provider 在最后一个 chunk 中返回 usage 统计
                                if chunk.get("usage"):
                                    _iter_usage = chunk["usage"]

            except httpx.HTTPStatusError as e:
                body = e.response.text[:500] if e.response else ""
                yield _sse_event("error", {"message": f"LLM API 错误: {e.response.status_code} - {body}"})
                return
            except Exception as e:
                yield _sse_event("error", {"message": f"请求失败: {type(e).__name__}: {str(e)}"})
                return

            if _should_retry:
                if _attempt < LLM_MAX_RETRIES - 1:
                    _delay = LLM_RETRY_BASE_DELAY * (2 ** _attempt) + random.uniform(0, 0.5)
                    yield _sse_event("status", {
                        "message": f"⏳ LLM 请求受限 ({_retry_reason})，{_delay:.1f}s 后重试 ({_attempt + 1}/{LLM_MAX_RETRIES})..."
                    })
                    await asyncio.sleep(_delay)
                    continue
                else:
                    yield _sse_event("error", {"message": f"LLM API 调用失败（已重试 {LLM_MAX_RETRIES} 次）: {_retry_reason}"})
                    return
            break  # 请求成功，退出重试循环

        # 累计本轮 token 用量
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total_usage[k] = total_usage.get(k, 0) + _iter_usage.get(k, 0)
        cost_tracker.add_usage(_iter_usage)

        if tool_calls_map:
            tool_calls_list = []
            for idx in sorted(tool_calls_map.keys()):
                tc = tool_calls_map[idx]
                tool_calls_list.append({
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["arguments"]},
                })

            assistant_msg: dict = {"role": "assistant", "content": full_content or None, "tool_calls": tool_calls_list}
            messages.append(assistant_msg)

            for tc in tool_calls_list:
                fname = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError:
                    args = {}

                yield _sse_event("tool_call", {"name": fname, "arguments": {k: v for k, v in args.items() if k != "html"}})

                # test_selector: auto-inject pre-loaded page HTML
                if fname == "test_selector" and "html" not in args and raw_page_html:
                    args["html"] = raw_page_html

                tool_fn = TOOL_MAP.get(fname)
                if tool_fn:
                    if asyncio.iscoroutinefunction(tool_fn):
                        result = await tool_fn(**args)
                    else:
                        result = tool_fn(**args)
                else:
                    result = f"未知工具: {fname}"

                result_str = str(result)
                if len(result_str) > 20000:
                    result_str = result_str[:20000] + "\n... [结果已截断]"

                yield _sse_event("tool_result", {
                    "name": fname,
                    "result": result_str[:5000],
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result_str,
                })

            yield _sse_event("status", {"message": f"🔄 Agent 第 {iteration + 2} 轮思考中..."})
            continue

        # No tool calls — final response
        if full_content:
            code = _extract_code(full_content)
            explanation = _extract_explanation(full_content)
            warnings = _detect_code_issues(code)
            yield _sse_event("final_code", {"code": code, "explanation": explanation, "warnings": warnings})
        break

    cost_summary = cost_tracker.to_summary()
    await persist_daily_usage(db, cost_summary)
    yield _sse_event("done", {"usage": total_usage, "cost": cost_summary})


def _extract_code(text: str) -> str:
    pattern = r"```python\s*\n(.*?)```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    pattern = r"```\s*\n(.*?)```"
    match = re.search(pattern, text, re.DOTALL)
    if match:
        return match.group(1).strip()
    return text.strip()


def _detect_code_issues(code: str) -> list[str]:
    """检测 LLM 生成代码中的常见问题，返回警告信息列表。"""
    import ast
    issues = []

    # 1. 检测全大写标识符被当作函数调用（如 CRAWL_ALL_PAGES(...)）
    caps_call_pattern = re.compile(r'\b([A-Z][A-Z0-9_]{3,})\s*\(')
    caps_calls = caps_call_pattern.findall(code)
    # 排除合法的已知大写调用（Python 内置等）
    allowed_caps = {
        'MISSING', 'DEPRECATED', 'OK',
    }
    bad_caps = [c for c in set(caps_calls) if c not in allowed_caps]
    if bad_caps:
        issues.append(f"⚠️ 代码中存在全大写函数调用，可能是未定义的伪函数：{', '.join(sorted(bad_caps))}。请检查这些调用是否真实存在。")

    # 2. 尝试 AST 解析，检测语法错误
    try:
        tree = ast.parse(code)
        # 收集所有定义的名称（函数名、类名、import 的名称）
        defined_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defined_names.add(node.name)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    defined_names.add(alias.asname or alias.name.split('.')[0])
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    defined_names.add(alias.asname or alias.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = [node.target] if isinstance(node, ast.AnnAssign) else node.targets
                for t in targets:
                    if isinstance(t, ast.Name):
                        defined_names.add(t.id)

        # 检查那些被调用的全大写名称是否在定义中出现
        undefined_caps = [c for c in bad_caps if c not in defined_names]
        if undefined_caps and not bad_caps:  # bad_caps already warned above; only add if first check missed
            issues.append(f"⚠️ 未定义的全大写调用：{', '.join(sorted(undefined_caps))}")

    except SyntaxError as e:
        issues.append(f"⚠️ 代码存在语法错误（第 {e.lineno} 行）：{e.msg}")

    # 3. 检测 TODO / FIXME 占位注释
    placeholder_lines = [
        ln.strip() for ln in code.splitlines()
        if re.search(r'#\s*(TODO|FIXME|待实现|placeholder|stub)', ln, re.IGNORECASE)
    ]
    if placeholder_lines:
        issues.append(f"⚠️ 代码中存在未实现的占位注释（{len(placeholder_lines)} 处），可能功能不完整。")

    return issues


def _extract_explanation(text: str) -> str:
    parts = text.split("```")
    if len(parts) >= 3:
        return parts[-1].strip()
    return ""


# ── Schema 直接提取模式 (借鉴 crawl4ai LLMExtractionStrategy: 分块 + 顺序 LLM 调用) ──

async def extract_data_stream(
    db: AsyncSession,
    target_url: str,
    page_html: str,
    fields: list[dict],
    instruction: str = "",
) -> AsyncIterator[str]:
    """直接从 HTML 中按 Schema 提取结构化数据，无需生成爬虫代码。
    流程：HTML 降噪 → 分块 → 顺序 LLM 调用 → 合并 JSON 结果 → SSE 流式输出。
    """
    config = await get_llm_config(db)
    if not config.get("api_key"):
        yield _sse_event("error", {"message": "请先在设置中配置 LLM API Key"})
        return

    api_url = config["api_url"]
    if not api_url.endswith("/chat/completions"):
        api_url = api_url.rstrip("/") + "/chat/completions"

    req_headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config['api_key']}",
    }

    # Step 1: 降噪
    yield _sse_event("status", {"message": "🔍 正在清理 HTML 噪声..."})
    cleaned_html = prune_html_for_llm(page_html, max_chars=80_000)

    # Step 2: 分块（HTML 仍然过大时）
    chunks = _chunk_html(cleaned_html, chunk_chars=30_000, overlap_chars=500)
    yield _sse_event("status", {"message": f"📄 HTML 已分为 {len(chunks)} 块，开始提取数据..."})

    # 构建 prompt 中的字段说明
    fields_desc = "\n".join(
        f"- **{f['name']}**: {f.get('description', f['name'])}" for f in fields
    )
    instruction_section = f"## 额外说明\n{instruction}\n\n" if instruction else ""

    all_items: list[dict] = []
    total_usage: dict = {}
    from app.core.cost_tracking import CostTracking, persist_daily_usage
    cost_tracker = CostTracking(model=config["model"])

    for chunk_idx, html_chunk in enumerate(chunks):
        if len(chunks) > 1:
            yield _sse_event("status", {"message": f"🔄 正在处理第 {chunk_idx + 1}/{len(chunks)} 块..."})

        prompt = EXTRACT_DATA_PROMPT.format(
            URL=target_url,
            FIELDS=fields_desc,
            INSTRUCTION_SECTION=instruction_section,
            HTML=html_chunk,
        )

        payload: dict = {
            "model": config["model"],
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "stream": True,
        }

        full_response = ""
        _iter_usage: dict = {}

        for _attempt in range(LLM_MAX_RETRIES):
            full_response = ""
            _iter_usage = {}
            _should_retry = False
            _retry_reason = ""

            try:
                async with httpx.AsyncClient(timeout=120) as client:
                    async with client.stream("POST", api_url, json=payload, headers=req_headers) as resp:
                        if resp.status_code in (429, 500, 502, 503, 504):
                            await resp.aread()
                            _should_retry = True
                            _retry_reason = f"HTTP {resp.status_code}"
                        else:
                            resp.raise_for_status()
                            async for line in resp.aiter_lines():
                                if not line.startswith("data: "):
                                    continue
                                data_str = line[6:]
                                if data_str.strip() == "[DONE]":
                                    break
                                try:
                                    c = json.loads(data_str)
                                except json.JSONDecodeError:
                                    continue
                                text = c.get("choices", [{}])[0].get("delta", {}).get("content", "")
                                if text:
                                    full_response += text
                                if c.get("usage"):
                                    _iter_usage = c["usage"]
            except httpx.HTTPStatusError as e:
                body = e.response.text[:300] if e.response else ""
                yield _sse_event("error", {"message": f"LLM API 错误: {e.response.status_code} - {body}"})
                return
            except Exception as e:
                yield _sse_event("error", {"message": f"请求失败: {type(e).__name__}: {str(e)}"})
                return

            if _should_retry:
                if _attempt < LLM_MAX_RETRIES - 1:
                    _delay = LLM_RETRY_BASE_DELAY * (2 ** _attempt) + random.uniform(0, 0.5)
                    yield _sse_event("status", {"message": f"⏳ LLM 请求受限 ({_retry_reason})，{_delay:.1f}s 后重试..."})
                    await asyncio.sleep(_delay)
                    continue
                else:
                    yield _sse_event("error", {"message": f"LLM API 调用失败（已重试 {LLM_MAX_RETRIES} 次）"})
                    return
            break

        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            total_usage[k] = total_usage.get(k, 0) + _iter_usage.get(k, 0)
        cost_tracker.add_usage(_iter_usage)

        # 解析 LLM 返回的 JSON
        text = full_response.strip()
        # 去掉可能存在的 markdown 代码块包裹
        if text.startswith("```"):
            text = re.sub(r"^```[a-z]*\n?", "", text)
            text = re.sub(r"\n?```$", "", text)
            text = text.strip()

        try:
            items = json.loads(text)
            # 兼容 LLM 返回 {"results": [...]} 这类单 key 包裹形式
            if isinstance(items, dict):
                vals = list(items.values())
                if len(vals) == 1 and isinstance(vals[0], list):
                    items = vals[0]
                else:
                    items = [items]
            if isinstance(items, list):
                all_items.extend(items)
                yield _sse_event("extracted", {
                    "items": items,
                    "chunk": chunk_idx + 1,
                    "total_chunks": len(chunks),
                })
        except json.JSONDecodeError:
            yield _sse_event("status", {"message": f"⚠️ 第 {chunk_idx + 1} 块 JSON 解析失败，已跳过"})

    cost_summary = cost_tracker.to_summary()
    await persist_daily_usage(db, cost_summary)
    yield _sse_event("done", {"total_items": len(all_items), "usage": total_usage, "cost": cost_summary})


def test_spider_code(code: str, target_url: str, timeout: int = 30) -> dict:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False, encoding="utf-8") as f:
        test_wrapper = (
            "import sys, json\n"
            "_items = []\n"
            "class _BrachyuraModule:\n"
            "    @staticmethod\n"
            "    def save_item(item):\n"
            "        _items.append(item)\n"
            "        print('##BRACHYURA_RESULT##' + json.dumps(item, ensure_ascii=False, default=str))\n"
            "    @staticmethod\n"
            "    def get_task_id(): return '0'\n"
            "    @staticmethod\n"
            "    def get_spider_id(): return '0'\n"
            "    @staticmethod\n"
            "    def get_proxy(): return None\n"
            "sys.modules['brachyura'] = type(sys)('brachyura')\n"
            "sys.modules['brachyura'].save_item = _BrachyuraModule.save_item\n"
            "sys.modules['brachyura'].get_task_id = _BrachyuraModule.get_task_id\n"
            "sys.modules['brachyura'].get_spider_id = _BrachyuraModule.get_spider_id\n"
            "sys.modules['brachyura'].get_proxy = _BrachyuraModule.get_proxy\n"
            "\n"
        )
        f.write(test_wrapper + code)
        tmp_path = f.name

    try:
        proc = subprocess.run(
            [sys.executable, tmp_path],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=tempfile.gettempdir(),
        )
        output = proc.stdout + proc.stderr
        items = []
        for line in proc.stdout.splitlines():
            if line.startswith("##BRACHYURA_RESULT##"):
                try:
                    item = json.loads(line[len("##BRACHYURA_RESULT##"):])
                    items.append(item)
                except json.JSONDecodeError:
                    pass
        return {
            "success": proc.returncode == 0,
            "output": output[-5000:] if len(output) > 5000 else output,
            "items": items[:50],
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "output": f"爬虫运行超时（{timeout}秒）", "items": []}
    except Exception as e:
        return {"success": False, "output": f"运行出错: {str(e)}", "items": []}
    finally:
        Path(tmp_path).unlink(missing_ok=True)
