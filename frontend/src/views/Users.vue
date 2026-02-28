<template>
  <div>
    <div class="page-header">
      <h2>用户管理</h2>
      <el-button type="primary" @click="showCreate = true">新建用户</el-button>
    </div>
    <el-table :data="users" border stripe v-loading="loading">
      <el-table-column prop="id" label="ID" width="80" />
      <el-table-column prop="username" label="用户名" />
      <el-table-column prop="email" label="邮箱" />
      <el-table-column prop="role" label="角色" width="100">
        <template #default="{ row }">
          <el-tag :type="row.role === 'admin' ? 'danger' : ''">{{ row.role }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="created_at" label="创建时间" width="180">
        <template #default="{ row }">{{ formatDate(row.created_at) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="150" fixed="right">
        <template #default="{ row }">
          <el-button size="small" type="danger" @click="handleDelete(row.id)" :disabled="row.username === 'admin'">删除</el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="showCreate" title="新建用户" width="500">
      <el-form :model="createForm" label-width="80px">
        <el-form-item label="用户名"><el-input v-model="createForm.username" /></el-form-item>
        <el-form-item label="密码"><el-input v-model="createForm.password" type="password" /></el-form-item>
        <el-form-item label="邮箱"><el-input v-model="createForm.email" /></el-form-item>
        <el-form-item label="角色">
          <el-select v-model="createForm.role">
            <el-option value="normal" label="普通用户" />
            <el-option value="admin" label="管理员" />
          </el-select>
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
import { getUsers, createUser, deleteUser } from '@/api'
import dayjs from 'dayjs'

const loading = ref(false)
const users = ref<any[]>([])
const showCreate = ref(false)
const createForm = reactive({ username: '', password: '', email: '', role: 'normal' })

function formatDate(d: string) { return d ? dayjs(d).format('YYYY-MM-DD HH:mm') : '' }

async function fetchData() {
  loading.value = true
  try {
    const res = await getUsers({ size: 100 })
    users.value = res.data.data
  } finally { loading.value = false }
}

async function handleCreate() {
  await createUser(createForm)
  showCreate.value = false
  ElMessage.success('创建成功')
  fetchData()
}

async function handleDelete(id: number) {
  await ElMessageBox.confirm('确定删除此用户？', '确认')
  await deleteUser(id)
  ElMessage.success('已删除')
  fetchData()
}

onMounted(fetchData)
</script>
