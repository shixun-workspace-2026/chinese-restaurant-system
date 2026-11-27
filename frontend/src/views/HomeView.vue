<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { api, money } from '../api/client'
import type { Dish } from '../types/restaurant'
import '../styles/home.css'

const slides = [
  { code: 'CHUAN-01', name: '麻婆豆腐', cuisine: '川菜', description: '一勺红油，软嫩入味。想吃麻辣，这道先上桌。', color: 'ember', credit: 'ZhengZhou · CC BY-SA 4.0', source: 'https://commons.wikimedia.org/wiki/File:Chen_Mapo_Tofu.jpg' },
  { code: 'SU-02', name: '松鼠鳜鱼', cuisine: '苏菜', description: '外脆里嫩，酸甜开胃。适合热闹的一桌人。', color: 'amber', credit: 'Chainwit. · CC BY 4.0', source: 'https://commons.wikimedia.org/wiki/File:Suzhou_Squirrel_fish_%E6%9D%BE%E9%BC%A0%E9%B3%9C%E9%B1%BC_-_img_02.jpg' },
  { code: 'YUE-01', name: '白切鸡', cuisine: '粤菜', description: '嫩滑鲜香，配一碟姜葱，吃鸡肉的本味。', color: 'olive', credit: 'Sjschen · CC BY-SA 3.0', source: 'https://commons.wikimedia.org/wiki/File:BeiQieJi-WhiteCutChicken.jpg' },
  { code: 'XIANG-01', name: '剁椒鱼头', cuisine: '湘菜', description: '椒香和鱼鲜一起上桌，给偏爱鲜辣的这一桌。', color: 'wine', credit: 'N509FZ · CC BY-SA 4.0', source: 'https://commons.wikimedia.org/wiki/File:Steamed_Fish_Head_with_Diced_Chili_(20150726122046).jpg' },
  { code: 'LU-01', name: '糖醋鲤鱼', cuisine: '鲁菜', description: '鱼皮炸得金亮，浇上糖醋汁，是一口酸甜的老味道。', color: 'clay', credit: 'Suginami · CC0', source: 'https://commons.wikimedia.org/wiki/File:%E7%B3%96%E9%86%8B%E9%B2%A4%E9%B1%BC2024%EF%BC%88%E5%BE%B7%E5%B7%9E%EF%BC%89.jpg' },
]

const cuisines = ['全部', '赣菜', '川菜', '粤菜', '湘菜', '苏菜', '浙菜', '鲁菜', '闽菜', '徽菜']
const specialPicks = ['GAN-04', 'ZHE-02', 'HUI-04', 'XIANG-02']
const strengths = [
  { title: '按这一桌来搭配', detail: '告诉助手人数、口味和预算，说一句「第二道换个清淡的」就能继续挑。', icon: '↗' },
  { title: '配料与来源有据可查', detail: '查已登记的配料、过敏原和采购批次。点过的菜也能回查当时的记录。', icon: '◎' },
  { title: '顾客确认，后厨接单', detail: '核对餐单后直接送厨。用餐中还可以追加菜、饮品，或发起桌边服务。', icon: '✓' },
]
const activities = [
  { title: '赣味家乡桌', label: '特色餐桌', detail: '从藜蒿炒腊肉到宁都三杯鸡，试着搭一桌熟悉的江西味。', photo: 'GAN-04', prompt: '请推荐一桌赣菜风味，以藜蒿炒腊肉为起点。' },
  { title: '家人来聚餐', label: '聚餐搭配', detail: '兼顾不同口味，来一份荤素平衡、适合分享的桌餐。', photo: 'SU-03', prompt: '四个人家庭聚餐，想要荤素搭配，加一道汤，口味清淡。' },
]

const dishes = ref<Dish[]>([])
const loading = ref(true)
const problem = ref(false)
const activeIndex = ref(0)
const selectedCuisine = ref('全部')
const paused = ref(false)
const hovered = ref(false)
let rotationTimer: ReturnType<typeof setInterval> | undefined

const byCode = computed(() => new Map(dishes.value.map(dish => [dish.dish_code, dish])))
const activeSlide = computed(() => {
  const feature = slides[activeIndex.value]!
  return { ...feature, dish: byCode.value.get(feature.code) }
})
const displayedDishes = computed(() => {
  if (selectedCuisine.value !== '全部') return dishes.value.filter(dish => dish.cuisine === selectedCuisine.value)
  const curated = specialPicks.flatMap(code => {
    const dish = byCode.value.get(code)
    return dish ? [dish] : []
  })
  const remaining = dishes.value.filter(dish => dish.menu_category !== 'DRINK' && !specialPicks.includes(dish.dish_code))
  return [...curated, ...remaining].slice(0, 4)
})

async function loadCatalog() {
  loading.value = true
  problem.value = false
  try {
    const catalog = await api<{ dishes: Dish[] }>('/catalog')
    dishes.value = catalog.dishes
  } catch {
    problem.value = true
  } finally {
    loading.value = false
  }
}

function goTo(index: number) {
  activeIndex.value = (index + slides.length) % slides.length
}

function orderLink(dish?: Dish) {
  return dish ? { path: '/order', query: { dish: String(dish.id) } } : '/order'
}

function imagePath(code: string) {
  return `/images/dishes/${code}.jpg`
}

onMounted(() => {
  void loadCatalog()
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) paused.value = true
  rotationTimer = setInterval(() => {
    if (!paused.value && !hovered.value && !document.hidden) goTo(activeIndex.value + 1)
  }, 6800)
})

onUnmounted(() => clearInterval(rotationTimer))
</script>

<template>
  <div class="storefront">
    <section class="storefront-shell home-feature" aria-label="特色菜轮播" aria-roledescription="轮播"
      @mouseenter="hovered = true" @mouseleave="hovered = false"
      @keydown.left.prevent="goTo(activeIndex - 1)" @keydown.right.prevent="goTo(activeIndex + 1)">
      <div class="home-hero" :class="`home-hero--${activeSlide.color}`">
        <div class="home-hero-copy" :key="`${activeSlide.code}-copy`">
          <p class="home-kicker">本店招牌 <span></span> {{ activeSlide.cuisine }}</p>
          <h1>{{ activeSlide.name }}</h1>
          <p class="home-hero-description">{{ activeSlide.description }}</p>
          <div class="home-hero-actions">
            <RouterLink class="home-cta home-cta--primary" :to="orderLink(activeSlide.dish)">问助手怎么搭配 <span aria-hidden="true">↗</span></RouterLink>
            <RouterLink class="home-cta home-cta--ghost" to="/menu">浏览菜单</RouterLink>
          </div>
          <p v-if="activeSlide.dish" class="home-hero-price">
            <strong>{{ money(activeSlide.dish.price_fen) }}</strong><span> / {{ activeSlide.dish.serving_unit }}</span>
            <small v-if="activeSlide.dish.issue === 'OUT_OF_STOCK'">今日售罄</small>
          </p>
        </div>
        <div class="home-hero-visual" :key="activeSlide.code">
          <img :src="activeSlide.dish?.image_path || imagePath(activeSlide.code)" :alt="activeSlide.name" width="1280" height="960" :fetchpriority="activeIndex === 0 ? 'high' : 'auto'">
        </div>
        <div class="home-carousel-controls" aria-label="轮播控制">
          <button type="button" :aria-label="paused ? '播放特色菜轮播' : '暂停特色菜轮播'" @click="paused = !paused"><span aria-hidden="true">{{ paused ? '▶' : 'Ⅱ' }}</span></button>
          <button type="button" aria-label="上一道特色菜" @click="goTo(activeIndex - 1)"><span aria-hidden="true">‹</span></button>
          <button type="button" aria-label="下一道特色菜" @click="goTo(activeIndex + 1)"><span aria-hidden="true">›</span></button>
        </div>
      </div>
      <div class="home-slide-picker" aria-label="选择特色菜">
        <button v-for="(slide, i) in slides" :key="slide.code" type="button" class="home-slide-button" :class="{ 'is-active': i === activeIndex }"
          :aria-pressed="i === activeIndex" :aria-label="`展示${slide.name}`" @click="goTo(i)">
          <img :src="imagePath(slide.code)" alt="" width="76" height="56">
          <span><small>{{ slide.cuisine }}</small><strong>{{ slide.name }}</strong></span>
        </button>
      </div>
    </section>

    <section id="cuisines" class="storefront-shell home-section home-cuisines" aria-labelledby="home-cuisine-title">
      <div class="home-section-head">
        <div><p class="home-kicker">今日菜单</p><h2 id="home-cuisine-title">九大菜系，按口味挑</h2></div>
        <RouterLink :to="{ path: '/menu', query: selectedCuisine === '全部' ? {} : { cuisine: selectedCuisine } }" class="home-text-link">查看完整菜单 <span aria-hidden="true">→</span></RouterLink>
      </div>
      <div class="home-cuisine-filter" aria-label="按菜系筛选">
        <button v-for="cuisine in cuisines" :key="cuisine" type="button" :aria-pressed="cuisine === selectedCuisine" @click="selectedCuisine = cuisine">{{ cuisine }}</button>
      </div>
      <div v-if="loading" class="home-catalog-status" role="status">正在加载今日菜品…</div>
      <div v-else-if="problem" class="home-catalog-status" role="status"><span>暂时无法读取今日菜单。</span><button type="button" @click="loadCatalog">重试</button></div>
      <div v-else-if="!displayedDishes.length" class="home-catalog-status" role="status">{{ selectedCuisine === '全部' ? '今日暂无上架菜品。' : `今日暂无上架${selectedCuisine}。` }}</div>
      <div v-else class="home-dish-grid">
        <RouterLink v-for="dish in displayedDishes" :key="dish.id" :to="orderLink(dish)" class="home-dish-card" :aria-label="`询问点餐助手关于${dish.name}`">
          <div class="home-dish-image"><img v-if="dish.image_path" :src="dish.image_path" :alt="dish.name" loading="lazy" width="360" height="270"><span v-else>暂无菜品图片</span></div>
          <div class="home-dish-meta">
            <span class="home-dish-cuisine">{{ dish.cuisine }}<template v-if="dish.tastes?.length"> · {{ dish.tastes.slice(0, 2).map(taste => taste.name).join('、') }}</template></span>
            <h3>{{ dish.name }}</h3>
            <div class="home-dish-price"><strong>{{ money(dish.price_fen) }}</strong><small> / {{ dish.serving_unit }}</small><span v-if="dish.issue === 'OUT_OF_STOCK'" class="home-dish-stock">今日售罄</span><span v-else class="home-dish-arrow" aria-hidden="true">↗</span></div>
          </div>
        </RouterLink>
      </div>
    </section>

    <section id="experience" class="home-experience" aria-labelledby="home-experience-title">
      <div class="storefront-shell home-section">
        <div class="home-section-head"><div><p class="home-kicker">桌边点餐助手</p><h2 id="home-experience-title">从想吃什么，到厨房开做</h2></div><RouterLink to="/order" class="home-text-link">体验点餐助手 <span aria-hidden="true">→</span></RouterLink></div>
        <div class="home-strengths">
          <article v-for="strength in strengths" :key="strength.title"><span aria-hidden="true">{{ strength.icon }}</span><h3>{{ strength.title }}</h3><p>{{ strength.detail }}</p></article>
        </div>
      </div>
    </section>

    <section id="activities" class="storefront-shell home-section" aria-labelledby="home-activity-title">
      <div class="home-section-head"><div><p class="home-kicker">聚餐灵感</p><h2 id="home-activity-title">本店主题餐桌</h2></div></div>
      <div class="home-activity-grid">
        <RouterLink v-for="activity in activities" :key="activity.title" :to="{ path: '/order', query: { prompt: activity.prompt } }" class="home-activity">
          <img :src="imagePath(activity.photo)" alt="" loading="lazy" width="620" height="320">
          <div><p>{{ activity.label }}</p><h3>{{ activity.title }}</h3><span>{{ activity.detail }}</span><strong>让助手推荐 <span aria-hidden="true">↗</span></strong></div>
        </RouterLink>
      </div>
    </section>

    <footer class="storefront-shell home-footer">
      <div class="home-footer-action"><div><h2>已经到店？</h2><p>打开就能点餐。会员登录可沿用口味、查看历史餐单。</p></div><div><RouterLink class="home-cta home-cta--primary" to="/order">开始点餐 <span aria-hidden="true">↗</span></RouterLink><RouterLink class="home-cta home-cta--secondary" to="/login">会员登录</RouterLink></div></div>
      <details class="home-photo-credits"><summary>轮播图片来源</summary><ul><li v-for="slide in slides" :key="slide.code"><a :href="slide.source" target="_blank" rel="noopener noreferrer">{{ slide.name }} · {{ slide.credit }}</a></li></ul></details>
    </footer>
  </div>
</template>
