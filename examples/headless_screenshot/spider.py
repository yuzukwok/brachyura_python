"""
示例爬虫：用 Playwright headless 抓取 GitHub Trending 页面
类型：headless
命令：python spider.py
命令参数（可选）：--lang python --since daily
"""

import argparse
import sys
import time

# Playwright 由 Brachyura 预先安装 Chromium
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

try:
    import brachyura_sdk as sdk
except ImportError:
    sys.path.insert(0, "/Users/yuzu/Downloads/crab/brachyura-python")
    from app.sdk import brachyura_sdk as sdk


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", default="", help="编程语言过滤，如 python、javascript")
    parser.add_argument("--since", default="daily", choices=["daily", "weekly", "monthly"])
    return parser.parse_args()


def scrape_trending(lang: str, since: str, proxy_url: str | None) -> list[dict]:
    url = "https://github.com/trending"
    if lang:
        url += f"/{lang}"
    url += f"?since={since}"

    proxy = {"server": proxy_url} if proxy_url else None

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            proxy=proxy,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()

        print(f"[INFO] 打开页面: {url}")
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=30_000)
            # 等待仓库列表加载
            page.wait_for_selector("article.Box-row", timeout=15_000)
        except PlaywrightTimeout:
            print("[WARN] 页面加载超时，尝试继续解析")

        items = []
        repos = page.query_selector_all("article.Box-row")
        print(f"[INFO] 找到 {len(repos)} 个仓库")

        for repo in repos:
            # 仓库名（owner/name）
            title_el = repo.query_selector("h2.h3 a")
            title = title_el.inner_text().strip().replace("\n", "").replace(" ", "") if title_el else ""
            href = title_el.get_attribute("href") if title_el else ""
            repo_url = f"https://github.com{href}" if href else ""

            # 描述
            desc_el = repo.query_selector("p")
            description = desc_el.inner_text().strip() if desc_el else ""

            # 语言
            lang_el = repo.query_selector("[itemprop='programmingLanguage']")
            language = lang_el.inner_text().strip() if lang_el else ""

            # Star 总数
            star_el = repo.query_selector("a[href$='/stargazers']")
            stars = star_el.inner_text().strip().replace(",", "") if star_el else "0"

            # 今日新增 Star
            today_el = repo.query_selector(".d-inline-block.float-sm-right")
            today_stars = today_el.inner_text().strip() if today_el else ""

            items.append({
                "repo": title,
                "url": repo_url,
                "description": description,
                "language": language,
                "stars": stars,
                "stars_today": today_stars,
                "since": since,
                "filter_lang": lang or "all",
            })

        # 截图存档（可选，保存到本地）
        screenshot_path = f"/tmp/github_trending_{since}.png"
        page.screenshot(path=screenshot_path, full_page=True)
        print(f"[INFO] 页面截图已保存到 {screenshot_path}")

        browser.close()
    return items


def main():
    args = parse_args()
    proxy_url = sdk.get_proxy()
    if proxy_url:
        print(f"[INFO] 使用代理: {proxy_url}")

    items = scrape_trending(args.lang, args.since, proxy_url)

    for item in items:
        sdk.save_item(item)

    print(f"[INFO] 完成，共保存 {len(items)} 条数据")


if __name__ == "__main__":
    main()
