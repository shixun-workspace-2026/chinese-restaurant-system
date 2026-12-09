<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import DishCard from '../components/DishCard.vue'
import { ApiError, api, errorText, money } from '../api/client'
import { useCatalogStore } from '../stores/catalog'
import { useTableStore } from '../stores/table'
import type { Dish, Evidence } from '../types/restaurant'
import { discountName, discountRate, labels, tasteGroupNames } from '../types/restaurant'

const route = useRoute()
const catalog = useCatalogStore()
const table = useTableStore()

const requestedTable = typeof route.query.table === 'string' ? route.query.table.toUpperCase() : ''
const invite = typeof route.query.invite === 'string' ? route.query.invite : ''

const dishes = computed(() => catalog.dishes)
const tasteGroups = computed(() => catalog.tasteGroups)
const loading = computed(() => catalog.loading)
const error = ref('')
const busy = ref(false)
const notice = ref('')
const showCartPreview = ref(false)
const confirmClearDraft = ref(false)

const cuisine = ref(typeof route.query.cuisine === 'string' ? route.query.cuisine : '')
const category = ref(typeof route.query.cat === 'string' ? route.query.cat : '')
const query = ref(typeof route.query.q === 'string' ? route.query.q : (typeof route.query.dish === 'string' ? route.query.dish : ''))
const tasteFilters = ref<string[]>([])
const hideConflicts = ref(false)
const sortBy = ref<'default' | 'price_asc' | 'price_desc'>('default')

const modal = ref<HTMLDialogElement | null>(null)
const selected = ref<Dish | null>(null)
const detail = ref<Evidence | null>(null)
const detailError = ref('')

const state = computed(() => table.state)
const token = computed(() => table.token)

const categories = ['COLD', 'MAIN', 'VEGETABLE', 'SOUP', 'STAPLE', 'SNACK', 'DESSERT', 'DRINK']
const cuisines = computed(() => [...new Set(dishes.value.map((d) => d.cuisine))])
const tasteNames = computed(() => tasteGroups.value.map((g) => g.name))

const tasteGroupMap = computed(() =>
  Object.fromEntries(
    tasteGroups.value.flatMap((g) =>
      g.taste_ids.map((id) => {
        const tasteName = dishes.value.flatMap((d) => d.tastes).find((t) => t.id === id)?.name
        return tasteName ? [[tasteName, g.name]] : []
      })
    )
  )
)

const draftQuantities = computed(() =>
  Object.fromEntries((state.value?.draft.items || []).map((item) => [item.dish_id, item.quantity]))
)

const draftCount = computed(() => table.draftCount)
const orderTarget = computed(() => ({
  path: '/order',
  query: invite ? { table: requestedTable, invite } : {},
}))

function decorateDish(d: Dish): Dish {
  const visit = state.value?.visit
  if (!visit) return d
  const conflicts: NonNullable<Dish['conflict_warnings']> = []
  for (const label of d.allergy_matches || []) {
    conflicts.push({ type: 'ALLERGY', label, detail: `过敏原：${label}`, blocking: true })
  }
  for (const label of d.diet_matches || []) {
    conflicts.push({ type: 'AVOID', label, detail: `忌口：${label}`, blocking: false })
  }
  if (visit.avoid_spicy && d.tastes.some((t) => ['香辣', '麻辣', '鲜辣', '酸辣'].includes(t.name))) {
    conflicts.push({ type: 'SPICY', label: '辣味', detail: '含辣味风味', blocking: false })
  }
  return conflicts.length ? { ...d, conflict_warnings: conflicts } : d
}

const displayed = computed(() => {
  const q = query.value.trim().toLowerCase()
  const filtered = dishes.value
    .filter((d) => d.is_listed)
    .map(decorateDish)
    .filter((d) => {
      if (cuisine.value && d.cuisine !== cuisine.value) return false
      if (category.value && d.menu_category !== category.value) return false
      if (tasteFilters.value.length) {
        const groupList = d.taste_groups || []
        const dishTasteNames = d.tastes.map((t) => t.name)
        const ok = tasteFilters.value.some((tf) => groupList.includes(tf) || dishTasteNames.includes(tf) || groupList.some((g) => tasteGroupNames[g] === tf))
        if (!ok) return false
      }
      if (hideConflicts.value && d.conflict_warnings?.length) return false
      if (q) {
        const blob = `${d.name} ${d.cuisine} ${d.composition || ''}`.toLowerCase()
        if (!blob.includes(q)) return false
      }
      return true
    })
  if (sortBy.value === 'price_asc') filtered.sort((a, b) => a.price_fen - b.price_fen)
  else if (sortBy.value === 'price_desc') filtered.sort((a, b) => b.price_fen - a.price_fen)
  return filtered
})

function toggleTaste(name: string) {
  const idx = tasteFilters.value.indexOf(name)
  if (idx >= 0) tasteFilters.value.splice(idx, 1)
  else tasteFilters.value.push(name)
}

async function load() {
  error.value = ''
  try {
    if (invite || requestedTable) {
      await table.joinByCode(requestedTable, invite)
    } else if (table.token) {
      await table.refresh()
    }
    await catalog.load(true, table.token)
  } catch (err) {
    error.value = errorText(err)
  }
}

async function changeDishQty(dish: { id: number; name: string }, delta: number, acknowledge = false) {
  notice.value = ''
  if (!token.value || !state.value) {
    table.openCart()
    notice.value = '请先绑定本桌邀请码，即可直接加入草稿'
    return
  }
  busy.value = true
  try {
    await table.changeItemQty(dish.id, delta, acknowledge ? { acknowledge_conflicts: true } : undefined)
    notice.value =
      delta > 0
        ? `已将「${dish.name}」加入本桌草稿${acknowledge ? '（已确认提示）' : ''}`
        : `已调整「${dish.name}」份数`
  } catch (err) {
    notice.value = errorText(err)
  } finally {
    busy.value = false
  }
}

async function clearMenuDraft() {
  busy.value = true
  notice.value = ''
  try {
    await table.clearDraft()
    notice.value = '已清空本桌未提交草稿'
  } catch (err) {
    notice.value = errorText(err)
  } finally {
    busy.value = false
  }
}

async function openEvidence(dish: Dish) {
  selected.value = dish
  detail.value = null
  detailError.value = ''
  modal.value?.showModal()
  if (!token.value) return
  try {
    detail.value = await api<Evidence>(`/guest/dishes/${dish.id}/evidence`, { token: token.value })
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      detailError.value = '桌台凭证已过期，请重新绑定邀请码查看批次溯源'
    } else {
      detailError.value = errorText(err)
    }
  }
}

watch(
  () => route.query,
  (q) => {
    if (typeof q.cuisine === 'string') cuisine.value = q.cuisine
    if (typeof q.cat === 'string') category.value = q.cat
    if (typeof q.q === 'string') query.value = q.q
  }
)

onMounted(() => {
  void load()
})
</script>

<template>
  <main class="page stack menu-page">
    <section class="menu-heading row between wrap">
      <div>
        <h1>今日菜单</h1>
        <p class="meta">支持跨菜系自由筛选、多口味叠选与单菜详情定制；忌口菜品保留提醒而不隐身。</p>
      </div>
      <RouterLink :to="orderTarget" class="site-cta">{{ state ? '回点餐助手' : '去点餐' }} ↗</RouterLink>
    </section>

    <div v-if="state" class="menu-cart stack">
      <div class="row between wrap">
        <div>
          <strong>{{ state.visit.display_name }}（{{ discountName[state.bill.discount_kind] }} {{ discountRate(state.bill) }}）</strong>
          <span class="meta"> · 草稿 {{ draftCount }} 份 · 估价 {{ money((state.estimated_bill || state.bill).payable_fen) }}</span>
        </div>
        <div class="row wrap">
          <button v-if="state.draft.items.length" type="button" class="secondary small" @click="showCartPreview = !showCartPreview">
            {{ showCartPreview ? '收起预览' : '预览草稿' }}
          </button>
          <button type="button" class="secondary small" @click="table.openCart()">打开餐单抽屉</button>
        </div>
      </div>

      <div v-if="showCartPreview && state.draft.items.length" class="menu-cart-items">
        <div v-for="item in state.draft.items" :key="item.dish_id" class="row between menu-cart-line">
          <span>
            {{ item.name }} × {{ item.quantity }}
            <small v-if="item.preparation_note" class="meta">（{{ item.preparation_note }}）</small>
          </span>
          <div class="row">
            <button type="button" class="secondary small" aria-label="减一份" :disabled="busy" @click="changeDishQty({ id: item.dish_id, name: item.name }, -1)">−</button>
            <b>{{ money(item.price_fen * item.quantity) }}</b>
            <button type="button" class="secondary small" aria-label="加一份" :disabled="busy" @click="changeDishQty({ id: item.dish_id, name: item.name }, 1)">＋</button>
          </div>
        </div>
        <div class="row between wrap">
          <div v-if="confirmClearDraft" class="row wrap">
            <button type="button" class="primary small" :disabled="busy" @click="confirmClearDraft = false; clearMenuDraft()">确认清空</button>
            <button type="button" class="secondary small" :disabled="busy" @click="confirmClearDraft = false">取消</button>
          </div>
          <button v-else type="button" class="link" :disabled="busy" @click="confirmClearDraft = true">清空草稿</button>
          <RouterLink to="/order?panel=cart" class="site-cta">前往确认送厨 ↗</RouterLink>
        </div>
      </div>
    </div>

    <p v-if="notice" class="notice menu-status" role="status">{{ notice }}</p>
    <p v-if="loading && !dishes.length" class="menu-status" role="status">正在读取今日菜单…</p>
    <div v-else-if="error" class="panel stack">
      <p role="alert">{{ error }}</p>
      <button class="secondary" @click="load">重新读取</button>
    </div>

    <template v-else>
      <div class="filters toolbar">
        <input v-model="query" aria-label="搜索菜名" placeholder="搜索菜名、风味或原料" />
        <select v-model="cuisine" aria-label="筛选菜系">
          <option value="">全部菜系</option>
          <option v-for="c in cuisines" :key="c">{{ c }}</option>
        </select>
        <select v-model="category" aria-label="筛选菜类">
          <option value="">全部分类</option>
          <option v-for="c in categories" :key="c" :value="c">{{ labels[c] }}</option>
        </select>
        <select v-model="sortBy" aria-label="排序方式">
          <option value="default">推荐排序</option>
          <option value="price_asc">价格从低到高</option>
          <option value="price_desc">价格从高到低</option>
        </select>
        <label v-if="state" class="safe-toggle">
          <input v-model="hideConflicts" type="checkbox" />
          <span>隐藏含本桌忌口/过敏菜</span>
        </label>
      </div>

      <div class="menu-tastes" role="group" aria-label="按精简口味筛选">
        <button type="button" :aria-pressed="tasteFilters.length === 0" @click="tasteFilters = []">全部口味</button>
        <button
          v-for="t in tasteNames"
          :key="t"
          type="button"
          :aria-pressed="tasteFilters.includes(t)"
          @click="toggleTaste(t)"
        >
          {{ t }}
        </button>
      </div>

      <div v-if="displayed.length" class="dish-grid menu-grid">
        <DishCard
          v-for="d in displayed"
          :key="d.id"
          :dish="d"
          :draft-qty="draftQuantities[d.id] || 0"
          :disabled="busy"
          :taste-groups="tasteGroupMap"
          show-detail-link
          @add="changeDishQty(d, 1)"
          @ack-add="changeDishQty(d, 1, true)"
          @remove="changeDishQty(d, -1)"
          @evidence="openEvidence(d)"
        />
      </div>
      <p v-else class="panel">当前筛选下没有菜品，试试取消限制条件或点击「全部口味」。</p>
    </template>

    <dialog ref="modal" class="menu-dialog" aria-labelledby="menu-dish-title" @close="selected = null">
      <section v-if="selected" class="stack">
        <div class="row between">
          <h2 id="menu-dish-title">{{ selected.name }}</h2>
          <button class="secondary small" @click="modal?.close()">关闭</button>
        </div>
        <p class="meta">{{ selected.cuisine }} · {{ labels[selected.menu_category] }} · {{ money(selected.price_fen) }}</p>
        <p v-if="selected.composition"><strong>配料与风味：</strong>{{ selected.composition }}</p>
        <p v-if="selected.allergens.length" class="notice">含常见过敏原：{{ selected.allergens.join('、') }}</p>
        <p v-else class="meta">当前没有已登记的过敏原标签。</p>

        <div v-if="detail" class="stack">
          <div v-for="lot in detail.lots" :key="lot.lot_code" class="ticket">
            <b>{{ lot.public_label || lot.lot_code }} · {{ lot.lot_code }}</b>
            <p>{{ lot.origin_label }} · {{ lot.received_on }}</p>
          </div>
        </div>
        <p v-else-if="detailError" class="meta">{{ detailError }}</p>

        <div class="row between wrap">
          <RouterLink :to="`/dish/${selected.id}`" class="site-cta" @click="modal?.close()">进入完整详情页定制 →</RouterLink>
          <RouterLink v-if="!state" :to="{ path: '/order', query: { dish: selected.id, ...(invite ? { table: requestedTable, invite } : {}) } }" class="link" @click="modal?.close()">查看供应资料</RouterLink>
        </div>
      </section>
    </dialog>
  </main>
</template>

<style scoped>
.menu-page{max-width:1240px;margin:0 auto;padding:20px clamp(14px,3vw,24px) 46px;gap:16px}
.menu-cart{padding:13px 16px;border-radius:14px;background:#faf5e8;border:1px solid #e4d8bd}
.menu-cart-items{display:grid;gap:8px;border-top:1px solid #e6dbc4;padding-top:10px}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
.safe-toggle{display:inline-flex;align-items:center;gap:6px;font-size:.84rem;color:#524432;padding:4px 8px;background:#f8f3e7;border-radius:8px;cursor:pointer}
.menu-tastes{display:flex;flex-wrap:wrap;gap:8px}
.menu-tastes button{border:1px solid #dad0bc;background:#fff;border-radius:999px;padding:6px 14px;cursor:pointer;font:inherit;font-size:.86rem}
.menu-tastes button[aria-pressed="true"]{background:#3c4a32;border-color:#3c4a32;color:#fff;font-weight:700}
.menu-dialog{border:0;border-radius:16px;max-width:520px;width:92vw;padding:20px}
.menu-dialog::backdrop{background:rgba(20,16,12,.5)}
</style>
