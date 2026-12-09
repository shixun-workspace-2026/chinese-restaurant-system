<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { money } from '../api/client'
import { useCatalogStore } from '../stores/catalog'
import { useMemberStore } from '../stores/member'
import { useTableStore } from '../stores/table'

const router = useRouter()
const catalog = useCatalogStore()
const table = useTableStore()
const member = useMemberStore()

const activeMega = ref<string | null>(null)
const searchText = ref('')
const searchFocused = ref(false)
let closeTimer: number | null = null

const MEGA_TABS = [
  { key: 'signature', label: '招牌必点', filter: (d: (typeof catalog.dishes)[number]) => d.menu_category === 'MAIN' && d.is_listed && !d.issue },
  { key: 'spicy', label: '川湘热辣', filter: (d: (typeof catalog.dishes)[number]) => (d.cuisine === '川菜' || d.cuisine === '湘菜') && d.is_listed },
  { key: 'fresh', label: '粤苏浙鲜', filter: (d: (typeof catalog.dishes)[number]) => ['粤菜', '苏菜', '浙菜', '鲁菜', '闽菜'].includes(d.cuisine) && d.is_listed },
  { key: 'local', label: '赣徽风味', filter: (d: (typeof catalog.dishes)[number]) => (d.cuisine === '赣菜' || d.cuisine === '徽菜') && d.is_listed },
  { key: 'staple', label: '主食甜饮', filter: (d: (typeof catalog.dishes)[number]) => ['STAPLE', 'DESSERT', 'DRINK', 'SNACK'].includes(d.menu_category) && d.is_listed },
]

const megaItems = computed(() => {
  const tab = MEGA_TABS.find((t) => t.key === activeMega.value)
  if (!tab) return []
  return catalog.dishes.filter(tab.filter).slice(0, 6)
})

const searchResults = computed(() => {
  if (!searchText.value.trim()) return []
  return catalog.searchDishes(searchText.value, 6)
})

function openMega(key: string) {
  if (closeTimer) {
    window.clearTimeout(closeTimer)
    closeTimer = null
  }
  activeMega.value = key
}

function scheduleCloseMega() {
  if (closeTimer) window.clearTimeout(closeTimer)
  closeTimer = window.setTimeout(() => {
    activeMega.value = null
  }, 130)
}

function cancelCloseMega() {
  if (closeTimer) {
    window.clearTimeout(closeTimer)
    closeTimer = null
  }
}

function submitSearch() {
  const q = searchText.value.trim()
  searchFocused.value = false
  void router.push(q ? { path: '/menu', query: { q } } : { path: '/menu' })
}

function pickSearchItem(dishId: number) {
  searchFocused.value = false
  searchText.value = ''
  void router.push(`/dish/${dishId}`)
}

function handleSearchBlur() {
  window.setTimeout(() => {
    searchFocused.value = false
  }, 180)
}
</script>

<template>
  <div class="site-chrome" @mouseleave="scheduleCloseMega">
    <div class="site-util">
      <div class="site-util-inner">
        <div class="util-links">
          <span>一桌好菜 · 九大菜系时令现烹</span>
          <span class="util-sep">|</span>
          <span>周二全天 9 折 · 会员 8.8 折（周二 7.9 折）</span>
        </div>
        <div class="util-links util-right">
          <span class="engine-badge" :class="catalog.engineMode === 'MODEL' ? 'is-model' : 'is-local'">
            {{ catalog.engineMode === 'MODEL' ? 'AI 大模型在线' : 'AI 智能引擎就绪' }}
          </span>
          <RouterLink to="/login">
            {{ member.profile ? `会员 ${member.profile.phone || '已登录'}` : '会员登录 / 注册' }}
          </RouterLink>
          <span class="util-sep">|</span>
          <RouterLink to="/staff">前厅工作台</RouterLink>
          <span class="util-sep">|</span>
          <RouterLink to="/kitchen">后厨看板</RouterLink>
          <button type="button" class="util-cart-btn" @click="table.openCart()">
            餐单草稿
            <strong v-if="table.draftCount">({{ table.draftCount }})</strong>
            <span v-else-if="table.state">({{ table.state.visit.table_code }})</span>
          </button>
        </div>
      </div>
    </div>

    <header class="site-nav">
      <div class="site-nav-inner">
        <RouterLink to="/" class="site-brand">
          <span class="brand-seal">菜</span>
          <span>
            <b>一桌好菜</b>
            <small>中餐智能协同</small>
          </span>
        </RouterLink>

        <nav class="mega-nav" aria-label="主导航">
          <button
            v-for="tab in MEGA_TABS"
            :key="tab.key"
            type="button"
            class="mega-trigger"
            :class="{ active: activeMega === tab.key }"
            @mouseenter="openMega(tab.key)"
            @focus="openMega(tab.key)"
            @click="router.push('/menu')"
          >
            {{ tab.label }}
          </button>
          <RouterLink to="/menu" class="mega-link">全部菜品</RouterLink>
          <RouterLink to="/order" class="mega-link mega-ai">AI 桌边点餐</RouterLink>
        </nav>

        <div class="nav-right-tools">
          <form class="nav-search" @submit.prevent="submitSearch">
            <input
              v-model="searchText"
              type="search"
              placeholder="搜菜名、菜系或口味"
              aria-label="搜索菜品"
              @focus="searchFocused = true"
              @blur="handleSearchBlur"
            />
            <button type="submit" aria-label="搜索">搜索</button>
            <div v-if="searchFocused && searchResults.length" class="search-dropdown">
              <button
                v-for="dish in searchResults"
                :key="dish.id"
                type="button"
                class="search-result-row"
                @mousedown.prevent="pickSearchItem(dish.id)"
              >
                <img :src="dish.image_path || undefined" :alt="dish.name" />
                <div>
                  <strong>{{ dish.name }}</strong>
                  <small>{{ dish.cuisine }} · {{ dish.tastes.map((t) => t.name).slice(0, 2).join(' / ') || '家常风味' }}</small>
                </div>
                <span>{{ money(dish.price_fen) }}</span>
              </button>
            </div>
          </form>

          <button type="button" class="nav-cart-pill" @click="table.openCart()">
            <span>本桌餐单</span>
            <b v-if="table.draftCount">{{ table.draftCount }}</b>
          </button>
        </div>
      </div>

      <transition name="mega-fade">
        <div
          v-if="activeMega && megaItems.length"
          class="mega-dropdown"
          @mouseenter="cancelCloseMega"
          @mouseleave="scheduleCloseMega"
        >
          <div class="mega-dropdown-inner">
            <RouterLink
              v-for="item in megaItems"
              :key="item.id"
              :to="`/dish/${item.id}`"
              class="mega-card"
              @click="activeMega = null"
            >
              <div class="mega-thumb">
                <img :src="item.image_path || undefined" :alt="item.name" />
              </div>
              <strong class="mega-title">{{ item.name }}</strong>
              <span class="mega-meta">{{ item.cuisine }} · {{ item.tastes.map((t) => t.name).slice(0, 2).join('/') || '招牌' }}</span>
              <b class="mega-price">{{ money(item.price_fen) }}</b>
            </RouterLink>
          </div>
        </div>
      </transition>
    </header>
  </div>
</template>
