from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import AsyncIterator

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

# ── Agent tool definitions (OpenAI function calling format) ──

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "fetch_url",
            "description": "抓取网页内容，返回 HTML 源码（截取前 15000 字符）。用于分析页面结构、发现数据字段和分页规则。",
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
            "name": "analyze_html",
            "description": "分析 HTML 内容，提取页面中的关键 CSS 选择器、链接结构和数据模式。",
            "parameters": {
                "type": "object",
                "properties": {
                    "html": {"type": "string", "description": "要分析的 HTML 内容"},
                    "focus": {"type": "string", "description": "重点关注的内容，如 '列表项' '分页' '文章详情' 等"},
                },
                "required": ["html"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "test_selector",
            "description": "在 HTML 中测试 CSS 选择器，返回匹配到的元素文本内容。",
            "parameters": {
                "type": "object",
                "properties": {
                    "html": {"type": "string", "description": "HTML 内容"},
                    "selector": {"type": "string", "description": "CSS 选择器"},
                    "limit": {"type": "integer", "description": "最多返回几个结果", "default": 5},
                },
                "required": ["html", "selector"],
            },
        },
    },
]

SYSTEM_PROMPT = """\
你是一个专业的爬虫开发 Agent。你的工作流程：

1. **探查阶段**：先用 fetch_url 工具抓取用户给的目标页面，了解页面结构
2. **分析阶段**：用 analyze_html 分析 HTML 结构，找到数据所在的 CSS 选择器
3. **验证阶段**：用 test_selector 测试关键选择器是否正确
4. **生成阶段**：根据分析结果生成完整可运行的爬虫代码

代码规范：
- 使用 requests + BeautifulSoup（普通脚本）或 Scrapy（Scrapy 模式）
- 使用 brachyura SDK 保存数据：from brachyura import save_item
- save_item(dict) 输出每条数据
- 处理反爬（User-Agent、请求间隔）
- 包含中文注释和错误处理

最终代码用 ```python ... ``` 包裹。代码之后附上 2-3 句简要说明。

重要：你必须先用工具探查页面，不要凭空猜测页面结构！
"""

SCRAPY_SYSTEM_PROMPT = """\
你是一个专业的 Scrapy 爬虫开发 Agent。你的工作流程：

1. **探查阶段**：先用 fetch_url 工具抓取用户给的目标页面，了解页面结构
2. **分析阶段**：用 analyze_html 分析 HTML 结构，找到数据所在的 CSS 选择器
3. **验证阶段**：用 test_selector 测试关键选择器是否正确
4. **生成阶段**：根据分析结果生成完整的 Scrapy Spider 代码

代码规范：
- 使用 Scrapy 框架，代码是完整的 Spider 类
- 使用 brachyura SDK：from brachyura import save_item
- 在 parse 方法中 yield item dict
- 处理反爬和错误
- 包含中文注释

最终代码用 ```python ... ``` 包裹。代码之后附上 2-3 句简要说明。

重要：你必须先用工具探查页面，不要凭空猜测页面结构！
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
            html = resp.text
            if len(html) > 15000:
                html = html[:15000] + f"\n\n... [HTML 已截断，共 {len(resp.text)} 字符]"
            return html
    except Exception as e:
        return f"抓取失败: {type(e).__name__}: {e}"


def _tool_analyze_html(html: str, focus: str | None = None) -> str:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html[:30000], "html.parser")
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

    soup = BeautifulSoup(html[:30000], "html.parser")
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


# ── Page analyze (wizard step 1) ──

async def analyze_target_page(url: str) -> dict:
    """Fetch URL, detect dynamic/SPA indicators, return HTML + structural hints."""
    from bs4 import BeautifulSoup

    html = await _tool_fetch_url(url)
    if html.startswith("抓取失败"):
        return {
            "html": "",
            "title": "",
            "is_dynamic": False,
            "hints": [html],
            "selectors": {},
        }

    soup = BeautifulSoup(html[:50000], "html.parser")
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

    # Structural hints
    analysis = _tool_analyze_html(html)
    hints = analysis.split("\n") if analysis else []
    if dynamic_signals:
        hints = dynamic_signals + hints

    # Auto-detect useful selectors
    selectors: dict = {}
    for container in soup.find_all(["div", "ul", "tbody", "section", "ol"], limit=20):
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
        found = soup.find_all(attrs={"class": lambda c: c and kw.lower() in " ".join(c).lower()}, limit=1)
        if found:
            classes = found[0].get("class", [])
            selectors["pagination"] = f".{'.'.join(classes)}"
            break

    return {
        "html": html[:60000],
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
) -> AsyncIterator[str]:
    """Run the Agent loop, yielding SSE events for each step."""
    config = await get_llm_config(db)

    if not config.get("api_key"):
        yield _sse_event("error", {"message": "请先在设置中配置 LLM API Key"})
        return

    system_prompt = SCRAPY_SYSTEM_PROMPT if spider_type == "scrapy" else SYSTEM_PROMPT

    # Build enriched user message with marks and dynamic hints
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
    yield _sse_event("status", {"message": "🚀 Agent 启动，开始分析目标页面..."})

    for iteration in range(max_iterations):
        payload: dict = {
            "model": config["model"],
            "messages": messages,
            "tools": TOOLS,
            "temperature": 0.2,
            "stream": True,
        }

        try:
            async with httpx.AsyncClient(timeout=120) as client:
                async with client.stream("POST", api_url, json=payload, headers=headers) as resp:
                    resp.raise_for_status()

                    full_content = ""
                    tool_calls_map: dict[int, dict] = {}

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

        except httpx.HTTPStatusError as e:
            body = e.response.text[:500] if e.response else ""
            yield _sse_event("error", {"message": f"LLM API 错误: {e.response.status_code} - {body}"})
            return
        except Exception as e:
            yield _sse_event("error", {"message": f"请求失败: {type(e).__name__}: {str(e)}"})
            return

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

                yield _sse_event("tool_call", {"name": fname, "arguments": args})

                tool_fn = TOOL_MAP.get(fname)
                if tool_fn:
                    import asyncio
                    if asyncio.iscoroutinefunction(tool_fn):
                        result = await tool_fn(**args)
                    else:
                        result = tool_fn(**args)
                else:
                    result = f"未知工具: {fname}"

                result_str = str(result)
                if len(result_str) > 8000:
                    result_str = result_str[:8000] + "\n... [结果已截断]"

                yield _sse_event("tool_result", {
                    "name": fname,
                    "result": result_str[:3000],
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
            yield _sse_event("final_code", {"code": code, "explanation": explanation})
        break

    yield _sse_event("done", {})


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


def _extract_explanation(text: str) -> str:
    parts = text.split("```")
    if len(parts) >= 3:
        return parts[-1].strip()
    return ""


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
