"""
示例爬虫：抓取 Hacker News 首页文章列表
类型：script（普通 Python 脚本）
命令：python spider.py
命令参数（可选）：--pages 3
"""

import argparse
import sys

import httpx
from bs4 import BeautifulSoup

# 从 SDK 导入结果保存函数和代理获取函数
# 运行时 SDK 通过 PYTHONPATH 注入，或直接复制 brachyura_sdk.py 到同目录
try:
    import brachyura_sdk as sdk
except ImportError:
    # 本地运行时 fallback：直接导入项目 SDK
    sys.path.insert(0, "/Users/yuzu/Downloads/crab/brachyura-python")
    from app.sdk import brachyura_sdk as sdk


BASE_URL = "https://news.ycombinator.com"


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=1, help="抓取页数")
    return parser.parse_args()


def fetch_page(client: httpx.Client, page: int) -> list[dict]:
    """抓取指定页码的文章列表，返回条目列表"""
    url = BASE_URL if page == 1 else f"{BASE_URL}/?p={page}"
    print(f"[INFO] 抓取第 {page} 页: {url}")

    resp = client.get(url, timeout=15)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    items = []

    # HN 文章行 class="athing"
    for row in soup.select("tr.athing"):
        rank_el = row.select_one(".rank")
        title_el = row.select_one(".titleline > a")
        if not title_el:
            continue

        rank = rank_el.get_text(strip=True).rstrip(".") if rank_el else ""
        title = title_el.get_text(strip=True)
        link = title_el.get("href", "")

        # 子行包含分数/作者/评论数
        subrow = row.find_next_sibling("tr")
        score, author, comments = "", "", ""
        if subrow:
            score_el = subrow.select_one(".score")
            author_el = subrow.select_one(".hnuser")
            comments_el = subrow.select_one("a[href^='item?id=']")
            if score_el:
                score = score_el.get_text(strip=True)
            if author_el:
                author = author_el.get_text(strip=True)
            if comments_el:
                comments = comments_el.get_text(strip=True)

        item = {
            "rank": rank,
            "title": title,
            "url": link,
            "score": score,
            "author": author,
            "comments": comments,
            "page": page,
        }
        items.append(item)

    return items


def main():
    args = parse_args()

    # 获取代理（若代理池有可用代理则使用）
    proxy_url = sdk.get_proxy()
    if proxy_url:
        print(f"[INFO] 使用代理: {proxy_url}")

    total = 0
    with httpx.Client(proxy=proxy_url, follow_redirects=True) as client:
        for page in range(1, args.pages + 1):
            items = fetch_page(client, page)
            for item in items:
                # 调用 save_item 即可将数据保存到 Brachyura 数据库
                sdk.save_item(item)
                total += 1

    print(f"[INFO] 完成，共保存 {total} 条数据")


if __name__ == "__main__":
    main()
