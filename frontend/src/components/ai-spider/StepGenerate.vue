<template>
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
          <el-table :data="pagedItems" border stripe max-height="300" size="small">
            <el-table-column v-for="key in itemKeys" :key="key" :prop="key" :label="key" min-width="120"
              show-overflow-tooltip />
          </el-table>
          <el-pagination
            v-if="testResult.items.length > pageSize"
            layout="total, prev, pager, next, sizes"
            :total="testResult.items.length"
            :page-size="pageSize"
            :current-page="currentPage"
            :page-sizes="[10, 20, 50, 100]"
            @current-change="currentPage = $event"
            @size-change="handleSizeChange"
            style="margin-top: 12px; justify-content: center"
          />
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
              <el-button @click="$emit('back')">返回修改</el-button>
              <el-button :loading="testing" @click="handleTest" :disabled="!generatedCode">
                <el-icon v-if="!testing"><VideoPlay /></el-icon>
                {{ testing ? '运行中...' : '测试运行' }}
              </el-button>
              <el-button type="success" @click="$emit('save', generatedCode)" :disabled="!generatedCode">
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
</template>

<script setup lang="ts">
import { ref, computed, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import { Loading, VideoPlay, FolderAdd, EditPen } from '@element-plus/icons-vue'
import { Codemirror } from 'vue-codemirror'
import { python } from '@codemirror/lang-python'
import { oneDark } from '@codemirror/theme-one-dark'
import { aiTest } from '@/api'
import type { AgentStep, ElementMark } from './types'

const props = defineProps<{
  targetUrl: string
  requirement: string
  spiderType: string
  marks: ElementMark[]
  isDynamic: boolean
  pageHtml: string
}>()

const emit = defineEmits<{
  back: []
  save: [code: string]
}>()

const generating = ref(false)
const testing = ref(false)
const generatedCode = ref('')
const testResult = ref<any>(null)
const agentSteps = ref<AgentStep[]>([])
const timelineRef = ref<HTMLElement | null>(null)
const currentPage = ref(1)
const pageSize = ref(10)

const editorExtensions = [oneDark, python()]

const TOOL_NAMES: Record<string, string> = {
  fetch_url: '抓取网页',
  analyze_html: '分析结构',
  test_selector: '测试选择器',
}

const itemKeys = computed(() => {
  if (!testResult.value?.items?.length) return []
  return Object.keys(testResult.value.items[0])
})

const pagedItems = computed(() => {
  const items = testResult.value?.items
  if (!items?.length) return []
  const start = (currentPage.value - 1) * pageSize.value
  return items.slice(start, start + pageSize.value)
})

function toolDisplayName(name?: string) {
  return TOOL_NAMES[name || ''] || name || ''
}

function renderText(text?: string) {
  if (!text) return ''
  return text
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/\n/g, '<br/>')
}

function handleSizeChange(size: number) {
  pageSize.value = size
  currentPage.value = 1
}

function scrollTimeline() {
  nextTick(() => {
    if (timelineRef.value) {
      timelineRef.value.scrollTop = timelineRef.value.scrollHeight
    }
  })
}

// ── Agent SSE generation ──
async function startGenerate() {
  generating.value = true
  testResult.value = null
  generatedCode.value = ''
  agentSteps.value = []
  currentPage.value = 1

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
        target_url: props.targetUrl,
        requirement: props.requirement,
        spider_type: props.spiderType,
        marks: props.marks,
        is_dynamic: props.isDynamic,
        page_html: props.pageHtml,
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
        if (data.warnings && data.warnings.length > 0) {
          for (const w of data.warnings) {
            agentSteps.value.push({ type: 'error', message: w })
          }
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

// ── Test spider code ──
async function handleTest() {
  testing.value = true
  testResult.value = null
  currentPage.value = 1
  try {
    const res = await aiTest({ code: generatedCode.value, target_url: props.targetUrl })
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

defineExpose({ startGenerate })
</script>

<style scoped lang="scss">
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
