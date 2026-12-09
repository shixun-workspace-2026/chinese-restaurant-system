<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, errorText } from '../api/client'
import { useCatalogStore } from '../stores/catalog'

const props = defineProps<{ role: 'STAFF' | 'KITCHEN' | 'MEMBER'; title: string; allowRegister?: boolean }>()
const emit = defineEmits<{ signedIn: [token: string] }>()

const catalog = useCatalogStore()
const member = computed(() => props.role === 'MEMBER')
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const pending = ref(false)
const error = ref('')
const filledAccount = ref('')

interface DemoCredential {
  label: string
  tag: string
  username: string
  password: string
  desc: string
}

const DEMO_ACCOUNTS: Record<'STAFF' | 'KITCHEN' | 'MEMBER', DemoCredential[]> = {
  STAFF: [
    { label: '前厅主管（默认）', tag: '全权限', username: 'staff', password: 'table-demo-2026', desc: '开台核单 / 收款结账 / 供餐管理 / AI配置' },
    { label: '前厅迎宾副班', tag: '协作岗', username: 'staff2', password: 'table-demo-2026', desc: '开台接待 / 餐桌二维码与传菜服务处理（受限权限）' },
  ],
  KITCHEN: [
    { label: '热菜主厨（默认）', tag: '灶台', username: 'kitchen', password: 'table-demo-2026', desc: '接单制作 / 出菜叫号 / 退撤单处理' },
    { label: '出菜复核厨师', tag: '协同岗', username: 'chef', password: 'table-demo-2026', desc: '多厨位同步看板与出餐协同演示' },
  ],
  MEMBER: [
    { label: '会员甲 · 美食常客', tag: '8.8折/周二7.9折', username: '13800001101', password: '001101', desc: '已存「清淡/咸鲜」口味记忆与历史账单' },
    { label: '会员乙 · 通用体验', tag: '8.8折/周二7.9折', username: '13800001102', password: '001102', desc: '适合体验全新口味绑定与消费累省' },
    { label: '会员丙 · 体验号三', tag: '8.8折/周二7.9折', username: '13800001103', password: '001103', desc: '备选会员演示账号（支持修改密码）' },
  ],
}

const demoList = computed(() => (catalog.demoMode && mode.value === 'login' ? DEMO_ACCOUNTS[props.role] : []))

function switchMode(next: 'login' | 'register') {
  mode.value = next
  error.value = ''
}

function fillDemo(item: DemoCredential) {
  username.value = item.username
  password.value = item.password
  filledAccount.value = item.username
  error.value = ''
}

async function fillAndEnter(item: DemoCredential) {
  fillDemo(item)
  await submit()
}

async function submit() {
  pending.value = true
  error.value = ''
  try {
    const endpoint = !member.value ? '/auth/login' : mode.value === 'register' ? '/auth/member/register' : '/auth/member/login'
    const body = !member.value
      ? { username: username.value.trim(), password: password.value }
      : mode.value === 'register'
        ? { phone: username.value.trim(), ...(password.value.trim() ? { password: password.value.trim() } : {}) }
        : { phone: username.value.trim(), password: password.value }
    const result = await api<{ role: string; token: string }>(endpoint, { method: 'POST', body })
    if (result.role !== props.role) {
      await api('/auth/logout', { method: 'POST', token: result.token })
      error.value = '请使用此工作区对应的账号'
      return
    }
    emit('signedIn', result.token)
    password.value = ''
  } catch (e) {
    error.value = errorText(e)
  } finally {
    pending.value = false
  }
}

onMounted(() => {
  void catalog.load()
})
</script>

<template>
  <form class="panel sign-in" @submit.prevent="submit">
    <div class="row between wrap">
      <h2>{{ mode === 'register' && member ? '免费注册会员' : title }}</h2>
      <div v-if="member && allowRegister !== false" class="auth-tabs" role="tablist" aria-label="会员方式切换">
        <button type="button" class="link" :aria-pressed="mode === 'login'" @click="switchMode('login')">已有会员登录</button>
        <button type="button" class="link" :aria-pressed="mode === 'register'" @click="switchMode('register')">新会员注册</button>
      </div>
    </div>
    <label>{{ member ? '手机号' : '账号' }}<input v-model="username" required autocomplete="username"
      :inputmode="member ? 'tel' : undefined" :maxlength="member ? 11 : undefined" :pattern="member ? '1[3-9][0-9]{9}' : undefined"
      :placeholder="member ? '请输入手机号' : '请输入工作台账号'"></label>
    <label>{{ mode === 'register' && member ? '设置密码（选填，留空默认手机号后六位）' : '密码' }}<input v-model="password" :required="!(member && mode === 'register')" type="password"
      :minlength="member && mode === 'register' ? 6 : undefined" :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
      :placeholder="member && mode === 'register' ? '至少 6 位，或留空默认后六位' : '请输入登录密码'"></label>
    <p v-if="member && mode === 'login'" class="meta">初始密码为手机号后六位；新顾客可切至「新会员注册」。</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button class="primary" :disabled="pending">{{ member && mode === 'register' ? '注册并登录' : '登录' }}</button>

    <div v-if="demoList.length" class="demo-accounts-box" aria-label="演示体验账号列表">
      <div class="demo-box-head">
        <strong>演示体验账号</strong>
        <small>点击填入或一键快捷体验</small>
      </div>
      <div class="demo-acc-list">
        <div
          v-for="item in demoList"
          :key="item.username"
          class="demo-acc-card"
          :class="{ active: filledAccount === item.username }"
        >
          <div class="demo-acc-main">
            <div class="demo-acc-top">
              <b>{{ item.label }}</b>
              <span class="demo-acc-tag">{{ item.tag }}</span>
            </div>
            <div class="demo-acc-creds">
              <span>{{ member ? '手机号' : '账号' }}：<code>{{ item.username }}</code></span>
              <span>密码：<code>{{ item.password }}</code></span>
            </div>
            <small class="demo-acc-desc">{{ item.desc }}</small>
          </div>
          <div class="demo-acc-actions">
            <button type="button" class="secondary small" :disabled="pending" @click="fillDemo(item)">填入</button>
            <button type="button" class="primary small" :disabled="pending" @click="fillAndEnter(item)">一键进入</button>
          </div>
        </div>
      </div>
    </div>
  </form>
</template>

<style scoped>
.demo-accounts-box{margin-top:8px;padding:12px 13px;border-radius:12px;background:#faf5e8;border:1px solid #e4d6b8;display:grid;gap:9px}
.demo-box-head{display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
.demo-box-head strong{font-size:.86rem;color:#583e1f}
.demo-box-head small{font-size:.74rem;color:#856c47}
.demo-acc-list{display:grid;gap:8px}
.demo-acc-card{display:flex;justify-content:space-between;align-items:center;gap:10px;padding:9px 10px;border-radius:9px;background:#fffdf8;border:1px solid #e7decb;flex-wrap:wrap}
.demo-acc-card.active{border-color:#b84c28;background:#fff8f4}
.demo-acc-main{display:grid;gap:3px;min-width:0;flex:1}
.demo-acc-top{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.demo-acc-top b{font-size:.83rem;color:#2c2419}
.demo-acc-tag{padding:1px 7px;border-radius:999px;background:#f2e7d2;color:#734c20;font-size:.7rem;font-weight:700}
.demo-acc-creds{display:flex;gap:10px;flex-wrap:wrap;font-size:.77rem;color:#554835}
.demo-acc-creds code{background:#f3ede0;padding:1px 5px;border-radius:4px;font-family:ui-monospace,Consolas,monospace;color:#933519}
.demo-acc-desc{font-size:.72rem;color:#766b59}
.demo-acc-actions{display:flex;gap:6px;flex:none}
</style>
