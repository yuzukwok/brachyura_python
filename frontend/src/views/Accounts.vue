<template>
  <div>
    <div class="page-header">
      <h2>账号管理</h2>
      <el-button type="primary" @click="openCreate">新建账号</el-button>
    </div>
    <div class="filter-bar">
      <el-select v-model="filterPlatform" placeholder="平台" clearable @change="fetchData" style="width:160px">
        <el-option label="全部" value="" />
        <el-option v-for="p in PLATFORMS" :key="p.value" :label="p.label" :value="p.value" />
      </el-select>
    </div>

    <el-table :data="accounts" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column prop="name" label="账号名称" min-width="140" />
      <el-table-column prop="platform" label="平台" width="120">
        <template #default="{ row }">
          <el-tag type="info" size="small">{{ platformLabel(row.platform) }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="login_type" label="登录方式" width="110">
        <template #default="{ row }">
          <el-tag :type="{ cookie: '', qrcode: 'warning', phone: 'success' }[row.login_type] || ''" size="small">
            {{ { cookie: 'Cookie', qrcode: '二维码', phone: '手机号' }[row.login_type] || row.login_type }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="{ active: 'success', expired: 'danger', disabled: 'info' }[row.status] || 'info'" size="small">
            {{ { active: '有效', expired: '已失效', disabled: '已禁用' }[row.status] || row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="notes" label="备注" min-width="140">
        <template #default="{ row }">
          <span style="color:#606266">{{ row.notes || '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="updated_at" label="更新时间" width="160">
        <template #default="{ row }">{{ formatDate(row.updated_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="230" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="openEdit(row)">编辑</el-button>
          <el-button
            size="small"
            type="warning"
            :disabled="row.status === 'expired'"
            @click="handleMarkExpired(row.id)"
          >失效</el-button>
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

    <!-- 新建/编辑对话框 -->
    <el-dialog v-model="showDialog" :title="editingId ? '编辑账号' : '新建账号'" width="560">
      <el-form :model="form" label-width="90px">
        <el-form-item label="账号名称" required>
          <el-input v-model="form.name" placeholder="便于识别的名称，如：小红书主号" />
        </el-form-item>
        <el-form-item label="平台" required>
          <el-select v-model="form.platform" style="width:100%">
            <el-option v-for="p in PLATFORMS" :key="p.value" :label="p.label" :value="p.value" />
          </el-select>
        </el-form-item>
        <el-form-item label="登录方式">
          <el-select v-model="form.login_type" style="width:100%">
            <el-option label="Cookie 导入" value="cookie" />
            <el-option label="二维码扫码" value="qrcode" />
            <el-option label="手机号登录" value="phone" />
          </el-select>
        </el-form-item>
        <el-form-item label="Cookie">
          <el-input
            v-model="form.cookie_str"
            type="textarea"
            :rows="4"
            placeholder="粘贴完整 Cookie 字符串，如: web_session=xxx; a1=yyy"
          />
          <div style="font-size:12px;color:#909399;margin-top:4px">
            Cookie 将以明文存储，仅在爬虫执行时注入到子进程环境变量中
          </div>
        </el-form-item>
        <el-form-item label="浏览器状态">
          <el-input v-model="form.browser_state_path" placeholder="Playwright storage_state JSON 文件路径（可选）" />
        </el-form-item>
        <el-form-item label="状态">
          <el-select v-model="form.status" style="width:200px">
            <el-option label="有效" value="active" />
            <el-option label="已失效" value="expired" />
            <el-option label="已禁用" value="disabled" />
          </el-select>
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="form.notes" type="textarea" :rows="2" placeholder="可选备注信息" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showDialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="handleSave">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getAccounts, createAccount, updateAccount, deleteAccount, markAccountExpired } from '@/api'
import dayjs from 'dayjs'

const PLATFORMS = [
  { value: 'xhs', label: '小红书' },
  { value: 'douyin', label: '抖音' },
  { value: 'weibo', label: '微博' },
  { value: 'bilibili', label: 'B 站' },
  { value: 'kuaishou', label: '快手' },
  { value: 'generic', label: '通用' },
]

const loading = ref(false)
const saving = ref(false)
const accounts = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const filterPlatform = ref('')
const showDialog = ref(false)
const editingId = ref<number | null>(null)

const form = reactive<any>({
  name: '',
  platform: 'xhs',
  login_type: 'cookie',
  cookie_str: '',
  browser_state_path: '',
  status: 'active',
  notes: '',
})

function platformLabel(val: string) {
  return PLATFORMS.find(p => p.value === val)?.label || val
}

function formatDate(d: string) {
  return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : ''
}

function openCreate() {
  editingId.value = null
  Object.assign(form, { name: '', platform: 'xhs', login_type: 'cookie', cookie_str: '', browser_state_path: '', status: 'active', notes: '' })
  showDialog.value = true
}

function openEdit(row: any) {
  editingId.value = row.id
  Object.assign(form, {
    name: row.name,
    platform: row.platform,
    login_type: row.login_type,
    cookie_str: row.cookie_str || '',
    browser_state_path: row.browser_state_path || '',
    status: row.status,
    notes: row.notes || '',
  })
  showDialog.value = true
}

async function fetchData() {
  loading.value = true
  try {
    const params: any = { page: page.value, size: 20 }
    if (filterPlatform.value) params.platform = filterPlatform.value
    const res = await getAccounts(params)
    accounts.value = res.data.data
    total.value = res.data.total
  } finally {
    loading.value = false
  }
}

async function handleSave() {
  if (!form.name) return ElMessage.warning('请填写账号名称')
  if (!form.platform) return ElMessage.warning('请选择平台')
  saving.value = true
  try {
    const payload = { ...form }
    if (!payload.cookie_str) payload.cookie_str = null
    if (!payload.browser_state_path) payload.browser_state_path = null
    if (!payload.notes) payload.notes = null
    if (editingId.value) {
      await updateAccount(editingId.value, payload)
      ElMessage.success('更新成功')
    } else {
      await createAccount(payload)
      ElMessage.success('创建成功')
    }
    showDialog.value = false
    fetchData()
  } finally {
    saving.value = false
  }
}

async function handleMarkExpired(id: number) {
  await ElMessageBox.confirm('确认将此账号标记为已失效？', '确认')
  await markAccountExpired(id)
  ElMessage.success('已标记为失效')
  fetchData()
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此账号？', '确认', { type: 'warning' })
  await deleteAccount(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>
