<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import SignIn from '../../components/SignIn.vue'
import QRCode from 'qrcode'
import { api, ApiError, errorText, money } from '../../api/client'
import type { Dish, Flag, Item, VisitState } from '../../types/restaurant'
import { discountName, discountRate, labels } from '../../types/restaurant'
import '../../styles/ops.css'

interface Table { table_code:string; display_name:string; session_id:number|null; guest_count:number|null; pending_orders:number; pending_requests:number; invite?:string|null }
interface Audit { event_code:string; object_kind:string; object_id:number; actor:string|null; happened_at:string }
interface Checkout { visitId:number; version:number; tableName:string; payable:number }
const token=ref(localStorage.getItem('restaurantStaff')||'')
const tables=ref<Table[]>([])
const state=ref<(VisitState & {audit:Audit[]})|null>(null)
const selected=ref<number|null>(null)
const notice=ref('')
const busy=ref(false)
const people=ref(4)
const section=ref<'floor'|'stock'>('floor')
const stock=ref<Dish[]>([])
const flags=ref<Flag[]>([])
const search=ref('')
const changed=ref<Dish|null>(null)
const stockForm=ref({quantity:0,price:0,listed:true})
const recipe=ref({ingredients:'',sauces:'',stocks:'',summary:'',reference:'',contains:[] as string[],checked:[] as string[],controlled:[] as string[]})
const lot=ref({ingredient:'',code:'',origin:'',label:''})
const showAudit=ref(false)
const qr=ref<{tableCode:string;sessionId:number;url:string;image:string}|null>(null)
const qrFeedback=ref('')
const checkout=ref<Checkout|null>(null)
const checkoutFeedback=ref('')
const checkoutDialog=ref<HTMLDialogElement|null>(null)
let timer: ReturnType<typeof setInterval>|undefined
const shownStock=computed(()=>stock.value.filter(x=>x.name.includes(search.value)||x.dish_code.includes(search.value)))
const diningCount=computed(()=>tables.value.filter(t=>t.session_id!==null).length)
const pendingServices=computed(()=>tables.value.reduce((sum,t)=>sum+t.pending_requests,0))
const pendingForTable=computed(()=>state.value?.requests.filter(r=>r.status==='PENDING').length ?? 0)

function staffApi<T>(path:string, method='GET', body?:unknown) {return api<T>('/staff'+path,{token:token.value,method,body})}
async function refresh() {
  tables.value=await staffApi<Table[]>('/tables')
  if(qr.value && !tables.value.some(t=>t.session_id===qr.value?.sessionId)) qr.value=null
  if(selected.value && tables.value.some(t=>t.session_id===selected.value)) state.value=await staffApi<VisitState & {audit:Audit[]}>('/visits/'+selected.value)
  else {selected.value=null;state.value=null}
}
async function run(f:()=>Promise<void>) {
  if(busy.value) return
  busy.value=true
  notice.value=''
  try {await f()} catch(e) {
    notice.value=errorText(e)
    if(e instanceof ApiError && e.status===401) signOut()
    else if(e instanceof ApiError && e.status===409) await refresh().catch(()=>{})
  } finally {busy.value=false}
}
async function signIn(value:string) {
  token.value=value
  localStorage.setItem('restaurantStaff',value)
  await run(refresh)
}
function signOut() {
  if(token.value) void api('/auth/logout',{method:'POST',token:token.value}).catch(()=>{})
  token.value=''
  localStorage.removeItem('restaurantStaff')
  tables.value=[]
  state.value=null
  selected.value=null
  changed.value=null
  qr.value=null
  checkoutDialog.value?.close()
  checkout.value=null
  section.value='floor'
}
async function select(t:Table) {
  await run(async()=>{
    selected.value=t.session_id
    if(selected.value) await refresh()
    else state.value=null
  })
}
async function open(t:Table) {
  await run(async()=>{
    const r=await staffApi<{table_code:string;invite:string;session_id:number}>('/tables/'+t.table_code+'/open','POST',{guest_count:Number(people.value)})
    selected.value=r.session_id
    await refresh()
    notice.value=t.display_name+'已开台，可出示入桌二维码。'
  })
}
async function confirm(id:number) {
  await run(async()=>{await staffApi('/orders/'+id+'/confirm','POST');await refresh();notice.value='已确认，后厨收到任务'})
}
async function updateItem(i:Item, action:'serve'|'cancel'|'abort') {
  const reason=action==='serve'?'':window.prompt(action==='cancel'?'填写撤销原因':'填写终止出品原因')
  if(reason===null)return
  await run(async()=>{await staffApi('/items/'+i.id+'/'+action,'POST',{expected_version:i.state_version,reason});await refresh()})
}
async function updateService(id:number, action:'done'|'cancel') {
  const reason=action==='done'?'':window.prompt('填写取消原因')
  if(reason===null)return
  await run(async()=>{await staffApi('/services/'+id+'/'+action,'POST',{expected_version:1,reason});await refresh()})
}
async function openCheckout() {
  if(!state.value || busy.value || checkoutDialog.value?.open)return
  const {visit,bill}=state.value
  checkout.value={visitId:visit.id,version:visit.bill_version,tableName:visit.display_name,payable:bill.payable_fen}
  checkoutFeedback.value=''
  await nextTick()
  checkoutDialog.value?.showModal()
}
async function settle() {
  const quote=checkout.value
  if(!quote || busy.value)return
  checkoutFeedback.value=''
  await run(async()=>{
    try {
      await staffApi('/visits/'+quote.visitId+'/close','POST',{
        expected_version:quote.version,reason:'',payment_confirmed:quote.payable>0,
      })
    } catch(e) {
      if(e instanceof ApiError && (e.status===401 || e.status===409))checkoutDialog.value?.close()
      else checkoutFeedback.value=errorText(e)
      throw e
    }
    checkoutDialog.value?.close()
    state.value=null
    selected.value=null
    await refresh()
    notice.value=quote.payable>0 ? '已记录收款 '+money(quote.payable)+'，本桌已关台。' : '已关台。'
  })
}
async function loadStock() {
  const res=await staffApi<{dishes:Dish[];flags:Flag[]}>('/stock')
  stock.value=res.dishes
  flags.value=res.flags
}
async function openStock() {
  section.value='stock'
  await run(loadStock)
}
function edit(d:Dish) {
  changed.value=d
  stockForm.value={quantity:d.available_qty,price:d.price_fen/100,listed:Boolean(d.is_listed)}
  recipe.value={ingredients:'',sauces:'',stocks:'',summary:'',reference:'',contains:[],checked:[],controlled:[]}
  lot.value={ingredient:'',code:'',origin:'',label:''}
}
async function saveStock() {
  await run(async()=>{
    if(!changed.value) return
    await staffApi('/stock/'+changed.value.id,'PUT',{
      available_qty:Number(stockForm.value.quantity),price_fen:Math.round(Number(stockForm.value.price)*100),
      is_listed:stockForm.value.listed,version_no:changed.value.version_no
    })
    const id=changed.value.id
    await loadStock()
    changed.value=stock.value.find(d=>d.id===id)||null
    notice.value='营业日供餐已更新'
  })
}
async function saveRecipe() {
  await run(async()=>{
    if(!changed.value)return
    await staffApi('/stock/'+changed.value.id+'/recipe','POST',{
      ingredients:recipe.value.ingredients.split(/[、,，\n]+/).map(s=>s.trim()).filter(Boolean),
      sauces:recipe.value.sauces.split(/[、,，]+/).map(s=>s.trim()).filter(Boolean),stocks:recipe.value.stocks.split(/[、,，]+/).map(s=>s.trim()).filter(Boolean),
      public_summary:recipe.value.summary,evidence_ref:recipe.value.reference,flags:recipe.value.contains,
      checked_flags:recipe.value.checked,controlled_flags:recipe.value.controlled.filter(f=>recipe.value.checked.includes(f)&&!recipe.value.contains.includes(f)),
    })
    const id=changed.value.id
    await loadStock()
    changed.value=stock.value.find(d=>d.id===id)||null
    notice.value='已绑定今日供餐的新核验配方'
  })
}
async function saveLot() {
  await run(async()=>{
    if(!changed.value)return
    await staffApi('/stock/'+changed.value.id+'/lots','POST',{
      ingredient:lot.value.ingredient,lot_code:lot.value.code,origin_label:lot.value.origin,public_label:lot.value.label,
    })
    const id=changed.value.id
    await loadStock()
    changed.value=stock.value.find(d=>d.id===id)||null
    notice.value='供餐批次已绑定，历史订单保留原记录'
  })
}
function tableLink(tableCode:string,invite:string) {
  const url=new URL('/order',location.origin)
  url.searchParams.set('table',tableCode)
  url.searchParams.set('invite',invite)
  return url.href
}
async function showQr(t:Table) {
  const {table_code:tableCode,session_id:sessionId,invite}=t
  if(!sessionId || !invite)return
  await run(async()=>{
    const url=tableLink(tableCode,invite)
    qrFeedback.value=''
    qr.value={tableCode,sessionId,url,image:await QRCode.toDataURL(url,{width:320,margin:2})}
  })
}
async function copyLink() {
  if(!qr.value)return
  try { await navigator.clipboard.writeText(qr.value.url); qrFeedback.value='已复制点餐链接。' }
  catch { qrFeedback.value='请右键点餐链接并选择复制。' }
}
onMounted(async()=>{
  if(token.value) await run(refresh)
  timer=setInterval(()=>{if(token.value&&!busy.value&&section.value==='floor') refresh().catch(()=>{})},3000)
})
onUnmounted(()=>clearInterval(timer))
</script>

<template>
  <div class="ops-page">
    <header class="ops-header">
      <div>
        <p class="ops-caption">门店运营</p>
        <h1>前厅工作台</h1>
        <p v-if="token" class="ops-subhead">开台、桌边服务与核单</p>
      </div>
      <div v-if="token" class="ops-header-actions">
        <span v-if="state" class="ops-date">{{ state.visit.business_date }}</span>
        <button type="button" class="ops-ghost" @click="signOut">退出</button>
      </div>
    </header>

    <p v-if="notice" class="notice ops-notice" role="status">{{ notice }}</p>
    <div v-if="!token" class="ops-login">
      <SignIn title="前厅登录" role="STAFF" @signed-in="signIn" />
    </div>
    <template v-else>
      <div class="ops-command">
        <nav class="ops-switch" aria-label="前厅功能">
          <button :aria-pressed="section==='floor'" @click="section='floor';run(refresh)">餐桌与服务</button>
          <button :aria-pressed="section==='stock'" @click="openStock">菜单与供餐</button>
        </nav>
        <dl class="ops-metrics" aria-label="堂食概况">
          <div><dt>用餐中</dt><dd>{{ diningCount }}</dd></div>
          <div><dt>空桌</dt><dd>{{ tables.length-diningCount }}</dd></div>
          <div><dt>待处理服务</dt><dd>{{ pendingServices }}</dd></div>
        </dl>
      </div>

      <div v-if="section==='floor'" class="ops-columns">
        <aside class="ops-panel ops-tableboard" aria-label="餐桌列表">
          <div class="ops-panel-head">
            <h2>餐桌</h2>
            <label class="ops-people">开台人数 <input v-model="people" type="number" min="1" max="20"></label>
          </div>
          <ul v-if="tables.length" class="ops-table-list">
            <li v-for="t in tables" :key="t.table_code" class="ticket ops-table" :class="{'ops-selected':t.session_id&&t.session_id===selected}">
              <div class="row between">
                <b>{{ t.display_name }}</b>
                <span class="ops-state" :class="{'ops-state-live':t.session_id}">{{ t.session_id ? t.guest_count+' 人用餐中' : '空桌' }}</span>
              </div>
              <div v-if="t.session_id" class="ops-table-meta">
                <span v-if="t.pending_orders">待确认 {{ t.pending_orders }}</span>
                <span :class="{'ops-warn-text':t.pending_requests}">桌边待办 {{ t.pending_requests }}</span>
              </div>
              <div class="ops-table-actions">
                <button class="primary small" :disabled="busy" @click="t.session_id?select(t):open(t)">{{ t.session_id?'打开餐桌':'开台' }}</button>
                <button v-if="t.session_id && t.invite" class="secondary small" :disabled="busy" @click="showQr(t)">餐桌二维码</button>
              </div>
            </li>
          </ul>
          <p v-else class="ops-empty">暂无可用餐桌。</p>
        </aside>
        <section v-if="!state" class="ops-panel ops-empty-desktop" aria-label="餐桌详情">
          <h2>餐桌详情</h2>
          <p>开台或选择用餐中的餐桌，即可查看订单和桌边服务。</p>
        </section>
        <section v-else class="ops-panel ops-receipt" aria-label="当前餐单">
          <header class="ops-panel-head ops-receipt-head">
            <div><p class="ops-caption">{{ state.visit.guest_count }} 人用餐</p><h2>{{ state.visit.display_name }} 餐单</h2></div>
            <div class="ops-total"><span>本餐应收</span><strong>{{ money(state.bill.payable_fen) }}</strong></div>
          </header>
          <dl class="ops-bill" aria-label="折扣账单">
            <div><dt>菜品原价</dt><dd>{{ money(state.bill.subtotal_fen) }}</dd></div>
            <div><dt>{{ discountName[state.bill.discount_kind] }}</dt><dd>{{ discountRate(state.bill) }}</dd></div>
            <div><dt>本餐优惠</dt><dd>{{ money(state.bill.discount_fen) }}</dd></div>
          </dl>
          <div v-if="state.diet_notes?.length" class="diet-strip ops-diet">
            <b>本桌饮食备注</b>
            <span v-for="note in state.diet_notes" :key="note.name">{{ note.exclusion_kind==='ALLERGY'?'过敏':'忌口' }} · {{ note.name }}</span>
          </div>
          <div class="ops-receipt-body">
            <section class="ops-batches" aria-label="点餐批次">
              <div class="ops-minor-head"><h3>点餐批次</h3><span>{{ state.batches.length }} 批</span></div>
              <p v-if="!state.batches.length" class="ops-empty">这桌还没有订单。</p>
              <article v-for="b in state.batches" :key="b.id" class="ticket ops-batch">
                <div class="row between">
                  <b>批次 {{ b.id }}</b>
                  <span class="ops-state" :class="{'ops-state-live':b.status==='CONFIRMED'}">
                    {{ labels[b.status] }} {{ b.return_reason ? labels[b.return_reason] || b.return_reason : '' }}
                  </span>
                </div>
                <div v-for="i in b.items" :key="i.id" class="ticket-item ops-item">
                  <div class="ops-item-main">
                    <b>{{ i.name }} <span>× {{ i.quantity }}</span></b>
                    <span v-if="i.diet_matches?.length" class="badge warn">含 {{ i.diet_matches.join('、') }}</span>
                    <span v-if="b.status==='CONFIRMED'" class="ops-item-stage">{{ labels[i.kitchen_state] }}</span>
                  </div>
                  <div class="ops-item-actions">
                    <span>{{ money(i.price_fen*i.quantity) }}</span>
                    <button v-if="b.status==='CONFIRMED'&&i.kitchen_state==='READY'" class="primary small" :disabled="busy" @click="updateItem(i,'serve')">已送达</button>
                    <button v-if="b.status==='CONFIRMED'&&i.kitchen_state==='QUEUED'" class="link" :disabled="busy" @click="updateItem(i,'cancel')">撤销</button>
                    <button v-if="b.status==='CONFIRMED'&&['COOKING','READY'].includes(i.kitchen_state)" class="link" :disabled="busy" @click="updateItem(i,'abort')">终止出品</button>
                  </div>
                </div>
                <button v-if="b.status==='SUBMITTED'" class="primary small" :disabled="busy" @click="confirm(b.id)">处理旧单并送厨房</button>
              </article>
            </section>
            <section class="ops-service-board" aria-label="桌边服务">
              <div class="ops-minor-head"><h3>桌边服务</h3><span>{{ pendingForTable }} 项待处理</span></div>
              <p v-if="!state.requests.length" class="ops-empty">暂无服务请求。</p>
              <article v-for="r in state.requests" :key="r.id" class="ops-service">
                <div class="row between wrap">
                  <b>{{ labels[r.request_kind] }} {{ r.dish_name || '' }}</b>
                  <span class="ops-state" :class="{'ops-state-warm':r.status==='PENDING'}">{{ labels[r.status] }}</span>
                </div>
                <div v-if="r.status==='PENDING'" class="row wrap">
                  <button class="primary small" :disabled="busy" @click="updateService(r.id,'done')">完成</button>
                  <button class="link" :disabled="busy" @click="updateService(r.id,'cancel')">取消</button>
                </div>
              </article>
            </section>
          </div>
          <footer class="ops-receipt-actions">
            <button class="secondary" :aria-expanded="showAudit" @click="showAudit=!showAudit">审计记录</button>
            <button class="primary" :disabled="busy" @click="openCheckout">核单关台</button>
          </footer>
          <div v-if="showAudit" class="ops-audit">
            <p v-if="!state.audit.length" class="ops-empty">暂无审计记录。</p>
            <p v-for="(event,index) in state.audit" :key="index">
              <time>{{ event.happened_at }}</time><b>{{ event.event_code }}</b><span>{{ event.actor || '顾客' }}</span>
            </p>
          </div>
        </section>
      </div>

      <div v-else class="ops-columns ops-supply">
        <aside class="ops-panel ops-stockboard">
          <div class="ops-panel-head"><h2>当日供餐</h2><span>{{ shownStock.length }} 道</span></div>
          <input v-model="search" aria-label="搜索供餐菜品" placeholder="查找菜名或编码">
          <div v-if="shownStock.length" class="stock-list">
            <button v-for="d in shownStock" :key="d.id" class="stock-row" :aria-pressed="changed?.id===d.id" @click="edit(d)">
              <span class="ops-stock-name"><b>{{ d.name }}</b><small>{{ d.dish_code }}</small></span>
              <span class="ops-stock-qty">{{ money(d.price_fen) }} · {{ d.is_listed ? '余 '+d.available_qty : '已下架' }}</span>
            </button>
          </div>
          <p v-else class="ops-empty">未找到匹配的菜品。</p>
        </aside>
        <section v-if="changed" class="ops-panel ops-editor" aria-label="菜品供餐设置">
          <div class="ops-panel-head"><h2>{{ changed.name }}</h2><span class="ops-state" :class="{'ops-state-live':changed.is_listed}">{{ changed.is_listed ? '当日上架' : '已下架' }}</span></div>
          <form class="ops-edit-form" @submit.prevent="saveStock">
            <div class="ops-form-grid">
              <label>售价（元）<input v-model="stockForm.price" type="number" min="0.01" step="0.01" required></label>
              <label>余量<input v-model="stockForm.quantity" type="number" min="0" required></label>
              <label class="inline ops-checkbox"><input v-model="stockForm.listed" type="checkbox">当日上架</label>
            </div>
            <button class="primary small" :disabled="busy">保存售价与余量</button>
          </form>
          <details class="ops-disclosure">
            <summary>登记供餐批次</summary>
            <form class="ops-edit-form" @submit.prevent="saveLot">
              <div class="ops-form-grid">
                <label>食材<input v-model="lot.ingredient" required></label><label>批次号<input v-model="lot.code" required></label>
                <label>产地<input v-model="lot.origin" required></label><label>可公开备注<input v-model="lot.label"></label>
              </div>
              <button class="primary small" :disabled="busy">确认并绑定批次</button>
            </form>
          </details>
          <details class="ops-disclosure">
            <summary>记录配方核验</summary>
            <form class="ops-edit-form" @submit.prevent="saveRecipe">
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
      <dialog v-if="qr" open class="modal" aria-labelledby="ops-qr-title" @keydown.esc="qr=null">
        <div class="panel ops-qr">
          <div class="row between"><h2 id="ops-qr-title">{{ qr.tableCode }} 入桌二维码</h2><button class="secondary small" @click="qr=null">关闭</button></div>
          <img class="table-qr" :src="qr.image" :alt="qr.tableCode + ' 入桌二维码'" width="210" height="210">
          <p>顾客扫描二维码即可进入这桌点餐。</p>
          <div class="ops-qr-actions"><a :href="qr.url" target="_blank" rel="noopener noreferrer">打开点餐页</a><button class="secondary small" @click="copyLink">复制入口</button></div>
          <p v-if="qrFeedback" role="status">{{ qrFeedback }}</p>
        </div>
      </dialog>
      <dialog ref="checkoutDialog" class="ops-checkout-dialog" aria-labelledby="ops-checkout-title" @close="checkout=null">
        <div v-if="checkout" class="ops-checkout-content">
          <h2 id="ops-checkout-title">{{ checkout.tableName }} · 结账</h2>
          <div class="ops-checkout-value"><span>本餐应收</span><strong>{{ money(checkout.payable) }}</strong></div>
          <p v-if="checkout.payable>0">请在现场收到这笔款项后确认关台。</p>
          <p v-else>本餐应收为零，可以直接关台。</p>
          <p v-if="checkoutFeedback" class="notice" role="alert">{{ checkoutFeedback }}</p>
          <div class="ops-checkout-actions">
            <button class="secondary" :disabled="busy" autofocus @click="checkoutDialog?.close()">取消</button>
            <button class="primary" :disabled="busy" @click="settle">{{ checkout.payable>0 ? '确认已收款并关台' : '确认关台' }}</button>
          </div>
        </div>
      </dialog>
    </template>
  </div>
</template>
