import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../api/client'
import type { Dish, TasteGroup } from '../types/restaurant'

interface CatalogPayload {
  dishes: Dish[]
  taste_groups: TasteGroup[]
  business_date: string
  demo: boolean
  engine_mode?: 'MODEL' | 'LOCAL'
}

export const useCatalogStore = defineStore('catalog', () => {
  const dishes = ref<Dish[]>([])
  const tasteGroups = ref<TasteGroup[]>([])
  const businessDate = ref('')
  const demoMode = ref(false)
  const engineMode = ref<'MODEL' | 'LOCAL'>('LOCAL')
  const loaded = ref(false)
  const loading = ref(false)
  let inflight: Promise<void> | null = null

  async function load(force = false, guestToken = '') {
    if (loaded.value && !force && !guestToken) return
    if (inflight && !force) return inflight
    loading.value = true
    const req = guestToken
      ? api<CatalogPayload>('/guest/menu', { token: guestToken }).catch(() => api<CatalogPayload>('/catalog'))
      : api<CatalogPayload>('/catalog')
    inflight = req
      .then((res) => {
        dishes.value = res.dishes || []
        if (res.taste_groups?.length) tasteGroups.value = res.taste_groups
        if (res.business_date) businessDate.value = res.business_date
        if (res.demo !== undefined) demoMode.value = Boolean(res.demo)
        if (res.engine_mode) engineMode.value = res.engine_mode === 'MODEL' ? 'MODEL' : 'LOCAL'
        loaded.value = true
      })
      .finally(() => {
        loading.value = false
        inflight = null
      })
    return inflight
  }

  const cuisines = computed(() => {
    const order: string[] = []
    for (const d of dishes.value) {
      if (d.cuisine === '饮品' || !d.is_listed) continue
      if (!order.includes(d.cuisine)) order.push(d.cuisine)
    }
    return order
  })

  function dishById(id: number) {
    return dishes.value.find((d) => d.id === id) || null
  }

  function searchDishes(query: string, limit = 8) {
    const q = query.trim().toLowerCase()
    if (!q) return dishes.value.filter((d) => d.is_listed).slice(0, limit)
    return dishes.value
      .filter((d) => {
        if (!d.is_listed) return false
        const blob = `${d.name} ${d.cuisine} ${d.composition || ''} ${d.tastes.map((t) => t.name).join(' ')}`.toLowerCase()
        return blob.includes(q)
      })
      .slice(0, limit)
  }

  return {
    dishes,
    tasteGroups,
    businessDate,
    demoMode,
    engineMode,
    loaded,
    loading,
    cuisines,
    load,
    dishById,
    searchDishes,
  }
})
