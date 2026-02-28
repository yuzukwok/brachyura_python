# Brachyura Python

基于 FastAPI + PostgreSQL 的单机爬虫管理平台。

## 技术栈

- **后端**: Python 3.13 + FastAPI + SQLAlchemy 2.0 (asyncpg) + APScheduler
- **数据库**: PostgreSQL（`brachyura` 数据库，用户 `yuzu`，无密码）
- **前端**: Vue 3 + Vite + Element Plus + Pinia + ECharts
- **headless 爬虫**: Playwright Chromium
- **认证**: JWT (HS256) + bcrypt

## 快速启动

### 后端

```bash
cd /Users/yuzu/Downloads/crab/brachyura

# 激活虚拟环境并启动
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

首次启动会自动创建管理员账号：`admin` / `admin`

- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/api/health

### 前端

```bash
cd /Users/yuzu/Downloads/crab/brachyura/frontend
npm run dev
```

前端地址：http://localhost:3000

### 数据库迁移（首次或更改模型后）

```bash
cd /Users/yuzu/Downloads/crab/brachyura
alembic upgrade head
```

## 爬虫开发

### 普通 Python 爬虫

```python
from app.sdk.brachyura_sdk import save_item, get_proxy

# 保存结果（通过 ##BRACHYURA_RESULT## 前缀传递）
save_item({"title": "test", "url": "https://example.com"})

# 获取代理
proxy_url = get_proxy()  # 返回 e.g. "http://user:pass@host:port"
```

在爬虫配置中：
- **命令**: `python spider.py`
- **类型**: `script`

### Headless 爬虫（Playwright）

```python
from playwright.sync_api import sync_playwright
from app.sdk.brachyura_sdk import save_item, get_proxy

with sync_playwright() as p:
    proxy_url = get_proxy()
    proxy = {"server": proxy_url} if proxy_url else None
    browser = p.chromium.launch(headless=True, proxy=proxy)
    page = browser.new_page()
    page.goto("https://example.com")
    save_item({"title": page.title()})
    browser.close()
```

在爬虫配置中：
- **命令**: `python spider.py`
- **类型**: `headless`

## 代理 IP 池

### 批量导入代理

POST `/api/proxies/import`，Body 格式（每行一个）：

```
http://host:port
https://user:pass@host:port
socks5://host:port
```

或通过前端「代理」页面批量导入。

系统每 300 秒自动检测代理可用性，失败 5 次自动封禁。

## 目录结构

```
brachyura/
├── app/
│   ├── api/          # FastAPI 路由（auth, users, spiders, tasks, ...）
│   ├── core/         # 核心逻辑（进程管理, 代理池, runner, security）
│   ├── models/       # SQLAlchemy ORM 模型
│   ├── schemas/      # Pydantic 请求/响应模型
│   ├── services/     # 任务服务, 调度服务
│   ├── sdk/          # 爬虫 SDK（save_item, get_proxy）
│   ├── config.py     # 配置（env 变量 BRACHYURA_* 前缀）
│   ├── database.py   # 数据库引擎和 session
│   └── main.py       # FastAPI 应用入口
├── alembic/          # 数据库迁移
├── frontend/         # Vue 3 前端
│   └── src/
│       ├── views/    # 页面组件
│       ├── api/      # API 调用封装
│       ├── stores/   # Pinia 状态管理
│       └── router/   # Vue Router
├── workspace/        # 爬虫文件存储目录（按 spider_id 分目录）
├── requirements.txt
└── alembic.ini
```

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `BRACHYURA_DB_URL` | `postgresql+asyncpg://yuzu@localhost/brachyura` | 数据库连接 |
| `BRACHYURA_SECRET_KEY` | `brachyura-secret-key-change-in-production` | JWT 密钥 |
| `BRACHYURA_MAX_RUNNERS` | `8` | 最大并发爬虫数 |
| `BRACHYURA_WORKSPACE_DIR` | `./workspace` | 爬虫文件目录 |
| `BRACHYURA_PROXY_CHECK_INTERVAL` | `300` | 代理检测间隔（秒）|
| `BRACHYURA_PROXY_MAX_FAIL` | `5` | 代理最大失败次数 |

## WebSocket 实时日志

任务运行时可通过 WebSocket 获取实时日志：

```
ws://localhost:8000/api/tasks/{task_id}/logs/ws
```

前端 TaskDetail 页面已集成。
