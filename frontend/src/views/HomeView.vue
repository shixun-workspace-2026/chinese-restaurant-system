<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { errorText, money } from '../api/client'
import { useCatalogStore } from '../stores/catalog'
import { useTableStore } from '../stores/table'
import type { Dish } from '../types/restaurant'
import { discountedFen, labels, tasteGroupNames } from '../types/restaurant'
import '../styles/home.css'

const catalog = useCatalogStore()
const table = useTableStore()

const slideIndex = ref(0)
const heroPaused = ref(false)
const hoverCat = ref<string | null>(null)
const selectedCuisine = ref('赣菜')
const spicyFloorTab = ref<'hot' | 'cold' | 'soup'>('hot')
const freshFloorTab = ref<'fresh' | 'sweet' | 'staple'>('fresh')
const quickFeedback = ref<{ type: 'error' | 'ok'; text: string } | null>(null)
const visibleSections = ref<Record<string, boolean>>({
  promo: true,
  cuisines: true,
  spicy: true,
  fresh: true,
  flagship: true,
})

const AUTO_INTERVAL_MS = 4600
let slideTimer: number | null = null
let revealObserver: IntersectionObserver | null = null

const CUISINES = ['赣菜', '川菜', '粤菜', '湘菜', '苏菜', '浙菜', '鲁菜', '闽菜', '徽菜']

const RAIL_GROUPS = [
  { key: '川湘', label: '川湘热辣 · 江湖菜', filter: (d: Dish) => ['川菜', '湘菜'].includes(d.cuisine) },
  { key: '粤闽', label: '粤闽清鲜 · 蒸炖海味', filter: (d: Dish) => ['粤菜', '闽菜'].includes(d.cuisine) },
  { key: '苏浙', label: '苏浙本味 · 江南时令', filter: (d: Dish) => ['苏菜', '浙菜'].includes(d.cuisine) },
  { key: '赣徽', label: '赣徽山珍 · 浓醇炖烧', filter: (d: Dish) => ['赣菜', '徽菜'].includes(d.cuisine) },
  { key: '鲁菜', label: '齐鲁经典 · 礼宴名馔', filter: (d: Dish) => d.cuisine === '鲁菜' },
  { key: '汤羹', label: '暖胃汤羹 · 滋补慢熬', filter: (d: Dish) => d.menu_category === 'SOUP' },
  { key: '冷碟', label: '下酒冷菜 · 开胃前奏', filter: (d: Dish) => d.menu_category === 'COLD' },
  { key: '主食', label: '手作主食 · 炒饭点心', filter: (d: Dish) => d.menu_category === 'STAPLE' || d.menu_category === 'SNACK' },
  { key: '甜饮', label: '餐后甜品 · 解腻茶饮', filter: (d: Dish) => d.menu_category === 'DESSERT' || d.menu_category === 'DRINK' },
]

const heroSlides = computed<Dish[]>(() => {
  const picks: Dish[] = []
  const targets = ['XIANG-04', 'CHUAN-02', 'STAPLE-04', 'GAN-04', 'CHUAN-03']
  for (const code of targets) {
    const found = catalog.dishes.find((d) => d.is_listed && d.dish_code === code && !d.issue)
    if (found) picks.push(found)
  }
  if (picks.length < 5) {
    for (const d of catalog.dishes) {
      if (d.is_listed && !picks.some((p) => p.id === d.id)) picks.push(d)
      if (picks.length >= 5) break
    }
  }
  return picks.slice(0, 5)
})

function dishPhoto(code: string, fallbackSlideIdx = 0) {
  const matched = catalog.dishes.find((d) => d.is_listed && d.dish_code === code && d.image_path)
  if (matched?.image_path) return matched.image_path
  return heroSlides.value[fallbackSlideIdx]?.image_path || undefined
}

const activeSlide = computed(() => heroSlides.value[slideIndex.value] || heroSlides.value[0] || null)

const flyoutDishes = computed(() => {
  const group = RAIL_GROUPS.find((g) => g.key === hoverCat.value)
  if (!group) return []
  return catalog.dishes.filter((d) => d.is_listed && group.filter(d)).slice(0, 12)
})

const cuisineDishes = computed(() => {
  return catalog.dishes
    .filter((d) => d.is_listed && (selectedCuisine.value === 'ALL' || d.cuisine === selectedCuisine.value))
    .slice(0, selectedCuisine.value === 'ALL' ? 10 : 8)
})

const spicyFloorDishes = computed(() => {
  const pool = catalog.dishes.filter((d) => d.is_listed)
  if (spicyFloorTab.value === 'cold') return pool.filter((d) => d.menu_category === 'COLD').slice(0, 8)
  if (spicyFloorTab.value === 'soup') return pool.filter((d) => d.menu_category === 'SOUP').slice(0, 8)
  return pool.filter((d) => ['川菜', '湘菜', '赣菜'].includes(d.cuisine) && d.menu_category === 'MAIN').slice(0, 8)
})

const freshFloorDishes = computed(() => {
  const pool = catalog.dishes.filter((d) => d.is_listed)
  if (freshFloorTab.value === 'sweet') return pool.filter((d) => d.menu_category === 'DESSERT' || d.menu_category === 'DRINK').slice(0, 8)
  if (freshFloorTab.value === 'staple') return pool.filter((d: Dish) => d.menu_category === 'STAPLE' || d.menu_category === 'SNACK').slice(0, 8)
  return pool.filter((d) => ['粤菜', '苏菜', '浙菜', '鲁菜', '闽菜'].includes(d.cuisine) && d.menu_category === 'MAIN').slice(0, 8)
})

function resetAutoTimer() {
  if (slideTimer) window.clearInterval(slideTimer)
  slideTimer = window.setInterval(() => {
    if (!heroPaused.value && !hoverCat.value && heroSlides.value.length > 1) {
      slideIndex.value = (slideIndex.value + 1) % heroSlides.value.length
    }
  }, AUTO_INTERVAL_MS)
}

function goSlide(idx: number) {
  if (!heroSlides.value.length) return
  slideIndex.value = (idx + heroSlides.value.length) % heroSlides.value.length
  resetAutoTimer()
}

function nextSlide() {
  goSlide(slideIndex.value + 1)
}

function prevSlide() {
  goSlide(slideIndex.value - 1)
}

function togglePause() {
  heroPaused.value = !heroPaused.value
  if (!heroPaused.value) resetAutoTimer()
}

async function quickAdd(dishId: number) {
  quickFeedback.value = null
  if (!table.token || !table.state) {
    table.openCart()
    return
  }
  try {
    await table.changeItemQty(dishId, 1)
    const dishName = catalog.dishById(dishId)?.name || '菜品'
    quickFeedback.value = { type: 'ok', text: `已将「${dishName}」加入本桌草稿` }
  } catch (err) {
    quickFeedback.value = { type: 'error', text: errorText(err) }
  }
}

function setupScrollReveals() {
  if (typeof IntersectionObserver === 'undefined') return
  const targets = document.querySelectorAll<HTMLElement>('[data-reveal]')
  if (!targets.length) return
  for (const el of targets) {
    const key = el.dataset.reveal
    if (key) visibleSections.value[key] = false
  }
  revealObserver = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          const key = (entry.target as HTMLElement).dataset.reveal
          if (key) visibleSections.value[key] = true
          revealObserver?.unobserve(entry.target)
        }
      }
    },
    { threshold: 0.08, rootMargin: '0px 0px -30px 0px' }
  )
  for (const el of targets) revealObserver.observe(el)
}

onMounted(async () => {
  await catalog.load()
  resetAutoTimer()
  setupScrollReveals()
})

onBeforeUnmount(() => {
  if (slideTimer) window.clearInterval(slideTimer)
  revealObserver?.disconnect()
})
</script>

<template>
  <main class="home-page">
    <section class="hero-stage" @mouseleave="hoverCat = null">
      <div class="hero-backdrop home-hero-visual">
        <img
          v-for="(slide, idx) in heroSlides"
          :key="slide.id"
          :src="slide.image_path || undefined"
          :alt="slide.name"
          class="hero-slide-img"
          :class="{ 'is-active': slideIndex === idx }"
        />
      </div>

      <div class="hero-container">
        <aside class="hero-cat-rail" aria-label="风味快速导航" @mouseleave="hoverCat = null">
          <button
            v-for="group in RAIL_GROUPS"
            :key="group.key"
            type="button"
            class="hero-cat-btn"
            :class="{ active: hoverCat === group.key }"
            @mouseenter="hoverCat = group.key"
            @focus="hoverCat = group.key"
          >
            <span>{{ group.label }}</span>
            <span>›</span>
          </button>

          <transition name="flyout-fade">
            <div v-if="hoverCat && flyoutDishes.length" class="hero-cat-flyout">
              <div class="flyout-head">
                <strong>{{ RAIL_GROUPS.find((g) => g.key === hoverCat)?.label }}</strong>
                <RouterLink to="/menu">进入完整菜单 →</RouterLink>
              </div>
              <div class="flyout-grid">
                <RouterLink
                  v-for="d in flyoutDishes"
                  :key="d.id"
                  :to="`/dish/${d.id}`"
                  class="flyout-item"
                >
                  <img :src="d.image_path || undefined" :alt="d.name" />
                  <div>
                    <strong>{{ d.name }}</strong>
                    <small>{{ money(d.price_fen) }}</small>
                  </div>
                </RouterLink>
              </div>
            </div>
          </transition>
        </aside>

        <div class="hero-main">
          <div class="hero-copy-wrap">
            <transition name="hero-copy-rise" mode="out-in">
              <div v-if="activeSlide" :key="activeSlide.id" class="hero-copy">
                <span class="hero-eyebrow">TODAY'S SIGNATURE · {{ activeSlide.cuisine }}</span>
                <div class="hero-title-row">
                  <h1>{{ activeSlide.name }}</h1>
                  <b class="hero-price-inline">{{ money(activeSlide.price_fen) }}</b>
                </div>
                <p class="hero-desc">
                  {{ activeSlide.composition || '当季鲜采原料搭配经典火候工艺，不设标签硬限制。' }}
                  <span>· 整桌 8.8 折约 {{ money(discountedFen(activeSlide.price_fen, 88)) }} · {{ (activeSlide.taste_groups || []).map((g) => tasteGroupNames[g] || g).join(' / ') || '经典风味' }}</span>
                </p>
                <div class="hero-actions">
                  <RouterLink :to="`/dish/${activeSlide.id}`" class="hero-btn primary">查看详情与加菜</RouterLink>
                  <RouterLink :to="`/order?dish=${activeSlide.id}`" class="hero-btn glass">AI 桌边问此菜</RouterLink>
                  <button type="button" class="hero-btn subtle" @click="nextSlide">下一道特色菜</button>
                </div>
              </div>
            </transition>
          </div>

          <div class="hero-controls-bar">
            <div class="hero-slide-strip" aria-label="特色轮播切换">
              <button
                v-for="(slide, idx) in heroSlides"
                :key="slide.id"
                type="button"
                class="home-slide-button"
                :aria-pressed="slideIndex === idx"
                @click="goSlide(idx)"
              >
                {{ slide.cuisine }} · {{ slide.name }}
                <span v-if="slideIndex === idx" class="slide-progress" :class="{ 'is-paused': heroPaused || Boolean(hoverCat) }" />
              </button>
            </div>
            <div class="hero-nav-arrows">
              <button type="button" class="hero-arrow-btn" aria-label="上一道特色菜" @click="prevSlide">‹</button>
              <button type="button" class="hero-arrow-btn" aria-label="切换下一道特色菜" @click="nextSlide">›</button>
              <button type="button" class="hero-pause-btn" @click="togglePause">{{ heroPaused ? '▶ 继续' : '❚❚ 暂停' }}</button>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section class="home-section reveal-section" :class="{ 'is-visible': visibleSections.promo }" data-reveal="promo">
      <div class="home-promo-strip">
        <div class="promo-tiles">
          <RouterLink to="/order" class="promo-tile"><b>AI</b><span>智能配餐</span></RouterLink>
          <RouterLink to="/login" class="promo-tile"><b>7.9折</b><span>周二会员日</span></RouterLink>
          <RouterLink to="/menu" class="promo-tile"><b>55+</b><span>九大菜系</span></RouterLink>
          <button type="button" class="promo-tile" @click="table.openCart()"><b>单</b><span>本桌清单</span></button>
          <RouterLink :to="{ path: '/menu', query: { cat: 'STAPLE' } }" class="promo-tile"><b>主食</b><span>粉面炒饭</span></RouterLink>
          <RouterLink to="/staff" class="promo-tile"><b>前厅</b><span>开桌协同</span></RouterLink>
        </div>

        <RouterLink :to="{ path: '/menu', query: { cuisine: '湘菜' } }" class="promo-poster">
          <img :src="dishPhoto('XIANG-01', 0)" alt="跨菜系自由混搭" />
          <div>
            <strong>跨菜系自由混搭</strong>
            <small>川湘粤赣同桌组合，随时增减或对比</small>
          </div>
        </RouterLink>

        <RouterLink :to="{ path: '/menu', query: { cat: 'STAPLE' } }" class="promo-poster">
          <img :src="dishPhoto('STAPLE-02', 2)" alt="鲜食主食与热汤" />
          <div>
            <strong>鲜食主食与热汤</strong>
            <small>小笼包、葱油拌面、扬州炒饭每日现做</small>
          </div>
        </RouterLink>

        <RouterLink :to="{ path: '/order', query: { prompt: '请先看看赣菜招牌推荐' } }" class="promo-poster home-activity">
          <img :src="dishPhoto('GAN-04', 3)" alt="以问答为主的桌边助手" />
          <div>
            <strong>以问答为主的桌边助手</strong>
            <small>先醒目提醒过敏忌口，再照常推荐解疑</small>
          </div>
        </RouterLink>
      </div>
    </section>

    <section id="cuisines" class="home-section home-cuisine-stage reveal-section" :class="{ 'is-visible': visibleSections.cuisines }" data-reveal="cuisines">
      <div class="floor-head">
        <div>
          <h2>九大风味 · 随心切换</h2>
          <p>点击任一菜系即时浏览招牌菜品；支持跨菜系点单，不受单一标签限制。</p>
        </div>
        <div class="cuisine-tabs" role="tablist" aria-label="菜系切换">
          <button type="button" :class="{ active: selectedCuisine === 'ALL' }" @click="selectedCuisine = 'ALL'">全部</button>
          <button
            v-for="c in CUISINES"
            :key="c"
            type="button"
            :class="{ active: selectedCuisine === c }"
            @click="selectedCuisine = c"
          >
            {{ c }}
          </button>
        </div>
      </div>

      <p
        v-if="quickFeedback"
        class="home-quick-feedback"
        :class="quickFeedback.type === 'error' ? 'is-error' : 'is-ok'"
        role="status"
      >
        <span>{{ quickFeedback.text }}</span>
        <button type="button" @click="quickFeedback = null">✕</button>
      </p>

      <transition name="grid-fade" mode="out-in">
        <div :key="selectedCuisine" class="home-dish-grid">
          <article v-for="dish in cuisineDishes" :key="dish.id" class="home-dish-card">
            <RouterLink :to="`/dish/${dish.id}`" class="home-dish-link">
              <div class="home-dish-media">
                <img :src="dish.image_path || undefined" :alt="dish.name" />
                <span class="home-dish-stock">{{ dish.available_qty ? `余 ${dish.available_qty}` : '售罄' }}</span>
              </div>
              <div class="home-dish-body">
                <h3>{{ dish.name }}</h3>
                <small>{{ dish.tastes.map((t) => t.name).slice(0, 3).join(' · ') || dish.cuisine }}</small>
              </div>
            </RouterLink>
            <div class="home-dish-foot">
              <b>{{ money(dish.price_fen) }}</b>
              <div class="home-card-btns">
                <RouterLink :to="`/order?dish=${dish.id}`" class="mini-ai-link">AI问</RouterLink>
                <button type="button" class="mini-add-btn" @click="quickAdd(dish.id)">+ 加菜</button>
              </div>
            </div>
          </article>
        </div>
      </transition>
    </section>

    <section id="showcases" class="home-section brick-floor reveal-section" :class="{ 'is-visible': visibleSections.spicy }" data-reveal="spicy">
      <div class="floor-head">
        <div>
          <h2>川湘赣辣韵 · 硬菜与开胃专区</h2>
        </div>
        <div class="floor-tabs">
          <button type="button" :class="{ active: spicyFloorTab === 'hot' }" @click="spicyFloorTab = 'hot'">热门硬菜</button>
          <button type="button" :class="{ active: spicyFloorTab === 'cold' }" @click="spicyFloorTab = 'cold'">凉菜冷碟</button>
          <button type="button" :class="{ active: spicyFloorTab === 'soup' }" @click="spicyFloorTab = 'soup'">招牌汤品</button>
        </div>
      </div>

      <div class="brick-body">
        <RouterLink to="/order" class="brick-promo">
          <img :src="dishPhoto('XIANG-05', 1)" alt="川湘热辣专题" />
          <div>
            <strong>现炒热辣 · 可定制少辣</strong>
            <small>支持点击菜品进入详情页填写「微辣 / 免辣」厨房备注</small>
          </div>
        </RouterLink>
        <transition name="grid-fade" mode="out-in">
          <div :key="spicyFloorTab" class="brick-grid">
            <RouterLink v-for="item in spicyFloorDishes" :key="item.id" :to="`/dish/${item.id}`" class="brick-card">
              <img :src="item.image_path || undefined" :alt="item.name" />
              <h3>{{ item.name }}</h3>
              <p>{{ item.cuisine }} · {{ item.tastes.map((t) => t.name).slice(0, 2).join('/') || labels[item.menu_category] }}</p>
              <b>{{ money(item.price_fen) }}</b>
            </RouterLink>
          </div>
        </transition>
      </div>
    </section>

    <section class="home-section brick-floor reveal-section" :class="{ 'is-visible': visibleSections.fresh }" data-reveal="fresh">
      <div class="floor-head">
        <div>
          <h2>粤苏浙鲁闽 · 清鲜匠心与主食茶饮</h2>
        </div>
        <div class="floor-tabs">
          <button type="button" :class="{ active: freshFloorTab === 'fresh' }" @click="freshFloorTab = 'fresh'">清鲜名菜</button>
          <button type="button" :class="{ active: freshFloorTab === 'staple' }" @click="freshFloorTab = 'staple'">主食点心</button>
          <button type="button" :class="{ active: freshFloorTab === 'sweet' }" @click="freshFloorTab = 'sweet'">甜品饮品</button>
        </div>
      </div>

      <div class="brick-body">
        <RouterLink to="/menu" class="brick-promo">
          <img :src="dishPhoto('DRINK-03', 2)" alt="江南清鲜专题" />
          <div>
            <strong>清雅本味 · 过敏可溯源</strong>
            <small>点击菜品查看进货批号、会员折后价及配料表</small>
          </div>
        </RouterLink>
        <transition name="grid-fade" mode="out-in">
          <div :key="freshFloorTab" class="brick-grid">
            <RouterLink v-for="item in freshFloorDishes" :key="item.id" :to="`/dish/${item.id}`" class="brick-card">
              <img :src="item.image_path || undefined" :alt="item.name" />
              <h3>{{ item.name }}</h3>
              <p>{{ item.cuisine }} · {{ item.tastes.map((t) => t.name).slice(0, 2).join('/') || labels[item.menu_category] }}</p>
              <b>{{ money(item.price_fen) }}</b>
            </RouterLink>
          </div>
        </transition>
      </div>
    </section>

    <section class="flagship-showcase reveal-section" :class="{ 'is-visible': visibleSections.flagship }" data-reveal="flagship">
      <div class="flagship-inner">
        <div class="flagship-head">
          <div>
            <span>CULINARY ARCHITECTURE · 智慧中餐协同旗舰体验</span>
            <h2>东方烟火气 · 智联每一席</h2>
          </div>
          <RouterLink to="/order">立即开启桌边点餐体验 →</RouterLink>
        </div>
        <div class="flagship-bento">
          <RouterLink to="/order" class="bento-tile">
            <img :src="dishPhoto('STAPLE-04', 2)" alt="AI 自由问答" />
            <div class="bento-copy">
              <em>AI 问答优先</em>
              <strong>不设标签围栏，提醒后照常推荐</strong>
              <p>自由对比两道菜风味、跨菜系随心混搭；涉及过敏忌口先高亮警示，支持确认后随单注明分开盛放。</p>
            </div>
          </RouterLink>
          <RouterLink to="/menu" class="bento-tile">
            <img :src="dishPhoto('HUI-01', 3)" alt="食材溯源" />
            <div class="bento-copy">
              <em>配方与溯源</em>
              <strong>55 道时令佳肴明厨亮灶</strong>
              <p>每日更新库存余量、过敏原提示与原料到店批号，点前心中有数。</p>
            </div>
          </RouterLink>
          <RouterLink to="/staff" class="bento-tile">
            <img :src="dishPhoto('STAPLE-01', 4)" alt="三端协同" />
            <div class="bento-copy">
              <em>前厅后厨协同</em>
              <strong>开台 · 备菜 · 结算毫秒同步</strong>
              <p>桌边服务即时送达、做法备注直显灶台，会员专享 8.8 折与周二 7.9 折。</p>
            </div>
          </RouterLink>
        </div>
      </div>
    </section>
  </main>
</template>
