<template>
  <el-dialog :modelValue="visible" @update:modelValue="$emit('update:visible', $event)" title="保存为爬虫" width="460px">
    <el-form :model="form" label-width="80px">
      <el-form-item label="爬虫名称">
        <el-input v-model="form.name" placeholder="给爬虫起个名字" />
      </el-form-item>
      <el-form-item label="所属项目">
        <el-select v-model="form.project_id" placeholder="可选" clearable style="width:100%">
          <el-option v-for="p in projects" :key="p.id" :value="p.id" :label="p.name" />
        </el-select>
      </el-form-item>
      <el-form-item label="描述">
        <el-input v-model="form.description" type="textarea" :rows="2" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="$emit('update:visible', false)">取消</el-button>
      <el-button type="primary" :loading="saving" @click="$emit('confirm')" :disabled="!form.name">保存</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
defineProps<{
  visible: boolean
  saving: boolean
  projects: any[]
}>()

const form = defineModel<{ name: string; project_id: number | null; description: string }>('form', { required: true })

defineEmits<{
  'update:visible': [val: boolean]
  confirm: []
}>()
</script>
