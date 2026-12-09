<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, ApiError, errorText, money, openAuthorizedEventSource } from '../../api/client'
import DraftCapsuleBar from '../../components/guest/DraftCapsuleBar.vue'
import GuestChatTurn from '../../components/guest/GuestChatTurn.vue'
import GuestModals from '../../components/guest/GuestModals.vue'
import GuestSummaryRail from '../../components/guest/GuestSummaryRail.vue'
import type { CheckoutResult } from '../../components/guest/CheckoutLedgerCard.vue'
import type {
  AgentReply,
  Chat,
  ClarifyResult,
  DraftCardResult,
  Effect,
  GuestPanel,
  ItemSelection,
  Profile,
  ServiceProposal,
} from '../../components/guest/types'
import { useCatalogStore } from '../../stores/catalog'
import { useTableStore } from '../../stores/table'
import type { Dish, Evidence, Flag, Plan, Taste, TasteGroup, VisitState } from '../../types/restaurant'
import { discountName, discountRate, stripNotePrefixes, tasteGroupNames } from '../../types/restaurant'
import './workspace.css'

const catalogStore = useCatalogStore()
const tableStore = useTableStore()
const stripAck = stripNotePrefixes

const route = useRoute()
const token = ref(localStorage.getItem('restaurantGuest') || '')
const profileToken = ref(localStorage.getItem('restaurantMember') || '')
const phone = ref('')
const state = ref<VisitState | null>(null)
const dishes = ref<Dish[]>([])
const tastes = ref<Taste[]>([])
const menuTasteGroups = ref<TasteGroup[]>([])
const flags = ref<Flag[]>([])
const panel = ref<GuestPanel | null>(null)
const panelLabels: Record<GuestPanel, string> = {
  cart: '本桌餐单',
  progress: '出菜进度',
  settings: '本餐偏好',
  member: '会员服务',
  evidence: '配料与来源',
  phone: '绑定本餐手机号',
}
const requestedTable = typeof route.query.table === 'string' ? route.query.table.toUpperCase() : ''
const invite = typeof route.query.invite === 'string' ? route.query.invite : ''
const menuTarget = invite ? { path: '/menu', query: { table: requestedTable, invite } } : '/menu'
const joinRequest = ref('')
const guestClosed = ref(false)
const composer = ref<HTMLTextAreaElement | null>(null)
const streamText = ref('')
const streamStatus = ref('')
const showSummaryRail = ref(true)
const dialogue = ref<HTMLElement | null>(null)
const chatEnd = ref<HTMLElement | null>(null)
const followsLatest = ref(true)
const draftNeedsReview = ref(false)
const lastMessage = ref<{ text: string; id: string } | null>(null)
const notice = ref('')
const busy = ref(false)
const form = ref({ people: 4, budget: 200, context: '朋友聚餐', tastes: [] as number[], lessSpicy: false, flags: [] as string[], avoids: [] as string[] })
const evidence = ref<Evidence | null>(null)
const chat = ref<Chat[]>([])
const message = ref('')
const previousSuggestions = ref(new Set<Effect>())
const sentServices = ref(new Set<Effect>())
const profile = ref<Profile | null>(null)
const lastSubmit = ref<{ id: number; version: number; request: string } | null>(null)
let timer: ReturnType<typeof setInterval> | undefined
let refreshVersion = 0
let activeStream: AbortController | null = null
let guestStream: EventSource | null = null
let streamForToken = ''

const dishTotal = computed(() => state.value?.draft.items.reduce((sum, i) => sum + i.quantity, 0) || 0)
const cartTotal = computed(() => state.value?.draft.items.reduce((total, i) => total + i.quantity * i.price_fen, 0) || 0)
const estimated = computed(() => state.value?.estimated_bill?.payable_fen ?? (state.value?.confirmed_total_fen || 0) + cartTotal.value)
const budgetOver = computed(() => (state.value?.visit.budget_fen == null ? 0 : Math.max(0, estimated.value - state.value.visit.budget_fen)))

const activeTasteGroups = computed(() => {
  if (menuTasteGroups.value.length) return menuTasteGroups.value
  const groups = new Map<string, TasteGroup>()
  for (const taste of tastes.value) {
    const name = tasteGroupNames[taste.name]
    if (!name) continue
    const group = groups.get(name) || { id: taste.id, name, taste_ids: [] }
    group.taste_ids.push(taste.id)
    if (taste.name === name) group.id = taste.id
    groups.set(name, group)
  }
  return ['清淡', '咸鲜', '香辣', '酸甜', '酱香', '甜口', '清香'].flatMap((name) => groups.get(name) || [])
})
const cardTasteGroups = computed(() =>
  Object.fromEntries(
    activeTasteGroups.value.flatMap((group) => tastes.value.filter((taste) => group.taste_ids.includes(taste.id)).map((taste) => [taste.name, group.name]))
  )
)
const selectedGroup = (group: TasteGroup, ids: number[]) => group.taste_ids.some((id) => ids.includes(id))
function toggleTaste(group: TasteGroup) {
  form.value.tastes = selectedGroup(group, form.value.tastes) ? form.value.tastes.filter((id) => !group.taste_ids.includes(id)) : [...form.value.tastes, group.id]
}
const preferencesText = computed(() => {
  const visit = state.value?.visit
  if (!visit) return ''
  const current = activeTasteGroups.value.filter((group) => selectedGroup(group, visit.taste_ids)).map((group) => group.name)
  if (visit.avoid_spicy) current.unshift('少辣优先')
  return [visit.preferred_cuisine, ...current].filter(Boolean).join(' · ')
})

function latestEffect(match: (effect: Effect) => boolean) {
  for (let i = chat.value.length - 1; i >= 0; i--) {
    const effect = chat.value[i].effects?.find(match)
    if (effect) return effect
  }
}
function planOf(effect: Effect) {
  return effect.tool === 'recommend_table' ? (effect.result as Plan | undefined) : undefined
}
function hasSuggestion(effect: Effect) {
  const plan = planOf(effect)
  const list = plan?.options || (effect.tool === 'search_menu' && Array.isArray(effect.result) ? (effect.result as Dish[]) : [])
  return Boolean(plan?.items?.length || list.length)
}
const latestCardEffect = computed(() => latestEffect(hasSuggestion))
const latestServiceEffect = computed(() => latestEffect((effect) => effect.tool === 'suggest_service' && Boolean(effect.result)))
const latestDraftEffect = computed(() => latestEffect((effect) => ['edit_draft', 'apply_plan'].includes(effect.tool) && Boolean(effect.result)))
const latestReviewEffect = computed(() => latestEffect((effect) => effect.tool === 'review_order' && Boolean(effect.result)))
const latestCheckoutEffect = computed(() => latestEffect((effect) => effect.tool === 'review_checkout' && Boolean(effect.result)))

function matchesContext(effect: Effect) {
  const context = effect.tool === 'recommend_table' ? (effect.result as Plan)?.context : effect.context
  const visit = state.value?.visit
  if (!context || !visit) return false
  const tasteIds = [...visit.taste_ids].sort((a, b) => a - b)
  const exclusions = [...visit.exclusions].sort((a, b) => a.code.localeCompare(b.code))
  return (
    context.cuisine === visit.preferred_cuisine &&
    context.avoid_spicy === visit.avoid_spicy &&
    context.guest_count === visit.guest_count &&
    context.budget_fen === visit.budget_fen &&
    context.is_member === visit.is_member &&
    context.taste_ids.join(',') === tasteIds.join(',') &&
    context.exclusions.map((x) => x.code + ':' + x.kind).join(',') === exclusions.map((x) => x.code + ':' + x.kind).join(',')
  )
}
function togglePrevious(effect: Effect) {
  if (previousSuggestions.value.has(effect)) previousSuggestions.value.delete(effect)
  else previousSuggestions.value.add(effect)
}
function liveDish(dish: Dish) {
  return dishes.value.find((row) => row.id === dish.id) ?? { ...dish, issue: 'NOT_LISTED' }
}

const prompts = [
  { title: '搭配一桌', hint: '一起照顾两种口味', text: '我们四个人，预算约 200 元，两位喜欢清淡，两位想吃香辣，帮我们搭配一桌' },
  { title: '找江西风味', hint: '看看赣菜怎么搭', text: '帮我搭配一桌赣菜风味' },
  { title: '看看饮品', hint: '查今天有哪些选择', text: '今天有哪些饮品？' },
]
function requestId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (n) => n.toString(16).padStart(2, '0')).join('')
}
const renewable = computed(() => state.value?.batches.find((b) => b.status === 'RETURNED'))
const pendingItems = computed(
  () => state.value?.batches.flatMap((b) => (b.status === 'CONFIRMED' ? b.items.filter((i) => ['QUEUED', 'COOKING', 'READY'].includes(i.kitchen_state)) : [])) || []
)
const confirmedDishTotal = computed(
  () =>
    state.value?.batches.reduce(
      (sum, b) => (b.status === 'CONFIRMED' ? sum + b.items.filter((i) => !['CANCELLED', 'ABORTED'].includes(i.kitchen_state)).reduce((s, i) => s + i.quantity, 0) : sum),
      0
    ) || 0
)
const hasConfirmedOrder = computed(() => state.value?.batches.some((batch) => batch.status === 'CONFIRMED'))
const pendingCheckoutRequest = computed(() => state.value?.requests.find((request) => request.request_kind === 'CHECKOUT' && request.status === 'PENDING'))
const checkoutPending = computed(() => Boolean(pendingCheckoutRequest.value))
const prepPresets = ['少油少盐', '微辣少辣', '免辣处理', '免香菜葱蒜', '分开盛放', '常温/热饮'] as const
const selectedPrepNote = ref('')
const customPrepInput = ref('')
const activePrepNote = computed(() => customPrepInput.value.trim() || selectedPrepNote.value)
const draftQtyOf = (dishId: number) => state.value?.draft.items.find((i) => i.dish_id === dishId)?.quantity || 0
function togglePrepPreset(tag: string) {
  customPrepInput.value = ''
  selectedPrepNote.value = selectedPrepNote.value === tag ? '' : tag
}
function canNotifyCheckout(effect: Effect) {
  const review = effect.result as CheckoutResult
  return (
    effect === latestCheckoutEffect.value &&
    review.can_checkout &&
    Boolean(hasConfirmedOrder.value) &&
    !checkoutPending.value &&
    dishTotal.value === 0 &&
    review.bill.payable_fen === state.value?.bill.payable_fen
  )
}
const quickPrompts = computed(() => {
  if (!state.value || !chat.value.length) return []
  const lastTurn = chat.value[chat.value.length - 1]
  const clarify = lastTurn?.role === 'assistant' ? (lastTurn.effects?.find((e) => e.tool === 'clarify_selection')?.result as ClarifyResult | undefined) : undefined
  if (clarify?.options?.length) {
    return [
      ...clarify.options.slice(0, 2).map((d, idx) => ({ title: `选第${idx + 1}道 · ${d.name}`, text: `第${idx + 1}道来一份` })),
      { title: '全部对比一下', text: `对比${clarify.options.slice(0, 3).map((d) => d.name).join('和')}` },
    ]
  }
  const hasConflictWarn = Boolean(lastTurn?.role === 'assistant' && (lastTurn.text.includes('过敏') || lastTurn.text.includes('⚠️')))
  if (hasConfirmedOrder.value && dishTotal.value)
    return [
      { title: '核对本批加菜', text: '帮我核对餐单，准备下单' },
      { title: '统一结算', text: '统一结算本桌账单' },
      { title: '加个米饭', text: '再加一份五常丝苗米饭' },
    ]
  if (hasConfirmedOrder.value)
    return [
      { title: '上菜进度', text: '我们这桌的出菜进度怎么样？' },
      { title: '加点饮品', text: '给这桌推荐几款饮品' },
      { title: '统一结算', text: '统一结算本桌账单' },
    ]
  if (dishTotal.value)
    return [
      { title: '核对餐单', text: '帮我核对餐单，准备下单' },
      ...(hasConflictWarn ? [{ title: '换低敏替代', text: '按本餐偏好换一批推荐' }] : [{ title: '补一道汤', text: '给当前餐单推荐一道汤' }]),
      { title: '点个主食', text: '今天有哪些主食推荐？' },
      { title: '来杯热饮', text: '加两杯无糖乌龙茶热饮' },
    ]
  return [
    ...(hasConflictWarn ? [{ title: '换低敏推荐', text: '按本餐偏好换一批推荐' }] : [{ title: '搭配一桌', text: '按本餐偏好帮我搭配一桌' }]),
    { title: '直接点热菜', text: '来一份麻婆豆腐少油微辣和两份米饭' },
    { title: '看看饮品', text: '今天有哪些饮品？' },
  ]
})

function openPanel(value: GuestPanel) {
  if (!state.value && value !== 'member') return
  if (value === 'settings' && state.value) setForm(state.value)
  panel.value = value
}
function closePanel() {
  panel.value = null
}
function guestApi<T>(path: string, method = 'GET', body?: unknown) {
  return api<T>('/guest' + path, { token: token.value, method, body })
}
function setForm(value: VisitState) {
  form.value = {
    people: value.visit.guest_count,
    budget: value.visit.budget_fen === null ? 0 : value.visit.budget_fen / 100,
    context: value.visit.dining_context || '朋友聚餐',
    tastes: [...value.visit.taste_ids],
    lessSpicy: value.visit.avoid_spicy,
    flags: value.visit.exclusions.filter((x) => x.kind === 'ALLERGY').map((x) => x.code),
    avoids: value.visit.exclusions.filter((x) => x.kind === 'AVOID').map((x) => x.code),
  }
}
function stopGuestEvents() {
  guestStream?.close()
  guestStream = null
  streamForToken = ''
}
async function connectGuestEvents() {
  const currentToken = token.value
  if (!currentToken || typeof EventSource === 'undefined') return
  if (guestStream && streamForToken === currentToken) return
  stopGuestEvents()
  streamForToken = currentToken
  try {
    const source = await openAuthorizedEventSource('GUEST', '/guest/events', currentToken)
    if (token.value !== currentToken || streamForToken !== currentToken) {
      source.close()
      return
    }
    source.addEventListener('sync', (event) => {
      if (token.value !== currentToken) return
      try {
        const data = JSON.parse((event as MessageEvent).data || '{}')
        if (data.topic === 'visit_closed') {
          clearClosedMeal()
          return
        }
      } catch {
        /* fallback to state refresh */
      }
      if (busy.value) return
      refresh().catch((e) => {
        if (visitEnded(e)) clearClosedMeal()
      })
    })
    guestStream = source
  } catch {
    if (streamForToken === currentToken) streamForToken = ''
  }
}
async function refresh(initial = false) {
  const currentToken = token.value
  const version = ++refreshVersion
  const [latest, menu] = await Promise.all([
    guestApi<VisitState>('/state'),
    guestApi<{ dishes: Dish[]; tastes: Taste[]; taste_groups?: TasteGroup[]; flags: Flag[] }>('/menu'),
  ])
  if (token.value !== currentToken || version !== refreshVersion) return
  if (initial || !state.value) setForm(latest)
  state.value = latest
  tableStore.state = latest
  dishes.value = menu.dishes
  tastes.value = menu.tastes
  menuTasteGroups.value = menu.taste_groups || []
  flags.value = menu.flags
  void connectGuestEvents()
}
function leave() {
  const previousToken = token.value
  activeStream?.abort()
  stopGuestEvents()
  ++refreshVersion
  token.value = ''
  state.value = null
  dishes.value = []
  tastes.value = []
  menuTasteGroups.value = []
  flags.value = []
  phone.value = ''
  message.value = ''
  chat.value = []
  streamText.value = ''
  streamStatus.value = ''
  joinRequest.value = ''
  lastMessage.value = null
  lastSubmit.value = null
  previousSuggestions.value.clear()
  sentServices.value.clear()
  selectedPrepNote.value = ''
  customPrepInput.value = ''
  followsLatest.value = true
  evidence.value = null
  draftNeedsReview.value = false
  form.value = { people: 4, budget: 0, context: '', tastes: [], lessSpicy: false, flags: [], avoids: [] }
  closePanel()
  if (previousToken && localStorage.getItem('restaurantGuest') === previousToken) localStorage.removeItem('restaurantGuest')
  if (tableStore.token === previousToken) {
    tableStore.syncToken('')
    tableStore.state = null
  }
}
function clearClosedMeal() {
  leave()
  guestClosed.value = true
  notice.value = '本餐已结束，对话与本餐偏好已清除。'
}
function visitEnded(error: unknown) {
  return error instanceof ApiError && ['VISIT_REQUIRED', 'VISIT_CLOSED'].includes(error.code)
}
async function work(fn: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  notice.value = ''
  try {
    await fn()
  } catch (e) {
    notice.value = errorText(e)
    if (visitEnded(e)) clearClosedMeal()
    else if (state.value && e instanceof ApiError && e.status === 409) await refresh().catch(() => {})
  } finally {
    busy.value = false
  }
}
async function join() {
  if (state.value || busy.value) return
  guestClosed.value = false
  await work(async () => {
    if (!token.value) {
      if (!joinRequest.value) joinRequest.value = requestId()
      const r = await api<{ token: string }>('/guest/join', {
        method: 'POST',
        body: { ...(requestedTable ? { table_code: requestedTable } : {}), ...(invite ? { invite } : {}), request_id: joinRequest.value },
      })
      token.value = r.token
      localStorage.setItem('restaurantGuest', r.token)
      tableStore.syncToken(r.token)
    }
    await refresh(true)
    await autoLinkMember()
  })
}
async function joinDemoTable(tableCode: string) {
  if (busy.value) return
  guestClosed.value = false
  await work(async () => {
    const r = await api<{ token: string }>('/guest/join', { method: 'POST', body: { table_code: tableCode, request_id: requestId() } })
    token.value = r.token
    localStorage.setItem('restaurantGuest', r.token)
    tableStore.syncToken(r.token)
    await refresh(true)
    await autoLinkMember()
  })
  if (state.value) {
    closePanel()
    void nextTick(() => composer.value?.focus())
  }
}
async function startOrdering() {
  await join()
  if (state.value) {
    closePanel()
    void nextTick(() => composer.value?.focus())
  }
}
async function bindPhone() {
  await work(async () => {
    await guestApi('/phone', 'POST', { phone: phone.value.trim() })
    phone.value = ''
    await refresh()
    closePanel()
    notice.value = '手机号已绑定本餐。'
  })
}
async function saveSettings() {
  let needsPlan = false
  await work(async () => {
    const previous = latestCardEffect.value
    state.value = await guestApi<VisitState>('/settings', 'PUT', {
      guest_count: Number(form.value.people),
      budget_fen: form.value.budget ? Math.round(form.value.budget * 100) : null,
      dining_context: form.value.context,
      taste_ids: form.value.tastes,
      avoid_spicy: form.value.lessSpicy,
      exclusions: [
        ...form.value.flags.map((code) => ({ code, kind: 'ALLERGY' })),
        ...form.value.avoids.filter((code) => !form.value.flags.includes(code)).map((code) => ({ code, kind: 'AVOID' })),
      ],
    })
    await refresh()
    closePanel()
    notice.value =
      state.value?.batches.some((b) => b.status === 'CONFIRMED') && (form.value.flags.length || form.value.avoids.length)
        ? '已更新本餐条件，请和店员核对已确认菜品。'
        : '已更新本餐条件'
    needsPlan = Boolean(previous && !matchesContext(previous))
  })
  if (needsPlan) await ask('按刚更新的本餐偏好重新推荐')
}
function itemsFromDraft(): ItemSelection[] {
  return (
    state.value?.draft.items.map((x) => ({
      dish_id: x.dish_id,
      quantity: x.quantity,
      note: stripAck(x.preparation_note),
      acknowledge_conflicts: Boolean(x.conflict_acknowledged),
      modifier_option_ids: [...(x.modifier_option_ids || [])],
    })) || []
  )
}
async function saveDraft(items: ItemSelection[], version = state.value?.draft.draft_version, id = state.value?.draft.id) {
  if (!state.value) return
  const result = await guestApi<VisitState['draft']>('/draft', 'PUT', { draft_id: id ?? null, draft_version: version ?? 0, items })
  state.value = { ...state.value, draft: result }
  tableStore.state = state.value
  draftNeedsReview.value = false
  await refresh()
}
async function changeDish(dishId: number, delta: number, acknowledgeConflicts = false, customNote?: string) {
  await work(async () => {
    const old = itemsFromDraft()
    const existing = old.find((i) => i.dish_id === dishId)
    const qty = (existing?.quantity || 0) + delta
    const next = old.filter((i) => i.dish_id !== dishId)
    const note = customNote !== undefined ? customNote.trim() : delta > 0 ? existing?.note || activePrepNote.value : existing?.note || ''
    if (qty > 0) {
      next.push({
        dish_id: dishId,
        quantity: qty,
        note,
        acknowledge_conflicts: acknowledgeConflicts || Boolean(existing?.acknowledge_conflicts),
        modifier_option_ids: [...(existing?.modifier_option_ids || [])],
      })
    }
    await saveDraft(next)
    notice.value = acknowledgeConflicts
      ? `${dishes.value.find((d) => d.id === dishId)?.name || '菜品'}已确认提醒并保留`
      : delta > 0
        ? (dishes.value.find((d) => d.id === dishId)?.name || '菜品') + (note ? `（${note}）` : '') + '已加入餐单'
        : '餐单已更新'
  })
}
async function updateItemNote(dishId: number, note: string) {
  await work(async () => {
    const clean = note.trim().slice(0, 40)
    const next = itemsFromDraft().map((i) => (i.dish_id === dishId ? { ...i, note: clean } : i))
    await saveDraft(next)
    notice.value = clean ? `已更新后厨做法备注：${clean}` : '已清除该菜品做法备注'
  })
}
function reviewMatches(review: DraftCardResult) {
  return review.draft_id === state.value?.draft.id && review.draft_version === state.value?.draft.draft_version
}
const draftCanSubmit = computed(() =>
  Boolean(state.value?.draft.items.length && !state.value.draft.items.some((item) => item.allergy_matches?.length && !item.conflict_acknowledged) && !draftNeedsReview.value)
)
async function submitOrder(review?: DraftCardResult) {
  if (!draftCanSubmit.value || (review && !reviewMatches(review))) return
  await work(async () => {
    if (!state.value?.draft.id) return
    const d = state.value.draft
    if (!d.id) return
    const last = lastSubmit.value
    if (!last || last.id !== d.id || last.version !== d.draft_version) lastSubmit.value = { id: d.id, version: d.draft_version, request: requestId() }
    try {
      const result = await guestApi<{ status: string }>('/orders', 'POST', { draft_id: d.id, draft_version: d.draft_version, request_id: lastSubmit.value!.request })
      if (result.status === 'RETURNED') {
        await refresh()
        openPanel('progress')
        notice.value = '订单已退回，请核对出菜进度里的变动。'
        return
      }
    } catch (error) {
      if (error instanceof ApiError && ['PRICE_CHANGED', 'OUT_OF_STOCK', 'STOCK_CHANGED', 'NOT_LISTED'].includes(error.code)) draftNeedsReview.value = true
      throw error
    }
    closePanel()
    await refresh()
    notice.value = '订单已送厨房，可以继续加菜或问出菜进度。'
  })
}
async function refreshDraftQuote() {
  await work(async () => {
    await refresh()
    const live = new Map(dishes.value.map((d) => [d.id, d]))
    const available = itemsFromDraft().filter((i) => {
      const d = live.get(i.dish_id)
      return d && !d.issue && d.available_qty >= i.quantity
    })
    const remaining = new Set(available.map((item) => item.dish_id))
    const removed = state.value?.draft.items.filter((item) => !remaining.has(item.dish_id)).map((item) => item.name) || []
    await saveDraft(available)
    notice.value = removed.length ? '已移除暂不可点的' + removed.join('、') + '，请核对餐单后确认。' : '已更新草稿和价格，请核对后确认。'
  })
}
async function getPlan(redo = false) {
  await work(async () => {
    await showPlan(redo)
    closePanel()
  })
}
async function showPlan(redo = false) {
  const body = redo && renewable.value ? { returned_batch_id: renewable.value.id } : {}
  const suggestion = await guestApi<Plan>('/recommendations', 'POST', body)
  chat.value.push({ role: 'assistant', text: suggestion.message, effects: [{ tool: 'recommend_table', result: suggestion }] })
  void followChat()
}
function canAdopt(value: Plan) {
  return (
    value.adoptable &&
    value.draft_id === state.value?.draft.id &&
    value.draft_version === state.value?.draft.draft_version &&
    value.items.every((item) => dishes.value.some((d) => d.id === item.dish_id && !d.issue && d.available_qty >= item.quantity && d.price_fen === item.price_fen))
  )
}
async function adopt(suggestion: Plan) {
  if (!canAdopt(suggestion)) return
  await work(async () => {
    await saveDraft(suggestion.items.map((i) => ({ dish_id: i.dish_id, quantity: i.quantity })), suggestion.draft_version, suggestion.draft_id)
    notice.value = '整桌搭配已加入本桌餐单'
    openPanel('cart')
  })
}
async function restore(batch: VisitState['batches'][number]) {
  await work(async () => {
    const allowed = new Map(dishes.value.filter((d) => !d.issue).map((d) => [d.id, d.available_qty]))
    const old = batch.items.filter((i) => (allowed.get(i.dish_id) || 0) >= i.quantity)
    await saveDraft(old.map((i) => ({ dish_id: i.dish_id, quantity: i.quantity })))
    openPanel('cart')
    notice.value = '可售菜已放回草稿，可以继续替换'
  })
}
async function findEvidence(id: number, orderItem?: number) {
  await work(async () => {
    evidence.value = await guestApi<Evidence>('/dishes/' + id + '/evidence' + (orderItem ? '?order_item_id=' + orderItem : ''))
    openPanel('evidence')
  })
}
function pendingService(proposal: ServiceProposal) {
  return state.value?.requests.find((request) => request.status === 'PENDING' && request.request_kind === proposal.request_kind && (request.order_item_id ?? null) === (proposal.order_item_id ?? null))
}
async function createService(kind: string, item?: number, effect?: Effect) {
  await work(async () => {
    if (kind === 'REMIND_DISH' && !item) {
      openPanel('progress')
      notice.value = '请选择要催的菜'
      return
    }
    await guestApi('/services', 'POST', { request_kind: kind, order_item_id: item ?? null })
    if (effect) sentServices.value.add(effect)
    await refresh()
    notice.value = kind === 'CHECKOUT' ? '已通知前台来结账，请等候。' : '已发送给前厅'
  })
}
function confirmSuggestedService(effect: Effect) {
  const service = effect.result as ServiceProposal
  return createService(service.request_kind, service.order_item_id, effect)
}
async function cancelService(id: number, effect?: Effect) {
  await work(async () => {
    await guestApi('/services/' + id + '/cancel', 'POST')
    if (effect) sentServices.value.delete(effect)
    await refresh()
    notice.value = '已撤回该服务请求'
  })
}
function sameSelection(a: ItemSelection[], b: ItemSelection[]) {
  if (a.length !== b.length) return false
  const left = new Map(a.map((x) => [x.dish_id, x.quantity]))
  return b.every((x) => left.get(x.dish_id) === x.quantity)
}
function canRevertDraftEffect(effect: Effect) {
  if (effect !== latestDraftEffect.value || !state.value) return false
  const result = effect.result as DraftCardResult | undefined
  if (!result || result.is_undo || !Array.isArray(result.before)) return false
  if (result.draft_id !== state.value.draft.id || result.draft_version !== state.value.draft.draft_version) return false
  return !sameSelection(result.before, itemsFromDraft())
}
async function revertDraftEffect(effect: Effect) {
  const result = effect.result as DraftCardResult | undefined
  if (!result?.before) return
  await work(async () => {
    await saveDraft(result.before!)
    notice.value = '已退回上一步餐单'
  })
}
async function clearDraft() {
  if (!dishTotal.value) return
  await work(async () => {
    await saveDraft([])
    notice.value = '已清空待下单餐单'
  })
}
async function loadHistory() {
  const records = await guestApi<{ text: string; reply: AgentReply }[]>('/assistant')
  chat.value = records.flatMap(({ text, reply }) => [...(text ? [{ role: 'guest' as const, text }] : []), { role: 'assistant' as const, text: reply.text, effects: reply.effects || [] }])
  previousSuggestions.value.clear()
  sentServices.value.clear()
}
function trackScroll() {
  const pane = dialogue.value
  if (pane) followsLatest.value = pane.scrollHeight - pane.clientHeight - pane.scrollTop < 120
}
async function followChat(force = false) {
  await nextTick()
  if (force) followsLatest.value = true
  if (followsLatest.value) chatEnd.value?.scrollIntoView({ block: 'nearest' })
}
async function ask(suggested?: string) {
  const text = (suggested ?? message.value).trim()
  if (!text || busy.value) return
  if (!state.value) {
    message.value = text
    await join()
    if (!state.value) return
  }
  const old = lastMessage.value
  const request = old?.text === text ? old : { text, id: requestId() }
  lastMessage.value = request
  await work(async () => {
    if (!old || old.id !== request.id) chat.value.push({ role: 'guest', text })
    message.value = ''
    streamText.value = ''
    streamStatus.value = ''
    void followChat(true)
    const controller = new AbortController()
    const streamToken = token.value
    activeStream = controller
    try {
      const response = await fetch('/api/v1/guest/assistant/stream', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + streamToken },
        body: JSON.stringify({ text, request_id: request.id }),
        signal: controller.signal,
      })
      if (!response.ok) {
        const result = await response.json().catch(() => ({}))
        throw new ApiError(result.code || 'REQUEST_FAILED', result.message || '对话暂未连接，请重试', response.status, result)
      }
      if (!response.body) throw new Error('对话暂未连接，请重试')
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let reply: AgentReply | undefined
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const records = buffer.split('\n\n')
        buffer = records.pop() ?? ''
        for (const record of records) {
          if (!record.startsWith('event:') || !record.includes('data: ')) continue
          const event = record.split('\n')[0]?.slice(7)
          const content = JSON.parse(record.slice(record.indexOf('data: ') + 6))
          if (event === 'status') {
            streamStatus.value = String(content || '')
            void followChat()
          }
          if (event === 'delta') {
            streamText.value += content
            void followChat()
          }
          if (event === 'reset') streamText.value = ''
          if (event === 'error') throw new ApiError(content.code || 'REQUEST_FAILED', content.message || '对话暂未连接，请重试', 409, content)
          if (event === 'result') reply = content as AgentReply
        }
      }
      if (!reply) throw new Error('对话已断开，请重试')
      if (token.value !== streamToken) return
      chat.value.push({ role: 'assistant', text: reply.text, effects: reply.effects || [] })
      lastMessage.value = null
      await refresh()
      if (state.value && panel.value !== 'settings') setForm(state.value)
    } catch (error) {
      if (controller.signal.aborted || token.value !== streamToken) return
      if (lastMessage.value?.id === request.id && !visitEnded(error)) message.value = text
      throw error
    } finally {
      if (activeStream === controller) activeStream = null
      streamText.value = ''
      streamStatus.value = ''
      void followChat()
    }
  })
}
async function attachMember(value: string) {
  if (state.value) {
    await api('/guest/member', { token: token.value, method: 'POST', headers: { 'x-member-token': 'Bearer ' + value } })
    await refresh()
  }
}
async function autoLinkMember() {
  if (!profileToken.value || !state.value || state.value.visit.is_member) return
  const value = profileToken.value
  try {
    const latest = await api<Profile>('/member/profile', { token: value })
    await attachMember(value)
    profile.value = latest
  } catch (error) {
    if (visitEnded(error)) {
      throw error
    } else if (error instanceof ApiError && error.status === 401) {
      if (profileToken.value === value) profileToken.value = ''
      if (localStorage.getItem('restaurantMember') === value) localStorage.removeItem('restaurantMember')
    } else {
      notice.value = errorText(error)
    }
  }
}
async function connectMember(value: string) {
  await work(async () => {
    const latest = await api<Profile>('/member/profile', { token: value })
    await attachMember(value)
    profileToken.value = value
    localStorage.setItem('restaurantMember', value)
    profile.value = latest
    if (state.value?.bill) notice.value = '本桌已享' + discountName[state.value.bill.discount_kind] + ' ' + discountRate(state.value.bill)
  })
}
async function loadMember() {
  openPanel('member')
  if (profileToken.value && !profile.value) await connectMember(profileToken.value)
}
async function savePreference() {
  await work(async () => {
    await api('/member/preferences', { method: 'PUT', token: profileToken.value, body: { taste_ids: state.value?.visit.taste_ids || [] } })
    profile.value = await api<Profile>('/member/profile', { token: profileToken.value })
    notice.value = '会员口味已保存'
  })
}
function useMemberPreference() {
  if (!state.value || !profile.value) return
  setForm(state.value)
  form.value.tastes = [...profile.value.taste_ids]
  form.value.lessSpicy = false
  void saveSettings()
}
async function deletePreference() {
  await work(async () => {
    await api('/member/preferences', { method: 'DELETE', token: profileToken.value })
    profile.value = await api<Profile>('/member/profile', { token: profileToken.value })
    notice.value = '已删除会员口味'
  })
}
async function unlinkMember() {
  await work(async () => {
    await guestApi('/member', 'DELETE')
    await refresh()
    notice.value = '已解除本桌会员绑定，恢复普通顾客计价。'
  })
}
async function logoutMember() {
  const old = profileToken.value
  profileToken.value = ''
  profile.value = null
  if (old && localStorage.getItem('restaurantMember') === old) localStorage.removeItem('restaurantMember')
  if (old) await api('/auth/logout', { method: 'POST', token: old }).catch(() => {})
  if (state.value?.visit.is_member) await unlinkMember()
}
async function prefill() {
  if (message.value.trim()) return
  const prompt = route.query.prompt
  if (typeof prompt === 'string') {
    message.value = prompt.slice(0, 500)
    return
  }
  const id = Number(route.query.dish)
  if (!Number.isSafeInteger(id) || id <= 0) return
  const menu = dishes.value.length ? dishes.value : (await api<{ dishes: Dish[] }>('/catalog')).dishes
  const dish = menu.find((d) => d.id === id)
  if (dish && !message.value.trim()) message.value = '想了解' + dish.name + '的口味、价格和余量'
}
function submitOnEnter(event: KeyboardEvent) {
  if (event.shiftKey || event.isComposing) return
  event.preventDefault()
  void ask()
}
onMounted(async () => {
  if (token.value) {
    await work(async () => {
      await refresh(true)
      if (requestedTable && state.value?.visit.table_code !== requestedTable) {
        token.value = ''
        state.value = null
        dishes.value = []
        return
      }
      await autoLinkMember()
      await loadHistory()
      void followChat(true)
    })
  }
  if (invite && !state.value) await join()
  if (route.query.panel === 'cart' && state.value) openPanel('cart')
  if (route.query.member) void loadMember()
  void catalogStore.load()
  void prefill().catch(() => {})
  timer = setInterval(() => {
    if (token.value && !busy.value) {
      refresh().catch((e) => {
        if (visitEnded(e)) clearClosedMeal()
      })
    }
  }, 12000)
})
onUnmounted(() => {
  clearInterval(timer)
  stopGuestEvents()
  activeStream?.abort()
})
</script>

<template>
  <div class="order-workspace">
    <aside class="order-rail" aria-label="点餐工作区导航">
      <RouterLink to="/" class="workspace-brand" aria-label="返回一桌好菜首页">
        <span class="workspace-mark" aria-hidden="true">桌</span><span>一桌好菜</span>
      </RouterLink>
      <div class="rail-table">
        <div v-if="state"><span>当前餐桌</span><strong>{{ state.visit.display_name }}<small>{{ state.visit.guest_count }} 人</small></strong></div>
        <button v-else class="rail-join" :disabled="busy" @click="startOrdering"><span aria-hidden="true">＋</span> 开始点餐</button>
      </div>
      <nav class="rail-links" aria-label="餐桌操作">
        <button type="button" class="rail-active" @click="composer?.focus()"><span aria-hidden="true">⌘</span> 点餐助手</button>
        <RouterLink :to="menuTarget"><span aria-hidden="true">≡</span> 查看菜单</RouterLink>
        <button v-if="state" @click="openPanel('progress')"><span aria-hidden="true">◷</span> 出菜进度</button>
        <button v-if="state" @click="openPanel('settings')"><span aria-hidden="true">☷</span> 本餐偏好</button>
      </nav>
      <div class="rail-bottom">
        <span v-if="state?.bill" class="rail-rate">{{ discountName[state.bill.discount_kind] }} · {{ discountRate(state.bill) }}</span>
        <button @click="loadMember">{{ state?.visit.is_member ? '会员服务' : '会员登录' }}</button>
        <button v-if="state && !state.visit.is_member && !state.visit.phone_bound" @click="openPanel('phone')">绑定本餐手机号</button>
        <button v-if="state" @click="leave">退出本餐</button>
      </div>
    </aside>

    <main class="conversation-shell">
      <header class="conversation-head">
        <div class="conversation-title">
          <RouterLink to="/" class="mobile-brand" aria-label="返回首页"><span class="workspace-mark" aria-hidden="true">桌</span></RouterLink>
          <div>
            <b>桌边点餐</b>
            <small>
              {{ state ? state.visit.display_name + ' · ' + state.visit.guest_count + ' 人' : '直接点餐' }} ·
              {{ catalogStore.engineMode === 'MODEL' ? '大模型实时推理' : '本地智能引擎' }}
            </small>
          </div>
        </div>
        <div class="conversation-actions">
          <RouterLink :to="menuTarget" class="workspace-link mobile-menu">菜单</RouterLink>
          <button v-if="state" class="workspace-link compact-action" @click="openPanel('progress')">进度</button>
          <button v-if="state" class="workspace-link compact-action" @click="openPanel('settings')">偏好</button>
          <button v-if="state" type="button" class="workspace-link rail-toggle-btn" @click="showSummaryRail=!showSummaryRail">{{ showSummaryRail ? '收起概览' : '实时概览' }}</button>
          <button v-if="state" class="workspace-button bill-entry" @click="openPanel('cart')">餐单 <span>{{ dishTotal || money(estimated) }}</span></button>
          <button v-else class="workspace-button" :disabled="busy" @click="startOrdering">{{ busy ? '正在分配餐桌…' : '开始点餐' }}</button>
        </div>
      </header>

      <section ref="dialogue" class="dialogue-scroll" aria-label="点餐对话" @scroll.passive="trackScroll">
        <div v-if="state && !chat.length && !state.visit.is_member && !state.visit.phone_bound" class="meal-binding">
          <span>本餐手机号可稍后绑定</span><button class="workspace-link" @click="openPanel('phone')">绑定手机号</button>
        </div>
        <div v-if="!chat.length" class="workspace-welcome">
          <span class="welcome-emblem" aria-hidden="true">桌</span>
          <h1>今天，想吃点什么？</h1>
          <p>告诉我你们几位、想吃什么。我也可以帮你加菜、催菜和核对账单。</p>
          <div v-if="state" class="welcome-ready-card" role="region" aria-label="本桌入座状态">
            <div class="row between wrap">
              <b>{{ state.visit.display_name }} · {{ state.visit.guest_count }} 人已就位</b>
              <strong>{{ discountName[state.bill.discount_kind] }} {{ discountRate(state.bill) }}</strong>
            </div>
            <p class="meta">可直接说出人数、口味、忌口或想点的主食/菜名（如「麻婆豆腐和五常丝苗米饭各来一份」）。</p>
          </div>
          <div class="workspace-starters">
            <button v-for="prompt in prompts" :key="prompt.title" :disabled="busy" @click="ask(prompt.text)">
              <b>{{ prompt.title }}</b><small>{{ prompt.hint }}</small><span aria-hidden="true">↗</span>
            </button>
          </div>
          <div class="welcome-perks">
            <template v-if="state?.bill"><strong>{{ discountName[state.bill.discount_kind] }} {{ discountRate(state.bill) }}</strong></template>
            <template v-else><span>会员 8.8 折</span><span>周二会员 7.9 折</span><span>周二顾客 9 折</span><span>平日顾客原价</span></template>
          </div>
          <div v-if="catalogStore.demoMode && !state" class="demo-guest-bar" role="region" aria-label="演示餐桌与账号快捷体验">
            <div class="demo-guest-head">
              <strong>快速开启演示空桌 / 账号体验</strong>
              <small>会员示例：13800001101 / 001101 · 已开台桌（如 DEMO-FLOOR）请从<RouterLink to="/staff">前厅扫码</RouterLink>加入</small>
            </div>
            <div class="demo-guest-buttons">
              <button type="button" :disabled="busy" @click="joinDemoTable('DEMO-GUEST')">
                <b>DEMO-GUEST</b><span>演示空桌（从零AI点餐）</span>
              </button>
              <button type="button" :disabled="busy" @click="joinDemoTable('DEMO-G2')">
                <b>DEMO-G2</b><span>雅座二桌（独立空桌体验）</span>
              </button>
              <RouterLink to="/staff" class="workspace-link">前往前厅取 DEMO-FLOOR 二维码 ↗</RouterLink>
            </div>
          </div>
          <div class="welcome-actions row wrap">
            <button v-if="!state?.visit.is_member" class="workspace-link" @click="loadMember">会员登录</button>
            <button v-if="profile?.taste_ids.length && state?.visit.is_member" class="workspace-link" @click="useMemberPreference">沿用上次口味</button>
            <RouterLink v-if="!state && requestedTable && (guestClosed || notice)" to="/order" class="workspace-link">开始新一餐</RouterLink>
          </div>
        </div>
        <div v-else class="dialogue-history" aria-live="polite">
          <GuestChatTurn
            v-for="(line, index) in chat"
            :key="index"
            v-model:selected-prep-note="selectedPrepNote"
            v-model:custom-prep-input="customPrepInput"
            :line="line"
            :state="state"
            :busy="busy"
            :draft-can-submit="draftCanSubmit"
            :latest-card-effect="latestCardEffect"
            :latest-service-effect="latestServiceEffect"
            :latest-review-effect="latestReviewEffect"
            :latest-checkout-effect="latestCheckoutEffect"
            :previous-suggestions="previousSuggestions"
            :sent-services="sentServices"
            :pending-checkout-request="pendingCheckoutRequest"
            :checkout-pending="checkoutPending"
            :card-taste-groups="cardTasteGroups"
            :prep-presets="prepPresets"
            :active-prep-note="activePrepNote"
            :matches-context="matchesContext"
            :can-adopt="canAdopt"
            :review-matches="reviewMatches"
            :can-revert-draft-effect="canRevertDraftEffect"
            :can-notify-checkout="canNotifyCheckout"
            :pending-service="pendingService"
            :live-dish="liveDish"
            :draft-qty-of="draftQtyOf"
            @toggle-previous="togglePrevious"
            @toggle-prep-preset="togglePrepPreset"
            @adopt="adopt"
            @ask="ask"
            @change-dish="(id, delta, ack) => changeDish(id, delta, ack)"
            @find-evidence="findEvidence"
            @submit-order="r => submitOrder(r)"
            @refresh-draft-quote="refreshDraftQuote"
            @revert-draft-effect="revertDraftEffect"
            @open-panel="openPanel"
            @focus-composer="composer?.focus()"
            @create-checkout="eff => createService('CHECKOUT', undefined, eff)"
            @cancel-service="(id, eff) => cancelService(id, eff)"
            @confirm-service="confirmSuggestedService"
          />
          <article v-if="busy && lastMessage" class="dialogue-turn assistant">
            <div class="turn-label"><span class="mini-mark" aria-hidden="true">桌</span>点餐助手</div>
            <p class="turn-text">{{ streamText || streamStatus || '正在为本桌查询…' }}</p>
          </article>
          <div ref="chatEnd"></div>
        </div>
      </section>

      <div class="workspace-composer">
        <DraftCapsuleBar
          v-if="state"
          :state="state"
          :dish-total="dishTotal"
          :confirmed-dish-total="confirmedDishTotal"
          :has-confirmed-order="Boolean(hasConfirmedOrder)"
          :estimated="estimated"
          :draft-can-submit="draftCanSubmit"
          :busy="busy"
          @change-dish="(id, delta, ack) => changeDish(id, delta, ack)"
          @update-note="(id, note) => updateItemNote(id, note)"
          @submit-order="submitOrder()"
          @open-panel="p => openPanel(p)"
          @ask="q => ask(q)"
        />
        <div v-if="quickPrompts.length || !followsLatest" class="composer-shortcuts">
          <button v-for="prompt in quickPrompts" :key="prompt.title" type="button" :disabled="busy" @click="ask(prompt.text)">{{ prompt.title }}</button>
          <button v-if="!followsLatest" type="button" class="jump-latest" @click="followChat(true)">↓ 跳到最新</button>
        </div>
        <button v-if="preferencesText" type="button" class="current-preferences" :disabled="busy" @click="openPanel('settings')">
          <span>当前推荐偏好</span><b>{{ preferencesText }}</b>
        </button>
        <p v-if="notice && !panel" class="workspace-status" role="status">{{ notice }}</p>
        <form class="composer-inner" @submit.prevent="ask()">
          <textarea
            ref="composer"
            v-model="message"
            rows="2"
            maxlength="500"
            aria-label="输入问题"
            placeholder="想吃什么可直接说出与微调（如「麻婆豆腐少油微辣来一份、无糖乌龙茶热饮两杯」）…"
            @keydown.enter="submitOnEnter"
          ></textarea>
          <div class="composer-actions">
            <button v-if="state" class="composer-attach" type="button" @click="openPanel('settings')">本餐偏好</button>
            <RouterLink v-else :to="menuTarget" class="composer-attach">先浏览菜单</RouterLink>
            <button type="submit" class="send-meal" aria-label="发送" :disabled="busy || !message.trim()"><span aria-hidden="true">↑</span></button>
          </div>
        </form>
      </div>
    </main>

    <GuestSummaryRail
      v-if="state && showSummaryRail"
      :state="state"
      :dish-total="dishTotal"
      :estimated="estimated"
      :busy="busy"
      @open-panel="openPanel"
      @change-dish="(id, delta, ack) => changeDish(id, delta, ack)"
    />
  </div>

  <GuestModals
    v-model:phone="phone"
    v-model:form="form"
    :panel="panel"
    :panel-labels="panelLabels"
    :notice="notice"
    :state="state"
    :busy="busy"
    :dish-total="dishTotal"
    :estimated="estimated"
    :budget-over="budgetOver"
    :draft-needs-review="draftNeedsReview"
    :draft-can-submit="draftCanSubmit"
    :pending-items="pendingItems"
    :renewable="renewable"
    :active-taste-groups="activeTasteGroups"
    :flags="flags"
    :profile="profile"
    :evidence="evidence"
    @close="closePanel"
    @open-panel="openPanel"
    @bind-phone="bindPhone"
    @change-dish="(id, delta, ack) => changeDish(id, delta, ack)"
    @refresh-draft-quote="refreshDraftQuote"
    @submit-order="submitOrder()"
    @clear-draft="clearDraft"
    @load-member="loadMember"
    @find-evidence="(id, itemId) => findEvidence(id, itemId)"
    @create-service="(kind, item) => createService(kind, item)"
    @cancel-service="id => cancelService(id)"
    @restore="restore"
    @get-plan="redo => getPlan(redo)"
    @toggle-taste="toggleTaste"
    @save-settings="saveSettings"
    @leave="leave"
    @connect-member="connectMember"
    @start-ordering="startOrdering"
    @use-member-preference="useMemberPreference"
    @save-preference="savePreference"
    @delete-preference="deletePreference"
    @unlink-member="unlinkMember"
    @logout-member="logoutMember"
  />
</template>
