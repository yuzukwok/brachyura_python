BOT_NAME = "scrapy_quotes"

SPIDER_MODULES = ["spiders"]
NEWSPIDER_MODULE = "spiders"

# 启用 Brachyura Pipeline（保存结果到 Brachyura）
ITEM_PIPELINES = {
    "brachyura_pipeline.BrachyuraPipeline": 300,
}

# 礼貌抓取：请求间隔 0.5 秒
DOWNLOAD_DELAY = 0.5
ROBOTSTXT_OBEY = True

# 日志级别：只输出 WARNING 及以上，避免干扰结果解析
LOG_LEVEL = "WARNING"
