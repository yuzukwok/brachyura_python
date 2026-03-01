<template>
  <el-dialog :modelValue="visible" @update:modelValue="$emit('update:visible', $event)" title="标记元素" width="400px"
    @close="$emit('update:mark', null)">
    <el-form v-if="mark" label-width="80px">
      <el-form-item label="元素类型">
        <el-radio-group :modelValue="mark.role" @update:modelValue="updateField('role', $event)">
          <el-radio value="field">数据字段</el-radio>
          <el-radio value="pagination">翻页元素</el-radio>
          <el-radio value="detail_link">详情链接</el-radio>
        </el-radio-group>
      </el-form-item>
      <el-form-item label="字段名称">
        <el-input :modelValue="mark.label" @update:modelValue="updateField('label', $event)"
          placeholder="例如: title, price, author" />
      </el-form-item>
      <el-form-item label="选择器">
        <code style="font-size:13px;color:#e6518a">{{ mark.selector }}</code>
      </el-form-item>
      <el-form-item label="链接URL" v-if="mark.href">
        <el-text size="small" type="success" truncated style="max-width:260px">{{ mark.href }}</el-text>
      </el-form-item>
      <el-form-item label="示例文本">
        <el-text size="small" type="info" truncated>{{ mark.sample_text }}</el-text>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="$emit('update:visible', false)">取消</el-button>
      <el-button type="primary" @click="handleConfirm" :disabled="!mark?.label">确认标记</el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import type { ElementMark } from './types'

const props = defineProps<{
  visible: boolean
  mark: ElementMark | null
}>()

const emit = defineEmits<{
  'update:visible': [val: boolean]
  'update:mark': [val: ElementMark | null]
  confirm: [mark: ElementMark]
}>()

function updateField(field: keyof ElementMark, value: any) {
  if (props.mark) {
    emit('update:mark', { ...props.mark, [field]: value })
  }
}

function handleConfirm() {
  if (props.mark && props.mark.label) {
    emit('confirm', props.mark)
  }
}
</script>
