<template>
  <div>
    <div class="page-header">
      <h2>AI 爬虫向导</h2>
    </div>

    <!-- 步骤条 -->
    <el-steps :active="currentStep" finish-status="success" align-center style="margin-bottom:24px">
      <el-step title="输入网址" description="填写目标页面 URL" />
      <el-step title="标记元素" description="在页面上标记要采集的内容" />
      <el-step title="采集需求" description="定义采集要求和范围" />
      <el-step title="生成代码" description="AI 生成并测试爬虫" />
    </el-steps>

    <!-- Step 0: 输入网址 -->
    <div v-show="currentStep === 0">
      <StepUrl v-model:url="targetUrl" :loading="analyzing" :error="analyzeError" @analyze="handleAnalyze" />
    </div>

    <!-- Step 1: 标记元素 -->
    <div v-show="currentStep === 1">
      <StepMark
        v-model:marks="marks"
        :target-url="targetUrl"
        :page-title="pageTitle"
        :page-html="pageHtml"
        :is-dynamic="isDynamic"
        :page-hints="pageHints"
        :auto-selectors="autoSelectors"
        @prev="currentStep = 0"
        @next="currentStep = 2"
      />
    </div>

    <!-- Step 2: 采集需求 -->
    <div v-show="currentStep === 2">
      <StepRequirement
        v-model:spider-type="spiderType"
        v-model:requirement="requirement"
        :target-url="targetUrl"
        :is-dynamic="isDynamic"
        :marks="marks"
        @prev="currentStep = 1"
        @generate="handleGenerate"
      />
    </div>

    <!-- Step 3: 生成代码 -->
    <div v-show="currentStep === 3">
      <StepGenerate
        ref="stepGenerateRef"
        :target-url="targetUrl"
        :requirement="requirement"
        :spider-type="spiderType"
        :marks="marks"
        :is-dynamic="isDynamic"
        :page-html="rawHtml"
        @back="currentStep = 2"
        @save="handleSave"
      />
    </div>

    <!-- 保存对话框 -->
    <SaveDialog
      v-model:visible="showSaveDialog"
      v-model:form="saveForm"
      :saving="saving"
      :projects="projects"
      @confirm="doSave"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { aiAnalyze, aiSave, getProjects } from '@/api'
import { StepUrl, StepMark, StepRequirement, StepGenerate, SaveDialog } from '@/components/ai-spider'
import type { ElementMark } from '@/components/ai-spider'

const router = useRouter()

// ── Wizard state ──
const currentStep = ref(0)
const targetUrl = ref('')
const analyzing = ref(false)
const analyzeError = ref('')
const pageTitle = ref('')
const pageHtml = ref('')
const rawHtml = ref('')
const isDynamic = ref(false)
const pageHints = ref<string[]>([])
const autoSelectors = ref<Record<string, string>>({})

// ── Mark state ──
const marks = ref<ElementMark[]>([])

// ── Generate state ──
const spiderType = ref('script')
const requirement = ref('')
const saving = ref(false)
const projects = ref<any[]>([])
const showSaveDialog = ref(false)
const saveForm = ref({ name: '', project_id: null as number | null, description: '' })
const stepGenerateRef = ref<InstanceType<typeof StepGenerate> | null>(null)
const pendingSaveCode = ref('')

// ── Step 0: Analyze ──
async function handleAnalyze() {
  analyzing.value = true
  analyzeError.value = ''
  try {
    const res = await aiAnalyze({ target_url: targetUrl.value })
    const data = res.data
    pageHtml.value = data.html
    rawHtml.value = data.raw_html || data.html
    pageTitle.value = data.title
    isDynamic.value = data.is_dynamic
    pageHints.value = data.hints || []
    autoSelectors.value = data.selectors || {}
    currentStep.value = 1
  } catch (e: any) {
    analyzeError.value = e.response?.data?.detail || '页面分析失败，请检查 URL 是否正确'
  } finally {
    analyzing.value = false
  }
}

// ── Step 3: Generate ──
function handleGenerate() {
  currentStep.value = 3
  nextTick(() => stepGenerateRef.value?.startGenerate())
}

// ── Save ──
function handleSave(code: string) {
  pendingSaveCode.value = code
  showSaveDialog.value = true
}

async function doSave() {
  saving.value = true
  try {
    const res = await aiSave({
      name: saveForm.value.name,
      code: pendingSaveCode.value,
      project_id: saveForm.value.project_id || undefined,
      description: saveForm.value.description || `AI 生成 - ${targetUrl.value}`,
    })
    ElMessage.success('爬虫已保存')
    showSaveDialog.value = false
    router.push(`/spiders/${res.data.id}`)
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    const res = await getProjects({ size: 200 })
    projects.value = res.data.data
  } catch { /* ignore */ }
})
</script>

<style scoped lang="scss">
.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
}
</style>
