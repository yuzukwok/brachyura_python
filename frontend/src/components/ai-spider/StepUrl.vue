<template>
  <el-card shadow="never">
    <template #header><span>目标网址</span></template>
    <el-form label-width="100px">
      <el-form-item label="页面 URL">
        <el-input v-model="url" placeholder="https://example.com/list" clearable size="large">
          <template #append>
            <el-button type="primary" :loading="loading" @click="$emit('analyze')" :disabled="!url">
              {{ loading ? '分析中...' : '分析页面' }}
            </el-button>
          </template>
        </el-input>
      </el-form-item>
    </el-form>
    <el-alert v-if="error" :title="error" type="error" show-icon :closable="false" style="margin-top:12px" />
  </el-card>
</template>

<script setup lang="ts">
const url = defineModel<string>('url', { required: true })
defineProps<{ loading: boolean; error: string }>()
defineEmits<{ analyze: [] }>()
</script>
