<template>
  <el-row :gutter="16">
    <el-col :span="12">
      <el-card shadow="never">
        <template #header><span>采集需求</span></template>
        <el-form label-width="100px">
          <el-form-item label="爬虫类型">
            <el-radio-group v-model="spiderType">
              <el-radio value="script">普通脚本</el-radio>
              <el-radio value="scrapy">Scrapy</el-radio>
            </el-radio-group>
          </el-form-item>
          <el-form-item label="采集需求">
            <el-input v-model="requirement" type="textarea" :rows="5"
              placeholder="描述你想采集的内容和规则，例如：&#10;采集所有列表项的标题、链接、描述，支持翻页到第5页" />
          </el-form-item>
          <el-form-item v-if="isDynamic" label="渲染方式">
            <el-alert type="info" :closable="false" style="width:100%">
              <template #title>
                该页面需要浏览器渲染。AI 将自动使用 Playwright 无头浏览器方案。
              </template>
            </el-alert>
          </el-form-item>
        </el-form>
      </el-card>
    </el-col>
    <el-col :span="12">
      <el-card shadow="never">
        <template #header><span>标记摘要</span></template>
        <el-descriptions :column="1" border size="small">
          <el-descriptions-item label="目标网址">
            <el-link :href="targetUrl" target="_blank" type="primary">{{ targetUrl }}</el-link>
          </el-descriptions-item>
          <el-descriptions-item label="页面类型">
            <el-tag :type="isDynamic ? 'warning' : 'success'" size="small">
              {{ isDynamic ? '动态加载' : '静态页面' }}
            </el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="数据字段">
            {{ marks.filter(m => m.role === 'field').map(m => m.label || m.selector).join(', ') || '无' }}
          </el-descriptions-item>
          <el-descriptions-item label="翻页元素">
            {{ marks.filter(m => m.role === 'pagination').map(m => m.selector).join(', ') || '无' }}
          </el-descriptions-item>
          <el-descriptions-item label="详情链接">
            {{ marks.filter(m => m.role === 'detail_link').map(m => m.selector).join(', ') || '无' }}
          </el-descriptions-item>
        </el-descriptions>
      </el-card>
      <div style="margin-top:16px;display:flex;gap:8px">
        <el-button @click="$emit('prev')">上一步</el-button>
        <el-button type="primary" @click="$emit('generate')" :disabled="!requirement">
          <el-icon><MagicStick /></el-icon>
          开始生成
        </el-button>
      </div>
    </el-col>
  </el-row>
</template>

<script setup lang="ts">
import { MagicStick } from '@element-plus/icons-vue'
import type { ElementMark } from './types'

defineProps<{
  targetUrl: string
  isDynamic: boolean
  marks: ElementMark[]
}>()

const spiderType = defineModel<string>('spiderType', { required: true })
const requirement = defineModel<string>('requirement', { required: true })

defineEmits<{ prev: []; generate: [] }>()
</script>
