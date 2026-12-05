<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, errorText, openAuthorizedEventSource } from '../../api/client'
import SignIn from '../../components/SignIn.vue'
import { labels } from '../../types/restaurant'
import '../../styles/ops.css'
interface Queue { table_code:string; display_name:string; order_item_id:number; batch_id:number; dish_name_snapshot:string; quantity:number; kitchen_state:string; state_version:number; preparation_note:string|null; decided_at:string; is_reminded?:number|boolean; station?:string; station_label?:string; elapsed_seconds?:number }
const token=ref(localStorage.getItem('restaurantKitchen')||'')
const queue=ref<Queue[]>([])
const status=ref('')
const busy=ref<number|null>(null)
const tableFilter=ref('')
const stationFilter=ref('')
const soundEnabled=ref(false)
const tickOffset=ref(0)
const knownItemIds=new Set<number>()
const remindedItemIds=new Set<number>()
let initializedQueue=false
const STATIONS = [
  { key: '', label: '全部档口' },
  { key: 'HOT_WOK', label: '热菜炉灶' },
  { key: 'COLD_BAR', label: '凉菜拼盘' },
  { key: 'SOUP_POT', label: '汤羹煲仔' },
  { key: 'TEA_BAR', label: '饮品茶吧' },
  { key: 'STAPLE_BAR', label: '主食点心' },
] as const
const tables=computed(()=>[...new Map(queue.value.map(x=>[x.table_code,x.display_name]))])
const filtered=computed(()=>queue.value.filter(x=>(!tableFilter.value||x.table_code===tableFilter.value) && (!stationFilter.value||x.station===stationFilter.value)))
const lanes=computed(()=>['QUEUED','COOKING','READY'].map(key=>({
  key,
  rows:filtered.value.filter(x=>x.kitchen_state===key).sort((a,b)=>Number(Boolean(b.is_reminded))-Number(Boolean(a.is_reminded))),
})))
const laneHints:Record<string,string>={QUEUED:'按餐单顺序接单',COOKING:'完成后通知前厅',READY:'等前厅送达'}
const portions=computed(()=>filtered.value.reduce((sum,item)=>sum+item.quantity,0))
let timer:ReturnType<typeof setInterval>|undefined
let clockTimer:ReturnType<typeof setInterval>|undefined
let kitchenStream:EventSource|null=null
let streamForToken=''

function chime() {
  if(!soundEnabled.value || typeof AudioContext==='undefined') return
  try {
    const ctx=new AudioContext()
    for(const [offset,freq] of [[0,660],[0.14,880]] as const){
      const osc=ctx.createOscillator()
      const gain=ctx.createGain()
      osc.frequency.value=freq
      gain.gain.setValueAtTime(0.08,ctx.currentTime+offset)
      gain.gain.exponentialRampToValueAtTime(0.001,ctx.currentTime+offset+0.18)
      osc.connect(gain); gain.connect(ctx.destination)
      osc.start(ctx.currentTime+offset); osc.stop(ctx.currentTime+offset+0.2)
    }
    setTimeout(()=>void ctx.close().catch(()=>{}),600)
  } catch {}
}

function elapsedMinutes(row: Queue) {
  return Math.max(0, Math.floor(((row.elapsed_seconds ?? 0) + tickOffset.value) / 60))
}
function slaClass(row: Queue) {
  const m = elapsedMinutes(row)
  return m >= 15 ? 'ops-sla-danger' : m >= 8 ? 'ops-sla-warn' : ''
}

function stopStream() {
  kitchenStream?.close()
  kitchenStream=null
  streamForToken=''
}
async function connectStream() {
  const current=token.value
  if(!current || typeof EventSource==='undefined') return
  if(kitchenStream && streamForToken===current) return
  stopStream()
  streamForToken=current
  try {
    const source=await openAuthorizedEventSource('KITCHEN','/kitchen/events',current)
    if(token.value!==current || streamForToken!==current){ source.close(); return }
    source.addEventListener('sync',()=>{if(token.value===current && busy.value===null) void refresh()})
    kitchenStream=source
  } catch {
    if(streamForToken===current) streamForToken=''
  }
}

async function refresh() {
  try {
    const rows=await api<Queue[]>('/kitchen/queue',{token:token.value})
    tickOffset.value=0
    const hasNew=rows.some(x=>!knownItemIds.has(x.order_item_id)) || rows.some(x=>Boolean(x.is_reminded)&&!remindedItemIds.has(x.order_item_id))
    knownItemIds.clear(); remindedItemIds.clear()
    for(const row of rows){
      knownItemIds.add(row.order_item_id)
      if(row.is_reminded) remindedItemIds.add(row.order_item_id)
    }
    if(initializedQueue && hasNew) chime()
    initializedQueue=true
    queue.value=rows
    if(tableFilter.value&&!queue.value.some(x=>x.table_code===tableFilter.value)) tableFilter.value=''
    void connectStream()
  }
  catch(e){ status.value=errorText(e);if(e instanceof ApiError&&e.status===401)signOut() }
}
async function login(value:string){token.value=value;localStorage.setItem('restaurantKitchen',value);initializedQueue=false;await refresh()}
function signOut(){stopStream();if(token.value)void api('/auth/logout',{method:'POST',token:token.value}).catch(()=>{});token.value='';localStorage.removeItem('restaurantKitchen');queue.value=[];tableFilter.value='';stationFilter.value='';initializedQueue=false;knownItemIds.clear();remindedItemIds.clear()}
async function advance(i:Queue){
  if(busy.value!==null) return
  busy.value=i.order_item_id
  status.value=''
  try{
    await api('/kitchen/items/'+i.order_item_id+'/'+(i.kitchen_state==='QUEUED'?'cook':'ready'),{method:'POST',token:token.value,body:{expected_version:i.state_version}})
    await refresh()
  }catch(e){status.value=errorText(e);await refresh()}finally{busy.value=null}
}
function refreshWhenVisible(){
  if(document.visibilityState==='visible' && token.value && busy.value===null) void refresh()
}
onMounted(()=>{
  refreshWhenVisible()
  timer=setInterval(refreshWhenVisible,12000)
  clockTimer=setInterval(()=>{ tickOffset.value+=15 },15000)
  document.addEventListener('visibilitychange',refreshWhenVisible)
})
onUnmounted(()=>{
  clearInterval(timer)
  clearInterval(clockTimer)
  stopStream()
  document.removeEventListener('visibilitychange',refreshWhenVisible)
})
</script>

<template>
  <div class="ops-page kitchen-page">
    <header class="ops-header">
      <div>
        <p class="ops-caption">出品工作区</p>
        <h1>后厨看板</h1>
        <p v-if="token" class="ops-subhead">点餐确认后，按桌号、批次与制作档口进入出品队列</p>
      </div>
      <div class="ops-header-actions">
        <nav class="ops-nav-links" aria-label="三端切换">
          <RouterLink to="/">首页</RouterLink>
          <RouterLink to="/order">顾客点餐</RouterLink>
          <RouterLink to="/staff">前厅工作台</RouterLink>
        </nav>
        <button v-if="token" class="ops-ghost" @click="signOut">退出</button>
      </div>
    </header>
    <p v-if="status" class="notice ops-notice" role="status">{{ status }}</p>
    <div v-if="!token" class="ops-login"><SignIn title="后厨登录" role="KITCHEN" @signed-in="login" /></div>
    <template v-else>
      <div class="ops-command kitchen-command">
        <div class="row wrap">
          <label class="ops-queue-filter">筛选餐桌
            <select v-model="tableFilter">
              <option value="">全部餐桌</option>
              <option v-for="[code,name] in tables" :key="code" :value="code">{{ name }}</option>
            </select>
          </label>
          <div class="ops-stock-filters" role="group" aria-label="档口筛选">
            <button v-for="st in STATIONS" :key="st.key" type="button" :aria-pressed="stationFilter===st.key" @click="stationFilter=st.key">
              {{ st.label }}
            </button>
          </div>
          <button type="button" class="secondary small" :aria-pressed="soundEnabled" @click="soundEnabled=!soundEnabled">
            {{ soundEnabled ? '提示音：已开启' : '提示音：静音' }}
          </button>
        </div>
        <dl class="ops-metrics" aria-label="出品概况">
          <div><dt>队列餐桌</dt><dd>{{ tableFilter ? 1 : tables.length }}</dd></div>
          <div><dt>菜品任务</dt><dd>{{ filtered.length }}</dd></div>
          <div><dt>合计份数</dt><dd>{{ portions }}</dd></div>
        </dl>
      </div>
      <section class="lanes ops-lanes" aria-label="出品队列">
        <section v-for="lane in lanes" :key="lane.key" class="ops-lane" :data-stage="lane.key">
          <header class="ops-lane-head">
            <div><h2>{{ labels[lane.key] }}</h2><p>{{ laneHints[lane.key] }}</p></div>
            <span class="ops-lane-count">{{ lane.rows.length }}</span>
          </header>
          <div v-if="lane.rows.length" class="ops-lane-list">
            <article v-for="i in lane.rows" :key="i.order_item_id" class="ticket ops-kitchen-ticket" :class="{'ops-ticket-reminded':i.is_reminded}">
              <header class="row between">
                <div class="row" style="gap:6px">
                  <b class="ops-table-tag">{{ i.display_name }}</b>
                  <span v-if="i.station_label" class="ops-station-tag">{{ i.station_label }}</span>
                </div>
                <div class="ops-kitchen-timing">
                  <span v-if="i.is_reminded" class="ops-remind-badge">顾客催菜</span>
                  <span v-if="i.elapsed_seconds !== undefined" class="ops-sla-badge" :class="slaClass(i)">已等 {{ elapsedMinutes(i) }} 分</span>
                  <span>批次 {{ i.batch_id }}</span>
                </div>
              </header>
              <h3>{{ i.dish_name_snapshot }} <span>× {{ i.quantity }}</span></h3>
              <p v-if="i.preparation_note" class="ops-prep-note">{{ i.preparation_note }}</p>
              <button v-if="lane.key!=='READY'" class="primary" :class="{'ops-cooking-action':lane.key==='COOKING'}" :disabled="busy!==null" @click="advance(i)">{{ lane.key==='QUEUED' ? '开始制作' : '制作完成' }}</button>
            </article>
          </div>
          <p v-else class="ops-empty">当前没有{{ labels[lane.key] }}的菜品。</p>
        </section>
      </section>
    </template>
  </div>
</template>
