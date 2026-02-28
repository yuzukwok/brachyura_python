"""
Proxy Fetcher — 从国内免费代理网站抓取代理IP
移植自 proxy_pool (https://github.com/jhao104/proxy_pool)
"""
from __future__ import annotations

import logging
import random
import re
import time
from threading import Thread
from typing import Generator

import requests
from lxml import etree

logger = logging.getLogger(__name__)

# 格式验证正则：支持 user:pass@ip:port 和 ip:port
IP_REGEX = re.compile(r"(.*:.*@)?\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}:\d{1,5}")

UA_LIST = [
    "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/30.0.1599.101",
    "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/38.0.2125.122",
    "Mozilla/5.0 (Windows NT 6.1; WOW64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/39.0.2171.71",
    "Mozilla/5.0 (Windows NT 6.1; WOW64; rv:34.0) Gecko/20100101 Firefox/34.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0",
]

HEADER = {
    "Accept": "*/*",
    "Connection": "keep-alive",
    "Accept-Language": "zh-CN,zh;q=0.8",
}

# 启用的代理源列表
DEFAULT_FETCHERS = [
    "freeProxy02",
    "freeProxy03",
    "freeProxy05",
    "freeProxy06",
    "freeProxy07",
    "freeProxy08",
    "freeProxy09",
    "freeProxy10",
    "freeProxy11",
]

HTTP_VALIDATE_URL = "http://httpbin.org"
HTTPS_VALIDATE_URL = "https://www.qq.com"
VALIDATE_TIMEOUT = 10


def _get_header() -> dict:
    h = HEADER.copy()
    h["User-Agent"] = random.choice(UA_LIST)
    return h


def _web_get(url: str, timeout: int = 10, retry: int = 2, **kwargs) -> requests.Response | None:
    """带重试的 GET 请求"""
    for i in range(retry):
        try:
            resp = requests.get(url, headers=_get_header(), timeout=timeout, **kwargs)
            return resp
        except Exception as e:
            logger.debug("Request %s failed (%d/%d): %s", url, i + 1, retry, e)
            if i < retry - 1:
                time.sleep(2)
    return None


def _web_get_tree(url: str, **kwargs) -> etree._Element | None:
    resp = _web_get(url, **kwargs)
    if resp and resp.content:
        return etree.HTML(resp.content)
    return None


# ──────────────────────── 代理源 ────────────────────────


class ProxyFetcher:
    """免费代理抓取器，每个静态方法对应一个代理源，yield "ip:port" """

    @staticmethod
    def freeProxy02() -> Generator[str, None, None]:
        """代理66 http://www.66ip.cn/"""
        tree = _web_get_tree("http://www.66ip.cn/", timeout=10)
        if tree is None:
            return
        for i, tr in enumerate(tree.xpath("(//table)[3]//tr")):
            if i > 0:
                ip = "".join(tr.xpath("./td[1]/text()")).strip()
                port = "".join(tr.xpath("./td[2]/text()")).strip()
                if ip and port:
                    yield f"{ip}:{port}"

    @staticmethod
    def freeProxy03() -> Generator[str, None, None]:
        """开心代理"""
        urls = ["http://www.kxdaili.com/dailiip.html", "http://www.kxdaili.com/dailiip/2/1.html"]
        for url in urls:
            tree = _web_get_tree(url)
            if tree is None:
                continue
            for tr in tree.xpath("//table[@class='active']//tr")[1:]:
                ip = "".join(tr.xpath("./td[1]/text()")).strip()
                port = "".join(tr.xpath("./td[2]/text()")).strip()
                if ip and port:
                    yield f"{ip}:{port}"

    @staticmethod
    def freeProxy05(page_count: int = 1) -> Generator[str, None, None]:
        """快代理 https://www.kuaidaili.com"""
        patterns = [
            "https://www.kuaidaili.com/free/inha/{}/",
            "https://www.kuaidaili.com/free/intr/{}/",
        ]
        for page in range(1, page_count + 1):
            for pat in patterns:
                tree = _web_get_tree(pat.format(page))
                if tree is None:
                    continue
                for tr in tree.xpath(".//table//tr")[1:]:
                    td = tr.xpath("./td/text()")
                    if len(td) >= 2:
                        yield f"{td[0].strip()}:{td[1].strip()}"
                time.sleep(1)

    @staticmethod
    def freeProxy06() -> Generator[str, None, None]:
        """冰凌代理 https://www.binglx.cn"""
        try:
            tree = _web_get_tree("https://www.binglx.cn/?page=1")
            if tree is None:
                return
            for tr in tree.xpath(".//table//tr")[1:]:
                td = tr.xpath("./td/text()")
                if len(td) >= 2:
                    yield f"{td[0].strip()}:{td[1].strip()}"
        except Exception as e:
            logger.debug("freeProxy06 error: %s", e)

    @staticmethod
    def freeProxy07() -> Generator[str, None, None]:
        """云代理"""
        urls = ["http://www.ip3366.net/free/?stype=1", "http://www.ip3366.net/free/?stype=2"]
        for url in urls:
            resp = _web_get(url, timeout=10)
            if resp is None:
                continue
            proxies = re.findall(
                r"<td>(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})</td>[\s\S]*?<td>(\d+)</td>",
                resp.text,
            )
            for proxy in proxies:
                yield ":".join(proxy)

    @staticmethod
    def freeProxy08() -> Generator[str, None, None]:
        """小幻代理"""
        resp = _web_get("https://ip.ihuan.me/address/5Lit5Zu9.html", timeout=10)
        if resp is None:
            return
        proxies = re.findall(
            r">\s*?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\s*?</a></td><td>(\d+)</td>",
            resp.text,
        )
        for proxy in proxies:
            yield ":".join(proxy)

    @staticmethod
    def freeProxy09(page_count: int = 1) -> Generator[str, None, None]:
        """免费代理库"""
        for i in range(1, page_count + 1):
            url = f"http://ip.jiangxianli.com/?country=中国&page={i}"
            tree = _web_get_tree(url, verify=False)
            if tree is None:
                continue
            for idx, tr in enumerate(tree.xpath("//table//tr")):
                if idx == 0:
                    continue
                td = tr.xpath("./td/text()")
                if len(td) >= 2:
                    yield f"{td[0].strip()}:{td[1].strip()}"

    @staticmethod
    def freeProxy10() -> Generator[str, None, None]:
        """89免费代理"""
        resp = _web_get("https://www.89ip.cn/index_1.html", timeout=10)
        if resp is None:
            return
        proxies = re.findall(
            r"<td.*?>[\s\S]*?(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})[\s\S]*?</td>[\s\S]*?<td.*?>[\s\S]*?(\d+)[\s\S]*?</td>",
            resp.text,
        )
        for proxy in proxies:
            yield ":".join(proxy)

    @staticmethod
    def freeProxy11() -> Generator[str, None, None]:
        """稻壳代理 https://www.docip.net/"""
        resp = _web_get("https://www.docip.net/data/free.json", timeout=10)
        if resp is None:
            return
        try:
            data = resp.json()
            for each in data.get("data", []):
                if "ip" in each:
                    yield each["ip"]
        except Exception as e:
            logger.debug("freeProxy11 error: %s", e)


# ──────────────────────── 格式校验 ────────────────────────


def validate_proxy_format(proxy: str) -> bool:
    """检查代理格式 ip:port"""
    return bool(IP_REGEX.fullmatch(proxy))


def validate_proxy_http(proxy: str, timeout: int = VALIDATE_TIMEOUT) -> bool:
    """HTTP可用性检测"""
    proxies = {"http": f"http://{proxy}", "https": f"https://{proxy}"}
    try:
        r = requests.head(HTTP_VALIDATE_URL, headers=_get_header(), proxies=proxies, timeout=timeout)
        return r.status_code == 200
    except Exception:
        return False


def validate_proxy_https(proxy: str, timeout: int = VALIDATE_TIMEOUT) -> bool:
    """HTTPS可用性检测"""
    proxies = {"http": f"http://{proxy}", "https": f"https://{proxy}"}
    try:
        r = requests.head(HTTPS_VALIDATE_URL, headers=_get_header(), proxies=proxies, timeout=timeout, verify=False)
        return r.status_code == 200
    except Exception:
        return False


# ──────────────────────── 多线程抓取编排 ────────────────────────


class _FetcherThread(Thread):
    """单个代理源的抓取线程"""

    def __init__(self, source_name: str, result_dict: dict):
        super().__init__(daemon=True, name=f"fetcher-{source_name}")
        self.source_name = source_name
        self.result_dict = result_dict
        self.fetcher = getattr(ProxyFetcher, source_name, None)

    def run(self) -> None:
        if not self.fetcher or not callable(self.fetcher):
            logger.warning("Proxy source %s not found or not callable", self.source_name)
            return
        logger.info("ProxyFetch [%s]: start", self.source_name)
        try:
            for proxy_str in self.fetcher():
                proxy_str = proxy_str.strip()
                if proxy_str and validate_proxy_format(proxy_str):
                    if proxy_str in self.result_dict:
                        self.result_dict[proxy_str]["sources"].add(self.source_name)
                    else:
                        self.result_dict[proxy_str] = {"sources": {self.source_name}}
                    logger.debug("ProxyFetch [%s]: %s", self.source_name, proxy_str)
        except Exception:
            logger.exception("ProxyFetch [%s]: error", self.source_name)


def fetch_all_proxies(fetcher_list: list[str] | None = None) -> list[dict]:
    """
    从所有启用的代理源多线程抓取代理。

    Returns:
        [{"proxy": "ip:port", "source": "source1/source2"}, ...]
    """
    if fetcher_list is None:
        fetcher_list = DEFAULT_FETCHERS

    result_dict: dict[str, dict] = {}
    threads = []

    for source in fetcher_list:
        t = _FetcherThread(source, result_dict)
        threads.append(t)
        t.start()

    for t in threads:
        t.join(timeout=60)

    logger.info("ProxyFetch complete: %d proxies collected", len(result_dict))

    return [
        {"proxy": proxy_str, "source": "/".join(info["sources"])}
        for proxy_str, info in result_dict.items()
    ]
