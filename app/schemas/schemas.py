from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


# ── Auth ──
class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    token: str
    username: str
    role: str


# ── User ──
class UserCreate(BaseModel):
    username: str
    password: str
    email: str | None = None
    role: str = "normal"


class UserUpdate(BaseModel):
    email: str | None = None
    role: str | None = None
    password: str | None = None


class UserOut(BaseModel):
    id: int
    username: str
    email: str | None
    role: str
    created_at: datetime | None
    model_config = {"from_attributes": True}


# ── Project ──
class ProjectCreate(BaseModel):
    name: str
    description: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None


class ProjectOut(BaseModel):
    id: int
    name: str
    description: str | None
    created_at: datetime | None
    model_config = {"from_attributes": True}


# ── Spider ──
class ETLConfigSchema(BaseModel):
    enabled: bool = False
    dsn: str = ""
    target_table: str = ""
    unique_keys: list[str] = []
    column_mapping: dict[str, str] | None = None


class SpiderCreate(BaseModel):
    name: str
    project_id: int | None = None
    cmd: str = "python main.py"
    param: str | None = None
    description: str | None = None
    etl_config: ETLConfigSchema | None = None
    use_proxy: bool = False
    account_id: int | None = None


class SpiderUpdate(BaseModel):
    name: str | None = None
    project_id: int | None = None
    cmd: str | None = None
    param: str | None = None
    description: str | None = None
    etl_config: ETLConfigSchema | None = None
    use_proxy: bool | None = None
    account_id: int | None = None


class SpiderOut(BaseModel):
    id: int
    name: str
    project_id: int | None
    cmd: str
    param: str | None
    description: str | None
    etl_config: ETLConfigSchema | None = None
    use_proxy: bool = False
    account_id: int | None = None
    created_at: datetime | None
    model_config = {"from_attributes": True}


# ── Task ──
class TaskCreate(BaseModel):
    spider_id: int
    cmd: str | None = None
    param: str | None = None
    priority: int = 0  # 0=normal, 1-10=elevated; higher runs sooner


class TaskOut(BaseModel):
    id: int
    spider_id: int
    status: str
    source: str
    priority: int = 0
    cmd: str | None
    param: str | None
    pid: int | None
    error: str | None
    created_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    model_config = {"from_attributes": True}


class TaskLogOut(BaseModel):
    id: int
    task_id: int
    content: str
    created_at: datetime | None
    model_config = {"from_attributes": True}


# ── Schedule ──
class ScheduleCreate(BaseModel):
    spider_id: int
    cron: str
    enabled: bool = True
    description: str | None = None


class ScheduleUpdate(BaseModel):
    cron: str | None = None
    enabled: bool | None = None
    description: str | None = None


class ScheduleOut(BaseModel):
    id: int
    spider_id: int
    cron: str
    enabled: bool
    description: str | None
    created_at: datetime | None
    model_config = {"from_attributes": True}


# ── Result ──
class ResultOut(BaseModel):
    id: int
    task_id: int
    spider_id: int
    data: dict
    created_at: datetime | None
    model_config = {"from_attributes": True}


# ── Proxy ──
class ProxyCreate(BaseModel):
    protocol: str = "http"
    host: str
    port: int
    username: str | None = None
    password: str | None = None


class ProxyUpdate(BaseModel):
    protocol: str | None = None
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None
    status: str | None = None


class ProxyOut(BaseModel):
    id: int
    protocol: str
    host: str
    port: int
    username: str | None
    status: str
    latency_ms: float | None
    fail_count: int
    success_count: int
    check_count: int = 0
    last_checked_at: datetime | None
    created_at: datetime | None
    source: str | None = None
    region: str | None = None
    https: bool = False
    model_config = {"from_attributes": True}

    @property
    def url(self) -> str:
        auth = f"{self.username}:***@" if self.username else ""
        return f"{self.protocol}://{auth}{self.host}:{self.port}"


class ProxyImport(BaseModel):
    proxies: list[str]  # e.g. ["http://1.2.3.4:8080", "socks5://user:pass@5.6.7.8:1080"]


# ── Account ──
class AccountCreate(BaseModel):
    name: str
    platform: str
    login_type: str = "cookie"
    cookie_str: str | None = None
    browser_state_path: str | None = None
    status: str = "active"
    notes: str | None = None


class AccountUpdate(BaseModel):
    name: str | None = None
    platform: str | None = None
    login_type: str | None = None
    cookie_str: str | None = None
    browser_state_path: str | None = None
    status: str | None = None
    notes: str | None = None


class AccountOut(BaseModel):
    id: int
    name: str
    platform: str
    login_type: str
    cookie_str: str | None = None
    browser_state_path: str | None = None
    status: str
    notes: str | None = None
    created_at: datetime | None
    updated_at: datetime | None
    model_config = {"from_attributes": True}


# ── Setting ──
class SettingOut(BaseModel):
    id: int
    key: str
    value: dict
    model_config = {"from_attributes": True}


class SettingUpdate(BaseModel):
    value: dict


# ── AI Spider ──
class AIAnalyzeRequest(BaseModel):
    target_url: str

class AIAnalyzeResponse(BaseModel):
    html: str
    raw_html: str = ""
    title: str
    is_dynamic: bool
    hints: list[str]
    selectors: dict

class ElementMark(BaseModel):
    label: str            # e.g. "title", "price", "next_page"
    selector: str         # CSS selector
    sample_text: str = ""
    role: str = "field"   # "field" | "pagination" | "detail_link"

class AIGenerateRequest(BaseModel):
    target_url: str
    requirement: str
    spider_type: str = "script"  # script | scrapy
    marks: list[ElementMark] = []
    is_dynamic: bool = False
    page_html: str = ""  # pre-loaded HTML from analyze step

class AIGenerateResponse(BaseModel):
    code: str
    explanation: str

class AITestRequest(BaseModel):
    code: str
    target_url: str

class AITestResponse(BaseModel):
    success: bool
    output: str
    items: list[dict] = []

class AISaveRequest(BaseModel):
    name: str
    code: str
    project_id: int | None = None
    description: str | None = None


class AIExtractField(BaseModel):
    name: str           # 字段键名，如 "title"
    description: str    # 描述要提取的内容，如 "文章标题"


class AIExtractRequest(BaseModel):
    target_url: str
    page_html: str
    fields: list[AIExtractField]
    instruction: str = ""  # 可选额外提取说明


# ── Stats ──
class StatsOverview(BaseModel):
    projects: int
    spiders: int
    tasks: int
    results: int
    active_proxies: int


class DailyTaskStats(BaseModel):
    date: str
    total: int
    finished: int
    error: int


# ── Pagination ──
class PaginatedResponse(BaseModel):
    total: int
    data: list


# ── File ──
class FileNode(BaseModel):
    name: str
    path: str
    is_dir: bool
    children: list[FileNode] | None = None


class FileContent(BaseModel):
    path: str
    content: str


class FileWrite(BaseModel):
    content: str
