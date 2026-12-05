<script setup lang="ts">
import { money } from '../../api/client'
import type { Dish, Flag } from '../../types/restaurant'
import { labels } from '../../types/restaurant'

defineProps<{
  shownStock: Dish[]
  stockCategories: string[]
  changed: Dish | null
  flags: Flag[]
  busy: boolean
}>()

const search = defineModel<string>('search', { required: true })
const stockCategory = defineModel<string>('stockCategory', { required: true })
const stockFilter = defineModel<'all' | 'low' | 'unverified'>('stockFilter', { required: true })
const stockForm = defineModel<{ quantity: number; price: number; listed: boolean }>('stockForm', { required: true })
const recipe = defineModel<{
  ingredients: string
  sauces: string
  stocks: string
  summary: string
  reference: string
  contains: string[]
  checked: string[]
  controlled: string[]
}>('recipe', { required: true })
const lot = defineModel<{ ingredient: string; code: string; origin: string; label: string }>('lot', { required: true })

const emit = defineEmits<{
  edit: [dish: Dish]
  saveStock: []
  saveLot: []
  saveRecipe: []
}>()
</script>

<template>
  <div class="ops-columns ops-supply">
    <aside class="ops-panel ops-stockboard">
      <div class="ops-panel-head"><h2>当日供餐</h2><span>{{ shownStock.length }} 道</span></div>
      <input v-model="search" aria-label="搜索供餐菜品" placeholder="查找菜名或编码">
      <select v-model="stockCategory" aria-label="按菜类筛选供餐">
        <option value="">全部菜类</option>
        <option v-for="c in stockCategories" :key="c" :value="c">{{ labels[c] || c }}</option>
      </select>
      <div class="ops-stock-filters" role="group" aria-label="库存与配方筛选">
        <button type="button" :aria-pressed="stockFilter==='all'" @click="stockFilter='all'">全部</button>
        <button type="button" :aria-pressed="stockFilter==='low'" @click="stockFilter='low'">低库存 (&lt;5)</button>
        <button type="button" :aria-pressed="stockFilter==='unverified'" @click="stockFilter='unverified'">待核验配方</button>
      </div>
      <div v-if="shownStock.length" class="stock-list">
        <button v-for="d in shownStock" :key="d.id" class="stock-row" :aria-pressed="changed?.id===d.id" @click="emit('edit', d)">
          <span class="ops-stock-name"><b>{{ d.name }}</b><small>{{ d.dish_code }} · {{ d.verified_recipe ? '已核验' : '待核验' }}</small></span>
          <span class="ops-stock-qty">{{ money(d.price_fen) }} · {{ d.is_listed ? '余 ' + d.available_qty : '已下架' }}</span>
        </button>
      </div>
      <p v-else class="ops-empty">未找到匹配的菜品。</p>
    </aside>

    <section v-if="changed" class="ops-panel ops-editor" aria-label="菜品供餐设置">
      <div class="ops-panel-head"><h2>{{ changed.name }}</h2><span class="ops-state" :class="{'ops-state-live':changed.is_listed}">{{ changed.is_listed ? '当日上架' : '已下架' }}</span></div>
      <form class="ops-edit-form" @submit.prevent="emit('saveStock')">
        <div class="ops-form-grid">
          <label>售价（元）<input v-model="stockForm.price" type="number" min="0.01" step="0.01" required></label>
          <label>余量<input v-model="stockForm.quantity" type="number" min="0" required></label>
          <label class="inline ops-checkbox"><input v-model="stockForm.listed" type="checkbox">当日上架</label>
        </div>
        <button class="primary small" :disabled="busy">保存售价与余量</button>
      </form>
      <details class="ops-disclosure">
        <summary>登记供餐批次</summary>
        <form class="ops-edit-form" @submit.prevent="emit('saveLot')">
          <div class="ops-form-grid">
            <label>食材<input v-model="lot.ingredient" required></label><label>批次号<input v-model="lot.code" required></label>
            <label>产地<input v-model="lot.origin" required></label><label>可公开备注<input v-model="lot.label"></label>
          </div>
          <button class="primary small" :disabled="busy">确认并绑定批次</button>
        </form>
      </details>
      <details class="ops-disclosure">
        <summary>记录配方核验</summary>
        <form class="ops-edit-form" @submit.prevent="emit('saveRecipe')">
          <div class="ops-form-grid">
            <label>主料（顿号分隔）<input v-model="recipe.ingredients" required></label>
            <label>酱料（顿号分隔）<input v-model="recipe.sauces"></label>
            <label>汤底（顿号分隔）<input v-model="recipe.stocks"></label>
            <label>可公开摘要<input v-model="recipe.summary" required></label>
            <label>核验证明编号<input v-model="recipe.reference" required></label>
          </div>
          <fieldset class="ops-flag-group">
            <legend>配方含有</legend>
            <div class="checks"><label v-for="f in flags" :key="f.code"><input v-model="recipe.contains" type="checkbox" :value="f.code">{{ f.name }}</label></div>
          </fieldset>
          <fieldset class="ops-flag-group">
            <legend>配方未列入</legend>
            <div class="checks"><label v-for="f in flags.filter(a=>!recipe.contains.includes(a.code))" :key="f.code"><input v-model="recipe.checked" type="checkbox" :value="f.code">{{ f.name }}</label></div>
          </fieldset>
          <fieldset v-if="recipe.checked.length" class="ops-flag-group">
            <legend>接触受控</legend>
            <div class="checks"><label v-for="f in flags.filter(a=>recipe.checked.includes(a.code)&&!recipe.contains.includes(a.code))" :key="f.code"><input v-model="recipe.controlled" type="checkbox" :value="f.code">{{ f.name }}</label></div>
          </fieldset>
          <button class="primary small" :disabled="busy">提交核验版本</button>
        </form>
      </details>
    </section>
    <section v-else class="ops-panel ops-empty-desktop">
      <h2>供餐设置</h2><p>选择一道菜，管理售价、余量、配方和进货批次。</p>
    </section>
  </div>
</template>
