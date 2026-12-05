<script setup lang="ts">
import { ref } from 'vue'
import type { AgentConfigStatus, AgentTestResult } from '../../types/restaurant'

defineProps<{
  aiStatus: AgentConfigStatus | null
  aiTestResult: AgentTestResult | null
  busy: boolean
  isDemo: boolean
  defaultModel: string
}>()

const aiForm = defineModel<{
  base_url: string
  model_name: string
  api_key: string
  keep_existing_key: boolean
}>({ required: true })

const emit = defineEmits<{
  applyPreset: [preset: 'deepseek' | 'openai' | 'ollama']
  verifyAndSave: []
  testConnection: []
  saveConfig: []
  disableConfig: []
}>()

const apiKeyInput = ref<HTMLElement | null>(null)
function focusApiKey() {
  apiKeyInput.value?.focus()
}
defineExpose({ focusApiKey })
</script>

<template>
  <section class="ops-panel stack" aria-label="AI 引擎配置">
    <div class="ops-panel-head">
      <div>
        <h2>AI 对话引擎配置</h2>
        <p class="meta">支持 OpenAI 兼容接口（DeepSeek / OpenAI / 本机 Ollama）。仅影响桌边助手问答推理，不影响菜单库存与账单核算。</p>
      </div>
      <span v-if="aiStatus" class="ops-state" :class="{'ops-state-live':aiStatus.configured}">
        {{ aiStatus.configured ? `大模型在线 (${aiStatus.model_name})` : '本地规则智能引擎 (LOCAL)' }}
      </span>
    </div>

    <div class="row wrap" style="gap:8px">
      <button type="button" class="secondary small" @click="emit('applyPreset', 'deepseek')">填入 DeepSeek 预设</button>
      <button type="button" class="secondary small" @click="emit('applyPreset', 'openai')">填入 OpenAI 预设</button>
      <button type="button" class="secondary small" @click="emit('applyPreset', 'ollama')">填入本机 Ollama 预设</button>
    </div>

    <p v-if="!aiStatus?.configured" class="meta">已为您自动预填 DeepSeek 接口地址与模型（{{ aiForm.model_name || defaultModel }}），只需在下方输入 <strong>API Key</strong> 并按回车或点击「一键验证并启用」。</p>

    <form class="stack" style="max-width:620px" @submit.prevent="emit('verifyAndSave')">
      <label>接口 Base URL（需 HTTPS 或本机 localhost/127.0.0.1 HTTP）
        <input v-model.trim="aiForm.base_url" placeholder="例如 https://api.deepseek.com/v1" />
      </label>
      <label>模型名称
        <input v-model.trim="aiForm.model_name" placeholder="例如 deepseek-chat / gpt-4o-mini / qwen2.5:7b" />
      </label>
      <label>API Key {{ aiStatus?.has_api_key ? '（已安全保存在服务端，留空沿用当前密钥）' : '' }}
        <input ref="apiKeyInput" v-model.trim="aiForm.api_key" type="password" autocomplete="off" placeholder="请粘贴您的 DeepSeek API Key（本机 Ollama 可留空）" />
      </label>
      <label v-if="aiStatus?.has_api_key" class="row" style="gap:8px">
        <input v-model="aiForm.keep_existing_key" type="checkbox" style="width:auto" />
        <span>留空密钥字段时沿用服务端已有 API Key</span>
      </label>
      <div class="row wrap" style="gap:10px">
        <button type="submit" class="primary" :disabled="busy || !isDemo">{{ isDemo ? '一键验证并启用' : '仅演示模式允许在线改写' }}</button>
        <button type="button" class="secondary" :disabled="busy" @click="emit('testConnection')">仅测试连通</button>
        <button v-if="isDemo" type="button" class="secondary" :disabled="busy" @click="emit('saveConfig')">仅保存配置</button>
        <button v-if="aiStatus?.configured && isDemo" type="button" class="ops-ghost" :disabled="busy" @click="emit('disableConfig')">切回本地引擎</button>
      </div>
    </form>

    <div v-if="aiTestResult" class="ticket" :style="{borderColor: aiTestResult.ok ? '#89b77c' : '#e09a84', background: aiTestResult.ok ? '#f2faef' : '#fdf0ea'}">
      <strong>{{ aiTestResult.ok ? `✓ 连接成功（延迟 ${aiTestResult.latency_ms} ms）` : `✕ 连接失败（${aiTestResult.latency_ms} ms）` }}</strong>
      <p v-if="aiTestResult.ok" class="meta">模型 {{ aiTestResult.model_name }} 返回预览：{{ aiTestResult.reply_preview || 'OK' }}</p>
      <p v-else class="ops-warn-text">{{ aiTestResult.error }}</p>
    </div>
  </section>
</template>
