<template>
  <div>
    <div class="page-header">
      <h2>系统设置</h2>
    </div>
    <el-tabs v-model="activeTab">
      <el-tab-pane label="系统信息" name="system">
        <el-descriptions border :column="2" v-if="systemInfo">
          <el-descriptions-item label="平台">{{ systemInfo.platform }}</el-descriptions-item>
          <el-descriptions-item label="Python 版本">{{ systemInfo.python_version }}</el-descriptions-item>
          <el-descriptions-item label="CPU 核心">{{ systemInfo.cpu_count }}</el-descriptions-item>
          <el-descriptions-item label="CPU 使用率">{{ systemInfo.cpu_percent }}%</el-descriptions-item>
          <el-descriptions-item label="内存使用率">{{ systemInfo.memory_percent }}%</el-descriptions-item>
          <el-descriptions-item label="内存使用">{{ formatBytes(systemInfo.memory_used) }} / {{ formatBytes(systemInfo.memory_total) }}</el-descriptions-item>
        </el-descriptions>
      </el-tab-pane>

      <el-tab-pane label="LLM 配置" name="llm">
        <el-card shadow="never" style="max-width:600px">
          <template #header><span>AI 爬虫 LLM 设置</span></template>
          <el-form :model="llmConfig" label-width="120px">
            <el-form-item label="API 地址">
              <el-input v-model="llmConfig.api_url" placeholder="https://api.openai.com/v1/chat/completions" />
              <div class="form-tip">
                需填写完整的 <code>/chat/completions</code> 路径，常用地址：<br/>
                · 阿里 DashScope：<code>https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions</code><br/>
                · DeepSeek：<code>https://api.deepseek.com/v1/chat/completions</code><br/>
                · 本地 Ollama：<code>http://localhost:11434/v1/chat/completions</code>
              </div>
            </el-form-item>
            <el-form-item label="API Key">
              <el-input v-model="llmConfig.api_key" type="password" show-password placeholder="sk-..." />
            </el-form-item>
            <el-form-item label="模型名称">
              <el-input v-model="llmConfig.model" placeholder="gpt-4o" />
              <div class="form-tip">
                · OpenAI: <code>gpt-4o</code> / <code>gpt-4o-mini</code><br/>
                · 阿里 DashScope: <code>qwen-max</code> / <code>qwen-plus</code> / <code>qwen-turbo</code><br/>
                · DeepSeek: <code>deepseek-chat</code><br/>
                · Ollama: <code>llama3.2</code> / <code>qwen2.5</code>
              </div>
            </el-form-item>
            <el-form-item>
              <el-button type="primary" @click="saveLLMConfig" :loading="savingLLM">保存配置</el-button>
              <el-button @click="testLLMConnection" :loading="testingLLM">测试连接</el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-tab-pane>

      <el-tab-pane label="全局设置" name="settings">
        <el-empty v-if="!settings.length" description="暂无设置项" />
        <el-form v-else label-width="160px" style="max-width:600px">
          <el-form-item v-for="s in settings" :key="s.key" :label="s.key">
            <el-input :model-value="JSON.stringify(s.value)" @change="(v: string) => handleUpdate(s.key, v)" />
          </el-form-item>
        </el-form>
      </el-tab-pane>

      <el-tab-pane label="消息通知" name="notification">
        <el-card shadow="never" style="max-width:600px">
          <template #header><span>通知渠道配置</span></template>
          <el-form :model="notifyConfig" label-width="140px">
            <el-form-item label="启用通知">
              <el-switch v-model="notifyConfig.enabled" />
            </el-form-item>
            <el-form-item label="通知渠道">
              <el-radio-group v-model="notifyConfig.channel">
                <el-radio value="feishu">飞书</el-radio>
                <el-radio value="telegram">Telegram</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item label="触发事件">
              <el-checkbox-group v-model="notifyConfig.notify_on">
                <el-checkbox value="finished">任务完成</el-checkbox>
                <el-checkbox value="error">任务失败</el-checkbox>
                <el-checkbox value="cancelled">任务取消</el-checkbox>
              </el-checkbox-group>
            </el-form-item>

            <template v-if="notifyConfig.channel === 'feishu'">
              <el-form-item label="Webhook URL">
                <el-input v-model="notifyConfig.feishu_webhook" placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..." />
                <div class="form-tip">在飞书群设置中添加自定义机器人，复制 Webhook 地址</div>
              </el-form-item>
            </template>

            <template v-if="notifyConfig.channel === 'telegram'">
              <el-form-item label="Bot Token">
                <el-input v-model="notifyConfig.telegram_bot_token" type="password" show-password placeholder="123456:ABC-DEF..." />
                <div class="form-tip">通过 @BotFather 创建 Bot 后获取 Token</div>
              </el-form-item>
              <el-form-item label="Chat ID">
                <el-input v-model="notifyConfig.telegram_chat_id" placeholder="-1001234567890" />
                <div class="form-tip">群组或频道的 Chat ID，可通过 @userinfobot 获取</div>
              </el-form-item>
            </template>

            <el-form-item>
              <el-button type="primary" @click="saveNotifyConfig" :loading="savingNotify">保存配置</el-button>
              <el-button @click="testNotify" :loading="testingNotify" :disabled="!notifyConfig.channel">发送测试消息</el-button>
            </el-form-item>
          </el-form>
        </el-card>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { getSystemInfo, getSettings, updateSetting, getNotificationConfig, updateNotificationConfig, testNotification } from '@/api'
import request from '@/api/request'

const activeTab = ref('system')
const systemInfo = ref<any>(null)
const settings = ref<any[]>([])
const savingLLM = ref(false)
const testingLLM = ref(false)

// Notification config
const savingNotify = ref(false)
const testingNotify = ref(false)
const notifyConfig = ref({
  enabled: false,
  channel: '',
  notify_on: ['finished', 'error'],
  feishu_webhook: '',
  telegram_bot_token: '',
  telegram_chat_id: '',
})

const llmConfig = ref({
  api_url: 'https://api.openai.com/v1/chat/completions',
  api_key: '',
  model: 'gpt-4o',
})

function formatBytes(bytes: number) {
  if (!bytes) return '0 B'
  const k = 1024
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return (bytes / Math.pow(k, i)).toFixed(1) + ' ' + units[i]
}

async function handleUpdate(key: string, rawValue: string) {
  try {
    const value = JSON.parse(rawValue)
    await updateSetting(key, value)
    ElMessage.success('已保存')
  } catch {
    ElMessage.error('JSON 格式错误')
  }
}

async function loadLLMConfig() {
  try {
    const res = await request.get('/settings/llm_config')
    if (res.data?.value) {
      llmConfig.value = { ...llmConfig.value, ...res.data.value }
    }
  } catch {
    // Setting doesn't exist yet, use defaults
  }
}

async function saveLLMConfig() {
  savingLLM.value = true
  try {
    await updateSetting('llm_config', llmConfig.value)
    ElMessage.success('LLM 配置已保存')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingLLM.value = false
  }
}

async function testLLMConnection() {
  if (!llmConfig.value.api_key) {
    ElMessage.warning('请先填写 API Key')
    return
  }
  testingLLM.value = true
  try {
    // Save first, then test via a minimal generate call
    await updateSetting('llm_config', llmConfig.value)
    const res = await request.post('/ai/generate', {
      target_url: 'https://example.com',
      requirement: '测试连接：返回 "连接成功"',
      spider_type: 'script',
    })
    if (res.data?.code) {
      ElMessage.success('LLM 连接成功！')
    }
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || 'LLM 连接失败，请检查配置')
  } finally {
    testingLLM.value = false
  }
}

// ── Notification Config ──

async function loadNotifyConfig() {
  try {
    const res = await getNotificationConfig()
    if (res.data) {
      notifyConfig.value = { ...notifyConfig.value, ...res.data }
    }
  } catch { /* defaults */ }
}

async function saveNotifyConfig() {
  savingNotify.value = true
  try {
    await updateNotificationConfig(notifyConfig.value)
    ElMessage.success('通知配置已保存')
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingNotify.value = false
  }
}

async function testNotify() {
  testingNotify.value = true
  try {
    await testNotification({
      channel: notifyConfig.value.channel,
      feishu_webhook: notifyConfig.value.feishu_webhook,
      telegram_bot_token: notifyConfig.value.telegram_bot_token,
      telegram_chat_id: notifyConfig.value.telegram_chat_id,
    })
    ElMessage.success('测试消息已发送，请检查对应渠道')
  } catch (e: any) {
    ElMessage.error(e.response?.data?.detail || '发送失败')
  } finally {
    testingNotify.value = false
  }
}

onMounted(async () => {
  systemInfo.value = (await getSystemInfo()).data
  settings.value = (await getSettings()).data
  await loadLLMConfig()
  await loadNotifyConfig()
})
</script>

<style scoped lang="scss">
.form-tip {
  font-size: 12px;
  color: #909399;
  line-height: 1.8;
  margin-top: 4px;
  code {
    background: #f0f2f5;
    padding: 1px 4px;
    border-radius: 3px;
    font-family: 'Menlo', 'Monaco', 'Consolas', monospace;
    font-size: 11px;
    color: #e6518a;
    user-select: all;
  }
}
</style>
