<template>
  <div>
    <div class="page-header">
      <h2>爬虫管理</h2>
      <el-button type="primary" @click="openCreate()">新建爬虫</el-button>
    </div>
    <el-table :data="spiders" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="name" label="名称" />
      <el-table-column label="所属项目" width="140">
        <template #default="{ row }">
          <el-tag v-if="row.project_id" type="info" size="small">{{ projectName(row.project_id) }}</el-tag>
          <span v-else style="color:#c0c4cc">—</span>
        </template>
      </el-table-column>
      <el-table-column prop="spider_type" label="类型" width="120">
        <template #default="{ row }">
          <el-tag :type="row.spider_type === 'headless' ? 'warning' : 'success'">{{ row.spider_type }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="代理" width="80" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.use_proxy" type="primary" size="small">启用</el-tag>
          <span v-else style="color:#c0c4cc">—</span>
        </template>
      </el-table-column>
      <el-table-column label="绑定账号" width="120">
        <template #default="{ row }">
          <el-tag v-if="row.account_id" type="warning" size="small">
            {{ accountName(row.account_id) }}
          </el-tag>
          <span v-else style="color:#c0c4cc">—</span>
        </template>
      </el-table-column>
      <el-table-column prop="cmd" label="命令" />
      <el-table-column prop="created_at" label="创建时间" width="160">
        <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="230" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="success" @click="handleRun(row.id)">运行</el-button>
          <el-button size="small" @click="$router.push(`/spiders/${row.id}`)">详情</el-button>
          <el-button size="small" type="danger" @click="handleDelete(row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-pagination
      v-if="total > 20"
      layout="total, prev, pager, next"
      :total="total"
      :page-size="20"
      :current-page="page"
      @current-change="(p: number) => { page = p; fetchData() }"
      style="margin-top: 16px"
    />

    <!-- 新建爬虫对话框 -->
    <el-dialog v-model="showCreate" title="新建爬虫" width="520">
      <el-form :model="createForm" label-width="90px">
        <el-form-item label="名称" required>
          <el-input v-model="createForm.name" placeholder="爬虫名称" />
        </el-form-item>
        <el-form-item label="所属项目">
          <el-select v-model="createForm.project_id" placeholder="无（可后续关联）" clearable style="width:100%">
            <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="p.name" />
          </el-select>
        </el-form-item>
        <el-form-item label="类型">
          <el-select v-model="createForm.spider_type">
            <el-option label="脚本 (Script)" value="script" />
            <el-option label="无头浏览器 (Headless)" value="headless" />
          </el-select>
        </el-form-item>
        <el-form-item label="执行命令">
          <el-input v-model="createForm.cmd" placeholder="如: python main.py" />
        </el-form-item>
        <el-form-item label="使用代理">
          <el-switch v-model="createForm.use_proxy" />
          <span style="margin-left:8px;font-size:12px;color:#909399">启用后任务运行时自动从代理池获取代理</span>
        </el-form-item>
        <el-form-item v-if="createForm.spider_type === 'headless'" label="绑定账号">
          <el-select v-model="createForm.account_id" placeholder="无（可后续关联）" clearable style="width:100%">
            <el-option v-for="a in accounts" :key="a.id" :value="a.id" :label="`${a.name} (${a.platform})`" />
          </el-select>
          <div style="font-size:12px;color:#909399;margin-top:4px">账号 Cookie 将在任务运行时自动注入子进程环境</div>
        </el-form-item>
        <!-- 上传初始文件（可选） -->
        <el-form-item label="上传文件">
          <el-upload
            ref="uploadRef"
            :auto-upload="false"
            :limit="1"
            accept=".py,.zip,.txt,.json,.yml,.yaml,.sh,.cfg,.toml"
            :on-change="(f: any) => uploadFile = f.raw"
            :on-remove="() => uploadFile = null"
          >
            <el-button size="small">选择文件</el-button>
            <template #tip>
              <div style="font-size:12px;color:#909399">支持 .py 单文件或 .zip 压缩包</div>
            </template>
          </el-upload>
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="createForm.description" type="textarea" :rows="2" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="handleCreate">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getSpiders, createSpider, deleteSpider, runSpider, getProjects, uploadSpiderFiles, getAccounts } from '@/api'
import dayjs from 'dayjs'

const loading = ref(false)
const creating = ref(false)
const spiders = ref<any[]>([])
const projects = ref<any[]>([])
const accounts = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const showCreate = ref(false)
const uploadFile = ref<File | null>(null)
const createForm = reactive<any>({
  name: '',
  spider_type: 'script',
  cmd: 'python main.py',
  description: '',
  project_id: null,
  use_proxy: false,
  account_id: null,
})

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : '' }
function projectName(id: number) { return projects.value.find(p => p.id === id)?.name || String(id) }
function accountName(id: number) { return accounts.value.find(a => a.id === id)?.name || String(id) }

function openCreate() {
  Object.assign(createForm, { name: '', spider_type: 'script', cmd: 'python main.py', description: '', project_id: null, use_proxy: false, account_id: null })
  uploadFile.value = null
  showCreate.value = true
}

async function fetchData() {
  loading.value = true
  try {
    const [spRes, prRes, acRes] = await Promise.all([
      getSpiders({ page: page.value, size: 20 }),
      getProjects({ size: 200 }),
      getAccounts({ size: 200 }),
    ])
    spiders.value = spRes.data.data
    total.value = spRes.data.total
    projects.value = prRes.data.data
    accounts.value = acRes.data.data
  } finally { loading.value = false }
}

async function handleCreate() {
  if (!createForm.name) return ElMessage.warning('请填写名称')
  creating.value = true
  try {
    const res = await createSpider(createForm)
    const spiderId = res.data.id
    // 如果选择了文件，自动上传
    if (uploadFile.value) {
      await uploadSpiderFiles(spiderId, uploadFile.value)
    }
    showCreate.value = false
    ElMessage.success('创建成功')
    fetchData()
  } finally { creating.value = false }
}

async function handleRun(id: number) {
  await runSpider(id)
  ElMessage.success('任务已提交')
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此爬虫？', '确认')
  await deleteSpider(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>
