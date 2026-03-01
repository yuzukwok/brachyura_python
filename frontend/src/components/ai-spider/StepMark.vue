<template>
  <el-row :gutter="16">
    <!-- 左侧：页面预览 -->
    <el-col :span="16">
      <el-card shadow="never" class="preview-card">
        <template #header>
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span>
              页面预览 — {{ currentPageTitle }}
              <el-tag v-if="isDynamic" type="warning" size="small" style="margin-left:8px">动态页面</el-tag>
              <el-tag v-else type="success" size="small" style="margin-left:8px">静态页面</el-tag>
            </span>
            <el-button-group>
              <el-button size="small" :type="interactionMode === 'select' ? 'primary' : 'default'"
                @click="setMode('select')">
                点击选择
              </el-button>
              <el-button size="small" :type="interactionMode === 'drag' ? 'primary' : 'default'"
                @click="setMode('drag')">
                框选元素
              </el-button>
            </el-button-group>
          </div>
        </template>

        <!-- 详情页导航面包屑 -->
        <div v-if="pageStack.length > 0" class="page-breadcrumb">
          <el-button size="small" text type="primary" @click="navigateBack" :loading="analyzeLoading">
            ← 返回列表页
          </el-button>
          <el-icon style="margin:0 4px;color:#c0c4cc"><ArrowRight /></el-icon>
          <span class="breadcrumb-current">{{ currentPageTitle }}</span>
        </div>
        <div v-else-if="analyzeLoading" class="page-breadcrumb">
          <el-icon class="is-loading"><Loading /></el-icon>
          <span style="margin-left:6px;font-size:12px;color:#909399">正在加载详情页…</span>
        </div>

        <!-- 标记模式快捷栏 -->
        <div class="mark-mode-bar">
          <span style="margin-right:8px;font-size:12px;color:#909399">标记为：</span>
          <el-radio-group v-model="markRole" size="small">
            <el-radio-button value="field">数据字段</el-radio-button>
            <el-radio-button value="pagination">翻页</el-radio-button>
            <el-radio-button value="detail_link">详情链接</el-radio-button>
          </el-radio-group>
        </div>

        <div class="preview-container">
          <iframe
            ref="iframeRef"
            class="preview-iframe"
            sandbox="allow-scripts"
            :srcdoc="iframeSrcdoc"
            @load="onIframeLoad"
          />
        </div>

        <!-- 状态栏 -->
        <div class="preview-status-bar">
          <span v-if="hoveredSelector" class="hovered-info">
            悬停: <code>{{ hoveredSelector }}</code>
          </span>
          <span v-else class="hovered-info hint-text">
            {{ interactionMode === 'drag' ? '拖拽框选页面区域' : '鼠标移到页面元素上进行标记' }}
          </span>
          <span v-if="editingSelector" style="margin-left:auto;display:flex;align-items:center;gap:6px">
            <el-input
              v-model="selectorInput"
              size="small"
              placeholder="输入 CSS 选择器"
              style="width:240px"
              @keyup.enter="querySelectorCount"
            />
            <el-button size="small" @click="querySelectorCount">查询</el-button>
            <el-tag v-if="selectorMatchCount >= 0" size="small">匹配 {{ selectorMatchCount }} 个</el-tag>
            <el-button size="small" type="primary" @click="applyEditedSelector" :disabled="selectorMatchCount <= 0">
              应用
            </el-button>
            <el-button size="small" text @click="editingSelector = false">取消</el-button>
          </span>
          <el-button v-else size="small" text style="margin-left:auto" @click="startEditSelector">
            手动编辑选择器
          </el-button>
        </div>
      </el-card>
    </el-col>

    <!-- 右侧：标记列表 + 分析 -->
    <el-col :span="8">
      <!-- 页面分析 -->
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
            <el-button size="small" text type="primary" @click="handleAutoSelector(key as string, sel)">
              + 添加
            </el-button>
          </div>
        </div>
      </el-card>

      <!-- 推荐相似元素 -->
      <el-card v-if="similarSuggestion" shadow="never" style="margin-bottom:16px" class="similar-card">
        <template #header><span>💡 发现相似元素</span></template>
        <div style="font-size:13px">
          <p>选择器 <code>{{ similarSuggestion.selector }}</code> 匹配到
            <el-tag size="small" type="warning">{{ similarSuggestion.count }}</el-tag> 个相似元素
          </p>
          <div style="margin-top:8px;display:flex;gap:8px">
            <el-button size="small" type="primary" @click="addSimilarMark">标记全部</el-button>
            <el-button size="small" @click="highlightSimilar">预览高亮</el-button>
            <el-button size="small" text @click="similarSuggestion = null">忽略</el-button>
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
            :class="{ 'mark-field': mark.role === 'field', 'mark-pagination': mark.role === 'pagination', 'mark-detail': mark.role === 'detail_link' }"
            @mouseenter="sendToIframe('highlight', { selector: mark.selector })"
            @mouseleave="sendToIframe('clearHighlights', {})">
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
              <!-- link URL -->
              <div v-if="mark.href" class="mark-href">
                <el-icon style="font-size:11px;margin-right:2px"><Link /></el-icon>
                <span>{{ truncateUrl(mark.href) }}</span>
              </div>
              <!-- pagination URL pattern -->
              <div v-if="mark.url_pattern" class="mark-url-pattern">
                <el-icon style="font-size:11px;margin-right:2px"><Promotion /></el-icon>
                <span>{{ mark.url_pattern }}</span>
                <el-button size="small" text type="primary" style="padding:0 2px;height:auto"
                  @click="editUrlPattern(i)">编辑</el-button>
              </div>
              <!-- source page indicator -->
              <el-tag v-if="mark.source_url" size="small" type="info" style="margin-top:2px">
                来自详情页
              </el-tag>
            </div>
            <!-- enter detail page button -->
            <div v-if="mark.role === 'detail_link' && mark.href" style="margin-top:4px">
              <el-button size="small" type="success" plain @click="enterDetailPage(mark.href!)" :loading="analyzeLoading">
                进入详情页标记
              </el-button>
            </div>
          </div>
        </div>
      </el-card>

      <div style="margin-top:16px;display:flex;gap:8px">
        <el-button @click="$emit('prev')">上一步</el-button>
        <el-button type="primary" @click="$emit('next')" :disabled="!marks.length">
          下一步
        </el-button>
      </div>
    </el-col>
  </el-row>

  <!-- 标记命名对话框 -->
  <MarkDialog v-model:visible="showMarkDialog" v-model:mark="pendingMark" @confirm="confirmMark" />
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { ArrowRight, Loading, Link, Promotion } from '@element-plus/icons-vue'
import MarkDialog from './MarkDialog.vue'
import { BRIDGE_SCRIPT } from './bridge'
import type { ElementMark } from './types'

const props = defineProps<{
  targetUrl: string
  pageTitle: string
  pageHtml: string
  isDynamic: boolean
  pageHints: string[]
  autoSelectors: Record<string, string>
}>()

const marks = defineModel<ElementMark[]>('marks', { required: true })

defineEmits<{ prev: []; next: [] }>()

const iframeRef = ref<HTMLIFrameElement | null>(null)
const interactionMode = ref<'select' | 'drag'>('select')
const markRole = ref<'field' | 'pagination' | 'detail_link'>('field')
const hoveredSelector = ref('')
const showMarkDialog = ref(false)
const pendingMark = ref<ElementMark | null>(null)
const similarSuggestion = ref<{ selector: string; count: number } | null>(null)

// Selector editing
const editingSelector = ref(false)
const selectorInput = ref('')
const selectorMatchCount = ref(-1)

// ── Detail page navigation stack ──
interface PageEntry { url: string; html: string; title: string }
const pageStack = ref<PageEntry[]>([])
const analyzeLoading = ref(false)

const currentPageEntry = computed<PageEntry>(() =>
  pageStack.value.length > 0
    ? pageStack.value[pageStack.value.length - 1]
    : { url: props.targetUrl, html: props.pageHtml, title: props.pageTitle || props.targetUrl }
)
const currentPageTitle = computed(() => currentPageEntry.value.title || currentPageEntry.value.url)

// Pending pagination mark index awaiting link pattern detection
const pendingPaginationIdx = ref(-1)

const selectorLabels: Record<string, string> = {
  list_container: '列表容器',
  list_item: '列表项',
  pagination: '分页',
}

// ── Build iframe srcdoc ──
const iframeSrcdoc = computed(() => {
  const pageHtml = currentPageEntry.value.html
  if (!pageHtml) return ''
  let html = pageHtml
  // Inject <base> tag so relative proxy URLs resolve against our origin
  const baseTag = `<base href="${window.location.origin}/">`
  if (html.includes('<head>')) {
    html = html.replace('<head>', `<head>${baseTag}`)
  } else if (html.includes('<html>')) {
    html = html.replace('<html>', `<html><head>${baseTag}</head>`)
  } else {
    html = `<head>${baseTag}</head>${html}`
  }
  // Inject bridge script before </body> or at end
  const bridgeTag = `<script>${BRIDGE_SCRIPT}<\/script>`
  if (html.includes('</body>')) {
    html = html.replace('</body>', `${bridgeTag}</body>`)
  } else {
    html += bridgeTag
  }
  return html
})

// ── Iframe communication ──
function sendToIframe(type: string, data: Record<string, unknown> = {}) {
  const iframe = iframeRef.value
  if (iframe?.contentWindow) {
    iframe.contentWindow.postMessage({ source: 'brachyura-host', type, ...data }, '*')
  }
}

function setMode(m: 'select' | 'drag') {
  interactionMode.value = m
  sendToIframe('setMode', { mode: m })
}

function onIframeLoad() {
  // Bridge will send 'ready' when initialized
}

function handleBridgeMessage(e: MessageEvent) {
  const d = e.data
  if (!d || d.source !== 'brachyura-bridge') return

  switch (d.type) {
    case 'hover':
      hoveredSelector.value = d.selector || ''
      break

    case 'select':
      pendingMark.value = {
        label: '',
        selector: d.selector,
        sample_text: d.sampleText || '',
        role: markRole.value,
        href: d.href || undefined,
        source_url: currentPageEntry.value.url !== props.targetUrl ? currentPageEntry.value.url : undefined,
      }
      if (d.similar && d.similar.count > 1) {
        similarSuggestion.value = d.similar
      }
      showMarkDialog.value = true
      break

    case 'dragSelect':
      if (d.selector && d.count > 0) {
        pendingMark.value = {
          label: '',
          selector: d.selector,
          sample_text: '',
          role: markRole.value,
        }
        similarSuggestion.value = { selector: d.selector, count: d.count }
        showMarkDialog.value = true
      }
      break

    case 'matchCount':
      if (editingSelector.value && d.selector === selectorInput.value) {
        selectorMatchCount.value = d.count
      }
      break

    case 'links':
      // After confirming a pagination mark, receive hrefs to detect URL pattern
      if (pendingPaginationIdx.value >= 0 && Array.isArray(d.hrefs) && d.hrefs.length > 0) {
        const pattern = detectUrlPattern(d.hrefs, currentPageEntry.value.url)
        if (pattern && pendingPaginationIdx.value < marks.value.length) {
          marks.value[pendingPaginationIdx.value].url_pattern = pattern
        }
        pendingPaginationIdx.value = -1
      }
      break

    case 'ready':
      break
  }
}

onMounted(() => {
  window.addEventListener('message', handleBridgeMessage)
})

onBeforeUnmount(() => {
  window.removeEventListener('message', handleBridgeMessage)
})

// ── Selector editing ──
function startEditSelector() {
  editingSelector.value = true
  selectorInput.value = ''
  selectorMatchCount.value = -1
}

function querySelectorCount() {
  if (!selectorInput.value.trim()) return
  sendToIframe('highlight', { selector: selectorInput.value.trim() })
}

function applyEditedSelector() {
  pendingMark.value = {
    label: '',
    selector: selectorInput.value.trim(),
    sample_text: '',
    role: markRole.value,
  }
  showMarkDialog.value = true
  editingSelector.value = false
}

// ── Similar elements ──
function highlightSimilar() {
  if (similarSuggestion.value) {
    sendToIframe('highlight', { selector: similarSuggestion.value.selector })
  }
}

function addSimilarMark() {
  if (similarSuggestion.value) {
    pendingMark.value = {
      label: '',
      selector: similarSuggestion.value.selector,
      sample_text: '',
      role: markRole.value,
    }
    showMarkDialog.value = true
  }
}

// ── Mark helpers ──
function roleLabel(role: string) {
  return { field: '字段', pagination: '翻页', detail_link: '详情链接' }[role] || role
}

function roleTagType(role: string) {
  return ({ field: 'primary', pagination: 'warning', detail_link: 'success' } as Record<string, string>)[role] || 'info'
}

function confirmMark(mark: ElementMark) {
  marks.value.push({ ...mark })
  showMarkDialog.value = false
  pendingMark.value = null
  sendToIframe('highlight', { selector: mark.selector })
  ElMessage.success('元素已标记')
  // After confirming a pagination mark, ask bridge for hrefs to detect URL pattern
  if (mark.role === 'pagination') {
    pendingPaginationIdx.value = marks.value.length - 1
    sendToIframe('getLinks', { selector: mark.selector })
  }
}

// ── Detail page navigation ──
async function enterDetailPage(href: string) {
  let resolvedUrl = href
  try { resolvedUrl = new URL(href, currentPageEntry.value.url).href } catch {}
  analyzeLoading.value = true
  try {
    const token = localStorage.getItem('token')
    const resp = await fetch('/api/ai/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Authorization': `Bearer ${token}` },
      body: JSON.stringify({ url: resolvedUrl }),
    })
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
    const data = await resp.json()
    pageStack.value.push({ url: resolvedUrl, html: data.html, title: data.title || resolvedUrl })
  } catch (err: any) {
    ElMessage.error('加载详情页失败：' + (err.message || err))
  } finally {
    analyzeLoading.value = false
  }
}

function navigateBack() {
  pageStack.value.pop()
}

// ── URL pattern detection for pagination ──
function detectUrlPattern(hrefs: string[], baseUrl: string): string | null {
  const resolved = hrefs
    .map(h => { try { return new URL(h, baseUrl).href } catch { return h } })
    .filter(u => /^https?:\/\//.test(u))
  if (resolved.length === 0) return hrefs[0] || null
  if (resolved.length === 1) return resolved[0]

  // Check for query param pattern: ?page=N or ?p=N etc.
  const qpRe = /[?&]([a-zA-Z_]{1,12})=(\d+)/
  const first = resolved[0]
  const qpMatch = first.match(qpRe)
  if (qpMatch) {
    const param = qpMatch[1]
    const re = new RegExp('([?&]' + param + '=)\\d+')
    // Verify at least two URLs share this param
    if (resolved.filter(u => re.test(u)).length >= 2) {
      return first.replace(re, `$1{page}`)
    }
  }

  // Check for numeric path segment that differs across URLs
  const rev = (s: string) => s.split('').reverse().join('')
  let prefix = resolved[0]
  for (const u of resolved.slice(1)) {
    let i = 0
    while (i < prefix.length && i < u.length && prefix[i] === u[i]) i++
    prefix = prefix.slice(0, i)
  }
  let suffix = rev(resolved[0])
  for (const u of resolved.slice(1)) {
    const ru = rev(u)
    let i = 0
    while (i < suffix.length && i < ru.length && suffix[i] === ru[i]) i++
    suffix = suffix.slice(0, i)
  }
  suffix = rev(suffix)
  const middle = resolved[0].slice(prefix.length, resolved[0].length - suffix.length)
  if (/^\d+$/.test(middle)) {
    return prefix + '{page}' + suffix
  }

  return resolved[0]
}

// ── Misc helpers ──
function truncateUrl(url: string) {
  try {
    const u = new URL(url)
    const p = u.pathname + u.search
    return p.length > 50 ? p.slice(0, 47) + '…' : p
  } catch {
    return url.length > 50 ? url.slice(0, 47) + '…' : url
  }
}

async function editUrlPattern(idx: number) {
  const current = marks.value[idx].url_pattern || ''
  try {
    const { value } = await ElMessageBox.prompt('编辑翻页 URL 模板（用 {page} 表示页码）', '翻页URL', {
      inputValue: current,
      inputPlaceholder: 'https://example.com/list?page={page}',
      confirmButtonText: '确定',
      cancelButtonText: '取消',
    })
    marks.value[idx].url_pattern = value
  } catch {}
}

function handleAutoSelector(key: string, sel: string) {
  const role = key === 'pagination' ? 'pagination' : 'field'
  const label = selectorLabels[key] || key
  pendingMark.value = {
    label,
    selector: sel,
    sample_text: '',
    role: role as ElementMark['role'],
  }
  showMarkDialog.value = true
}
</script>

<style scoped lang="scss">
.preview-card {
  :deep(.el-card__body) {
    padding: 0;
  }
}

.mark-mode-bar {
  display: flex;
  align-items: center;
  padding: 6px 12px;
  background: #f5f7fa;
  border-bottom: 1px solid #e4e7ed;
}

.page-breadcrumb {
  display: flex;
  align-items: center;
  padding: 4px 12px;
  background: #ecf5ff;
  border-bottom: 1px solid #d9ecff;
  font-size: 12px;
  color: #606266;

  .breadcrumb-current {
    font-weight: 500;
    color: #303133;
    max-width: 300px;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.preview-container {
  height: 520px;
  background: #fff;
  border: 1px solid #e4e7ed;
  position: relative;
}

.preview-iframe {
  width: 100%;
  height: 100%;
  border: none;
  display: block;
}

.preview-status-bar {
  display: flex;
  align-items: center;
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

.similar-card {
  :deep(.el-card__header) {
    background: #fdf6ec;
  }

  code {
    background: #f0f2f5;
    padding: 1px 6px;
    border-radius: 3px;
    font-size: 12px;
    color: #e6518a;
  }
}

.hints-list {
  max-height: 150px;
  overflow-y: auto;

  .hint-item {
    padding: 2px 0;
    border-bottom: 1px dashed #f0f0f0;
    &:last-child { border-bottom: none; }
  }
}

.auto-selector-item {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 6px;

  code {
    font-size: 12px;
    background: #f5f7fa;
    padding: 2px 6px;
    border-radius: 3px;
    color: #e6518a;
    font-family: 'Menlo', monospace;
  }
}

.marks-list {
  max-height: 400px;
  overflow-y: auto;

  .mark-item {
    padding: 8px;
    margin-bottom: 8px;
    border-radius: 6px;
    border-left: 3px solid #dcdfe6;
    cursor: pointer;

    &.mark-field { border-left-color: #409eff; background: #f0f7ff; }
    &.mark-pagination { border-left-color: #e6a23c; background: #fff8ec; }
    &.mark-detail { border-left-color: #67c23a; background: #f0f9eb; }

    &:hover { filter: brightness(0.97); }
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

    .mark-href {
      display: flex;
      align-items: center;
      color: #67c23a;
      font-size: 11px;
      word-break: break-all;
    }

    .mark-url-pattern {
      display: flex;
      align-items: center;
      color: #e6a23c;
      font-size: 11px;
      gap: 4px;
      word-break: break-all;
    }
  }
}
</style>
