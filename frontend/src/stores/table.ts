import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { ApiError, api, errorText, openAuthorizedEventSource } from '../api/client'
import type { VisitState } from '../types/restaurant'
import { stripNotePrefixes } from '../types/restaurant'

const GUEST_KEY = 'restaurantGuest'
const MEMBER_KEY = 'restaurantMember'

const stripAckPrefix = stripNotePrefixes

function nextRequestId() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID().replace(/-/g, '').slice(0, 32)
  }
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('')
}

export interface DraftItemPayload {
  dish_id: number
  quantity: number
  note?: string
  acknowledge_conflicts?: boolean
  modifier_option_ids?: number[]
}

export const useTableStore = defineStore('table', () => {
  const token = ref(localStorage.getItem(GUEST_KEY) || '')
  const state = ref<VisitState | null>(null)
  const loading = ref(false)
  const notice = ref('')
  const error = ref('')
  const cartDrawerOpen = ref(false)
  let stream: EventSource | null = null
  let streamToken = ''

  function syncToken(value: string) {
    token.value = value
    if (value) localStorage.setItem(GUEST_KEY, value)
    else localStorage.removeItem(GUEST_KEY)
  }

  function stopStream() {
    if (stream) {
      stream.close()
      stream = null
    }
    streamToken = ''
  }

  async function startStream() {
    if (!token.value || typeof EventSource === 'undefined') return
    if (stream && streamToken === token.value) return
    stopStream()
    const current = token.value
    streamToken = current
    try {
      const es = await openAuthorizedEventSource('GUEST', '/guest/events', current)
      if (token.value !== current || streamToken !== current) {
        es.close()
        return
      }
      const onUpdate = () => {
        if (token.value === current) void refresh()
      }
      for (const evt of ['sync', 'visit', 'orders', 'kitchen', 'service', 'stock', 'reset']) {
        es.addEventListener(evt, onUpdate)
      }
      stream = es
    } catch {
      if (streamToken === current) streamToken = ''
    }
  }

  async function refresh() {
    const activeToken = token.value
    if (!activeToken) {
      state.value = null
      return null
    }
    loading.value = true
    try {
      const res = await api<VisitState>('/guest/state', { token: activeToken })
      if (token.value === activeToken) state.value = res
      return res
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && token.value === activeToken) {
        syncToken('')
        stopStream()
        state.value = null
      }
      return null
    } finally {
      loading.value = false
    }
  }

  async function joinByCode(codeOrUrl: string, explicitInvite = '') {
    error.value = ''
    notice.value = ''
    const raw = codeOrUrl.trim()
    let tableCode = ''
    let inviteToken = explicitInvite.trim()
    if (!inviteToken && raw.includes('invite=')) {
      try {
        const parsed = new URL(raw, window.location.origin)
        tableCode = (parsed.searchParams.get('table') || '').toUpperCase()
        inviteToken = parsed.searchParams.get('invite') || ''
      } catch {
        // ignore invalid url
      }
    } else if (!inviteToken && /^[1-9][0-9]{0,18}\.[0-9a-f]{64}$/i.test(raw)) {
      inviteToken = raw
    } else if (raw) {
      tableCode = raw.toUpperCase()
    }
    const reqId = nextRequestId()
    const joined = await api<{ token: string; session_id: number }>('/guest/join', {
      method: 'POST',
      body: {
        ...(tableCode ? { table_code: tableCode } : {}),
        ...(inviteToken ? { invite: inviteToken } : {}),
        request_id: reqId,
      },
    })
    syncToken(joined.token)
    const memberToken = localStorage.getItem(MEMBER_KEY)
    if (memberToken) {
      try {
        await api('/guest/member', {
          method: 'POST',
          token: joined.token,
          headers: { 'X-Member-Token': 'Bearer ' + memberToken },
        })
      } catch (err) {
        if (err instanceof ApiError && err.status === 401 && localStorage.getItem(MEMBER_KEY) === memberToken) {
          localStorage.removeItem(MEMBER_KEY)
        }
      }
    }
    await refresh()
    startStream()
    notice.value = '已连接本桌点餐会话，全站加菜实时同步'
    return state.value
  }

  async function ensureDraftPayload(items: DraftItemPayload[]) {
    if (!token.value || !state.value) throw new Error('请先输入邀请码绑定餐桌')
    error.value = ''
    await api('/guest/draft', {
      method: 'PUT',
      token: token.value,
      body: {
        draft_id: state.value.draft.id,
        draft_version: state.value.draft.draft_version,
        items,
      },
    })
    return refresh()
  }

  async function changeItemQty(
    dishId: number,
    delta: number,
    opts?: { note?: string; acknowledge_conflicts?: boolean; modifier_option_ids?: number[] }
  ) {
    if (!state.value) return null
    const items = state.value.draft.items.map((row) => ({
      dish_id: row.dish_id,
      quantity: row.quantity,
      note: stripAckPrefix(row.preparation_note),
      acknowledge_conflicts: Boolean(row.conflict_acknowledged),
      modifier_option_ids: [...(row.modifier_option_ids || [])],
    }))
    const existing = items.find((row) => row.dish_id === dishId)
    if (existing) {
      existing.quantity += delta
      if (opts?.note !== undefined) existing.note = opts.note.trim()
      if (opts?.acknowledge_conflicts) existing.acknowledge_conflicts = true
      if (opts?.modifier_option_ids !== undefined) existing.modifier_option_ids = [...opts.modifier_option_ids]
    } else if (delta > 0) {
      items.push({
        dish_id: dishId,
        quantity: delta,
        note: (opts?.note || '').trim(),
        acknowledge_conflicts: Boolean(opts?.acknowledge_conflicts),
        modifier_option_ids: [...(opts?.modifier_option_ids || [])],
      })
    }
    const filtered = items.filter((row) => row.quantity > 0)
    return ensureDraftPayload(filtered)
  }

  async function updateItemMeta(
    dishId: number,
    opts: { note?: string; acknowledge_conflicts?: boolean }
  ) {
    if (!state.value) return null
    const items = state.value.draft.items.map((row) => ({
      dish_id: row.dish_id,
      quantity: row.quantity,
      note: row.dish_id === dishId && opts.note !== undefined ? opts.note.trim() : stripAckPrefix(row.preparation_note),
      acknowledge_conflicts:
        row.dish_id === dishId && opts.acknowledge_conflicts !== undefined
          ? opts.acknowledge_conflicts
          : Boolean(row.conflict_acknowledged),
      modifier_option_ids: [...(row.modifier_option_ids || [])],
    }))
    return ensureDraftPayload(items)
  }

  async function clearDraft() {
    return ensureDraftPayload([])
  }

  async function submitDraft() {
    if (!token.value || !state.value || !state.value.draft.items.length || !state.value.draft.id) return null
    error.value = ''
    try {
      const res = await api<{ id: number; status: string }>('/guest/orders', {
        method: 'POST',
        token: token.value,
        body: {
          draft_id: state.value.draft.id,
          draft_version: state.value.draft.draft_version,
          request_id: nextRequestId(),
        },
      })
      notice.value =
        res.status === 'RETURNED'
          ? '订单因余量或价格变化退回，请在点餐页核对'
          : '订单已直接送往后厨制作，可随时查看出菜进度'
      return await refresh()
    } catch (err) {
      error.value = errorText(err)
      throw err
    }
  }

  async function requestService(kind: 'WATER' | 'SERVING_CHOPSTICKS' | 'CHILD_CHAIR' | 'REMIND_DISH' | 'CHECKOUT', orderItemId?: number) {
    if (!token.value) return null
    const res = await api<{ id: number; status: string }>('/guest/services', {
      method: 'POST',
      token: token.value,
      body: { request_kind: kind, order_item_id: orderItemId ?? null },
    })
    await refresh()
    return res
  }

  async function saveSettings(payload: Record<string, unknown>) {
    if (!token.value) return null
    const res = await api<VisitState>('/guest/settings', {
      method: 'PUT',
      token: token.value,
      body: payload,
    })
    state.value = res
    return res
  }

  function signOutGuest() {
    stopStream()
    syncToken('')
    state.value = null
  }

  const draftCount = computed(() =>
    (state.value?.draft.items || []).reduce((acc, item) => acc + item.quantity, 0)
  )

  const confirmedCount = computed(() =>
    (state.value?.batches || [])
      .filter((b) => b.status === 'CONFIRMED')
      .reduce((acc, b) => acc + b.items.filter((i) => i.kitchen_state !== 'CANCELLED' && i.kitchen_state !== 'ABORTED').reduce((s, i) => s + i.quantity, 0), 0)
  )

  const draftSubtotalFen = computed(() =>
    (state.value?.draft.items || []).reduce((acc, i) => acc + i.price_fen * i.quantity, 0)
  )

  return {
    token,
    state,
    loading,
    notice,
    error,
    cartDrawerOpen,
    draftCount,
    confirmedCount,
    draftSubtotalFen,
    syncToken,
    refresh,
    joinByCode,
    startStream,
    stopStream,
    ensureDraftPayload,
    changeItemQty,
    updateItemMeta,
    clearDraft,
    submitDraft,
    requestService,
    saveSettings,
    signOutGuest,
    openCart: () => { cartDrawerOpen.value = true },
    closeCart: () => { cartDrawerOpen.value = false },
    toggleCart: () => { cartDrawerOpen.value = !cartDrawerOpen.value },
  }
})
