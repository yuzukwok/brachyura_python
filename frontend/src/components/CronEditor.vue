<template>
  <div class="cron-editor">
    <!-- 预设快捷选项 -->
    <div class="cron-presets">
      <span class="preset-label">快捷选择：</span>
      <el-tag
        v-for="p in presets"
        :key="p.cron"
        :type="modelValue === p.cron ? 'primary' : 'info'"
        style="cursor:pointer;margin-right:6px;margin-bottom:6px"
        @click="emit('update:modelValue', p.cron)"
      >{{ p.label }}</el-tag>
    </div>

    <!-- 可视化字段 -->
    <el-row :gutter="8" style="margin-top:10px">
      <el-col :span="4" v-for="(field, i) in fields" :key="i">
        <div class="cron-field">
          <div class="cron-field-label">{{ field.label }}</div>
          <el-select
            :model-value="parts[i]"
            @update:model-value="(v: string) => updatePart(i, v)"
            placeholder="选择"
            style="width:100%"
          >
            <el-option v-for="opt in field.options" :key="opt.value" :label="opt.label" :value="opt.value" />
          </el-select>
        </div>
      </el-col>
    </el-row>

    <!-- 表达式预览 -->
    <div class="cron-preview">
      <span class="cron-expr">{{ modelValue }}</span>
      <span class="cron-desc">{{ description }}</span>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import cronstrue from 'cronstrue'

const props = defineProps<{ modelValue: string }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: string): void }>()

const presets = [
  { label: '每分钟', cron: '* * * * *' },
  { label: '每5分钟', cron: '*/5 * * * *' },
  { label: '每10分钟', cron: '*/10 * * * *' },
  { label: '每30分钟', cron: '*/30 * * * *' },
  { label: '每小时', cron: '0 * * * *' },
  { label: '每天凌晨', cron: '0 0 * * *' },
  { label: '每天中午', cron: '0 12 * * *' },
  { label: '每周一', cron: '0 9 * * 1' },
  { label: '每月1号', cron: '0 9 1 * *' },
]

// 字段定义
const minuteOpts = [
  { label: '每分钟 (*)', value: '*' },
  ...['*/2','*/5','*/10','*/15','*/20','*/30'].map(v => ({ label: v, value: v })),
  ...[...Array(60).keys()].map(n => ({ label: `${n} 分`, value: String(n) })),
]
const hourOpts = [
  { label: '每小时 (*)', value: '*' },
  ...['*/2','*/4','*/6','*/8','*/12'].map(v => ({ label: v, value: v })),
  ...[...Array(24).keys()].map(n => ({ label: `${n} 时`, value: String(n) })),
]
const dayOpts = [
  { label: '每天 (*)', value: '*' },
  ...[...Array(31).keys()].map(n => ({ label: `${n + 1} 日`, value: String(n + 1) })),
]
const monthOpts = [
  { label: '每月 (*)', value: '*' },
  ...['一月','二月','三月','四月','五月','六月','七月','八月','九月','十月','十一月','十二月'].map((l, i) => ({ label: l, value: String(i + 1) })),
]
const weekOpts = [
  { label: '每天 (*)', value: '*' },
  ...['周日','周一','周二','周三','周四','周五','周六'].map((l, i) => ({ label: l, value: String(i) })),
]

const fields = [
  { label: '分钟', options: minuteOpts },
  { label: '小时', options: hourOpts },
  { label: '日期', options: dayOpts },
  { label: '月份', options: monthOpts },
  { label: '星期', options: weekOpts },
]

const parts = computed(() => {
  const p = (props.modelValue || '* * * * *').split(' ')
  while (p.length < 5) p.push('*')
  return p.slice(0, 5)
})

function updatePart(idx: number, val: string) {
  const p = [...parts.value]
  p[idx] = val
  emit('update:modelValue', p.join(' '))
}

const description = computed(() => {
  try {
    return cronstrue.toString(props.modelValue || '* * * * *', { locale: 'zh_CN' })
  } catch {
    return '表达式格式错误'
  }
})
</script>

<style scoped>
.cron-editor {
  padding: 4px 0;
}
.preset-label {
  font-size: 13px;
  color: #606266;
  margin-right: 4px;
}
.cron-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.cron-field-label {
  font-size: 12px;
  color: #909399;
  text-align: center;
}
.cron-preview {
  margin-top: 12px;
  padding: 8px 12px;
  background: #f5f7fa;
  border-radius: 4px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.cron-expr {
  font-family: monospace;
  font-size: 14px;
  color: #303133;
  font-weight: 600;
  letter-spacing: 2px;
}
.cron-desc {
  font-size: 12px;
  color: #67c23a;
}
</style>
