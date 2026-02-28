<template>
  <div>
    <div class="page-header">
      <h2>定时任务</h2>
      <el-button type="primary" @click="openCreate">新建调度</el-button>
    </div>
    <el-table :data="schedules" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="70" />
      <el-table-column label="爬虫" min-width="140">
        <template #default="{ row }">
          <span>{{ spiderName(row.spider_id) }}</span>
          <span style="color:#c0c4cc;font-size:12px;margin-left:4px">#{{ row.spider_id }}</span>
        </template>
      </el-table-column>
      <el-table-column prop="cron" label="Cron 表达式" width="160" />
      <el-table-column label="执行描述" min-width="160">
        <template #default="{ row }">{{ cronDesc(row.cron) }}</template>
      </el-table-column>
      <el-table-column prop="description" label="备注" />
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-switch :model-value="row.enabled" @change="toggleEnabled(row)" />
        </template>
      </el-table-column>
      <el-table-column label="创建时间" width="160">
        <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="80" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="danger" @click="handleDelete(row.id)">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <!-- 新建/编辑对话框 -->
    <el-dialog v-model="showCreate" title="新建调度" width="620">
      <el-form :model="createForm" label-width="90px">
        <el-form-item label="选择爬虫" required>
          <el-select v-model="createForm.spider_id" placeholder="请选择爬虫" style="width:100%" filterable>
            <el-option
              v-for="s in spiders"
              :key="s.id"
              :value="s.id"
              :label="`${s.name}  (#${s.id})`"
            />
          </el-select>
        </el-form-item>
        <el-form-item label="执行计划" required>
          <CronEditor v-model="createForm.cron" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="createForm.description" placeholder="可选备注" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" @click="handleCreate">确定</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getSchedules, createSchedule, enableSchedule, disableSchedule, deleteSchedule, getSpiders } from '@/api'
import CronEditor from '@/components/CronEditor.vue'
import cronstrue from 'cronstrue'
import dayjs from 'dayjs'

const loading = ref(false)
const schedules = ref<any[]>([])
const spiders = ref<any[]>([])
const showCreate = ref(false)
const createForm = reactive<{ spider_id: number | null; cron: string; description: string }>({
  spider_id: null,
  cron: '*/5 * * * *',
  description: '',
})

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : '' }
function spiderName(id: number) {
  return spiders.value.find(s => s.id === id)?.name || ''
}
function cronDesc(cron: string) {
  try { return cronstrue.toString(cron, { locale: 'zh_CN' }) } catch { return cron }
}

async function fetchData() {
  loading.value = true
  try {
    const [schRes, spRes] = await Promise.all([
      getSchedules({ size: 200 }),
      getSpiders({ size: 200 }),
    ])
    schedules.value = schRes.data.data
    spiders.value = spRes.data.data
  } finally { loading.value = false }
}

function openCreate() {
  createForm.spider_id = spiders.value[0]?.id ?? null
  createForm.cron = '*/5 * * * *'
  createForm.description = ''
  showCreate.value = true
}

async function toggleEnabled(row: any) {
  if (row.enabled) await disableSchedule(row.id)
  else await enableSchedule(row.id)
  fetchData()
}

async function handleCreate() {
  if (!createForm.spider_id) return ElMessage.warning('请选择爬虫')
  await createSchedule(createForm)
  showCreate.value = false
  ElMessage.success('创建成功')
  fetchData()
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此调度？', '确认')
  await deleteSchedule(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>
