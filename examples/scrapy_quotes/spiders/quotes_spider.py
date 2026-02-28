"""
Scrapy 爬虫示例：抓取 quotes.toscrape.com 的名言
类型：script
命令：scrapy crawl quotes -s CLOSESPIDER_ITEMCOUNT=50

Scrapy 与 Brachyura 集成方式：
  通过自定义 Pipeline 将数据用 save_item() 输出到 stdout，
  Brachyura runner 识别 ##BRACHYURA_RESULT## 前缀并写入数据库。
  settings.py 中启用 BrachyuraPipeline 即可，无需其他改动。
"""
import scrapy


class QuoteItem(scrapy.Item):
    text = scrapy.Field()
    author = scrapy.Field()
    tags = scrapy.Field()
    author_url = scrapy.Field()


class QuotesSpider(scrapy.Spider):
    name = "quotes"
    start_urls = ["https://quotes.toscrape.com/"]

    def parse(self, response):
        for quote in response.css("div.quote"):
            yield QuoteItem(
                text=quote.css("span.text::text").get("").strip(),
                author=quote.css("small.author::text").get("").strip(),
                tags=quote.css("a.tag::text").getall(),
                author_url=response.urljoin(
                    quote.css("span a::attr(href)").get("")
                ),
            )

        # 翻页
        next_page = response.css("li.next a::attr(href)").get()
        if next_page:
            yield response.follow(next_page, self.parse)
