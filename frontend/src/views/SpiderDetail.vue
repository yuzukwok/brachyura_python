<template>
  <div v-if="spider">
    <div class="page-header">
      <h2>{{ spider.name }}</h2>
      <div style="display:flex;gap:8px">
        <el-button type="success" @click="handleRun">运行</el-button>
        <!-- 文件上传：支持 .py 单文件和 .zip 包 -->
        <el-upload :show-file-list="false" :before-upload="handleUpload" accept=".zip,.py,.txt,.json,.yml,.yaml,.sh,.cfg,.toml">
          <el-button>上传文件</el-button>
        </el-upload>
      </div>
    </div>

    <el-tabs v-model="activeTab">
      <!-- ───── 文件 Tab ───── -->
      <el-tab-pane label="文件" name="files">
        <div style="display:flex;gap:16px;height:520px">
          <!-- 文件树 -->
          <el-card style="width:220px;overflow-y:auto;flex-shrink:0" shadow="never">
            <el-tree
              :data="fileTree"
              :props="{ label: 'name', children: 'children' }"
              @node-click="handleFileClick"
              highlight-current
              default-expand-all
            >
              <template #default="{ node, data }">
                <span style="display:flex;align-items:center;gap:4px">
                  <el-icon v-if="data.is_dir"><Folder /></el-icon>
                  <el-icon v-else><Document /></el-icon>
                  {{ node.label }}
                </span>
              </template>
            </el-tree>
          </el-card>

          <!-- 编辑器区域 -->
          <el-card style="flex:1;display:flex;flex-direction:column;overflow:hidden" shadow="never">
            <template #header>
              <div style="display:flex;justify-content:space-between;align-items:center">
                <span style="font-family:monospace;color:#606266">{{ currentFile?.path || '请选择文件' }}</span>
                <div style="display:flex;gap:8px;align-items:center">
                  <el-tag v-if="currentFile" size="small" type="info">{{ editorLang }}</el-tag>
                  <el-button v-if="currentFile" type="primary" size="small" @click="handleSave">保存</el-button>
                </div>
              </div>
            </template>
            <!-- CodeMirror 编辑器（有语法高亮） -->
            <div v-if="currentFile" style="flex:1;overflow:auto;height:440px">
              <Codemirror
                v-model="fileContent"
                :extensions="editorExtensions"
                :style="{ height: '100%', fontSize: '13px' }"
                :autofocus="true"
              />
            </div>
            <el-empty v-else description="请从左侧选择文件" />
          </el-card>
        </div>
      </el-tab-pane>

      <!-- ───── 任务 Tab ───── -->
      <el-tab-pane label="任务" name="tasks">
        <el-table :data="tasks" border stripe>
          <el-table-column prop="id" label="ID" width="80" />
          <el-table-column prop="status" label="状态" width="100">
            <template #default="{ row }">
              <el-tag :type="statusType(row.status)">{{ row.status }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="created_at" label="创建时间" width="180">
            <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="100">
            <template #default="{ row }">
              <el-button size="small" @click="$router.push(`/tasks/${row.id}`)">查看</el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>

      <!-- ───── 设置 Tab ───── -->
      <el-tab-pane label="设置" name="settings">
        <el-form :model="spider" label-width="100px" style="max-width:500px">
          <el-form-item label="名称"><el-input v-model="spider.name" /></el-form-item>
          <el-form-item label="所属项目">
            <el-select v-model="spider.project_id" placeholder="无（不关联项目）" clearable style="width:100%">
              <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="p.name" />
            </el-select>
          </el-form-item>
          <el-form-item label="类型">
            <el-select v-model="spider.spider_type">
              <el-option value="script" label="脚本 (Script)" />
              <el-option value="headless" label="无头浏览器 (Headless)" />
            </el-select>
          </el-form-item>
          <el-form-item label="执行命令"><el-input v-model="spider.cmd" /></el-form-item>
          <el-form-item label="参数"><el-input v-model="spider.param" /></el-form-item>
          <el-form-item label="描述"><el-input v-model="spider.description" type="textarea" /></el-form-item>
          <el-form-item label="使用代理">
            <el-switch v-model="spider.use_proxy" />
            <span style="margin-left:8px;font-size:12px;color:#909399">启用后任务运行时自动从代理池获取代理</span>
          </el-form-item>
          <el-form-item><el-button type="primary" @click="handleUpdate">保存设置</el-button></el-form-item>
        </el-form>
      </el-tab-pane>

      <!-- ───── 数据 ETL Tab ───── -->
      <el-tab-pane label="数据 ETL" name="etl">
        <el-card shadow="never" style="max-width:650px">
          <template #header><span>自动 ETL 配置（任务完成后自动同步到外部 PostgreSQL）</span></template>
          <el-form :model="etlConfig" label-width="140px">
            <el-form-item label="启用自动 ETL">
              <el-switch v-model="etlConfig.enabled" />
            </el-form-item>
            <el-form-item label="PostgreSQL DSN">
              <el-input v-model="etlConfig.dsn" placeholder="postgresql://user:pass@host:5432/dbname" />
              <div class="form-tip">目标 PostgreSQL 连接字符串，数据将 UPSERT 写入目标表</div>
            </el-form-item>
            <el-form-item label="目标表名">
              <el-input v-model="etlConfig.target_table" placeholder="spider_results" />
            </el-form-item>
            <el-form-item label="去重字段">
              <el-select v-model="etlConfig.unique_keys" multiple filterable allow-create default-first-option placeholder="输入字段名按回车添加" style="width:100%">
              </el-select>
              <div class="form-tip">用于 ON CONFLICT 去重的列名（如 url、title）</div>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="saveETLConfig" :loading="savingETL">保存配置</el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { Folder, Document } from '@element-plus/icons-vue'
import { Codemirror } from 'vue-codemirror'
import { python } from '@codemirror/lang-python'
import { javascript } from '@codemirror/lang-javascript'
import { json } from '@codemirror/lang-json'
import { oneDark } from '@codemirror/theme-one-dark'
import { getSpider, getSpiderFiles, getSpiderFile, saveSpiderFile, uploadSpiderFiles, runSpider, updateSpider, getTasks, getProjects, getSpiderETLConfig, updateSpiderETLConfig } from '@/api'
import dayjs from 'dayjs'

const route = useRoute()
const spider = ref<any>(null)
const activeTab = ref('files')
const fileTree = ref<any[]>([])
const currentFile = ref<any>(null)
const fileContent = ref('')
const tasks = ref<any[]>([])
const projects = ref<any[]>([])

// ETL config
const savingETL = ref(false)
const etlConfig = ref({
  enabled: false,
  dsn: '',
  target_table: '',
  unique_keys: [] as string[],
})

const id = Number(route.params.id)

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : '' }
function statusType(s: string) {
  return { finished: 'success', error: 'danger', running: 'warning', cancelled: 'info', pending: '' }[s] || ''
}

// 根据文件扩展名自动选择语言
const editorLang = computed(() => {
  const ext = currentFile.value?.name?.split('.').pop()?.toLowerCase() || ''
  return ext || 'text'
})

const editorExtensions = computed(() => {
  const ext = currentFile.value?.name?.split('.').pop()?.toLowerCase() || ''
  const langMap: Record<string, any> = {
    py: python(),
    js: javascript(),
    ts: javascript({ typescript: true }),
    json: json(),
  }
  return [oneDark, ...(langMap[ext] ? [langMap[ext]] : [])]
})

async function fetchSpider() {
  spider.value = (await getSpider(id)).data
}
async function fetchFiles() {
  fileTree.value = (await getSpiderFiles(id)).data
}
async function fetchTasks() {
  const res = await getTasks({ spider_id: id, size: 50 })
  tasks.value = res.data.data
}
async function fetchProjects() {
  const res = await getProjects({ size: 200 })
  projects.value = res.data.data
}

async function handleFileClick(node: any) {
  if (node.is_dir) return
  const res = await getSpiderFile(id, node.path)
  currentFile.value = node
  fileContent.value = res.data.content
}

async function handleSave() {
  if (!currentFile.value) return
  await saveSpiderFile(id, currentFile.value.path, fileContent.value)
  ElMessage.success('已保存')
}

async function handleUpload(file: File) {
  await uploadSpiderFiles(id, file)
  ElMessage.success('上传成功')
  fetchFiles()
  return false
}

async function handleRun() {
  await runSpider(id)
  ElMessage.success('任务已提交')
  fetchTasks()
}

async function handleUpdate() {
  await updateSpider(id, spider.value)
  ElMessage.success('已更新')
}

async function loadETLConfig() {
  try {
    const res = await getSpiderETLConfig(id)
    if (res.data) {
      etlConfig.value = { ...etlConfig.value, ...res.data }
    }
  } catch { /* defaults */ }
}

async function saveETLConfig() {
  savingETL.value = true
  try {
    await updateSpiderETLConfig(id, etlConfig.value)
    ElMessage.success('ETL 配置已保存')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingETL.value = false
  }
}

onMounted(() => {
  fetchSpider()
  fetchFiles()
  fetchTasks()
  fetchProjects()
  loadETLConfig()
})
</script>

<style scoped>
.form-tip {
  font-size: 12px;
  color: #909399;
  line-height: 1.8;
  margin-top: 4px;
}
</style>
