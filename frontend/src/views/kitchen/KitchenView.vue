<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api, ApiError, errorText } from '../../api/client'
import SignIn from '../../components/SignIn.vue'
import { labels } from '../../types/restaurant'
import '../../styles/ops.css'
interface Queue { table_code:string; display_name:string; order_item_id:number; batch_id:number; dish_name_snapshot:string; quantity:number; kitchen_state:string; state_version:number; preparation_note:string|null; decided_at:string }
const token=ref(localStorage.getItem('restaurantKitchen')||'')
const queue=ref<Queue[]>([])
const status=ref('')
const busy=ref<number|null>(null)
const tableFilter=ref('')
const tables=computed(()=>[...new Map(queue.value.map(x=>[x.table_code,x.display_name]))])
const filtered=computed(()=>queue.value.filter(x=>!tableFilter.value||x.table_code===tableFilter.value))
const lanes=computed(()=>['QUEUED','COOKING','READY'].map(key=>({key,rows:filtered.value.filter(x=>x.kitchen_state===key)})))
const laneHints:Record<string,string>={QUEUED:'按餐单顺序接单',COOKING:'完成后通知前厅',READY:'等前厅送达'}
const portions=computed(()=>filtered.value.reduce((sum,item)=>sum+item.quantity,0))
let timer:ReturnType<typeof setInterval>|undefined
async function refresh() {
  try {
    queue.value=await api<Queue[]>('/kitchen/queue',{token:token.value})
    if(tableFilter.value&&!queue.value.some(x=>x.table_code===tableFilter.value)) tableFilter.value=''
  }
  catch(e){ status.value=errorText(e);if(e instanceof ApiError&&e.status===401)signOut() }
}
async function login(value:string){token.value=value;localStorage.setItem('restaurantKitchen',value);await refresh()}
function signOut(){if(token.value)void api('/auth/logout',{method:'POST',token:token.value}).catch(()=>{});token.value='';localStorage.removeItem('restaurantKitchen');queue.value=[];tableFilter.value=''}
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
  timer=setInterval(refreshWhenVisible,3000)
  document.addEventListener('visibilitychange',refreshWhenVisible)
})
onUnmounted(()=>{
  clearInterval(timer)
  document.removeEventListener('visibilitychange',refreshWhenVisible)
})
</script>

<template>
  <div class="ops-page kitchen-page">
    <header class="ops-header">
      <div>
        <p class="ops-caption">出品工作区</p>
        <h1>后厨看板</h1>
        <p v-if="token" class="ops-subhead">点餐确认后，按桌号与批次进入制作队列</p>
      </div>
      <div v-if="token" class="ops-header-actions"><button class="ops-ghost" @click="signOut">退出</button></div>
    </header>
    <p v-if="status" class="notice ops-notice" role="status">{{ status }}</p>
    <div v-if="!token" class="ops-login"><SignIn title="后厨登录" role="KITCHEN" @signed-in="login" /></div>
    <template v-else>
      <div class="ops-command kitchen-command">
        <label class="ops-queue-filter">筛选餐桌
          <select v-model="tableFilter">
            <option value="">全部餐桌</option>
            <option v-for="[code,name] in tables" :key="code" :value="code">{{ name }}</option>
          </select>
        </label>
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
            <article v-for="i in lane.rows" :key="i.order_item_id" class="ticket ops-kitchen-ticket">
              <header class="row between">
                <b class="ops-table-tag">{{ i.display_name }}</b>
                <div class="ops-kitchen-timing"><span>批次 {{ i.batch_id }}</span><time v-if="i.decided_at">{{ i.decided_at.slice(11,16) }}</time></div>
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
