<template>
  <div>
    <div class="page-header">
      <h2>AI 爬虫向导</h2>
    </div>

    <!-- ── 步骤条 ── -->
    <el-steps :active="currentStep" finish-status="success" align-center style="margin-bottom:24px">
      <el-step title="输入网址" description="填写目标页面 URL" />
      <el-step title="标记元素" description="在页面上标记要采集的内容" />
      <el-step title="采集需求" description="定义采集要求和范围" />
      <el-step title="生成代码" description="AI 生成并测试爬虫" />
    </el-steps>

    <!-- ════════ Step 0: 输入网址 ════════ -->
    <div v-show="currentStep === 0">
      <el-card shadow="never">
        <template #header><span>目标网址</span></template>
        <el-form label-width="100px">
          <el-form-item label="页面 URL">
            <el-input v-model="targetUrl" placeholder="https://example.com/list" clearable size="large">
              <template #append>
                <el-button type="primary" :loading="analyzing" @click="handleAnalyze" :disabled="!targetUrl">
                  {{ analyzing ? '分析中...' : '分析页面' }}
                </el-button>
              </template>
            </el-input>
          </el-form-item>
        </el-form>
        <el-alert v-if="analyzeError" :title="analyzeError" type="error" show-icon :closable="false"
          style="margin-top:12px" />
      </el-card>
    </div>

    <!-- ════════ Step 1: 标记元素 ════════ -->
    <div v-show="currentStep === 1">
      <el-row :gutter="16">
        <!-- 左侧：页面预览 -->
        <el-col :span="16">
          <el-card shadow="never" class="preview-card">
            <template #header>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span>
                  页面预览 — {{ pageTitle || targetUrl }}
                  <el-tag v-if="isDynamic" type="warning" size="small" style="margin-left:8px">动态页面</el-tag>
                  <el-tag v-else type="success" size="small" style="margin-left:8px">静态页面</el-tag>
                </span>
                <el-button-group>
                  <el-button size="small" :type="markMode === 'field' ? 'primary' : 'default'"
                    @click="markMode = 'field'">标记字段</el-button>
                  <el-button size="small" :type="markMode === 'pagination' ? 'warning' : 'default'"
                    @click="markMode = 'pagination'">标记翻页</el-button>
                  <el-button size="small" :type="markMode === 'detail_link' ? 'success' : 'default'"
                    @click="markMode = 'detail_link'">标记详情链接</el-button>
                </el-button-group>
              </div>
            </template>
            <div class="preview-container" ref="previewContainer">
              <div class="preview-frame" ref="previewFrame" v-html="sanitizedHtml" @mouseover="handleHover"
                @mouseout="handleHoverOut" @click.prevent="handleElementClick"></div>
            </div>
            <div class="preview-status-bar">
              <span v-if="hoveredSelector" class="hovered-info">
                悬停: <code>{{ hoveredSelector }}</code>
              </span>
              <span v-else class="hovered-info hint-text">鼠标移到页面元素上进行标记</span>
            </div>
          </el-card>
        </el-col>

        <!-- 右侧：标记列表 + 页面分析 -->
        <el-col :span="8">
          <!-- 动态检测信息 -->
          <el-card shadow="never" style="margin-bottom:16px">
            <template #header><span>页面分析</span></template>
            <el-alert :type="isDynamic ? 'warning' : 'success'" :closable="false" style="margin-bottom:12px">
              <template #title>
                {{ isDynamic ? '⚡ 动态加载页面 — 建议使用无头浏览器' : '📄 静态页面 — 可使用 requests 直接抓取' }}
              </template>
            </el-alert>
            <div v-if="pageHints.length" class="hints-list">
              <div v-for="(hint, i) in pageHints.slice(0, 8)" :key="i" class="hint-item">
                <el-text size="small" type="info">{{ hint }}</el-text>
              </div>
            </div>
            <div v-if="autoSelectors && Object.keys(autoSelectors).length" style="margin-top:12px">
              <el-text size="small" tag="b">自动检测到的选择器：</el-text>
              <div v-for="(sel, key) in autoSelectors" :key="key" class="auto-selector-item">
                <el-tag size="small" type="info">{{ selectorLabels[key] || key }}</el-tag>
                <code>{{ sel }}</code>
                <el-button size="small" text type="primary" @click="addAutoSelector(key as string, sel)">+ 添加</el-button>
              </div>
            </div>
          </el-card>

          <!-- 已标记元素 -->
          <el-card shadow="never">
            <template #header>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span>已标记元素 ({{ marks.length }})</span>
                <el-button size="small" text type="danger" @click="marks = []" v-if="marks.length">清空</el-button>
              </div>
            </template>
            <el-empty v-if="!marks.length" description="点击页面元素添加标记" :image-size="60" />
            <div v-else class="marks-list">
              <div v-for="(mark, i) in marks" :key="i" class="mark-item"
                :class="{ 'mark-field': mark.role === 'field', 'mark-pagination': mark.role === 'pagination', 'mark-detail': mark.role === 'detail_link' }">
                <div class="mark-header">
                  <el-tag :type="roleTagType(mark.role)" size="small">
                    {{ roleLabel(mark.role) }}
                  </el-tag>
                  <el-input v-model="mark.label" size="small" placeholder="字段名" style="width:100px;margin:0 8px" />
                  <el-button size="small" text type="danger" @click="marks.splice(i, 1)">删除</el-button>
                </div>
                <div class="mark-detail-info">
                  <code>{{ mark.selector }}</code>
                  <el-text v-if="mark.sample_text" size="small" type="info" truncated style="max-width:200px">
                    {{ mark.sample_text }}
                  </el-text>
                </div>
              </div>
            </div>
          </el-card>

          <div style="margin-top:16px;display:flex;gap:8px">
            <el-button @click="currentStep = 0">上一步</el-button>
            <el-button type="primary" @click="currentStep = 2" :disabled="!marks.length">
              下一步
            </el-button>
          </div>
        </el-col>
      </el-row>
    </div>

    <!-- ════════ Step 2: 采集需求 ════════ -->
    <div v-show="currentStep === 2">
      <el-row :gutter="16">
        <el-col :span="12">
          <el-card shadow="never">
            <template #header><span>采集需求</span></template>
            <el-form label-width="100px">
              <el-form-item label="爬虫类型">
                <el-radio-group v-model="spiderType">
                  <el-radio value="script">普通脚本</el-radio>
                  <el-radio value="scrapy">Scrapy</el-radio>
                </el-radio-group>
              </el-form-item>
              <el-form-item label="采集需求">
                <el-input v-model="requirement" type="textarea" :rows="5"
                  placeholder="描述你想采集的内容和规则，例如：&#10;采集所有列表项的标题、链接、描述，支持翻页到第5页" />
              </el-form-item>
              <el-form-item v-if="isDynamic" label="渲染方式">
                <el-alert type="info" :closable="false" style="width:100%">
                  <template #title>
                    该页面需要浏览器渲染。AI 将自动使用 Playwright 无头浏览器方案。
                  </template>
                </el-alert>
              </el-form-item>
            </el-form>
          </el-card>
        </el-col>
        <el-col :span="12">
          <el-card shadow="never">
            <template #header><span>标记摘要</span></template>
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="目标网址">
                <el-link :href="targetUrl" target="_blank" type="primary">{{ targetUrl }}</el-link>
              </el-descriptions-item>
              <el-descriptions-item label="页面类型">
                <el-tag :type="isDynamic ? 'warning' : 'success'" size="small">
                  {{ isDynamic ? '动态加载' : '静态页面' }}
                </el-tag>
              </el-descriptions-item>
              <el-descriptions-item label="数据字段">
                {{ marks.filter(m => m.role === 'field').map(m => m.label || m.selector).join(', ') || '无' }}
              </el-descriptions-item>
              <el-descriptions-item label="翻页元素">
                {{ marks.filter(m => m.role === 'pagination').map(m => m.selector).join(', ') || '无' }}
              </el-descriptions-item>
              <el-descriptions-item label="详情链接">
                {{ marks.filter(m => m.role === 'detail_link').map(m => m.selector).join(', ') || '无' }}
              </el-descriptions-item>
            </el-descriptions>
          </el-card>
          <div style="margin-top:16px;display:flex;gap:8px">
            <el-button @click="currentStep = 1">上一步</el-button>
            <el-button type="primary" @click="handleGenerate" :disabled="!requirement">
              <el-icon><MagicStick /></el-icon>
              开始生成
            </el-button>
          </div>
        </el-col>
      </el-row>
    </div>

    <!-- ════════ Step 3: 生成代码 ════════ -->
    <div v-show="currentStep === 3">
      <el-row :gutter="16">
        <!-- 左侧：Agent 过程 -->
        <el-col :span="10">
          <el-card shadow="never" class="agent-process">
            <template #header>
              <span>🤖 Agent 工作过程</span>
            </template>
            <div class="agent-timeline" ref="timelineRef">
              <div v-for="(step, i) in agentSteps" :key="i" class="agent-step" :class="step.type">
                <div v-if="step.type === 'status'" class="step-status">
                  <el-icon class="spin" v-if="generating && i === agentSteps.length - 1"><Loading /></el-icon>
                  <span>{{ step.message }}</span>
                </div>
                <div v-else-if="step.type === 'tool_call'" class="step-tool-call">
                  <div class="tool-header">
                    <el-tag size="small" type="warning">🔧 {{ toolDisplayName(step.name) }}</el-tag>
                    <el-button size="small" text @click="step.expanded = !step.expanded">
                      {{ step.expanded ? '收起' : '展开' }}
                    </el-button>
                  </div>
                  <div v-if="step.expanded" class="tool-args">
                    <div v-if="step.name === 'fetch_url'" class="tool-arg-line">
                      <span class="arg-label">URL:</span>
                      <code>{{ step.arguments?.url }}</code>
                    </div>
                    <div v-else-if="step.name === 'test_selector'" class="tool-arg-line">
                      <span class="arg-label">选择器:</span>
                      <code>{{ step.arguments?.selector }}</code>
                    </div>
                    <div v-else-if="step.name === 'analyze_html'" class="tool-arg-line">
                      <span class="arg-label">关注点:</span>
                      <span>{{ step.arguments?.focus || '全局分析' }}</span>
                    </div>
                    <div v-else>
                      <pre class="tool-json">{{ JSON.stringify(step.arguments, null, 2) }}</pre>
                    </div>
                  </div>
                </div>
                <div v-else-if="step.type === 'tool_result'" class="step-tool-result">
                  <div class="tool-header">
                    <el-tag size="small" type="success">✅ {{ toolDisplayName(step.name) }} 完成</el-tag>
                    <el-button size="small" text @click="step.expanded = !step.expanded">
                      {{ step.expanded ? '收起' : '展开' }}
                    </el-button>
                  </div>
                  <div v-if="step.expanded" class="tool-result-content">
                    <pre>{{ step.result }}</pre>
                  </div>
                </div>
                <div v-else-if="step.type === 'text'" class="step-text">
                  <span v-html="renderText(step.content)"></span>
                </div>
                <div v-else-if="step.type === 'error'" class="step-error">
                  <el-alert :title="step.message" type="error" :closable="false" />
                </div>
              </div>
            </div>
          </el-card>

          <!-- 测试结果 -->
          <el-card v-if="testResult" shadow="never" style="margin-top:16px">
            <template #header>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span>
                  测试结果
                  <el-tag :type="testResult.success ? 'success' : 'danger'" size="small" style="margin-left:8px">
                    {{ testResult.success ? '成功' : '失败' }}
                  </el-tag>
                </span>
                <el-badge :value="testResult.items?.length || 0" type="primary">
                  <span style="font-size:13px;color:#909399">采集条数</span>
                </el-badge>
              </div>
            </template>
            <div v-if="testResult.output" class="test-output"><pre>{{ testResult.output }}</pre></div>
            <div v-if="testResult.items?.length">
              <el-divider content-position="left">数据预览</el-divider>
              <el-table :data="testResult.items.slice(0, 10)" border stripe max-height="300" size="small">
                <el-table-column v-for="key in itemKeys" :key="key" :prop="key" :label="key" min-width="120"
                  show-overflow-tooltip />
              </el-table>
            </div>
          </el-card>
        </el-col>

        <!-- 右侧：代码编辑器 -->
        <el-col :span="14">
          <el-card shadow="never" style="height:100%">
            <template #header>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span>
                  <el-icon><EditPen /></el-icon>
                  生成代码
                  <el-tag size="small" type="info" style="margin-left:8px">Python</el-tag>
                </span>
                <div style="display:flex;gap:8px">
                  <el-button @click="currentStep = 2">返回修改</el-button>
                  <el-button :loading="testing" @click="handleTest" :disabled="!generatedCode">
                    <el-icon v-if="!testing"><VideoPlay /></el-icon>
                    {{ testing ? '运行中...' : '测试运行' }}
                  </el-button>
                  <el-button type="success" @click="showSaveDialog = true" :disabled="!generatedCode">
                    <el-icon><FolderAdd /></el-icon>
                    保存为爬虫
                  </el-button>
                </div>
              </div>
            </template>
            <div v-if="generatedCode" style="height:560px;overflow:auto">
              <Codemirror v-model="generatedCode" :extensions="editorExtensions"
                :style="{ height: '100%', fontSize: '13px' }" />
            </div>
            <el-empty v-else :description="generating ? 'Agent 正在生成代码...' : '等待 AI 生成'" :image-size="120"
              style="height:560px;display:flex;align-items:center;justify-content:center" />
          </el-card>
        </el-col>
      </el-row>
    </div>

    <!-- ── 保存对话框 ── -->
    <el-dialog v-model="showSaveDialog" title="保存为爬虫" width="460px">
      <el-form :model="saveForm" label-width="80px">
        <el-form-item label="爬虫名称">
          <el-input v-model="saveForm.name" placeholder="给爬虫起个名字" />
        </el-form-item>
        <el-form-item label="所属项目">
          <el-select v-model="saveForm.project_id" placeholder="可选" clearable style="width:100%">
            <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="p.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="saveForm.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showSaveDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave" :disabled="!saveForm.name">保存</el-button>
      </template>
    </el-dialog>

    <!-- ── 标记命名对话框 ── -->
    <el-dialog v-model="showMarkDialog" title="标记元素" width="400px" @close="pendingMark = null">
      <el-form v-if="pendingMark" label-width="80px">
        <el-form-item label="元素类型">
          <el-radio-group v-model="pendingMark.role">
            <el-radio value="field">数据字段</el-radio>
            <el-radio value="pagination">翻页元素</el-radio>
            <el-radio value="detail_link">详情链接</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item label="字段名称">
          <el-input v-model="pendingMark.label" placeholder="例如: title, price, author" />
        </el-form-item>
        <el-form-item label="选择器">
          <code style="font-size:13px;color:#e6518a">{{ pendingMark.selector }}</code>
        </el-form-item>
        <el-form-item label="示例文本">
          <el-text size="small" type="info" truncated>{{ pendingMark.sample_text }}</el-text>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showMarkDialog = false">取消</el-button>
        <el-button type="primary" @click="confirmMark" :disabled="!pendingMark?.label">确认标记</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { MagicStick, VideoPlay, FolderAdd, EditPen, Loading } from '@element-plus/icons-vue'
import { Codemirror } from 'vue-codemirror'
import { python } from '@codemirror/lang-python'
import { oneDark } from '@codemirror/theme-one-dark'
import { aiAnalyze, aiTest, aiSave, getProjects } from '@/api'

const router = useRouter()

// ── Wizard state ──
const currentStep = ref(0)
const targetUrl = ref('')
const analyzing = ref(false)
const analyzeError = ref('')
const pageTitle = ref('')
const pageHtml = ref('')
const isDynamic = ref(false)
const pageHints = ref<string[]>([])
const autoSelectors = ref<Record<string, string>>({})

// ── Mark state ──
const markMode = ref<'field' | 'pagination' | 'detail_link'>('field')
interface ElementMark {
  label: string
  selector: string
  sample_text: string
  role: 'field' | 'pagination' | 'detail_link'
}
const marks = ref<ElementMark[]>([])
const hoveredSelector = ref('')
const showMarkDialog = ref(false)
const pendingMark = ref<ElementMark | null>(null)
const previewFrame = ref<HTMLElement | null>(null)
const previewContainer = ref<HTMLElement | null>(null)

// ── Generate state ──
const spiderType = ref('script')
const requirement = ref('')
const generating = ref(false)
const generatedCode = ref('')
const testing = ref(false)
const saving = ref(false)
const testResult = ref<any>(null)
const projects = ref<any[]>([])
const showSaveDialog = ref(false)
const saveForm = ref({ name: '', project_id: null as number | null, description: '' })
const timelineRef = ref<HTMLElement | null>(null)

interface AgentStep {
  type: 'status' | 'tool_call' | 'tool_result' | 'text' | 'error'
  message?: string
  name?: string
  arguments?: any
  result?: string
  content?: string
  expanded?: boolean
}
const agentSteps = ref<AgentStep[]>([])

const editorExtensions = [oneDark, python()]
const selectorLabels: Record<string, string> = {
  list_container: '列表容器',
  list_item: '列表项',
  pagination: '分页',
}

const itemKeys = computed(() => {
  if (!testResult.value?.items?.length) return []
  return Object.keys(testResult.value.items[0])
})

const TOOL_NAMES: Record<string, string> = {
  fetch_url: '抓取网页',
  analyze_html: '分析结构',
  test_selector: '测试选择器',
}

// ── Sanitize HTML for preview (remove scripts, on-handlers, forms) ──
const sanitizedHtml = computed(() => {
  let html = pageHtml.value
  if (!html) return ''
  // Remove script tags
  html = html.replace(/<script[\s\S]*?<\/script>/gi, '')
  // Remove event handlers
  html = html.replace(/\s+on\w+="[^"]*"/gi, '')
  html = html.replace(/\s+on\w+='[^']*'/gi, '')
  // Remove forms action (prevent submission)
  html = html.replace(/<form/gi, '<form onsubmit="return false"')
  // Remove iframes
  html = html.replace(/<iframe[\s\S]*?<\/iframe>/gi, '')
  html = html.replace(/<iframe[^>]*\/>/gi, '')
  // Remove link stylesheet to avoid conflicts, keep inline styles
  html = html.replace(/<link[^>]*rel=["']stylesheet["'][^>]*>/gi, '')
  // Remove base tags
  html = html.replace(/<base[^>]*>/gi, '')
  return html
})

function toolDisplayName(name: string) {
  return TOOL_NAMES[name] || name
}

function roleLabel(role: string) {
  return { field: '字段', pagination: '翻页', detail_link: '详情链接' }[role] || role
}

function roleTagType(role: string) {
  return ({ field: 'primary', pagination: 'warning', detail_link: 'success' } as Record<string, string>)[role] || 'info'
}

function renderText(text: string) {
  return text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br/>')
}

function scrollTimeline() {
  nextTick(() => {
    if (timelineRef.value) {
      timelineRef.value.scrollTop = timelineRef.value.scrollHeight
    }
  })
}

// ── Build CSS selector for element ──
function buildSelector(el: HTMLElement): string {
  if (el.id) return `#${el.id}`
  const classes = Array.from(el.classList).filter(c => !c.startsWith('__brachyura'))
  if (classes.length) {
    const sel = `${el.tagName.toLowerCase()}.${classes.join('.')}`
    const container = previewFrame.value
    if (container && container.querySelectorAll(sel).length === 1) {
      return sel
    }
  }
  const parts: string[] = []
  let current: HTMLElement | null = el
  let depth = 0
  while (current && current !== previewFrame.value && depth < 4) {
    let part = current.tagName.toLowerCase()
    if (current.id) {
      part = `#${current.id}`
      parts.unshift(part)
      break
    }
    const cls = Array.from(current.classList).filter(c => !c.startsWith('__brachyura'))
    if (cls.length) {
      part += `.${cls.join('.')}`
    }
    parts.unshift(part)
    current = current.parentElement
    depth++
  }
  return parts.join(' > ')
}

// ── Hover/click handlers for element marking ──
let lastHovered: HTMLElement | null = null

function handleHover(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (!target || target === previewFrame.value) return
  if (lastHovered) lastHovered.style.outline = ''
  target.style.outline = '2px solid #409eff'
  target.style.outlineOffset = '-1px'
  lastHovered = target
  hoveredSelector.value = buildSelector(target)
}

function handleHoverOut(e: MouseEvent) {
  const target = e.target as HTMLElement
  if (target && target !== previewFrame.value) {
    target.style.outline = ''
  }
}

function handleElementClick(e: MouseEvent) {
  e.preventDefault()
  e.stopPropagation()
  const target = e.target as HTMLElement
  if (!target || target === previewFrame.value) return

  const selector = buildSelector(target)
  const sampleText = target.textContent?.trim().slice(0, 100) || ''

  pendingMark.value = {
    label: '',
    selector,
    sample_text: sampleText,
    role: markMode.value,
  }
  showMarkDialog.value = true
}

function confirmMark() {
  if (pendingMark.value && pendingMark.value.label) {
    marks.value.push({ ...pendingMark.value })
    showMarkDialog.value = false
    pendingMark.value = null
    ElMessage.success('元素已标记')
  }
}

function addAutoSelector(key: string, sel: string) {
  const role = key === 'pagination' ? 'pagination' : 'field'
  const label = selectorLabels[key] || key
  pendingMark.value = {
    label,
    selector: sel,
    sample_text: '',
    role: role as any,
  }
  showMarkDialog.value = true
}

// ── Step 0: Analyze page ──
async function handleAnalyze() {
  analyzing.value = true
  analyzeError.value = ''
  try {
    const res = await aiAnalyze({ target_url: targetUrl.value })
    const data = res.data
    pageHtml.value = data.html
    pageTitle.value = data.title
    isDynamic.value = data.is_dynamic
    pageHints.value = data.hints || []
    autoSelectors.value = data.selectors || {}
    currentStep.value = 1
  } catch (e: any) {
    analyzeError.value = e.response?.data?.detail || '页面分析失败，请检查 URL 是否正确'
  } finally {
    analyzing.value = false
  }
}

// ── Step 3: Generate ──
async function handleGenerate() {
  currentStep.value = 3
  generating.value = true
  testResult.value = null
  generatedCode.value = ''
  agentSteps.value = []

  let currentTextStep: AgentStep | null = null
  const token = localStorage.getItem('token')

  try {
    const resp = await fetch('/api/ai/generate', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify({
        target_url: targetUrl.value,
        requirement: requirement.value,
        spider_type: spiderType.value,
        marks: marks.value,
        is_dynamic: isDynamic.value,
      }),
    })

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }))
      ElMessage.error(err.detail || 'AI 生成失败')
      generating.value = false
      return
    }

    const reader = resp.body!.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      let eventType = ''
      for (const line of lines) {
        if (line.startsWith('event: ')) {
          eventType = line.slice(7).trim()
        } else if (line.startsWith('data: ') && eventType) {
          try {
            const data = JSON.parse(line.slice(6))
            handleSSEEvent(eventType, data)
          } catch { /* skip malformed */ }
          eventType = ''
        }
      }
    }

    if (generatedCode.value) {
      ElMessage.success('代码生成完成')
    }
  } catch (e: any) {
    ElMessage.error('连接失败: ' + (e.message || ''))
  } finally {
    generating.value = false
  }

  function handleSSEEvent(event: string, data: any) {
    switch (event) {
      case 'status':
        currentTextStep = null
        agentSteps.value.push({ type: 'status', message: data.message })
        scrollTimeline()
        break
      case 'tool_call':
        currentTextStep = null
        agentSteps.value.push({ type: 'tool_call', name: data.name, arguments: data.arguments, expanded: true })
        scrollTimeline()
        break
      case 'tool_result':
        currentTextStep = null
        agentSteps.value.push({ type: 'tool_result', name: data.name, result: data.result, expanded: false })
        scrollTimeline()
        break
      case 'text':
        if (!currentTextStep) {
          currentTextStep = { type: 'text', content: '' }
          agentSteps.value.push(currentTextStep)
        }
        currentTextStep.content += data.content
        scrollTimeline()
        break
      case 'final_code':
        currentTextStep = null
        generatedCode.value = data.code
        if (data.explanation) {
          agentSteps.value.push({ type: 'status', message: '✅ ' + data.explanation })
        }
        scrollTimeline()
        break
      case 'error':
        currentTextStep = null
        agentSteps.value.push({ type: 'error', message: data.message })
        scrollTimeline()
        break
      case 'done':
        break
    }
  }
}

async function handleTest() {
  testing.value = true
  testResult.value = null
  try {
    const res = await aiTest({ code: generatedCode.value, target_url: targetUrl.value })
    testResult.value = res.data
    if (res.data.success) {
      ElMessage.success(`测试成功，采集到 ${res.data.items?.length || 0} 条数据`)
    } else {
      ElMessage.warning('测试运行失败，请查看输出')
    }
  } catch {
    ElMessage.error('测试请求失败')
  } finally {
    testing.value = false
  }
}

async function handleSave() {
  saving.value = true
  try {
    const res = await aiSave({
      name: saveForm.value.name,
      code: generatedCode.value,
      project_id: saveForm.value.project_id || undefined,
      description: saveForm.value.description || `AI 生成 - ${targetUrl.value}`,
    })
    ElMessage.success('爬虫已保存')
    showSaveDialog.value = false
    router.push(`/spiders/${res.data.id}`)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    const res = await getProjects({ size: 200 })
    projects.value = res.data.data
  } catch { /* ignore */ }
})
</script>

<style scoped lang="scss">
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}

/* ── Preview ── */
.preview-card {
  :deep(.el-card__body) {
    padding: 0;
  }
}

.preview-container {
  height: 520px;
  overflow: auto;
  background: #fff;
  border: 1px solid #e4e7ed;
  position: relative;
}

.preview-frame {
  all: initial;
  display: block;
  padding: 8px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  font-size: 14px;
  line-height: 1.5;
  color: #333;

  :deep(*) {
    cursor: crosshair !important;
  }

  :deep(a) {
    pointer-events: none;
  }
}

.preview-status-bar {
  padding: 6px 12px;
  background: #fafafa;
  border-top: 1px solid #e4e7ed;
  font-size: 12px;

  code {
    background: #f0f2f5;
    padding: 1px 6px;
    border-radius: 3px;
    font-size: 12px;
    color: #e6518a;
    font-family: 'Menlo', monospace;
  }

  .hint-text {
    color: #c0c4cc;
  }
}

/* ── Hints ── */
.hints-list {
  max-height: 150px;
  overflow-y: auto;
}

.hint-item {
  padding: 2px 0;
  border-bottom: 1px dashed #f0f0f0;
  &:last-child { border-bottom: none; }
}

.auto-selector-item {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;
  code {
    font-size: 12px;
    color: #e6518a;
    font-family: 'Menlo', monospace;
  }
}

/* ── Marks list ── */
.marks-list {
  max-height: 400px;
  overflow-y: auto;
}

.mark-item {
  padding: 8px;
  margin-bottom: 8px;
  border-radius: 4px;
  border-left: 3px solid #dcdfe6;

  &.mark-field { border-left-color: #409eff; background: #f0f7ff; }
  &.mark-pagination { border-left-color: #e6a23c; background: #fff8ec; }
  &.mark-detail { border-left-color: #67c23a; background: #f0f9eb; }
}

.mark-header {
  display: flex;
  align-items: center;
}

.mark-detail-info {
  margin-top: 4px;
  font-size: 12px;
  display: flex;
  flex-direction: column;
  gap: 2px;

  code {
    color: #e6518a;
    font-family: 'Menlo', monospace;
  }
}

/* ── Agent Timeline ── */
.agent-timeline {
  max-height: 500px;
  overflow-y: auto;
  padding-right: 4px;
}

.agent-step {
  margin-bottom: 12px;
  padding-left: 12px;
  border-left: 2px solid #e4e7ed;

  &.status { border-left-color: #409eff; }
  &.tool_call { border-left-color: #e6a23c; }
  &.tool_result { border-left-color: #67c23a; }
  &.text { border-left-color: #909399; }
  &.error { border-left-color: #f56c6c; }
}

.step-status {
  font-size: 13px;
  color: #409eff;
  display: flex;
  align-items: center;
  gap: 6px;
}

.step-text {
  font-size: 13px;
  color: #606266;
  line-height: 1.6;
  :deep(code) {
    background: #f0f2f5;
    padding: 1px 4px;
    border-radius: 3px;
    font-size: 12px;
    color: #e6518a;
  }
}

.tool-header {
  display: flex;
  align-items: center;
  gap: 8px;
}

.tool-args {
  margin-top: 6px;
  padding: 8px;
  background: #fdf6ec;
  border-radius: 4px;
  font-size: 12px;
}

.tool-arg-line {
  display: flex;
  align-items: center;
  gap: 6px;
  .arg-label {
    color: #909399;
    flex-shrink: 0;
  }
  code {
    background: #fff;
    padding: 2px 6px;
    border-radius: 3px;
    font-family: 'Menlo', monospace;
    font-size: 12px;
    word-break: break-all;
  }
}

.tool-json {
  margin: 0;
  font-size: 12px;
  font-family: 'Menlo', monospace;
  white-space: pre-wrap;
  word-break: break-all;
}

.tool-result-content {
  margin-top: 6px;
  max-height: 200px;
  overflow-y: auto;
  background: #f0f9eb;
  border-radius: 4px;
  padding: 8px;
  pre {
    margin: 0;
    font-size: 11px;
    font-family: 'Menlo', monospace;
    white-space: pre-wrap;
    word-break: break-all;
    color: #606266;
  }
}

.step-error {
  margin: 4px 0;
}

.test-output {
  max-height: 200px;
  overflow-y: auto;
  background: #1e1e1e;
  color: #d4d4d4;
  padding: 12px;
  border-radius: 4px;
  font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
  font-size: 12px;
  line-height: 1.5;
  pre { margin: 0; white-space: pre-wrap; word-break: break-all; }
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
