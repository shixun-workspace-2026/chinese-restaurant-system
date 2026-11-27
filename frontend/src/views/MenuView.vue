<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api, ApiError, errorText, money } from '../api/client'
import DishCard from '../components/DishCard.vue'
import type { Dish, Evidence, VisitState } from '../types/restaurant'
import { discountRate, labels } from '../types/restaurant'

const route=useRoute()
const token=ref(localStorage.getItem('restaurantGuest') || '')
const requestedTable=typeof route.query.table==='string' ? route.query.table.toUpperCase() : ''
const invite=typeof route.query.invite==='string' ? route.query.invite : ''
const orderTarget=invite ? {path:'/order',query:{table:requestedTable,invite}} : '/order'
const joinRequest=ref('')
const state=ref<VisitState|null>(null)
const dishes=ref<Dish[]>([])
const cuisine=ref(typeof route.query.cuisine==='string' ? route.query.cuisine : '')
const category=ref('')
const query=ref(typeof route.query.dish==='string' ? route.query.dish : '')
const loading=ref(true)
const busy=ref(false)
const notice=ref('')
const error=ref('')
const selected=ref<Dish|null>(null)
const detail=ref<Evidence|null>(null)
const modal=ref<HTMLDialogElement|null>(null)
let timer: ReturnType<typeof setInterval> | undefined
const cuisines=computed(()=>[...new Set(dishes.value.filter(d=>d.menu_category!=='DRINK').map(d=>d.cuisine))])
const categories=computed(()=>[...new Set(dishes.value.map(d=>d.menu_category))])
const displayed=computed(()=>dishes.value.filter(d=>(!cuisine.value || d.cuisine===cuisine.value)
  && (!category.value || d.menu_category===category.value)
  && (!query.value.trim() || d.name.includes(query.value.trim()) || String(d.id)===query.value.trim())))
const orderTotal=computed(()=>state.value?.estimated_bill?.payable_fen ?? 0)

function clearMeal(previousToken:string) {
  if(token.value!==previousToken) return
  if(localStorage.getItem('restaurantGuest')===previousToken) localStorage.removeItem('restaurantGuest')
  token.value=''
  state.value=null
  joinRequest.value=''
  dishes.value=dishes.value.map(dish=>({...dish,diet_matches:[]}))
  detail.value=null
  modal.value?.close()
}

async function load() {
  loading.value=true
  error.value=''
  try {
    if(token.value) {
      const previousToken=token.value
      try {
        const [latest,menu]=await Promise.all([
          api<VisitState>('/guest/state',{token:previousToken}), api<{dishes:Dish[]}>('/guest/menu',{token:previousToken}),
        ])
        if(!requestedTable || latest.visit.table_code===requestedTable){
          state.value=latest
          dishes.value=menu.dishes
          return
        }
        token.value=''
      } catch(e) {
        if(!(e instanceof ApiError && e.status===401)) throw e
        clearMeal(previousToken)
      }
    }
    dishes.value=(await api<{dishes:Dish[]}>('/catalog')).dishes
  } catch(e) {
    error.value=errorText(e)
  } finally {
    loading.value=false
  }
}

async function add(dish:Dish) {
  if(busy.value) return
  busy.value=true
  notice.value=''
  try {
    if(!state.value){
      if(!token.value){
        if(!joinRequest.value) joinRequest.value=Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')
        const joined=await api<{token:string}>('/guest/join',{method:'POST',body:{
          ...(requestedTable?{table_code:requestedTable}:{}),...(invite?{invite}:{}),request_id:joinRequest.value,
        }})
        token.value=joined.token
        localStorage.setItem('restaurantGuest',joined.token)
      }
      const memberToken=localStorage.getItem('restaurantMember')
      if(memberToken){
        try{
          await api('/guest/member',{method:'POST',token:token.value,headers:{'x-member-token':'Bearer '+memberToken}})
        }catch(error){
          if(error instanceof ApiError && error.code==='VISIT_REQUIRED') throw error
          if(error instanceof ApiError && error.status===401 && localStorage.getItem('restaurantMember')===memberToken)
            localStorage.removeItem('restaurantMember')
        }
      }
      state.value=await api<VisitState>('/guest/state',{token:token.value})
    }
    const draft=state.value.draft
    const items=draft.items.map(i=>({dish_id:i.dish_id,quantity:i.quantity}))
    const existing=items.find(i=>i.dish_id===dish.id)
    if(existing) existing.quantity++
    else items.push({dish_id:dish.id,quantity:1})
    await api<VisitState['draft']>('/guest/draft',{
      method:'PUT',token:token.value,body:{draft_id:draft.id,draft_version:draft.draft_version,items},
    })
    state.value=await api<VisitState>('/guest/state',{token:token.value})
    notice.value=dish.name+'已加入本桌餐单'
  } catch(e) {
    notice.value=errorText(e)
    if(e instanceof ApiError && (e.status===409 || e.status===401)){
      await load()
    }
  } finally {
    busy.value=false
  }
}

async function openDish(dish:Dish) {
  selected.value=dish
  detail.value=null
  if(!modal.value?.open) modal.value?.showModal()
  if(token.value) {
    try {
      const result=await api<Evidence>('/guest/dishes/'+dish.id+'/evidence',{token:token.value})
      if(selected.value?.id===dish.id) detail.value=result
    } catch(e) {
      if(selected.value?.id===dish.id) notice.value=errorText(e)
    }
  }
}
onMounted(()=>{
  void load()
  timer=setInterval(async()=>{
    const previousToken=token.value
    if(!previousToken || busy.value || loading.value) return
    try{
      const latest=await api<VisitState>('/guest/state',{token:previousToken})
      if(token.value===previousToken && !busy.value && !loading.value) state.value=latest
    }catch(error){
      if(error instanceof ApiError && error.status===401 && token.value===previousToken){
        clearMeal(previousToken)
        notice.value='本餐已结束。'
      }
    }
  },5000)
})
onUnmounted(()=>clearInterval(timer))
</script>

<template>
  <section class="menu-heading row between wrap">
    <div><h1>今日菜单</h1><p class="meta">按菜系、类别或菜名查找。</p></div>
    <RouterLink :to="orderTarget" class="site-cta">{{ state ? '回点餐助手' : '去点餐' }} ↗</RouterLink>
  </section>
  <div v-if="state" class="menu-cart row between wrap">
    <b>{{ state.visit.display_name }} · {{ state.draft.items.length }} 道待点<span v-if="state.estimated_bill"> · {{ discountRate(state.estimated_bill) }}</span></b>
    <RouterLink to="/order?panel=cart">核对餐单 {{ money(orderTotal) }}</RouterLink>
  </div>
  <p v-if="notice" class="notice menu-status" role="status">{{ notice }}</p>
  <p v-if="loading" class="menu-status" role="status">正在读取今日菜单…</p>
  <div v-else-if="error" class="panel stack"><p role="alert">{{ error }}</p><button class="secondary" @click="load">重新读取</button></div>
  <template v-else>
    <div class="filters toolbar">
      <input aria-label="搜索菜名" v-model="query" placeholder="搜索菜名">
      <select aria-label="筛选菜系" v-model="cuisine"><option value="">全部菜系</option><option v-for="c in cuisines" :key="c">{{ c }}</option></select>
      <select aria-label="筛选菜类" v-model="category"><option value="">全部分类</option><option v-for="c in categories" :key="c" :value="c">{{ labels[c] }}</option></select>
    </div>
    <div v-if="displayed.length" class="dish-grid menu-grid">
      <DishCard v-for="dish in displayed" :key="dish.id" :dish="dish" :disabled="busy" action-label="加菜"
        @add="add(dish)" @evidence="openDish(dish)" />
    </div>
    <p v-else class="panel">当前筛选下没有菜品。</p>
  </template>
  <dialog ref="modal" class="menu-dialog" aria-labelledby="menu-dish-title" @close="selected=null">
    <section v-if="selected" class="stack">
      <div class="row between"><h2 id="menu-dish-title">{{ selected.name }}</h2><button class="secondary small" @click="modal?.close()">关闭</button></div>
      <p v-if="selected.composition">配料参考 · {{ selected.composition }}</p>
      <p v-if="selected.allergens.length">已标记过敏原 · {{ selected.allergens.join('、') }}</p>
      <p v-else class="meta">当前没有已登记的过敏原标签。</p>
      <template v-if="detail">
        <div v-for="lot in detail.lots" :key="lot.lot_code" class="ticket"><b>{{ lot.lot_code }}</b><p>{{ lot.origin_label }} · {{ lot.received_on }}</p></div>
        <div v-for="record in detail.evidence" :key="record.id" class="ticket">
          <a v-if="record.source_url" :href="record.source_url" target="_blank" rel="noopener noreferrer">{{ record.title }}</a><b v-else>{{ record.title }}</b>
          <p class="meta">{{ record.summary }}</p>
        </div>
      </template>
      <RouterLink v-else-if="!state" :to="{path:'/order',query:{dish:selected.id,...(invite?{table:requestedTable,invite}:{})}}" class="site-cta">查看供应资料</RouterLink>
    </section>
  </dialog>
</template>

<style scoped>
.menu-heading,.menu-cart,.menu-status{margin-bottom:16px}
.menu-heading p{margin-top:7px}
.menu-cart{background:#eeeee3;border:1px solid #e1e0d0;padding:12px 16px;border-radius:10px;font-size:.9rem}
.menu-grid{grid-template-columns:repeat(4,minmax(0,1fr))}
.menu-dialog{border:0;border-radius:16px;width:min(550px,calc(100vw - 24px));padding:22px;max-height:82dvh;color:#171914}
.menu-dialog::backdrop{background:#17191477}
@media(max-width:1000px){.menu-grid{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media(max-width:680px){.menu-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
</style>
