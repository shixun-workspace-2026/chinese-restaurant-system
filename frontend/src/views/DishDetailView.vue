<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { api, errorText, money } from '../api/client'
import { useCatalogStore } from '../stores/catalog'
import { useTableStore } from '../stores/table'
import type { Evidence, ModifierGroup, ModifierOption } from '../types/restaurant'
import { discountedFen, labels, tasteGroupNames } from '../types/restaurant'

const route = useRoute()
const catalog = useCatalogStore()
const table = useTableStore()

const dishId = computed(() => Number(route.params.id))
const dish = computed(() => catalog.dishById(dishId.value))

const qty = ref(1)
const prepNote = ref('')
const ackConflicts = ref(false)
const selectedByGroup = ref<Record<number, number[]>>({})
const activeTab = ref<'spec' | 'trace' | 'pairings'>('spec')
const evidence = ref<Evidence | null>(null)
const evidenceLoading = ref(false)
const busy = ref(false)
const feedback = ref('')
const feedbackError = ref('')

const mergedTasteTags = computed(() => {
  if (!dish.value) return []
  const seen = new Set<string>()
  const out: { label: string; isGroup: boolean }[] = []
  for (const t of dish.value.tastes) {
    if (!seen.has(t.name)) {
      seen.add(t.name)
      out.push({ label: t.name, isGroup: false })
    }
  }
  for (const tg of dish.value.taste_groups || []) {
    const label = tasteGroupNames[tg] || tg
    if (!seen.has(label)) {
      seen.add(label)
      out.push({ label, isGroup: true })
    }
  }
  return out
})

const NOTE_PRESETS = ['少油少盐', '微辣少椒', '免辣处理', '免香菜葱蒜', '分开盛放', '少糖']

const selectedModIds = computed(() => Object.values(selectedByGroup.value).flat())
const selectedDeltaFen = computed(() => {
  if (!dish.value?.modifier_groups?.length) return 0
  const chosen = new Set(selectedModIds.value)
  return dish.value.modifier_groups
    .flatMap((g) => g.options)
    .filter((o) => chosen.has(o.id))
    .reduce((sum, o) => sum + o.price_delta_fen, 0)
})
const effectiveUnitPrice = computed(() => (dish.value?.price_fen || 0) + selectedDeltaFen.value)

function isModSelected(groupId: number, optionId: number) {
  return (selectedByGroup.value[groupId] || []).includes(optionId)
}

function toggleModifier(group: ModifierGroup, option: ModifierOption) {
  const cur = [...(selectedByGroup.value[group.id] || [])]
  if (cur.includes(option.id)) {
    if (group.is_required && cur.length === 1) return
    selectedByGroup.value = { ...selectedByGroup.value, [group.id]: cur.filter((id) => id !== option.id) }
    return
  }
  if (group.max_select <= 1) {
    selectedByGroup.value = { ...selectedByGroup.value, [group.id]: [option.id] }
    return
  }
  if (cur.length >= group.max_select) cur.shift()
  selectedByGroup.value = { ...selectedByGroup.value, [group.id]: [...cur, option.id] }
}

const conflicts = computed(() => {
  if (!dish.value || !table.state) return []
  const list: { type: string; detail: string; blocking: boolean }[] = []
  for (const label of dish.value.allergy_matches || []) {
    list.push({ type: 'ALLERGY', detail: `含已声明过敏原「${label}」`, blocking: true })
  }
  for (const label of dish.value.diet_matches || []) {
    list.push({ type: 'AVOID', detail: `含本桌忌口食材「${label}」`, blocking: false })
  }
  if (table.state.visit.avoid_spicy && dish.value.tastes.some((t) => ['香辣', '麻辣', '鲜辣', '酸辣'].includes(t.name))) {
    list.push({ type: 'SPICY', detail: '本桌开启了少辣偏好，此菜含辛辣风味', blocking: false })
  }
  if (!dish.value.verified_recipe && table.state.visit.exclusions.length) {
    list.push({ type: 'UNVERIFIED', detail: '配方完整核验待补全，敏感体质建议先向门店确认', blocking: false })
  }
  return list
})

const hasBlockingConflict = computed(() => conflicts.value.some((c) => c.blocking))

const pairings = computed(() => {
  if (!dish.value) return []
  const targetSlots = dish.value.meal_slot === 'SOUP'
    ? ['MAIN', 'VEGETABLE', 'STAPLE']
    : dish.value.meal_slot === 'STAPLE'
      ? ['MAIN', 'SOUP', 'COLD']
      : ['SOUP', 'VEGETABLE', 'STAPLE', 'DRINK']
  return catalog.dishes
    .filter((d) => d.id !== dish.value!.id && d.is_listed && targetSlots.includes(d.meal_slot))
    .slice(0, 4)
})

async function loadEvidence() {
  if (!table.token || !dish.value) {
    evidence.value = null
    return
  }
  evidenceLoading.value = true
  try {
    evidence.value = await api<Evidence>(`/guest/dishes/${dish.value.id}/evidence`, { token: table.token })
  } catch {
    evidence.value = null
  } finally {
    evidenceLoading.value = false
  }
}

function appendNote(preset: string) {
  const parts = prepNote.value
    .split(/[、,，]/)
    .map((s) => s.trim())
    .filter(Boolean)
  if (!parts.includes(preset)) parts.push(preset)
  prepNote.value = parts.join('、')
}

async function addToDraft() {
  if (!dish.value) return
  feedback.value = ''
  feedbackError.value = ''
  if (!table.token || !table.state) {
    table.openCart()
    feedback.value = '请先在右侧抽屉输入桌台邀请码绑定本桌，即可加入此菜'
    return
  }
  if (hasBlockingConflict.value && !ackConflicts.value) {
    ackConflicts.value = true
    feedback.value = '已为您勾选「确认知晓饮食提醒」，请再次点击或确认加入草稿'
    return
  }
  busy.value = true
  try {
    await table.changeItemQty(dish.value.id, qty.value, {
      note: prepNote.value,
      acknowledge_conflicts: ackConflicts.value || hasBlockingConflict.value,
      modifier_option_ids: selectedModIds.value,
    })
    feedback.value = `已将 ${qty.value} 份「${dish.value.name}」加入本桌餐单`
    table.openCart()
  } catch (err) {
    feedbackError.value = errorText(err)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  await catalog.load(Boolean(table.token), table.token)
  await loadEvidence()
})

watch(
  dish,
  (val) => {
    const defaults: Record<number, number[]> = {}
    for (const g of val?.modifier_groups || []) {
      const defIds = g.options.filter((o) => o.is_default).map((o) => o.id)
      if (defIds.length) defaults[g.id] = defIds.slice(0, g.max_select || 1)
    }
    selectedByGroup.value = defaults
  },
  { immediate: true }
)

watch([dishId, () => table.token], () => {
  qty.value = 1
  prepNote.value = ''
  ackConflicts.value = false
  feedback.value = ''
  feedbackError.value = ''
  void loadEvidence()
})
</script>

<template>
  <main class="detail-page">
    <div v-if="catalog.loading && !dish" class="detail-empty">正在加载菜品详情…</div>
    <div v-else-if="!dish" class="detail-empty">
      <h2>未找到该菜品</h2>
      <p>可能今日暂未上架或编号已变更。</p>
      <RouterLink to="/menu" class="detail-cta primary">返回完整菜单</RouterLink>
    </div>

    <template v-else>
      <nav class="detail-crumb" aria-label="面包屑">
        <RouterLink to="/">首页</RouterLink>
        <span>/</span>
        <RouterLink to="/menu">完整菜单</RouterLink>
        <span>/</span>
        <RouterLink :to="{ path: '/menu', query: { cuisine: dish.cuisine } }">{{ dish.cuisine }}</RouterLink>
        <span>/</span>
        <strong>{{ dish.name }}</strong>
      </nav>

      <section class="detail-hero">
        <div class="detail-gallery">
          <div class="detail-photo-frame">
            <img :src="dish.image_path || undefined" :alt="dish.name" />
            <span class="detail-badge">{{ dish.cuisine }}</span>
            <span class="detail-slot">{{ labels[dish.menu_category] || dish.menu_category }}</span>
          </div>
          <p class="detail-caption">今日可售余量：<b>{{ dish.available_qty }}</b> {{ dish.serving_unit }} · 影像授权：{{ dish.image_license || 'CC / 实拍图库' }}</p>
        </div>

        <div class="detail-summary">
          <div class="detail-title-row">
            <h1>{{ dish.name }}</h1>
            <span v-if="dish.verified_recipe" class="verified-chip">✓ 配方核验完备</span>
            <span v-else class="unverified-chip">配方待核实</span>
          </div>
          <p class="detail-comp">{{ dish.composition || '主厨当日现烹经典招牌风味，甄选鲜料搭配秘制火候。' }}</p>

          <div class="detail-price-box">
            <div class="price-main">
              <strong>{{ money(effectiveUnitPrice) }}</strong>
              <span>/ {{ dish.serving_unit }}</span>
              <small v-if="selectedDeltaFen > 0" class="mod-delta-tag">含规格加价 +{{ money(selectedDeltaFen) }}</small>
            </div>
            <div class="price-perks">
              <span>整桌 8.8 折参考：<b>{{ money(discountedFen(effectiveUnitPrice, 88)) }}</b></span>
              <span>周二会员日 7.9 折：<b>{{ money(discountedFen(effectiveUnitPrice, 79)) }}</b></span>
            </div>
          </div>

          <div class="detail-tastes">
            <div class="meta-line">
              <span>风味标签</span>
              <div>
                <em v-for="item in mergedTasteTags" :key="item.label" :class="{ 'group-pill': item.isGroup }">{{ item.label }}</em>
                <em v-if="!mergedTasteTags.length">鲜醇本味</em>
              </div>
            </div>
            <div class="meta-line">
              <span>过敏原提示</span>
              <div>
                <em v-for="a in dish.allergens" :key="a" class="allergen-pill">{{ a }}</em>
                <em v-if="!dish.allergens.length">暂未标注常见致敏原料</em>
              </div>
            </div>
          </div>

          <div v-if="conflicts.length" class="detail-conflict-box">
            <strong>⚠️ 本桌饮食提醒（照常支持按需点单）</strong>
            <ul>
              <li v-for="c in conflicts" :key="c.detail">{{ c.detail }}</li>
            </ul>
            <label class="ack-check">
              <input v-model="ackConflicts" type="checkbox" />
              <span>我已知晓上述提示（同行确认可食用），加入后请后厨注意分开盛放或备注处理</span>
            </label>
          </div>

          <div v-if="dish.modifier_groups?.length" class="detail-modifiers" role="region" aria-label="规格与加料选配">
            <div v-for="group in dish.modifier_groups" :key="group.id" class="mod-group">
              <div class="mod-group-head">
                <b>{{ group.group_name }}</b>
                <small>{{ group.max_select > 1 ? `最多选 ${group.max_select} 项` : '单选 / 可取消' }}</small>
              </div>
              <div class="mod-options">
                <button
                  v-for="opt in group.options"
                  :key="opt.id"
                  type="button"
                  class="mod-chip"
                  :aria-pressed="isModSelected(group.id, opt.id)"
                  @click="toggleModifier(group, opt)"
                >
                  <span>{{ opt.option_name }}</span>
                  <small v-if="opt.price_delta_fen > 0">+{{ money(opt.price_delta_fen) }}</small>
                </button>
              </div>
            </div>
          </div>

          <div class="detail-note-section">
            <span class="note-label">口味 / 烹饪备注（随单传至前厅与后厨）</span>
            <div class="note-presets">
              <button
                v-for="preset in NOTE_PRESETS"
                :key="preset"
                type="button"
                @click="appendNote(preset)"
              >
                + {{ preset }}
              </button>
            </div>
            <input
              v-model="prepNote"
              type="text"
              class="note-input"
              maxlength="120"
              placeholder="可选填写自定义要求，例如：微辣、免葱蒜、分开盛放"
            />
          </div>

          <div class="detail-buy-bar">
            <div class="detail-qty">
              <button type="button" @click="qty = Math.max(1, qty - 1)">−</button>
              <span>{{ qty }}</span>
              <button type="button" @click="qty = Math.min(20, qty + 1)">+</button>
            </div>
            <button
              type="button"
              class="detail-cta primary"
              :disabled="busy || !dish.available_qty"
              @click="addToDraft"
            >
              {{ !dish.available_qty ? '今日售罄' : busy ? '正在加入…' : (hasBlockingConflict && ackConflicts ? '确认提醒并加入餐单' : '加入本桌餐单') }}
            </button>
            <RouterLink :to="`/order?dish=${dish.id}`" class="detail-cta secondary">
              向 AI 助手询问 / 对比
            </RouterLink>
          </div>

          <p v-if="feedback" class="detail-msg ok">{{ feedback }}</p>
          <p v-if="feedbackError" class="detail-msg err">{{ feedbackError }}</p>
        </div>
      </section>

      <section class="detail-tabs-wrap">
        <div class="detail-tabs" role="tablist">
          <button type="button" :class="{ active: activeTab === 'spec' }" @click="activeTab = 'spec'">风味规格与配料</button>
          <button type="button" :class="{ active: activeTab === 'trace' }" @click="activeTab = 'trace'">食材批次与溯源</button>
          <button type="button" :class="{ active: activeTab === 'pairings' }" @click="activeTab = 'pairings'">主厨推荐搭配</button>
        </div>

        <div v-if="activeTab === 'spec'" class="detail-tab-panel">
          <div class="spec-grid">
            <div><small>所属菜系</small><b>{{ dish.cuisine }}</b></div>
            <div><small>菜单分类</small><b>{{ labels[dish.menu_category] || dish.menu_category }}</b></div>
            <div><small>桌席角色</small><b>{{ labels[dish.meal_slot] || dish.meal_slot }}</b></div>
            <div><small>计价单位</small><b>{{ dish.serving_unit }}</b></div>
            <div><small>版本编号</small><b>v{{ dish.version_no }}</b></div>
            <div><small>主要成分</small><b>{{ dish.composition || '当季鲜蔬与优选主料' }}</b></div>
          </div>
        </div>

        <div v-else-if="activeTab === 'trace'" class="detail-tab-panel">
          <div v-if="!table.token" class="trace-hint">
            绑定餐桌邀请码后即可实时查看该菜品关联的供应商原料批次与到货日期。
            <button type="button" class="inline-bind-btn" @click="table.openCart()">立即输入邀请码</button>
          </div>
          <div v-else-if="evidenceLoading" class="trace-hint">正在调取当日进货批次记录…</div>
          <div v-else-if="evidence" class="trace-grid">
            <p class="trace-meta">配方核验状态：<b>{{ evidence.status === 'VERIFIED' ? '已核验通过' : '部分信息待补充' }}</b></p>
            <div v-if="evidence.lots.length" class="lot-cards">
              <article v-for="lot in evidence.lots" :key="lot.lot_code" class="lot-card">
                <strong>{{ lot.public_label || lot.lot_code }}</strong>
                <span>批号：{{ lot.lot_code }}</span>
                <span>产地/来源：{{ lot.origin_label }}</span>
                <small>进货日期：{{ lot.received_on }}</small>
              </article>
            </div>
            <div v-if="evidence.evidence.length" class="lot-cards">
              <article v-for="rec in evidence.evidence" :key="rec.id" class="lot-card">
                <strong>{{ rec.title }}</strong>
                <span>{{ rec.summary }}</span>
              </article>
            </div>
            <p v-else-if="!evidence.lots.length" class="trace-hint">该菜品今日暂无绑定具体原料进货批号记录。</p>
          </div>
        </div>

        <div v-else class="detail-tab-panel">
          <div class="pairings-grid">
            <RouterLink
              v-for="p in pairings"
              :key="p.id"
              :to="`/dish/${p.id}`"
              class="pairing-card"
            >
              <img :src="p.image_path || undefined" :alt="p.name" />
              <div>
                <strong>{{ p.name }}</strong>
                <small>{{ p.cuisine }} · {{ labels[p.menu_category] }}</small>
                <b>{{ money(p.price_fen) }}</b>
              </div>
            </RouterLink>
          </div>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.detail-page{max-width:1240px;margin:0 auto;padding:18px clamp(14px,3vw,24px) 52px;display:grid;gap:24px}
.detail-empty{text-align:center;padding:64px 20px;display:grid;gap:12px;justify-items:center}
.detail-crumb{display:flex;align-items:center;gap:8px;font-size:.84rem;color:var(--soft);flex-wrap:wrap}
.detail-crumb a{color:var(--soft);text-decoration:none}
.detail-crumb a:hover{color:var(--accent)}
.detail-crumb strong{color:var(--ink)}

.detail-hero{display:grid;grid-template-columns:minmax(0,1.04fr) minmax(0,1fr);gap:clamp(22px,4vw,44px);align-items:start}
.detail-gallery{position:sticky;top:92px;display:grid;gap:10px}
.detail-photo-frame{position:relative;aspect-ratio:4/3;border-radius:20px;overflow:hidden;border:1px solid #e3d9c5;background:#f4efe4;box-shadow:0 18px 42px rgba(42,32,16,.1)}
.detail-photo-frame img{width:100%;height:100%;object-fit:cover;display:block}
.detail-badge,.detail-slot{position:absolute;top:14px;padding:5px 12px;border-radius:999px;font-size:.78rem;font-weight:700;backdrop-filter:blur(6px)}
.detail-badge{left:14px;background:rgba(32,27,21,.76);color:#f8eed8}
.detail-slot{right:14px;background:rgba(255,252,244,.9);color:#5d3b1d}
.detail-caption{margin:0;font-size:.82rem;color:var(--soft)}

.detail-summary{display:grid;gap:16px}
.detail-title-row{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.detail-title-row h1{margin:0;font-family:Georgia,"Songti SC","SimSun",serif;font-size:clamp(1.75rem,3vw,2.45rem)}
.verified-chip{padding:4px 10px;border-radius:999px;background:#eaf4e8;color:#2e6029;font-size:.78rem;font-weight:700}
.unverified-chip{padding:4px 10px;border-radius:999px;background:#faeedb;color:#82531f;font-size:.78rem;font-weight:700}
.detail-comp{margin:0;color:var(--soft);line-height:1.65;font-size:.96rem}

.detail-price-box{padding:16px 18px;border-radius:14px;background:linear-gradient(135deg,#fff8ec,#faefd9);border:1px solid #ead8b7;display:grid;gap:8px}
.price-main{display:flex;align-items:baseline;gap:6px}
.price-main strong{font-size:2rem;color:#b84c28;font-variant-numeric:tabular-nums}
.price-main span{color:var(--soft);font-size:.9rem}
.mod-delta-tag{margin-left:8px;padding:2px 8px;border-radius:999px;background:#b84c28;color:#fff;font-size:.76rem;font-weight:700}
.detail-modifiers{display:grid;gap:12px;padding:13px 15px;border-radius:13px;background:#fffdf7;border:1px solid #e7decb}
.mod-group{display:grid;gap:7px}
.mod-group-head{display:flex;justify-content:space-between;align-items:baseline;font-size:.85rem}
.mod-group-head small{font-size:.75rem;color:var(--soft)}
.mod-options{display:flex;flex-wrap:wrap;gap:7px}
.mod-chip{display:inline-flex;align-items:center;gap:5px;border:1px solid #dfd5bf;background:#fff;color:#41382a;border-radius:999px;padding:6px 13px;font-size:.82rem;cursor:pointer;transition:background .15s ease,border-color .15s ease}
.mod-chip:hover{border-color:#b84c28}
.mod-chip[aria-pressed="true"]{background:#b84c28;border-color:#b84c28;color:#fff;font-weight:700}
.mod-chip small{font-size:.74rem;opacity:.92}
.price-perks{display:flex;gap:18px;flex-wrap:wrap;font-size:.84rem;color:#6d4d26}

.detail-tastes{display:grid;gap:10px;padding:14px;border-radius:12px;background:#fff;border:1px solid #e7decb}
.meta-line{display:grid;grid-template-columns:84px 1fr;gap:10px;align-items:center;font-size:.86rem}
.meta-line>span{color:var(--soft);font-weight:600}
.meta-line div{display:flex;flex-wrap:wrap;gap:6px}
.meta-line em{font-style:normal;padding:3px 10px;border-radius:999px;background:#f4efe2;color:#4a3f2d;font-size:.78rem}
.meta-line em.group-pill{background:#edf3e8;color:#33532d}
.meta-line em.allergen-pill{background:#fcece4;color:#99381d;font-weight:600}

.detail-conflict-box{padding:14px 16px;border-radius:12px;background:#fdf1e8;border:1px solid #efc2aa;color:#8d3117;display:grid;gap:8px}
.detail-conflict-box ul{margin:0;padding-left:18px;font-size:.86rem;display:grid;gap:3px}
.ack-check{display:flex;align-items:flex-start;gap:8px;font-size:.84rem;font-weight:650;cursor:pointer}

.detail-note-section{display:grid;gap:8px}
.note-label{font-size:.86rem;font-weight:700;color:var(--ink)}
.note-presets{display:flex;flex-wrap:wrap;gap:7px}
.note-presets button{border:1px solid #ded4be;background:#fffdf8;color:#4f4331;border-radius:999px;padding:5px 11px;font-size:.8rem;cursor:pointer}
.note-presets button:hover{border-color:#b84c28;color:#b84c28;background:#fff7f2}
.note-input{padding:10px 13px;border-radius:10px;border:1px solid #d9cfb9;background:#fff;font:inherit;font-size:.9rem}

.detail-buy-bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.detail-qty{display:inline-flex;align-items:center;border:1px solid #d9cfb9;border-radius:10px;background:#fff;height:46px}
.detail-qty button{width:38px;height:100%;border:0;background:transparent;font-size:1.1rem;cursor:pointer}
.detail-qty span{min-width:34px;text-align:center;font-weight:750;font-variant-numeric:tabular-nums}
.detail-cta{display:inline-grid;place-items:center;min-height:46px;padding:0 22px;border-radius:10px;border:0;font:inherit;font-weight:750;font-size:.94rem;text-decoration:none;cursor:pointer}
.detail-cta.primary{background:#b84c28;color:#fff;flex:1;min-width:170px}
.detail-cta.primary:hover:not(:disabled){background:#9c3c1c}
.detail-cta.primary:disabled{opacity:.55;cursor:not-allowed}
.detail-cta.secondary{background:#f0eadb;color:#3d3325}
.detail-msg{margin:0;padding:10px 12px;border-radius:9px;font-size:.86rem}
.detail-msg.ok{background:#edf7ea;color:#2c5f27}
.detail-msg.err{background:#fdece5;color:#983118}

.detail-tabs-wrap{margin-top:12px;background:#fffdf8;border:1px solid #e6dcc8;border-radius:16px;overflow:hidden}
.detail-tabs{display:flex;border-bottom:1px solid #e8dfcd;background:#f8f3e7}
.detail-tabs button{border:0;background:transparent;padding:14px 22px;font:inherit;font-weight:700;color:var(--soft);cursor:pointer;border-bottom:2px solid transparent}
.detail-tabs button.active{color:#b84c28;background:#fffdf8;border-bottom-color:#b84c28}
.detail-tab-panel{padding:22px}
.spec-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px}
.spec-grid div{padding:12px 14px;border-radius:10px;background:#faf6eb;display:grid;gap:4px}
.spec-grid small{color:var(--soft);font-size:.78rem}
.trace-hint{display:flex;align-items:center;gap:12px;flex-wrap:wrap;color:var(--soft)}
.inline-bind-btn{padding:6px 12px;border-radius:8px;border:0;background:#b84c28;color:#fff;cursor:pointer}
.lot-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px;margin-top:10px}
.lot-card{padding:12px 14px;border-radius:10px;background:#faf6ec;border:1px solid #e5dac2;display:grid;gap:4px;font-size:.84rem}
.pairings-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}
.pairing-card{display:grid;gap:8px;text-decoration:none;color:var(--ink);border:1px solid #e7decb;border-radius:12px;overflow:hidden;background:#fff;transition:transform .16s ease}
.pairing-card:hover{transform:translateY(-3px)}
.pairing-card img{width:100%;aspect-ratio:4/3;object-fit:cover}
.pairing-card div{padding:0 12px 12px;display:grid;gap:3px}
.pairing-card small{color:var(--soft);font-size:.78rem}
.pairing-card b{color:#b84c28}

@media(max-width:900px){
  .detail-hero{grid-template-columns:1fr}
  .detail-gallery{position:static}
  .spec-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .pairings-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
}
</style>
