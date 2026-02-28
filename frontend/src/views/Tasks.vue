<template>
  <div>
    <div class="page-header">
      <h2>任务列表</h2>
    </div>
    <div class="filter-bar">
      <el-select v-model="filterStatus" placeholder="状态" clearable @change="fetchData" style="width:140px">
        <el-option label="全部" value="" />
        <el-option label="待执行" value="pending" />
        <el-option label="运行中" value="running" />
        <el-option label="已完成" value="finished" />
        <el-option label="错误" value="error" />
        <el-option label="已取消" value="cancelled" />
      </el-select>
    </div>
    <el-table :data="tasks" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="spider_id" label="爬虫 ID" width="100" />
      <el-table-column prop="source" label="来源" width="100">
        <template #default="{ row }">
          <el-tag :type="row.source === 'scheduled' ? 'warning' : 'primary'" size="small">
            {{ row.source === 'scheduled' ? '定时' : '手工' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="status" label="状态" width="100">
        <template #default="{ row }">
          <el-tag :type="statusType(row.status)">{{ row.status }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="cmd" label="命令" show-overflow-tooltip />
      <el-table-column prop="created_at" label="创建时间" width="180">
        <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
      </el-table-column>
      <el-table-column prop="finished_at" label="完成时间" width="180">
        <template #default="{ row }">{{ formatDate(row.finished_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="220" fixed="right">
        <template #default="{ row }">
          <el-button size="small" @click="$router.push(`/tasks/${row.id}`)">详情</el-button>
          <el-button v-if="row.status === 'running'" size="small" type="warning" @click="handleCancel(row.id)">取消</el-button>
          <el-button v-if="!['running','pending'].includes(row.status)" size="small" type="danger" @click="handleDelete(row.id)">删除</el-button>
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
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { getTasks, cancelTask, deleteTask } from '@/api'
import dayjs from 'dayjs'

const loading = ref(false)
const tasks = ref<any[]>([])
const total = ref(0)
const page = ref(1)
const filterStatus = ref('')

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : '' }
function statusType(s: string) {
  return { finished: 'success', error: 'danger', running: 'warning', cancelled: 'info', pending: '' }[s] || ''
}

async function fetchData() {
  loading.value = true
  try {
    const params: any = { page: page.value, size: 20 }
    if (filterStatus.value) params.status = filterStatus.value
    const res = await getTasks(params)
    tasks.value = res.data.data
    total.value = res.data.total
  } finally { loading.value = false }
}

async function handleCancel(id: number) {
  await cancelTask(id)
  ElMessage.success('已取消')
  fetchData()
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此任务？', '确认')
  await deleteTask(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>
