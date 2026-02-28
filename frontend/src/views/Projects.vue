<template>
  <div>
    <div class="page-header">
      <h2>项目管理</h2>
      <el-button type="primary" @click="showCreate = true">新建项目</el-button>
    </div>

    <div v-loading="loading" class="project-grid">
      <el-card
        v-for="p in projects"
        :key="p.id"
        class="project-card"
        shadow="hover"
        @click="openDetail(p)"
      >
        <div class="card-header">
          <el-icon size="28" color="#409eff"><Folder /></el-icon>
          <div class="card-actions" @click.stop>
            <el-button size="small" type="danger" link @click="handleDelete(p.id)">删除</el-button>
          </div>
        </div>
        <div class="card-title">{{ p.name }}</div>
        <div class="card-desc">{{ p.description || '暂无描述' }}</div>
        <div class="card-footer">
          <el-tag type="info" size="small">{{ spiderCount(p.id) }} 个爬虫</el-tag>
          <span class="card-date">{{ formatDate(p.created_at) }}</span>
        </div>
      </el-card>

      <el-empty v-if="!loading && projects.length === 0" description="暂无项目" style="width:100%;grid-column:1/-1" />
    </div>

    <!-- 新建项目 -->
    <el-dialog v-model="showCreate" title="新建项目" width="460">
      <el-form :model="createForm" label-width="80px">
        <el-form-item label="名称">
          <el-input v-model="createForm.name" placeholder="项目名称" />
        </el-form-item>
        <el-form-item label="描述">
          <el-input v-model="createForm.description" type="textarea" :rows="3" placeholder="项目描述（可选）" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="showCreate = false">取消</el-button>
        <el-button type="primary" @click="handleCreate">确定</el-button>
      </template>
    </el-dialog>

    <!-- 项目详情抽屉 -->
    <el-drawer v-model="showDetail" :title="currentProject?.name" size="600px" direction="rtl">
      <template v-if="currentProject">
        <el-descriptions :column="1" border style="margin-bottom:20px">
          <el-descriptions-item label="ID">{{ currentProject.id }}</el-descriptions-item>
          <el-descriptions-item label="名称">{{ currentProject.name }}</el-descriptions-item>
          <el-descriptions-item label="描述">{{ currentProject.description || '—' }}</el-descriptions-item>
          <el-descriptions-item label="创建时间">{{ formatDate(currentProject.created_at) }}</el-descriptions-item>
        </el-descriptions>

        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:10px">
          <strong>关联爬虫</strong>
          <el-button size="small" type="primary" plain @click="$router.push('/spiders')">前往新建爬虫</el-button>
        </div>

        <el-table :data="projectSpiders" border stripe v-loading="spidersLoading" size="small">
          <el-table-column prop="id" label="ID" width="60" />
          <el-table-column prop="name" label="名称" />
          <el-table-column prop="spider_type" label="类型" width="100">
            <template #default="{ row }">
              <el-tag size="small" :type="row.spider_type === 'headless' ? 'warning' : 'success'">{{ row.spider_type }}</el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="cmd" label="命令" />
          <el-table-column label="操作" width="80">
            <template #default="{ row }">
              <el-button size="small" @click="$router.push(`/spiders/${row.id}`)">详情</el-button>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!spidersLoading && projectSpiders.length === 0" description="暂无爬虫，可在爬虫详情页的「设置」中关联此项目" />
      </template>
    </el-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Folder } from '@element-plus/icons-vue'
import { getProjects, createProject, deleteProject, getSpiders } from '@/api'
import { useRouter } from 'vue-router'
import dayjs from 'dayjs'

const router = useRouter()
const loading = ref(false)
const spidersLoading = ref(false)
const projects = ref<any[]>([])
const allSpiders = ref<any[]>([])
const showCreate = ref(false)
const showDetail = ref(false)
const currentProject = ref<any>(null)
const projectSpiders = ref<any[]>([])
const createForm = reactive({ name: '', description: '' })

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : '' }
function spiderCount(pid: number) { return allSpiders.value.filter(s => s.project_id === pid).length }

async function fetchData() {
  loading.value = true
  try {
    const [prRes, spRes] = await Promise.all([
      getProjects({ size: 200 }),
      getSpiders({ size: 500 }),
    ])
    projects.value = prRes.data.data
    allSpiders.value = spRes.data.data
  } finally { loading.value = false }
}

async function openDetail(row: any) {
  currentProject.value = row
  showDetail.value = true
  spidersLoading.value = true
  try {
    const res = await getSpiders({ project_id: row.id, size: 200 })
    projectSpiders.value = res.data.data
  } finally { spidersLoading.value = false }
}

async function handleCreate() {
  if (!createForm.name) return ElMessage.warning('请填写名称')
  await createProject(createForm)
  showCreate.value = false
  ElMessage.success('创建成功')
  fetchData()
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此项目？关联爬虫不会被删除。', '确认')
  await deleteProject(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>

<style scoped>
.project-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
  gap: 16px;
  padding: 4px 0;
}

.project-card {
  cursor: pointer;
  transition: transform 0.15s;
}

.project-card:hover {
  transform: translateY(-2px);
}

.card-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 10px;
}

.card-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-desc {
  font-size: 13px;
  color: #909399;
  margin-bottom: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.card-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.card-date {
  font-size: 12px;
  color: #c0c4cc;
}
</style>
