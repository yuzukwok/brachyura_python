<template>
  <div>
    <div class="page-header">
      <h2>代理 IP 池</h2>
      <div style="display:flex;gap:8px">
        <el-button @click="handleFetch">抓取代理</el-button>
        <el-button @click="handleCheck">健康检查</el-button>
        <el-button @click="showImport = true">批量导入</el-button>
        <el-button type="primary" @click="showCreate = true">添加代理</el-button>
      </div>
    </div>
    <div class="filter-bar">
      <el-select v-model="filterStatus" placeholder="状态" clearable @change="fetchData" style="width:140px">
        <el-option label="全部" value="" />
        <el-option label="可用" value="active" />
        <el-option label="不可用" value="inactive" />
        <el-option label="已封禁" value="banned" />
      </el-select>
    </div>
    <el-table :data="proxies" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="protocol" label="协议" width="90" />
      <el-table-column prop="host" label="主机" />
      <el-table-column prop="port" label="端口" width="90" />
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="{ active: 'success', inactive: 'warning', banned: 'danger' }[row.status] || ''">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="latency_ms" label="延迟(ms)" width="100">
        <template #default="{ row }">{{ row.latency_ms ? Math.round(row.latency_ms) : '-' }}</template>
      </el-table-column>
      <el-table-column prop="success_count" label="成功" width="70" />
      <el-table-column prop="fail_count" label="失败" width="70" />
      <el-table-column label="HTTPS" width="80" align="center">
        <template #default="{ row }">
          <el-tag v-if="row.https" type="success" size="small">✓</el-tag>
          <span v-else style="color:#c0c4cc">—</span>
        </template>
      </el-table-column>
      <el-table-column prop="region" label="地区" width="120">
        <template #default="{ row }">{{ row.region || '—' }}</template>
      </el-table-column>
      <el-table-column prop="source" label="来源" width="130">
        <template #default="{ row }">
          <el-tooltip v-if="row.source" :content="row.source" placement="top">
            <el-tag size="small" type="info">{{ row.source.split('/')[0] }}</el-tag>
          </el-tooltip>
          <span v-else style="color:#c0c4cc">手动</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" width="100" fixed="right">
        <template #default="{ row }">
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

    <!-- Create dialog -->
    <el-dialog v-model="showCreate" title="添加代理" width="500">
      <el-form :model="createForm" label-width="80px">
        <el-form-item label="协议">
          <el-select v-model="createForm.protocol">
            <el-option value="http" /><el-option value="https" /><el-option value="socks5" />
          </el-select>
        </el-form-item>
        <el-form-item label="主机"><el-input v-model="createForm.host" /></el-form-item>
        <el-form-item label="端口"><el-input-number v-model="createForm.port" :min="1" :max="65535" /></el-form-item>
        <el-form-item label="用户名"><el-input v-model="createForm.username" /></el-form-item>
        <el-form-item label="密码"><el-input v-model="createForm.password" type="password" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" @click="handleCreate">确定</el-button>
      </template>
    </el-dialog>

    <!-- Import dialog -->
    <el-dialog v-model="showImport" title="批量导入代理" width="600">
      <el-input v-model="importText" type="textarea" :rows="10" placeholder="每行一个代理，格式：protocol://host:port 或 protocol://user:pass@host:port&#10;&#10;例如:&#10;http://1.2.3.4:8080&#10;socks5://user:pass@5.6.7.8:1080" />
      <template #footer>
        <el-button @click="showImport = false">取消</el-button>
        <el-button type="primary" @click="handleImport">导入</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getProxies, createProxy, deleteProxy, importProxies, checkProxies, fetchProxies } from '@/api'

const loading = ref(false)
const proxies = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const filterStatus = ref('')
const showCreate = ref(false)
const showImport = ref(false)
const importText = ref('')
const createForm = reactive({ protocol: 'http', host: '', port: 8080, username: '', password: '' })

async function fetchData() {
  loading.value = true
  try {
    const params: any = { page: page.value, size: 20 }
    if (filterStatus.value) params.status = filterStatus.value
    const res = await getProxies(params)
    proxies.value = res.data.data
    total.value = res.data.total
  } finally { loading.value = false }
}

async function handleCreate() {
  await createProxy(createForm)
  showCreate.value = false
  ElMessage.success('添加成功')
  fetchData()
}

async function handleImport() {
  const lines = importText.value.split('\n').map(l => l.trim()).filter(Boolean)
  if (!lines.length) return
  const res = await importProxies({ proxies: lines })
  showImport.value = false
  ElMessage.success(`成功导入 ${res.data.imported} 个代理`)
  if (res.data.errors?.length) {
    ElMessage.warning(`${res.data.errors.length} 条格式错误`)
  }
  fetchData()
}

async function handleCheck() {
  await checkProxies()
  ElMessage.success('健康检查已触发')
}

async function handleFetch() {
  await fetchProxies()
  ElMessage.success('代理抓取已触发，稍后刷新查看结果')
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此代理？', '确认')
  await deleteProxy(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>
