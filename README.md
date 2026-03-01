# Brachyura Python

> 基于 FastAPI + Vue 3 的智能爬虫管理平台


Brachyura（短尾蟹）是一个功能强大的爬虫管理平台，支持多种爬虫类型、AI 辅助生成、定时调度、代理池管理等企业级特性。

## ✨ 核心特性

### 🤖 AI 智能爬虫生成
- **可视化向导**：四步向导式流程，轻松创建爬虫
- **智能页面分析**：自动检测动态页面、提取页面结构
- **元素标记**：在页面预览中可视化标记要采集的内容
- **代码生成**：根据标记和需求自动生成爬虫代码
- **实时测试**：沙箱环境测试生成的代码，即时反馈

### 🕷️ 多类型爬虫支持
- **Script 爬虫**：普通 Python 脚本，支持 requests、httpx 等
- **Headless 爬虫**：基于 Playwright Chromium，支持动态页面
- **Scrapy 爬虫**：完整支持 Scrapy 框架和 Pipeline

### 📅 强大的调度系统
- **Cron 表达式**：灵活的定时任务配置
- **优先级队列**：任务优先级管理
- **并发控制**：可配置最大并发数
- **多种触发源**：手动执行、定时调度、API 触发

### 🌐 代理池管理
- **多协议支持**：HTTP、HTTPS、SOCKS5
- **自动检测**：定期检测代理可用性
- **智能封禁**：失败次数过多自动封禁
- **批量导入**：支持批量导入代理列表
- **来源追踪**：记录代理来源和地区信息

### 👤 账号管理
- **多平台支持**：小红书、抖音、微博、B站、快手等
- **Cookie 管理**：支持 Cookie 字符串和浏览器状态文件
- **自动注入**：运行时自动注入账号凭证到爬虫环境

### 📊 数据管理
- **结果存储**：JSONB 格式灵活存储爬取结果
- **数据导出**：支持 CSV、JSON、Excel 多种格式
- **实时日志**：WebSocket 实时推送任务执行日志
- **统计分析**：项目、爬虫、任务、结果多维度统计

## 🛠️ 技术栈

### 后端
- **Python 3.13+**：现代 Python 特性
- **FastAPI**：高性能异步 Web 框架
- **SQLAlchemy 2.0**：新一代 ORM（asyncpg 驱动）
- **PostgreSQL**：可靠的关系型数据库
- **APScheduler**：强大的任务调度器
- **Playwright**：现代化的浏览器自动化工具
- **JWT + bcrypt**：安全认证机制

### 前端
- **Vue 3**：渐进式 JavaScript 框架
- **Vite**：极速的构建工具
- **Element Plus**：优秀的 Vue 3 UI 组件库
- **Pinia**：Vue 官方状态管理
- **ECharts**：强大的数据可视化
- **TypeScript**：类型安全

## 🚀 快速开始

### 环境要求
- Python 3.13+
- PostgreSQL 14+
- npm 或 pnpm

### 后端安装

```bash
cd /Users/yuzu/Downloads/crab/brachyura_python

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安装依赖（使用 requirements.txt 或 uv）
pip install -r requirements.txt

# 数据库迁移
alembic upgrade head

# 启动后端
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

首次启动会自动创建管理员账号：
- 用户名：`admin`
- 密码：`admin`

**后端服务地址**：
- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/api/health

### 前端安装

```bash
cd brachyura_python/frontend

# 安装依赖
npm install  # 或 pnpm install

# 启动开发服务器
npm run dev
```

**前端地址**：http://localhost:3000

## 📖 使用指南

### 1. 创建项目

在「项目」页面创建新项目，用于组织和管理相关爬虫。

### 2. AI 生成爬虫

1. 进入「AI 爬虫」页面
2. 输入目标网址，系统自动分析页面结构
3. 在页面预览中标记要采集的元素
4. 定义采集需求和范围
5. AI 自动生成并测试爬虫代码
6. 保存到项目

### 3. 手动创建爬虫

在「爬虫」页面手动创建：
- **Script 类型**：编写 Python 脚本，使用 SDK 的 `save_item()` 保存结果
- **Headless 类型**：使用 Playwright 操作浏览器
- **Scrapy 类型**：创建完整的 Scrapy 项目

### 4. 配置调度

在「调度」页面为爬虫设置定时任务，支持标准 Cron 表达式。

### 5. 管理代理

在「代理」页面批量导入代理，系统会自动检测和管理代理池。

### 6. 查看结果

在「任务」页面查看执行记录和日志，在爬虫详情页查看爬取结果。

## 📝 爬虫开发示例

### 普通 Python 爬虫

```python
import httpx
from bs4 import BeautifulSoup
import brachyura_sdk as sdk

# 获取代理（可选）
proxy_url = sdk.get_proxy()

# 发起请求
with httpx.Client(proxy=proxy_url) as client:
    resp = client.get("https://example.com")
    soup = BeautifulSoup(resp.text, "html.parser")

    # 提取数据
    for item in soup.select(".item"):
        data = {
            "title": item.select_one(".title").get_text(),
            "url": item.select_one("a")["href"]
        }
        # 保存到数据库
        sdk.save_item(data)
```

### Headless 爬虫（Playwright）

```python
from playwright.sync_api import sync_playwright
import brachyura_sdk as sdk

with sync_playwright() as p:
    proxy_url = sdk.get_proxy()
    proxy = {"server": proxy_url} if proxy_url else None

    browser = p.chromium.launch(headless=True, proxy=proxy)
    page = browser.new_page()
    page.goto("https://example.com")

    # 等待动态内容加载
    page.wait_for_selector(".content")

    # 提取数据
    for item in page.query_selector_all(".item"):
        data = {
            "title": item.query_selector(".title").text_content(),
            "url": item.query_selector("a").get_attribute("href")
        }
        sdk.save_item(data)

    browser.close()
```

### Scrapy 爬虫

```python
import scrapy
from app.sdk.brachyura_pipeline import BrachyuraPipeline

class QuotesSpider(scrapy.Spider):
    name = "quotes"
    start_urls = ['http://quotes.toscrape.com']

    custom_settings = {
        'ITEM_PIPELINES': {BrachyuraPipeline: 1}
    }

    def parse(self, response):
        for quote in response.css('.quote'):
            yield {
                'text': quote.css('.text::text').get(),
                'author': quote.css('.author::text').get(),
                'tags': quote.css('.tags .tag::text').getall(),
            }

        next_page = response.css('.next a::attr(href)').get()
        if next_page:
            yield response.follow(next_page, self.parse)
```

## 📁 项目结构

```
brachyura_python/
├── app/
│   ├── api/              # FastAPI 路由
│   │   ├── auth.py       # 认证相关
│   │   ├── users.py      # 用户管理
│   │   ├── projects.py   # 项目管理
│   │   ├── spiders.py    # 爬虫管理
│   │   ├── tasks.py      # 任务管理
│   │   ├── schedules.py  # 调度管理
│   │   ├── proxies.py    # 代理管理
│   │   ├── accounts.py   # 账号管理
│   │   ├── ai.py         # AI 相关接口
│   │   └── stats.py      # 统计分析
│   ├── core/             # 核心功能
│   │   ├── security.py   # 安全相关
│   │   ├── runner.py     # 爬虫执行器
│   │   ├── queue.py      # 任务队列
│   │   ├── process.py    # 进程管理
│   │   ├── proxy_pool.py # 代理池
│   │   └── cost_tracking.py # 成本追踪
│   ├── models/           # SQLAlchemy ORM 模型
│   ├── schemas/          # Pydantic 请求/响应模型
│   ├── services/         # 业务服务层
│   │   ├── ai_service.py      # AI 服务
│   │   ├── task_service.py    # 任务服务
│   │   ├── scheduler_service.py # 调度服务
│   │   ├── notification_service.py # 通知服务
│   │   └── export_service.py # 导出服务
│   ├── sdk/              # 爬虫 SDK
│   │   └── brachyura_sdk.py # �供给爬虫使用的 SDK
│   ├── utils/            # 工具函数
│   ├── config.py         # 配置管理
│   ├── database.py       # 数据库连接
│   └── main.py           # FastAPI 应用入口
├── frontend/             # Vue 3 前端
│   └── src/
│       ├── views/        # 页面组件
│       ├── components/   # 可复用组件
│       ├── api/          # API 调用封装
│       ├── stores/       # Pinia 状态管理
│       └── router/       # 路由配置
├── workspace/            # 爬虫文件存储（按 spider_id 分目录）
├── examples/             # 示例爬虫
│   ├── hacker_news/      # Hacker News 示例
│   ├── headless_screenshot/  # 截图示例
│   └── scrapy_quotes/    # Scrapy 示例
├── alembic/              # 数据库迁移
├── requirements.txt      # Python 依赖
└── README.md
```

## ⚙️ 环境变量配置

创建 `.env` 文件或设置环境变量（`BRACHYURA_*` 前缀）：

| 变量名 | 默认值 | 说明 |
|--------|--------|------|
| `BRACHYURA_DB_URL` | `postgresql+asyncpg://yuzu@localhost/brachyura` | 数据库连接 URL |
| `BRACHYURA_SECRET_KEY` | `brachyura-secret-key-change-in-production` | JWT 签名密钥 |
| `BRACHYURA_MAX_RUNNERS` | `8` | 最大并发爬虫数 |
| `BRACHYURA_WORKSPACE_DIR` | `./workspace` | 爬虫文件存储目录 |
| `BRACHYURA_PROXY_CHECK_INTERVAL` | `300` | 代理检测间隔（秒）|
| `BRACHYURA_PROXY_MAX_FAIL` | `5` | 代理最大失败次数 |
| `BRACHYURA_ENABLE_AI` | `true` | 是否启用 AI 功能 |
| `BRACHYURA_AI_API_KEY` | - | AI 服务 API 密钥 |
| `BRACHYURA_AI_BASE_URL` | - | AI 服务基础 URL |

## 🔐 安全说明

1. **生产环境部署**：
   - 修改默认的 `SECRET_KEY`
   - 使用强密码的数据库账号
   - 修改默认管理员密码
   - 启用 HTTPS

2. **代理安全**：
   - iframe 代理仅允许公网 IP
   - 禁止访问内网地址
   - 设置超时和重定向限制

## 📡 API 接口

### 认证相关
- `POST /api/auth/register` - 用户注册
- `POST /api/auth/login` - 用户登录
- `GET /api/auth/me` - 获取当前用户信息

### 爬虫管理
- `GET /api/spiders` - 获取爬虫列表
- `POST /api/spiders` - 创建爬虫
- `GET /api/spiders/{id}` - 获取爬虫详情
- `PUT /api/spiders/{id}` - 更新爬虫
- `DELETE /api/spiders/{id}` - 删除爬虫

### AI 相关
- `POST /api/ai/analyze` - 分析目标页面
- `POST /api/ai/generate` - 生成爬虫代码（SSE）
- `POST /api/ai/test` - 测试爬虫代码
- `POST /api/ai/save` - 保存 AI 生成的爬虫

更多 API 详情请访问：http://localhost:8000/docs

## 🤝 贡献指南

欢迎贡献代码、报告问题或提出建议！

1. Fork 本仓库
2. 创建特性分支 (`git checkout -b feature/AmazingFeature`)
3. 提交更改 (`git commit -m 'Add some AmazingFeature'`)
4. 推送到分支 (`git push origin feature/AmazingFeature`)
5. 开启 Pull Request

## 📄 许可证

本项目采用 MIT 许可证 - 查看 [LICENSE](LICENSE) 文件了解详情

## 🙏 致谢

- [FastAPI](https://fastapi.tiangolo.com/) - 现代化的 Python Web 框架
- [Vue.js](https://vuejs.org/) - 渐进式 JavaScript 框架
- [Element Plus](https://element-plus.org/) - 优秀的 Vue 3 UI 组件库
- [Playwright](https://playwright.dev/) - 现代化的浏览器自动化工具
- [SQLAlchemy](https://www.sqlalchemy.org/) - Python SQL 工具包和 ORM

---

**Made with ❤️ by Brachyura Team**
