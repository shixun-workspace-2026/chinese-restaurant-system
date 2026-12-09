<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import QRCode from 'qrcode'
import { api, ApiError, errorText, money, openAuthorizedEventSource } from '../../api/client'
import SignIn from '../../components/SignIn.vue'
import StaffAiConfigPanel from '../../components/staff/StaffAiConfigPanel.vue'
import StaffDialogs, { type ActionPromptData, type CheckoutModalData } from '../../components/staff/StaffDialogs.vue'
import StaffSettlementsPanel from '../../components/staff/StaffSettlementsPanel.vue'
import StaffStockPanel from '../../components/staff/StaffStockPanel.vue'
import { useCatalogStore } from '../../stores/catalog'
import type { AgentConfigStatus, AgentTestResult, Dish, Flag, Item, SettlementsResponse, StaffProfile, VisitState } from '../../types/restaurant'
import { discountName, discountRate, labels } from '../../types/restaurant'
import '../../styles/ops.css'

interface Table {
  table_code: string
  display_name: string
  session_id: number | null
  guest_count: number | null
  is_member?: number | boolean
  phone_bound?: number | boolean
  pending_orders: number
  pending_requests: number
  pending_checkout?: number
  invite?: string | null
}
interface Audit { event_code: string; object_kind: string; object_id: number; actor: string | null; happened_at: string }

const token = ref(localStorage.getItem('restaurantStaff') || '')
const tables = ref<Table[]>([])
const state = ref<(VisitState & { audit: Audit[] }) | null>(null)
const selected = ref<number | null>(null)
const notice = ref('')
const busy = ref(false)
const people = ref(4)
const section = ref<'floor' | 'stock' | 'settlements' | 'ai'>('floor')
const isDemo = ref(false)
const catalogStore = useCatalogStore()
const DEFAULT_DEEPSEEK_BASE = 'https://api.deepseek.com/v1'
const DEFAULT_DEEPSEEK_MODEL = 'deepseek-chat'
const route = useRoute()
const aiStatus = ref<AgentConfigStatus | null>(null)
const aiForm = ref({ base_url: DEFAULT_DEEPSEEK_BASE, model_name: DEFAULT_DEEPSEEK_MODEL, api_key: '', keep_existing_key: true })
const aiTestResult = ref<AgentTestResult | null>(null)
const aiPanelRef = ref<InstanceType<typeof StaffAiConfigPanel> | null>(null)
const dialogsRef = ref<InstanceType<typeof StaffDialogs> | null>(null)
const settlementData = ref<SettlementsResponse | null>(null)
const stock = ref<Dish[]>([])
const flags = ref<Flag[]>([])
const search = ref('')
const stockCategory = ref('')
const stockFilter = ref<'all' | 'low' | 'unverified'>('all')
const changed = ref<Dish | null>(null)
const stockForm = ref({ quantity: 0, price: 0, listed: true })
const recipe = ref({ ingredients: '', sauces: '', stocks: '', summary: '', reference: '', contains: [] as string[], checked: [] as string[], controlled: [] as string[] })
const lot = ref({ ingredient: '', code: '', origin: '', label: '' })
const showAudit = ref(false)
const showAiTraces = ref(false)
const staffProfile = ref<StaffProfile | null>(null)
const isManager = computed(() => staffProfile.value?.staff_tier === 'MANAGER')
const qr = ref<{ tableCode: string; sessionId: number; url: string; image: string } | null>(null)
const qrFeedback = ref('')
const checkout = ref<CheckoutModalData | null>(null)
const checkoutFeedback = ref('')
const actionPrompt = ref<ActionPromptData | null>(null)
let pendingPromptAction: ((reason: string) => Promise<void>) | null = null
let timer: ReturnType<typeof setInterval> | undefined
let staffStream: EventSource | null = null
let streamForToken = ''

const isLocalOrigin = computed(() => ['127.0.0.1', 'localhost'].includes(location.hostname))
const stockCategories = computed(() => [...new Set(stock.value.map((x) => x.menu_category))])
const shownStock = computed(() =>
  stock.value.filter(
    (x) =>
      (!search.value || x.name.includes(search.value) || x.dish_code.includes(search.value)) &&
      (!stockCategory.value || x.menu_category === stockCategory.value) &&
      (stockFilter.value === 'all' || (stockFilter.value === 'low' ? x.available_qty < 5 : !x.verified_recipe))
  )
)
const diningCount = computed(() => tables.value.filter((t) => t.session_id !== null).length)
const pendingServices = computed(() => tables.value.reduce((sum, t) => sum + t.pending_requests, 0))
const pendingForTable = computed(() => state.value?.requests.filter((r) => r.status === 'PENDING').length ?? 0)
const selectedInviteUrl = computed(() => {
  const row = tables.value.find((t) => t.session_id && t.session_id === selected.value)
  return row?.invite ? tableLink(row.table_code, row.invite) : ''
})

function staffApi<T>(path: string, method = 'GET', body?: unknown) {
  return api<T>('/staff' + path, { token: token.value, method, body })
}
function stopStaffStream() {
  staffStream?.close()
  staffStream = null
  streamForToken = ''
}
async function connectStaffStream() {
  const current = token.value
  if (!current || typeof EventSource === 'undefined') return
  if (staffStream && streamForToken === current) return
  stopStaffStream()
  streamForToken = current
  try {
    const source = await openAuthorizedEventSource('STAFF', '/staff/events', current)
    if (token.value !== current || streamForToken !== current) {
      source.close()
      return
    }
    source.addEventListener('sync', () => {
      if (token.value !== current || busy.value) return
      if (section.value === 'floor') refresh().catch(() => {})
      else if (section.value === 'settlements') void Promise.all([refreshTablesOnly(), loadSettlements()]).catch(() => {})
      else void refreshTablesOnly().catch(() => {})
    })
    staffStream = source
  } catch {
    if (streamForToken === current) streamForToken = ''
  }
}
async function refreshTablesOnly() {
  tables.value = await staffApi<Table[]>('/tables')
}
async function loadStaffProfile() {
  if (!token.value) return
  staffProfile.value = await api<StaffProfile>('/auth/me', { token: token.value })
}
async function refresh() {
  if (!staffProfile.value) await loadStaffProfile()
  if (staffProfile.value && !isManager.value && section.value !== 'floor') section.value = 'floor'
  await refreshTablesOnly()
  if (qr.value && !tables.value.some((t) => t.session_id === qr.value?.sessionId)) qr.value = null
  if (selected.value && tables.value.some((t) => t.session_id === selected.value)) {
    state.value = await staffApi<VisitState & { audit: Audit[] }>('/visits/' + selected.value)
  } else {
    selected.value = null
    state.value = null
  }
  void connectStaffStream()
}
async function loadSettlements() {
  settlementData.value = await staffApi<SettlementsResponse>('/settlements')
}
async function openSettlements() {
  section.value = 'settlements'
  await run(loadSettlements)
}
async function openAiConfig() {
  section.value = 'ai'
  aiTestResult.value = null
  await run(async () => {
    const status = await staffApi<AgentConfigStatus>('/agent-config')
    aiStatus.value = status
    aiForm.value = {
      base_url: status.base_url || DEFAULT_DEEPSEEK_BASE,
      model_name: status.model_name || DEFAULT_DEEPSEEK_MODEL,
      api_key: '',
      keep_existing_key: status.has_api_key,
    }
  })
  if (!aiStatus.value?.has_api_key) {
    await nextTick()
    aiPanelRef.value?.focusApiKey()
  }
}
function applyAiPreset(preset: 'deepseek' | 'openai' | 'ollama') {
  if (preset === 'deepseek') {
    aiForm.value.base_url = DEFAULT_DEEPSEEK_BASE
    aiForm.value.model_name = DEFAULT_DEEPSEEK_MODEL
  } else if (preset === 'openai') {
    aiForm.value.base_url = 'https://api.openai.com/v1'
    aiForm.value.model_name = 'gpt-4o-mini'
  } else {
    aiForm.value.base_url = 'http://127.0.0.1:11434/v1'
    aiForm.value.model_name = 'qwen2.5:7b'
  }
  aiTestResult.value = null
}
async function persistAiConfig(successNotice?: string) {
  aiStatus.value = await staffApi<AgentConfigStatus>('/agent-config', 'PUT', aiForm.value)
  aiForm.value.api_key = ''
  aiForm.value.keep_existing_key = aiStatus.value.has_api_key
  await catalogStore.load(true)
  notice.value = successNotice || (aiStatus.value.configured ? `已切换至外部大模型 ${aiStatus.value.model_name}` : '已切换回本地智能点餐引擎')
}
async function testAiConnection() {
  aiTestResult.value = null
  await run(async () => {
    aiTestResult.value = await staffApi<AgentTestResult>('/agent-config/test', 'POST', aiForm.value)
  })
}
async function saveAiConfig() {
  await run(() => persistAiConfig())
}
async function verifyAndSaveAiConfig() {
  const base = aiForm.value.base_url.trim().toLowerCase()
  const isLocalHttp = base.startsWith('http://127.0.0.1') || base.startsWith('http://localhost')
  if (!aiForm.value.api_key && !aiForm.value.keep_existing_key && !isLocalHttp) {
    notice.value = '请先输入 API Key'
    await nextTick()
    aiPanelRef.value?.focusApiKey()
    return
  }
  aiTestResult.value = null
  await run(async () => {
    const result = await staffApi<AgentTestResult>('/agent-config/test', 'POST', aiForm.value)
    aiTestResult.value = result
    if (!result.ok) {
      notice.value = '模型连通测试未通过，请检查 API Key 或网络后再试'
      return
    }
    await persistAiConfig(`✓ 已验证连通并启用外部大模型 ${result.model_name}`)
  })
}
async function disableAiConfig() {
  aiForm.value = { base_url: '', model_name: '', api_key: '', keep_existing_key: false }
  await run(() => persistAiConfig())
  aiForm.value.base_url = DEFAULT_DEEPSEEK_BASE
  aiForm.value.model_name = DEFAULT_DEEPSEEK_MODEL
}
async function openInitialSection() {
  if (!token.value) return
  const target = typeof route.query.section === 'string' ? route.query.section : ''
  if (!target) return
  if (!isManager.value) {
    notice.value = '当前为前厅协作岗，仅支持餐桌与服务处理'
    return
  }
  if (target === 'ai') await openAiConfig()
  else if (target === 'stock') await openStock()
  else if (target === 'settlements') await openSettlements()
}
async function askWithModal(meta: ActionPromptData, handler: (reason: string) => Promise<void>) {
  if (busy.value) return
  actionPrompt.value = meta
  pendingPromptAction = handler
  await nextTick()
  dialogsRef.value?.showActionPromptModal()
}
async function executePromptAction(reason: string) {
  const fn = pendingPromptAction
  dialogsRef.value?.closeActionPromptModal()
  actionPrompt.value = null
  pendingPromptAction = null
  if (fn) await fn(reason)
}
function clearPromptAction() {
  actionPrompt.value = null
  pendingPromptAction = null
}
function resetDemoScene() {
  void askWithModal(
    {
      title: '恢复演示标准场景',
      description: '确认将演示餐桌恢复为初始标准状态？当前演示桌台未结账会话将一并清理（已保存的大模型配置会保留）。',
      requireReason: false,
      confirmLabel: '确认重置',
    },
    async () => {
      await run(async () => {
        await staffApi('/demo/reset', 'POST')
        selected.value = null
        state.value = null
        qr.value = null
        await refresh()
        if (section.value === 'settlements') await loadSettlements()
        if (section.value === 'stock') await loadStock()
        notice.value = '演示场景已恢复为初始标准状态。'
      })
    }
  )
}
async function run(f: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  notice.value = ''
  try {
    await f()
  } catch (e) {
    notice.value = errorText(e)
    if (e instanceof ApiError && e.status === 401) signOut()
    else if (e instanceof ApiError && e.status === 409) await refresh().catch(() => {})
  } finally {
    busy.value = false
  }
}
async function signIn(value: string) {
  token.value = value
  localStorage.setItem('restaurantStaff', value)
  await run(refresh)
  await openInitialSection()
}
function signOut() {
  stopStaffStream()
  if (token.value) void api('/auth/logout', { method: 'POST', token: token.value }).catch(() => {})
  token.value = ''
  localStorage.removeItem('restaurantStaff')
  staffProfile.value = null
  showAiTraces.value = false
  section.value = 'floor'
  tables.value = []
  state.value = null
  settlementData.value = null
  selected.value = null
  changed.value = null
  qr.value = null
  dialogsRef.value?.closeCheckoutModal()
  dialogsRef.value?.closeActionPromptModal()
  checkout.value = null
  clearPromptAction()
  section.value = 'floor'
}
async function select(t: Table) {
  await run(async () => {
    selected.value = t.session_id
    if (selected.value) await refresh()
    else state.value = null
  })
}
async function open(t: Table) {
  await run(async () => {
    const r = await staffApi<{ table_code: string; invite: string; session_id: number }>('/tables/' + t.table_code + '/open', 'POST', { guest_count: Number(people.value) })
    selected.value = r.session_id
    await refresh()
    notice.value = t.display_name + '已开台，可出示入桌二维码。'
  })
}
async function confirm(id: number) {
  await run(async () => {
    await staffApi('/orders/' + id + '/confirm', 'POST')
    await refresh()
    notice.value = '已确认，后厨收到任务'
  })
}
async function updateItem(i: Item, action: 'serve' | 'cancel' | 'abort') {
  if (action === 'serve') {
    await run(async () => {
      await staffApi('/items/' + i.id + '/serve', 'POST', { expected_version: i.state_version, reason: '' })
      await refresh()
    })
    return
  }
  await askWithModal(
    {
      title: action === 'cancel' ? `撤销「${i.name}」` : `终止出品「${i.name}」`,
      description: action === 'cancel' ? '菜品尚在待制作队列，撤销后当日库存将自动回补。' : '将通知本桌与后厨停止该菜品当前制作或传菜。',
      requireReason: true,
      confirmLabel: action === 'cancel' ? '确认撤销' : '确认终止',
      placeholder: action === 'cancel' ? '例如：顾客改换其他菜品' : '例如：原料临时短缺或顾客退菜',
    },
    async (reason) => {
      await run(async () => {
        await staffApi('/items/' + i.id + '/' + action, 'POST', { expected_version: i.state_version, reason })
        await refresh()
      })
    }
  )
}
async function updateService(id: number, action: 'done' | 'cancel') {
  if (action === 'done') {
    await run(async () => {
      await staffApi('/services/' + id + '/done', 'POST', { expected_version: 1, reason: '' })
      await refresh()
    })
    return
  }
  await askWithModal(
    {
      title: '取消该桌边服务请求',
      description: '取消原因将记录到本餐状态并同步至顾客端。',
      requireReason: true,
      confirmLabel: '确认取消',
      placeholder: '例如：现场暂缺或顾客已口头取消',
    },
    async (reason) => {
      await run(async () => {
        await staffApi('/services/' + id + '/cancel', 'POST', { expected_version: 1, reason })
        await refresh()
      })
    }
  )
}
async function openCheckout() {
  if (!state.value || busy.value || dialogsRef.value?.isCheckoutOpen()) return
  const { visit, bill, batches } = state.value
  const items = batches
    .filter((b) => b.status === 'CONFIRMED')
    .flatMap((b) => b.items)
    .filter((i) => !['CANCELLED', 'ABORTED'].includes(i.kitchen_state))
    .map((i) => ({ name: i.name, quantity: i.quantity, price_fen: i.price_fen }))
  checkout.value = {
    visitId: visit.id,
    version: visit.bill_version,
    tableName: visit.display_name,
    payable: bill.payable_fen,
    subtotal: bill.subtotal_fen,
    discount: bill.discount_fen,
    discountLabel: discountName[bill.discount_kind],
    discountRateLabel: discountRate(bill),
    items,
  }
  checkoutFeedback.value = ''
  await nextTick()
  dialogsRef.value?.showCheckoutModal()
}
async function settle() {
  const quote = checkout.value
  if (!quote || busy.value) return
  checkoutFeedback.value = ''
  await run(async () => {
    try {
      await staffApi('/visits/' + quote.visitId + '/close', 'POST', {
        expected_version: quote.version,
        reason: '',
        payment_confirmed: quote.payable > 0,
      })
    } catch (e) {
      if (e instanceof ApiError && (e.status === 401 || e.status === 409)) dialogsRef.value?.closeCheckoutModal()
      else checkoutFeedback.value = errorText(e)
      throw e
    }
    dialogsRef.value?.closeCheckoutModal()
    state.value = null
    selected.value = null
    await refresh()
    notice.value = quote.payable > 0 ? '已记录收款 ' + money(quote.payable) + '，本桌已关台。' : '已关台。'
  })
}
async function loadStock() {
  const res = await staffApi<{ dishes: Dish[]; flags: Flag[] }>('/stock')
  stock.value = res.dishes
  flags.value = res.flags
}
async function openStock() {
  section.value = 'stock'
  await run(loadStock)
}
function edit(d: Dish) {
  changed.value = d
  stockForm.value = { quantity: d.available_qty, price: d.price_fen / 100, listed: Boolean(d.is_listed) }
  recipe.value = { ingredients: '', sauces: '', stocks: '', summary: '', reference: '', contains: [], checked: [], controlled: [] }
  lot.value = { ingredient: '', code: '', origin: '', label: '' }
}
async function saveStock() {
  await run(async () => {
    if (!changed.value) return
    await staffApi('/stock/' + changed.value.id, 'PUT', {
      available_qty: Number(stockForm.value.quantity),
      price_fen: Math.round(Number(stockForm.value.price) * 100),
      is_listed: stockForm.value.listed,
      version_no: changed.value.version_no,
    })
    const id = changed.value.id
    await loadStock()
    changed.value = stock.value.find((d) => d.id === id) || null
    notice.value = '营业日供餐已更新'
  })
}
async function saveRecipe() {
  await run(async () => {
    if (!changed.value) return
    await staffApi('/stock/' + changed.value.id + '/recipe', 'POST', {
      ingredients: recipe.value.ingredients.split(/[、,，\n]+/).map((s) => s.trim()).filter(Boolean),
      sauces: recipe.value.sauces.split(/[、,，]+/).map((s) => s.trim()).filter(Boolean),
      stocks: recipe.value.stocks.split(/[、,，]+/).map((s) => s.trim()).filter(Boolean),
      public_summary: recipe.value.summary,
      evidence_ref: recipe.value.reference,
      flags: recipe.value.contains,
      checked_flags: recipe.value.checked,
      controlled_flags: recipe.value.controlled.filter((f) => recipe.value.checked.includes(f) && !recipe.value.contains.includes(f)),
    })
    const id = changed.value.id
    await loadStock()
    changed.value = stock.value.find((d) => d.id === id) || null
    notice.value = '已绑定今日供餐的新核验配方'
  })
}
async function saveLot() {
  await run(async () => {
    if (!changed.value) return
    await staffApi('/stock/' + changed.value.id + '/lots', 'POST', {
      ingredient: lot.value.ingredient,
      lot_code: lot.value.code,
      origin_label: lot.value.origin,
      public_label: lot.value.label,
    })
    const id = changed.value.id
    await loadStock()
    changed.value = stock.value.find((d) => d.id === id) || null
    notice.value = '供餐批次已绑定，历史订单保留原记录'
  })
}
function tableLink(tableCode: string, invite: string) {
  const url = new URL('/order', location.origin)
  url.searchParams.set('table', tableCode)
  url.searchParams.set('invite', invite)
  return url.href
}
async function showQr(t: Table) {
  const { table_code: tableCode, session_id: sessionId, invite } = t
  if (!sessionId || !invite) return
  await run(async () => {
    const url = tableLink(tableCode, invite)
    qrFeedback.value = ''
    qr.value = { tableCode, sessionId, url, image: await QRCode.toDataURL(url, { width: 320, margin: 2 }) }
  })
}
async function copyLink() {
  if (!qr.value) return
  try {
    await navigator.clipboard.writeText(qr.value.url)
    qrFeedback.value = '已复制点餐链接。'
  } catch {
    qrFeedback.value = '请右键点餐链接并选择复制。'
  }
}
onMounted(async () => {
  void api<{ demo?: boolean }>('/catalog').then((res) => { isDemo.value = Boolean(res.demo) }).catch(() => {})
  if (token.value) {
    await run(refresh)
    await openInitialSection()
  }
  timer = setInterval(() => {
    if (!token.value || busy.value) return
    if (section.value === 'floor') refresh().catch(() => {})
    else if (section.value === 'settlements') void loadSettlements().catch(() => {})
  }, 12000)
})
onUnmounted(() => {
  clearInterval(timer)
  stopStaffStream()
})
</script>

<template>
  <div class="ops-page">
    <header class="ops-header">
      <div>
        <p class="ops-caption">门店运营</p>
        <h1>前厅工作台</h1>
        <p v-if="token" class="ops-subhead">
          <template v-if="staffProfile">{{ isManager ? '前厅主管' : '前厅协作' }}（{{ staffProfile.username }}）· </template>开台、桌边服务与核单
        </p>
      </div>
      <div class="ops-header-actions">
        <nav class="ops-nav-links" aria-label="三端切换">
          <RouterLink to="/">首页</RouterLink>
          <RouterLink to="/order">顾客点餐</RouterLink>
          <RouterLink to="/kitchen">后厨看板</RouterLink>
        </nav>
        <span v-if="token && state" class="ops-date">{{ state.visit.business_date }}</span>
        <button v-if="token && isDemo && isManager" type="button" class="ops-ghost" :disabled="busy" @click="resetDemoScene">重置演示场景</button>
        <button v-if="token" type="button" class="ops-ghost" @click="signOut">退出</button>
      </div>
    </header>

    <p v-if="notice" class="notice ops-notice" role="status">{{ notice }}</p>
    <div v-if="!token" class="ops-login">
      <SignIn title="前厅登录" role="STAFF" @signed-in="signIn" />
    </div>
    <template v-else>
      <div class="ops-command">
        <nav class="ops-switch" aria-label="前厅功能">
          <button :aria-pressed="section==='floor'" @click="section='floor';run(refresh)">餐桌与服务</button>
          <button v-if="isManager" :aria-pressed="section==='stock'" @click="openStock">菜单与供餐</button>
          <button v-if="isManager" :aria-pressed="section==='settlements'" @click="openSettlements">营收账单</button>
          <button v-if="isManager" :aria-pressed="section==='ai'" @click="openAiConfig">AI 引擎配置</button>
        </nav>
        <dl class="ops-metrics" aria-label="堂食概况">
          <div><dt>用餐中</dt><dd>{{ diningCount }}</dd></div>
          <div><dt>空桌</dt><dd>{{ tables.length-diningCount }}</dd></div>
          <div><dt>待处理服务</dt><dd>{{ pendingServices }}</dd></div>
        </dl>
      </div>

      <div v-if="section==='floor'" class="ops-columns">
        <aside class="ops-panel ops-tableboard" aria-label="餐桌列表">
          <div class="ops-panel-head">
            <h2>餐桌</h2>
            <label class="ops-people">开台人数 <input v-model="people" type="number" min="1" max="20"></label>
          </div>
          <ul v-if="tables.length" class="ops-table-list">
            <li v-for="t in tables" :key="t.table_code" class="ticket ops-table" :class="{'ops-selected':t.session_id&&t.session_id===selected}">
              <div class="row between">
                <b>{{ t.display_name }}</b>
                <span class="ops-state" :class="{'ops-state-live':t.session_id}">{{ t.session_id ? t.guest_count+' 人用餐中' : '空桌' }}</span>
              </div>
              <div v-if="t.session_id" class="ops-table-meta">
                <span v-if="t.is_member" class="ops-member-chip">会员</span>
                <span v-else-if="t.phone_bound">已绑手机</span>
                <span v-if="t.pending_orders">待确认 {{ t.pending_orders }}</span>
                <span v-if="t.pending_checkout" class="ops-warn-text">待结账</span>
                <span :class="{'ops-warn-text':t.pending_requests}">桌边待办 {{ t.pending_requests }}</span>
              </div>
              <div class="ops-table-actions">
                <button class="primary small" :disabled="busy" @click="t.session_id?select(t):open(t)">{{ t.session_id?'打开餐桌':'开台' }}</button>
                <button v-if="t.session_id && t.invite" class="secondary small" :disabled="busy" @click="showQr(t)">餐桌二维码</button>
              </div>
            </li>
          </ul>
          <p v-else class="ops-empty">暂无可用餐桌。</p>
        </aside>
        <section v-if="!state" class="ops-panel ops-empty-desktop" aria-label="餐桌详情">
          <h2>餐桌详情</h2>
          <p>开台或选择用餐中的餐桌，即可查看订单和桌边服务。</p>
        </section>
        <section v-else class="ops-panel ops-receipt" aria-label="当前餐单">
          <header class="ops-panel-head ops-receipt-head">
            <div>
              <p class="ops-caption">
                {{ state.visit.guest_count }} 人用餐 · {{ state.visit.is_member ? '会员桌' : (state.visit.phone_bound ? '普通顾客（已绑手机）' : '普通顾客') }}
                <template v-if="state.visit.dining_context"> · {{ state.visit.dining_context }}</template>
              </p>
              <h2>{{ state.visit.display_name }} 餐单</h2>
            </div>
            <div class="ops-total"><span>本餐应收</span><strong>{{ money(state.bill.payable_fen) }}</strong></div>
          </header>
          <dl class="ops-bill" aria-label="折扣账单">
            <div><dt>菜品原价</dt><dd>{{ money(state.bill.subtotal_fen) }}</dd></div>
            <div><dt>{{ discountName[state.bill.discount_kind] }}</dt><dd>{{ discountRate(state.bill) }}</dd></div>
            <div><dt>本餐优惠</dt><dd>{{ money(state.bill.discount_fen) }}</dd></div>
          </dl>
          <div v-if="state.visit.taste_groups?.length || state.visit.preferred_cuisine || state.visit.avoid_spicy" class="diet-strip ops-diet">
            <b>桌边口味</b>
            <span v-if="state.visit.preferred_cuisine">{{ state.visit.preferred_cuisine }}</span>
            <span v-if="state.visit.avoid_spicy">少辣优先</span>
            <span v-for="taste in state.visit.taste_groups" :key="taste">{{ taste }}</span>
          </div>
          <div v-if="state.draft.items.length" class="diet-strip ops-diet ops-draft-preview">
            <b>顾客选菜中（未送厨草稿）</b>
            <span>{{ state.draft.items.map(i=>`${i.name} × ${i.quantity}`).join('、') }}</span>
          </div>
          <div v-if="state.diet_notes?.length" class="diet-strip ops-diet">
            <b>本桌饮食备注</b>
            <span v-for="note in state.diet_notes" :key="note.name">{{ note.exclusion_kind==='ALLERGY'?'过敏':'忌口' }} · {{ note.name }}</span>
          </div>
          <div class="ops-receipt-body">
            <section class="ops-batches" aria-label="点餐批次">
              <div class="ops-minor-head"><h3>点餐批次</h3><span>{{ state.batches.length }} 批</span></div>
              <p v-if="!state.batches.length" class="ops-empty">这桌还没有订单。</p>
              <article v-for="b in state.batches" :key="b.id" class="ticket ops-batch">
                <div class="row between">
                  <b>批次 {{ b.id }}</b>
                  <span class="ops-state" :class="{'ops-state-live':b.status==='CONFIRMED'}">
                    {{ labels[b.status] }} {{ b.return_reason ? labels[b.return_reason] || b.return_reason : '' }}
                  </span>
                </div>
                <div v-for="i in b.items" :key="i.id" class="ticket-item ops-item">
                  <div class="ops-item-main">
                    <b>{{ i.name }} <span>× {{ i.quantity }}</span></b>
                    <span v-if="i.diet_matches?.length" class="badge warn">含 {{ i.diet_matches.join('、') }}</span>
                    <span v-if="b.status==='CONFIRMED'" class="ops-item-stage">{{ labels[i.kitchen_state] }}</span>
                  </div>
                  <div class="ops-item-actions">
                    <span>{{ money(i.price_fen*i.quantity) }}</span>
                    <button v-if="b.status==='CONFIRMED'&&i.kitchen_state==='READY'" class="primary small" :disabled="busy" @click="updateItem(i,'serve')">已送达</button>
                    <button v-if="isManager&&b.status==='CONFIRMED'&&i.kitchen_state==='QUEUED'" class="link" :disabled="busy" @click="updateItem(i,'cancel')">撤销</button>
                    <button v-if="isManager&&b.status==='CONFIRMED'&&['COOKING','READY'].includes(i.kitchen_state)" class="link" :disabled="busy" @click="updateItem(i,'abort')">终止出品</button>
                  </div>
                </div>
                <button v-if="isManager&&b.status==='SUBMITTED'" class="primary small" :disabled="busy" @click="confirm(b.id)">处理旧单并送厨房</button>
              </article>
            </section>
            <section class="ops-service-board" aria-label="桌边服务">
              <div class="ops-minor-head"><h3>桌边服务</h3><span>{{ pendingForTable }} 项待处理</span></div>
              <p v-if="!state.requests.length" class="ops-empty">暂无服务请求。</p>
              <article v-for="r in state.requests" :key="r.id" class="ops-service">
                <div class="row between wrap">
                  <b>{{ labels[r.request_kind] }} {{ r.dish_name || '' }}</b>
                  <span class="ops-state" :class="{'ops-state-warm':r.status==='PENDING'}">{{ labels[r.status] }}</span>
                </div>
                <div v-if="r.status==='PENDING'" class="row wrap">
                  <button class="primary small" :disabled="busy" @click="updateService(r.id,'done')">完成</button>
                  <button class="link" :disabled="busy" @click="updateService(r.id,'cancel')">取消</button>
                </div>
              </article>
            </section>
          </div>
          <footer class="ops-receipt-actions">
            <a v-if="selectedInviteUrl" :href="selectedInviteUrl" target="_blank" rel="noopener noreferrer" class="secondary">打开该桌点餐页 ↗</a>
            <button class="secondary" :aria-expanded="showAudit" @click="showAudit=!showAudit">审计记录</button>
            <button class="secondary" :aria-expanded="showAiTraces" @click="showAiTraces=!showAiTraces">AI 调用依据</button>
            <button v-if="isManager" class="primary" :disabled="busy" @click="openCheckout">核单关台</button>
          </footer>
          <div v-if="showAudit" class="ops-audit">
            <p v-if="!state.audit.length" class="ops-empty">暂无审计记录。</p>
            <p v-for="(event,index) in state.audit" :key="index">
              <time>{{ event.happened_at }}</time><b>{{ event.event_code }}</b><span>{{ event.actor || '顾客' }}</span>
            </p>
          </div>
          <div v-if="showAiTraces" class="ops-audit">
            <p v-if="!state.ai_traces?.length" class="ops-empty">暂无 AI 调用或依据核验记录（对话原文已脱敏留痕）。</p>
            <p v-for="(trace,index) in state.ai_traces || []" :key="index">
              <time>{{ trace.happened_at }}</time><b>{{ trace.label }}</b><span>{{ trace.dish_name || trace.evidence_ref || trace.event_code }}</span>
            </p>
          </div>
        </section>
      </div>

      <StaffStockPanel
        v-else-if="isManager&&section==='stock'"
        v-model:search="search"
        v-model:stock-category="stockCategory"
        v-model:stock-filter="stockFilter"
        v-model:stock-form="stockForm"
        v-model:recipe="recipe"
        v-model:lot="lot"
        :shown-stock="shownStock"
        :stock-categories="stockCategories"
        :changed="changed"
        :flags="flags"
        :busy="busy"
        @edit="edit"
        @save-stock="saveStock"
        @save-lot="saveLot"
        @save-recipe="saveRecipe"
      />

      <StaffSettlementsPanel v-else-if="isManager&&section==='settlements'" :settlement-data="settlementData" />

      <StaffAiConfigPanel
        v-else-if="isManager&&section==='ai'"
        ref="aiPanelRef"
        v-model="aiForm"
        :ai-status="aiStatus"
        :ai-test-result="aiTestResult"
        :busy="busy"
        :is-demo="isDemo"
        :default-model="DEFAULT_DEEPSEEK_MODEL"
        @apply-preset="applyAiPreset"
        @verify-and-save="verifyAndSaveAiConfig"
        @test-connection="testAiConnection"
        @save-config="saveAiConfig"
        @disable-config="disableAiConfig"
      />

      <StaffDialogs
        ref="dialogsRef"
        :qr="qr"
        :qr-feedback="qrFeedback"
        :is-local-origin="isLocalOrigin"
        :checkout="checkout"
        :checkout-feedback="checkoutFeedback"
        :action-prompt="actionPrompt"
        :busy="busy"
        @close-qr="qr=null"
        @copy-link="copyLink"
        @close-checkout="checkout=null"
        @settle="settle"
        @close-action-prompt="clearPromptAction"
        @submit-action-prompt="executePromptAction"
      />
    </template>
  </div>
</template>
