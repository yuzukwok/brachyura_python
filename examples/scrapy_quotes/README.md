# scrapy_quotes

Scrapy 爬虫示例，抓取 quotes.toscrape.com 名言数据。

## 在 Brachyura 平台上配置

| 字段 | 值 |
|------|----|
| **执行命令** | `scrapy crawl quotes` |
| **参数** | `-s CLOSESPIDER_ITEMCOUNT=50`（可选，限制条数）|
| **类型** | `script` |

将整个目录打包为 zip 上传到爬虫文件。

## 目录结构

```
scrapy_quotes/
├── spiders/
│   └── quotes_spider.py   # Scrapy Spider
├── brachyura_pipeline.py    # Brachyura 结果收集 Pipeline
├── settings.py            # Scrapy 配置（启用 Pipeline）
└── scrapy.cfg
```

## 关键：BrachyuraPipeline

在 `settings.py` 中启用：
```python
ITEM_PIPELINES = {
    "brachyura_pipeline.BrachyuraPipeline": 300,
}
```

`BrachyuraPipeline.process_item()` 内部调用 `sdk.save_item(dict(item))`，
通过 `##BRACHYURA_RESULT##` 前缀输出到 stdout，Brachyura 自动入库。
