<template>
  <div v-if="task">
    <div class="page-header">
      <h2>任务 #{{ task.id }}</h2>
      <div style="display:flex;gap:8px">
        <el-tag :type="statusType(task.status)" size="large">{{ task.status }}</el-tag>
        <el-button v-if="task.status === 'running'" type="warning" @click="handleCancel">取消</el-button>
        <el-dropdown @command="handleExportCmd">
          <el-button>导出 <el-icon><ArrowDown /></el-icon></el-button>
          <template #dropdown>
            <el-dropdown-menu>
              <el-dropdown-item command="csv">导出 CSV</el-dropdown-item>
              <el-dropdown-item command="excel">导出 Excel</el-dropdown-item>
            </el-dropdown-menu>
          </template>
        </el-dropdown>
      </div>
    </div>

    <el-descriptions border :column="3" style="margin-bottom:20px">
      <el-descriptions-item label="爬虫 ID">{{ task.spider_id }}</el-descriptions-item>
      <el-descriptions-item label="PID">{{ task.pid || '-' }}</el-descriptions-item>
      <el-descriptions-item label="命令">{{ task.cmd }}</el-descriptions-item>
      <el-descriptions-item label="创建时间">{{ formatDate(task.created_at) }}</el-descriptions-item>
      <el-descriptions-item label="开始时间">{{ formatDate(task.started_at) }}</el-descriptions-item>
      <el-descriptions-item label="完成时间">{{ formatDate(task.finished_at) }}</el-descriptions-item>
      <el-descriptions-item v-if="task.error" label="错误" :span="3">
        <el-text type="danger">{{ task.error }}</el-text>
      </el-descriptions-item>
    </el-descriptions>

    <el-tabs v-model="activeTab">
      <el-tab-pane label="日志" name="logs">
        <div class="log-container" ref="logContainer">
          <pre class="log-content">{{ logText }}</pre>
        </div>
      </el-tab-pane>
      <el-tab-pane label="结果" name="results">
        <el-table :data="results" border stripe max-height="400">
          <el-table-column v-for="col in resultColumns" :key="col" :prop="col" :label="col" show-overflow-tooltip />
        </el-table>
        <el-pagination
          v-if="resultTotal > 50"
          layout="total, prev, pager, next"
          :total="resultTotal"
          :page-size="50"
          :current-page="resultPage"
          @current-change="(p: number) => { resultPage = p; fetchResults() }"
          style="margin-top: 16px"
        />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowDown } from '@element-plus/icons-vue'
import { getTask, getTaskLogs, getTaskResults, cancelTask, exportTaskCSV, exportTaskExcel } from '@/api'
import dayjs from 'dayjs'

const route = useRoute()
const id = Number(route.params.id)
const task = ref<any>(null)
const activeTab = ref('logs')
const logText = ref('')
const logContainer = ref<HTMLElement>()
const results = ref<any[]>([])
const resultColumns = ref<string[]>([])
const resultTotal = ref(0)
const resultPage = ref(1)

let ws: WebSocket | null = null

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm:ss') : '-' }
function statusType(s: string) {
  return { finished: 'success', error: 'danger', running: 'warning', cancelled: 'info', pending: '' }[s] || ''
}

async function fetchTask() {
  task.value = (await getTask(id)).data
}
async function fetchLogs() {
  const res = await getTaskLogs(id, { size: 200 })
  logText.value = res.data.data.map((l: any) => l.content).join('\n')
}
async function fetchResults() {
  const res = await getTaskResults(id, { page: resultPage.value, size: 50 })
  const raw = res.data.data
  resultTotal.value = res.data.total
  results.value = raw.map((r: any) => r.data)
  // Collect columns
  const cols = new Set<string>()
  results.value.forEach((r: any) => Object.keys(r).forEach(k => cols.add(k)))
  resultColumns.value = Array.from(cols)
}

function connectWs() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  ws = new WebSocket(`${proto}://${location.host}/api/tasks/${id}/logs/ws`)
  ws.onmessage = (e) => {
    if (e.data) {
      logText.value += (logText.value ? '\n' : '') + e.data
      nextTick(() => {
        if (logContainer.value) logContainer.value.scrollTop = logContainer.value.scrollHeight
      })
    }
  }
  ws.onerror = () => ws?.close()
}

async function handleCancel() {
  await cancelTask(id)
  ElMessage.success('已取消')
  fetchTask()
}

async function handleExportCmd(cmd: string) {
  try {
    const res = cmd === 'excel' ? await exportTaskExcel(id) : await exportTaskCSV(id)
    const ext = cmd === 'excel' ? 'xlsx' : 'csv'
    const url = window.URL.createObjectURL(new Blob([res.data]))
    const a = document.createElement('a')
    a.href = url
    a.download = `task_${id}_results.${ext}`
    a.click()
    window.URL.revokeObjectURL(url)
  } catch { ElMessage.error('导出失败') }
}

onMounted(() => {
  fetchTask()
  fetchLogs()
  fetchResults()
  connectWs()
})

onUnmounted(() => {
  ws?.close()
})
</script>

<style scoped>
.log-container {
  background: #1e1e1e;
  color: #d4d4d4;
  padding: 16px;
  border-radius: 6px;
  height: 400px;
  overflow-y: auto;
  font-family: 'Menlo', 'Consolas', monospace;
  font-size: 13px;
}
.log-content {
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}
</style>
