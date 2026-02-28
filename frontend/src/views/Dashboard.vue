<template>
  <div>
    <div class="stat-cards">
      <el-card v-for="stat in stats" :key="stat.label" class="stat-card" shadow="hover">
        <div class="stat-value">{{ stat.value }}</div>
        <div class="stat-label">{{ stat.label }}</div>
      </el-card>
    </div>
    <el-card shadow="never">
      <template #header><span>每日任务趋势</span></template>
      <div ref="chartRef" style="height: 350px"></div>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, watch } from 'vue'
import * as echarts from 'echarts'
import { getStatsOverview, getStatsDailyTasks } from '@/api'

const stats = ref([
  { label: '项目', value: 0 },
  { label: '爬虫', value: 0 },
  { label: '任务', value: 0 },
  { label: '结果', value: 0 },
  { label: '活跃代理', value: 0 },
])

const chartRef = ref<HTMLElement>()
let chart: echarts.ECharts | null = null

onMounted(async () => {
  const [overviewRes, dailyRes] = await Promise.all([getStatsOverview(), getStatsDailyTasks(30)])
  const o = overviewRes.data
  stats.value = [
    { label: '项目', value: o.projects },
    { label: '爬虫', value: o.spiders },
    { label: '任务', value: o.tasks },
    { label: '结果', value: o.results },
    { label: '活跃代理', value: o.active_proxies },
  ]

  if (chartRef.value) {
    chart = echarts.init(chartRef.value)
    const days = dailyRes.data as { date: string; total: number; finished: number; error: number }[]
    chart.setOption({
      tooltip: { trigger: 'axis' },
      legend: { data: ['总数', '完成', '错误'] },
      xAxis: { type: 'category', data: days.map(d => d.date) },
      yAxis: { type: 'value' },
      series: [
        { name: '总数', type: 'bar', data: days.map(d => d.total), color: '#409eff' },
        { name: '完成', type: 'bar', data: days.map(d => d.finished), color: '#67c23a' },
        { name: '错误', type: 'bar', data: days.map(d => d.error), color: '#f56c6c' },
      ],
    })
  }
})
</script>
