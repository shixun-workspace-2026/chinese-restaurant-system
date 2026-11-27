<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, ApiError, errorText, money } from '../../api/client'
import DishCard from '../../components/DishCard.vue'
import SignIn from '../../components/SignIn.vue'
import type { Batch, Bill, Dish, Evidence, Flag, Item, Plan, RecommendationContext, RequestRow, Taste, TasteGroup, VisitState } from '../../types/restaurant'
import { discountName, discountRate, labels, tasteGroupNames } from '../../types/restaurant'
import './workspace.css'

type ItemSelection = { dish_id: number; quantity: number }
type Effect = {tool:string; result?: unknown; context?:RecommendationContext}
type AgentReply = {text:string;mode:string;effects:Effect[]}
type Chat = {role:'guest'|'assistant';text:string;effects?:Effect[]}
type Profile = { taste_ids: number[]; history: {id:number; display_name:string; total_fen:number; closed_at:string}[] }
type DraftResult = { draft_id:number; draft_version:number; items:Item[]; estimated_bill?:Bill; over_budget_fen?:number; can_submit?:boolean; conflicts?:Batch['changes'] }
type CheckoutResult = { bill:Bill; items:Item[]; can_checkout:boolean; pending_items:number; draft_item_count:number }
type MealProgress = { batches:Batch[]; requests:RequestRow[] }
type ServiceProposal = { request_kind:string; order_item_id?:number; evidence?:{title:string;summary:string;evidence_ref:string} }

const route=useRoute()
const token=ref(localStorage.getItem('restaurantGuest') || '')
const profileToken=ref(localStorage.getItem('restaurantMember') || '')
const phone=ref('')
const state=ref<VisitState | null>(null)
const dishes=ref<Dish[]>([])
const tastes=ref<Taste[]>([])
const menuTasteGroups=ref<TasteGroup[]>([])
const flags=ref<Flag[]>([])
type Panel='cart'|'progress'|'settings'|'member'|'evidence'|'phone'
const panel=ref<Panel|null>(null)
const drawer=ref<HTMLDialogElement|null>(null)
const panelLabels:Record<Panel,string>={cart:'本桌餐单',progress:'出菜进度',settings:'本餐偏好',member:'会员服务',evidence:'配料与来源',phone:'绑定本餐手机号'}
const requestedTable=typeof route.query.table==='string' ? route.query.table.toUpperCase() : ''
const invite=typeof route.query.invite==='string' ? route.query.invite : ''
const menuTarget=invite ? {path:'/menu',query:{table:requestedTable,invite}} : '/menu'
const joinRequest=ref('')
const guestClosed=ref(false)
const composer=ref<HTMLTextAreaElement|null>(null)
const streamText=ref('')
const dialogue=ref<HTMLElement|null>(null)
const chatEnd=ref<HTMLElement|null>(null)
const followsLatest=ref(true)
const draftNeedsReview=ref(false)
const lastMessage=ref<{text:string;id:string}|null>(null)
const notice=ref('')
const busy=ref(false)
const form=ref({people:4,budget:200,context:'朋友聚餐',tastes:[] as number[],lessSpicy:false,flags:[] as string[],avoids:[] as string[]})
const evidence=ref<Evidence | null>(null)
const chat=ref<Chat[]>([])
const message=ref('')
const previousSuggestions=ref(new Set<Effect>())
const sentServices=ref(new Set<Effect>())
const profile=ref<Profile | null>(null)
const lastSubmit=ref<{id:number;version:number;request:string}|null>(null)
let timer: ReturnType<typeof setInterval> | undefined
let refreshVersion=0
let activeStream:AbortController|null=null
const dishTotal=computed(()=>state.value?.draft.items.reduce((sum,i)=>sum+i.quantity,0) || 0)
const cartTotal=computed(()=>state.value?.draft.items.reduce((total,i)=>total+i.quantity*i.price_fen,0) || 0)
const estimated=computed(()=>state.value?.estimated_bill?.payable_fen ?? ((state.value?.confirmed_total_fen || 0)+cartTotal.value))
const budgetOver=computed(()=>state.value?.visit.budget_fen==null?0:Math.max(0,estimated.value-state.value.visit.budget_fen))
const activeTasteGroups=computed(()=>{
  if(menuTasteGroups.value.length) return menuTasteGroups.value
  const groups=new Map<string,TasteGroup>()
  for(const taste of tastes.value){
    const name=tasteGroupNames[taste.name]
    if(!name) continue
    const group=groups.get(name) || {id:taste.id,name,taste_ids:[]}
    group.taste_ids.push(taste.id)
    if(taste.name===name) group.id=taste.id
    groups.set(name,group)
  }
  return ['清淡','咸鲜','香辣','酸甜','酱香','甜口','清香'].flatMap(name=>groups.get(name) || [])
})
const cardTasteGroups=computed(()=>Object.fromEntries(activeTasteGroups.value.flatMap(group=>
  tastes.value.filter(taste=>group.taste_ids.includes(taste.id)).map(taste=>[taste.name,group.name]))))
const selectedGroup=(group:TasteGroup,ids:number[])=>group.taste_ids.some(id=>ids.includes(id))
function toggleTaste(group:TasteGroup) {
  form.value.tastes=selectedGroup(group,form.value.tastes)
    ? form.value.tastes.filter(id=>!group.taste_ids.includes(id))
    : [...form.value.tastes,group.id]
}
const preferencesText=computed(()=>{
  const visit=state.value?.visit
  if(!visit) return ''
  const current=activeTasteGroups.value.filter(group=>selectedGroup(group,visit.taste_ids)).map(group=>group.name)
  if(visit.avoid_spicy) current.unshift('少辣优先')
  return [visit.preferred_cuisine,...current].filter(Boolean).join(' · ')
})
function latestEffect(match:(effect:Effect)=>boolean) {
  for(let i=chat.value.length-1;i>=0;i--){
    const effect=chat.value[i].effects?.find(match)
    if(effect) return effect
  }
}
const latestCardEffect=computed(()=>latestEffect(hasSuggestion))
const latestServiceEffect=computed(()=>latestEffect(effect=>effect.tool==='suggest_service' && Boolean(effect.result)))
const latestReviewEffect=computed(()=>latestEffect(effect=>effect.tool==='review_order' && Boolean(effect.result)))
const latestCheckoutEffect=computed(()=>latestEffect(effect=>effect.tool==='review_checkout' && Boolean(effect.result)))
function planOf(effect:Effect) {
  return effect.tool==='recommend_table' ? effect.result as Plan|undefined : undefined
}
function suggestionDishes(effect:Effect) {
  const candidates=planOf(effect)?.options || (effect.tool==='search_menu' && Array.isArray(effect.result) ? effect.result as Dish[] : [])
  return candidates.slice(0,3)
}
function hasSuggestion(effect:Effect) {
  return Boolean(planOf(effect)?.items?.length || suggestionDishes(effect).length)
}
function matchesContext(effect:Effect) {
  const context=effect.tool==='recommend_table' ? (effect.result as Plan)?.context : effect.context
  const visit=state.value?.visit
  if(!context || !visit) return false
  const tasteIds=[...visit.taste_ids].sort((a,b)=>a-b)
  const exclusions=[...visit.exclusions].sort((a,b)=>a.code.localeCompare(b.code))
  return context.cuisine===visit.preferred_cuisine && context.avoid_spicy===visit.avoid_spicy &&
    context.guest_count===visit.guest_count && context.budget_fen===visit.budget_fen && context.is_member===visit.is_member &&
    context.taste_ids.join(',')===tasteIds.join(',') &&
    context.exclusions.map(x=>x.code+':'+x.kind).join(',')===exclusions.map(x=>x.code+':'+x.kind).join(',')
}
function currentEffect(effect:Effect) {
  return effect===latestCardEffect.value && matchesContext(effect)
}
function togglePrevious(effect:Effect) {
  if(previousSuggestions.value.has(effect)) previousSuggestions.value.delete(effect)
  else previousSuggestions.value.add(effect)
}
function liveDish(dish:Dish) {
  return dishes.value.find(row=>row.id===dish.id) ?? {...dish,issue:'NOT_LISTED'}
}
function planTotal(plan:Plan) {
  return plan.estimated_bill?.payable_fen ?? plan.suggested_total_fen+plan.confirmed_total_fen
}
const prompts=[
  {title:'搭配一桌',hint:'一起照顾两种口味',text:'我们四个人，预算约 200 元，两位喜欢清淡，两位想吃香辣，帮我们搭配一桌'},
  {title:'找江西风味',hint:'看看赣菜怎么搭',text:'帮我搭配一桌赣菜风味'},
  {title:'看看饮品',hint:'查今天有哪些选择',text:'今天有哪些饮品？'},
]
function requestId(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')}
const renewable=computed(()=>state.value?.batches.find(b=>b.status==='RETURNED'))
const pendingItems=computed(()=>state.value?.batches.flatMap(b=>b.status==='CONFIRMED'
  ? b.items.filter(i=>['QUEUED','COOKING','READY'].includes(i.kitchen_state)) : []) || [])
const hasConfirmedOrder=computed(()=>state.value?.batches.some(batch=>batch.status==='CONFIRMED'))
const checkoutPending=computed(()=>state.value?.requests.some(request=>request.request_kind==='CHECKOUT' && request.status==='PENDING'))
function canNotifyCheckout(effect:Effect) {
  const review=effect.result as CheckoutResult
  return effect===latestCheckoutEffect.value && review.can_checkout && hasConfirmedOrder.value && !checkoutPending.value &&
    dishTotal.value===0 && review.bill.payable_fen===state.value?.bill.payable_fen
}
const quickPrompts=computed(()=>{
  if(!state.value || !chat.value.length) return []
  if(hasConfirmedOrder.value) return [
    {title:'上菜进度',text:'我们这桌的出菜进度怎么样？'},
    {title:'加点饮品',text:'给这桌推荐几款饮品'},
    {title:'看看账单',text:'帮我核对本桌账单'},
  ]
  if(dishTotal.value) return [
    {title:'核对餐单',text:'帮我核对餐单，准备下单'},
    {title:'补一道汤',text:'给当前餐单推荐一道汤'},
    {title:'推荐饮品',text:'给当前餐单推荐饮品'},
  ]
  return [{title:'搭配一桌',text:'按本餐偏好帮我搭配一桌'},{title:'看看饮品',text:'今天有哪些饮品？'}]
})

watch(panel,async(value)=>{
  await nextTick()
  if(value && !drawer.value?.open) drawer.value?.showModal()
  if(!value && drawer.value?.open) drawer.value?.close()
})
function openPanel(value:Panel) {
  if(!state.value && value!=='member') return
  if(value==='settings' && state.value) setForm(state.value)
  panel.value=value
}
function closePanel(){ panel.value=null }

function guestApi<T>(path:string,method='GET',body?:unknown) {
  return api<T>('/guest'+path,{token:token.value,method,body})
}
function setForm(value:VisitState) {
  form.value={people:value.visit.guest_count,budget:value.visit.budget_fen===null ? 0 : value.visit.budget_fen/100,
    context:value.visit.dining_context || '朋友聚餐',tastes:[...value.visit.taste_ids],lessSpicy:value.visit.avoid_spicy,flags:value.visit.exclusions.filter(x=>x.kind==='ALLERGY').map(x=>x.code),avoids:value.visit.exclusions.filter(x=>x.kind==='AVOID').map(x=>x.code)}
}
async function refresh(initial=false) {
  const currentToken=token.value
  const version=++refreshVersion
  const [latest,menu]=await Promise.all([
    guestApi<VisitState>('/state'),
    guestApi<{dishes:Dish[];tastes:Taste[];taste_groups?:TasteGroup[];flags:Flag[]}>('/menu'),
  ])
  if(token.value!==currentToken || version!==refreshVersion) return
  if(initial||!state.value) setForm(latest)
  state.value=latest
  dishes.value=menu.dishes
  tastes.value=menu.tastes
  menuTasteGroups.value=menu.taste_groups || []
  flags.value=menu.flags
}
function leave() {
  const previousToken=token.value
  activeStream?.abort()
  ++refreshVersion
  token.value=''
  state.value=null
  dishes.value=[]
  tastes.value=[]
  menuTasteGroups.value=[]
  flags.value=[]
  phone.value=''
  message.value=''
  chat.value=[]
  streamText.value=''
  joinRequest.value=''
  lastMessage.value=null
  lastSubmit.value=null
  previousSuggestions.value.clear()
  sentServices.value.clear()
  followsLatest.value=true
  evidence.value=null
  draftNeedsReview.value=false
  form.value={people:4,budget:0,context:'',tastes:[],lessSpicy:false,flags:[],avoids:[]}
  closePanel()
  if(previousToken && localStorage.getItem('restaurantGuest')===previousToken) localStorage.removeItem('restaurantGuest')
}
function clearClosedMeal() {
  leave()
  guestClosed.value=true
  notice.value='本餐已结束，对话与本餐偏好已清除。'
}
function visitEnded(error:unknown){
  return error instanceof ApiError && ['VISIT_REQUIRED','VISIT_CLOSED'].includes(error.code)
}
async function work(fn:()=>Promise<void>) {
  if(busy.value) return
  busy.value=true
  notice.value=''
  try { await fn() } catch(e) {
    notice.value=errorText(e)
    if(visitEnded(e)) clearClosedMeal()
    else if (state.value && e instanceof ApiError && e.status===409) await refresh().catch(()=>{})
  } finally { busy.value=false }
}
async function join() {
  if(state.value || busy.value) return
  guestClosed.value=false
  await work(async()=>{
    if(!token.value){
      if(!joinRequest.value) joinRequest.value=requestId()
      const r=await api<{token:string}>('/guest/join',{method:'POST',body:{
        ...(requestedTable?{table_code:requestedTable}:{}),...(invite?{invite}:{}),request_id:joinRequest.value,
      }})
      token.value=r.token
      localStorage.setItem('restaurantGuest',r.token)
    }
    await refresh(true)
    await autoLinkMember()
  })
}
async function startOrdering(){
  await join()
  if(state.value){closePanel();void nextTick(()=>composer.value?.focus())}
}
async function bindPhone(){
  await work(async()=>{
    await guestApi('/phone','POST',{phone:phone.value.trim()})
    phone.value=''
    await refresh()
    closePanel()
    notice.value='手机号已绑定本餐。'
  })
}
async function saveSettings() {
  let needsPlan=false
  await work(async()=>{
    const previous=latestCardEffect.value
    state.value=await guestApi<VisitState>('/settings','PUT',{
      guest_count:Number(form.value.people),budget_fen:form.value.budget ? Math.round(form.value.budget*100) : null,
      dining_context:form.value.context,taste_ids:form.value.tastes,avoid_spicy:form.value.lessSpicy,
      exclusions:[...form.value.flags.map(code=>({code,kind:'ALLERGY'})),...form.value.avoids.filter(code=>!form.value.flags.includes(code)).map(code=>({code,kind:'AVOID'}))],
    })
    await refresh()
    closePanel()
    notice.value=state.value?.batches.some(b=>b.status==='CONFIRMED') && (form.value.flags.length||form.value.avoids.length)
      ? '已更新本餐条件，请和店员核对已确认菜品。' : '已更新本餐条件'
    needsPlan=Boolean(previous && !matchesContext(previous))
  })
  if(needsPlan) await ask('按刚更新的本餐偏好重新推荐')
}
function itemsFromDraft() { return state.value?.draft.items.map(x=>({dish_id:x.dish_id,quantity:x.quantity})) || [] }
async function saveDraft(items:ItemSelection[], version=state.value?.draft.draft_version, id=state.value?.draft.id) {
  if(!state.value) return
  const result=await guestApi<VisitState['draft']>('/draft','PUT',{draft_id:id ?? null,draft_version:version ?? 0,items})
  state.value={...state.value,draft:result}
  draftNeedsReview.value=false
  await refresh()
}
async function changeDish(dishId:number,delta:number) {
  await work(async()=>{
    const old=itemsFromDraft()
    const qty=(old.find(i=>i.dish_id===dishId)?.quantity || 0)+delta
    const next=old.filter(i=>i.dish_id!==dishId)
    if(qty>0) next.push({dish_id:dishId,quantity:qty})
    await saveDraft(next)
    notice.value=delta>0 ? (dishes.value.find(d=>d.id===dishId)?.name || '菜品')+'已加入餐单' : '餐单已更新'
  })
}
function reviewMatches(review:DraftResult) {
  return review.draft_id===state.value?.draft.id && review.draft_version===state.value?.draft.draft_version
}
const draftCanSubmit=computed(()=>Boolean(state.value?.draft.items.length &&
  !state.value.draft.items.some(item=>item.allergy_matches?.length) && !draftNeedsReview.value))
async function submitOrder(review?:DraftResult) {
  if(!draftCanSubmit.value || (review && !reviewMatches(review))) return
  await work(async()=>{
    if(!state.value?.draft.id) return
    const d=state.value.draft
    if(!d.id) return
    const last=lastSubmit.value
    if(!last||last.id!==d.id||last.version!==d.draft_version) lastSubmit.value={id:d.id,version:d.draft_version,request:requestId()}
    try {
      const result=await guestApi<{status:string}>('/orders','POST',{draft_id:d.id,draft_version:d.draft_version,request_id:lastSubmit.value!.request})
      if(result.status==='RETURNED'){
        await refresh()
        openPanel('progress')
        notice.value='订单已退回，请核对出菜进度里的变动。'
        return
      }
    } catch(error) {
      if(error instanceof ApiError && ['PRICE_CHANGED','OUT_OF_STOCK','STOCK_CHANGED','NOT_LISTED'].includes(error.code))
        draftNeedsReview.value=true
      throw error
    }
    closePanel()
    await refresh()
    notice.value='订单已送厨房，可以继续加菜或问出菜进度。'
  })
}
async function refreshDraftQuote() {
  await work(async()=>{
    await refresh()
    const live=new Map(dishes.value.map(d=>[d.id,d]))
    const available=itemsFromDraft().filter(i=>{
      const d=live.get(i.dish_id)
      return d && !d.issue && d.available_qty>=i.quantity
    })
    const remaining=new Set(available.map(item=>item.dish_id))
    const removed=state.value?.draft.items.filter(item=>!remaining.has(item.dish_id)).map(item=>item.name) || []
    await saveDraft(available)
    notice.value=removed.length ? '已移除暂不可点的'+removed.join('、')+'，请核对餐单后确认。' : '已更新草稿和价格，请核对后确认。'
  })
}
async function getPlan(redo=false) {
  await work(async()=>{
    await showPlan(redo)
    closePanel()
  })
}
async function showPlan(redo=false) {
  const body=redo&&renewable.value ? {returned_batch_id:renewable.value.id} : {}
  const suggestion=await guestApi<Plan>('/recommendations','POST',body)
  chat.value.push({role:'assistant',text:suggestion.message,effects:[{tool:'recommend_table',result:suggestion}]})
  void followChat()
}
function canAdopt(value:Plan){
  return value.adoptable && value.draft_id===state.value?.draft.id && value.draft_version===state.value?.draft.draft_version
    && value.items.every(item=>dishes.value.some(d=>d.id===item.dish_id && !d.issue && d.available_qty>=item.quantity && d.price_fen===item.price_fen))
}
async function adopt(suggestion:Plan) {
  if(!canAdopt(suggestion)) return
  await work(async()=>{
    await saveDraft(suggestion.items.map(i=>({dish_id:i.dish_id,quantity:i.quantity})),suggestion.draft_version,suggestion.draft_id)
    notice.value='整桌搭配已加入本桌餐单'
    openPanel('cart')
  })
}
async function restore(batch:VisitState['batches'][number]) {
  await work(async()=>{
    const allowed=new Map(dishes.value.filter(d=>!d.issue).map(d=>[d.id,d.available_qty]))
    const old=batch.items.filter(i=>(allowed.get(i.dish_id)||0)>=i.quantity)
    await saveDraft(old.map(i=>({dish_id:i.dish_id,quantity:i.quantity})))
    openPanel('cart')
    notice.value='可售菜已放回草稿，可以继续替换'
  })
}
async function findEvidence(id:number,orderItem?:number) {
  await work(async()=>{
    evidence.value=await guestApi<Evidence>('/dishes/'+id+'/evidence'+(orderItem?'?order_item_id='+orderItem:''))
    openPanel('evidence')
  })
}
function pendingService(proposal:ServiceProposal) {
  return state.value?.requests.find(request=>request.status==='PENDING' && request.request_kind===proposal.request_kind &&
    (request.order_item_id ?? null)===(proposal.order_item_id ?? null))
}
async function createService(kind:string,item?:number,effect?:Effect) {
  await work(async()=>{
    if (kind==='REMIND_DISH' && !item) { openPanel('progress');notice.value='请选择要催的菜';return }
    await guestApi('/services','POST',{request_kind:kind,order_item_id:item??null})
    if(effect) sentServices.value.add(effect)
    await refresh()
    notice.value=kind==='CHECKOUT' ? '已通知前台来结账，请等候。' : '已发送给前厅'
  })
}
function confirmSuggestedService(effect:Effect) {
  const service=effect.result as ServiceProposal
  return createService(service.request_kind,service.order_item_id,effect)
}
async function loadHistory(){
  const records=await guestApi<{text:string;reply:AgentReply}[]>('/assistant')
  chat.value=records.flatMap(({text,reply})=>[...(text?[{role:'guest' as const,text}]:[]),
    {role:'assistant' as const,text:reply.text,effects:reply.effects || []}])
  previousSuggestions.value.clear()
  sentServices.value.clear()
}
function trackScroll(){
  const pane=dialogue.value
  if(pane) followsLatest.value=pane.scrollHeight-pane.clientHeight-pane.scrollTop<120
}
async function followChat(force=false){
  await nextTick()
  if(force) followsLatest.value=true
  if(followsLatest.value) chatEnd.value?.scrollIntoView({block:'nearest'})
}
async function ask(suggested?:string) {
  const text=(suggested ?? message.value).trim()
  if(!text||busy.value) return
  if(!state.value) {
    message.value=text
    await join()
    if(!state.value) return
  }
  const old=lastMessage.value
  const request=old?.text===text?old:{text,id:requestId()}
  lastMessage.value=request
  await work(async()=>{
    if(!old||old.id!==request.id) chat.value.push({role:'guest',text})
    message.value=''
    streamText.value=''
    void followChat(true)
    const controller=new AbortController()
    const streamToken=token.value
    activeStream=controller
    try{
      const response=await fetch('/api/v1/guest/assistant/stream',{method:'POST',
        headers:{'Content-Type':'application/json',Authorization:'Bearer '+streamToken},
        body:JSON.stringify({text,request_id:request.id}),signal:controller.signal})
      if(!response.ok){
        const result=await response.json().catch(()=>({}))
        throw new ApiError(result.code || 'REQUEST_FAILED',result.message || '对话暂未连接，请重试',response.status,result)
      }
      if(!response.body) throw new Error('对话暂未连接，请重试')
      const reader=response.body.getReader()
      const decoder=new TextDecoder()
      let buffer=''
      let reply:AgentReply|undefined
      for(;;){
        const {done,value}=await reader.read()
        if(done) break
        buffer+=decoder.decode(value,{stream:true})
        const records=buffer.split('\n\n')
        buffer=records.pop() ?? ''
        for(const record of records){
          if(!record.startsWith('event:') || !record.includes('data: ')) continue
          const event=record.split('\n')[0]?.slice(7)
          const content=JSON.parse(record.slice(record.indexOf('data: ')+6))
          if(event==='delta'){streamText.value+=content;void followChat()}
          if(event==='reset') streamText.value=''
          if(event==='error') throw new ApiError(content.code || 'REQUEST_FAILED',content.message || '对话暂未连接，请重试',409,content)
          if(event==='result') reply=content as AgentReply
        }
      }
      if(!reply) throw new Error('对话已断开，请重试')
      if(token.value!==streamToken) return
      chat.value.push({role:'assistant',text:reply.text,effects:reply.effects || []})
      lastMessage.value=null
      await refresh()
      if(state.value && panel.value!=='settings') setForm(state.value)
    } catch(error) {
      if(controller.signal.aborted || token.value!==streamToken) return
      if(lastMessage.value?.id===request.id && !visitEnded(error)) message.value=text
      throw error
    } finally {
      if(activeStream===controller) activeStream=null
      streamText.value=''
      void followChat()
    }
  })
}
async function attachMember(value:string) {
  if(state.value){
    await api('/guest/member',{token:token.value,method:'POST',headers:{'x-member-token':'Bearer '+value}})
    await refresh()
  }
}
async function autoLinkMember(){
  if(!profileToken.value || !state.value || state.value.visit.is_member) return
  const value=profileToken.value
  try{
    const latest=await api<Profile>('/member/profile',{token:value})
    await attachMember(value)
    profile.value=latest
  }catch(error){
    if(visitEnded(error)){
      throw error
    }else if(error instanceof ApiError && error.status===401){
      if(profileToken.value===value) profileToken.value=''
      if(localStorage.getItem('restaurantMember')===value) localStorage.removeItem('restaurantMember')
    }else{
      notice.value=errorText(error)
    }
  }
}
async function connectMember(value:string) {
  await work(async()=>{
    const latest=await api<Profile>('/member/profile',{token:value})
    await attachMember(value)
    profileToken.value=value
    localStorage.setItem('restaurantMember',value)
    profile.value=latest
    if(state.value?.bill) notice.value='本桌已享'+discountName[state.value.bill.discount_kind]+' '+discountRate(state.value.bill)
  })
}
async function loadMember() {
  openPanel('member')
  if(profileToken.value && !profile.value) await connectMember(profileToken.value)
}
async function savePreference() {
  await work(async()=>{
    await api('/member/preferences',{method:'PUT',token:profileToken.value,body:{taste_ids:state.value?.visit.taste_ids || []}})
    profile.value=await api<Profile>('/member/profile',{token:profileToken.value})
    notice.value='会员口味已保存'
  })
}
function useMemberPreference(){
  if(!state.value || !profile.value) return
  setForm(state.value)
  form.value.tastes=[...profile.value.taste_ids]
  form.value.lessSpicy=false
  void saveSettings()
}
async function deletePreference() {
  await work(async()=>{
    await api('/member/preferences',{method:'DELETE',token:profileToken.value})
    profile.value=await api<Profile>('/member/profile',{token:profileToken.value})
    notice.value='已删除会员口味'
  })
}
async function prefill(){
  if(message.value.trim()) return
  const prompt=route.query.prompt
  if(typeof prompt==='string') {
    message.value=prompt.slice(0,500)
    return
  }
  const id=Number(route.query.dish)
  if(!Number.isSafeInteger(id) || id<=0) return
  const menu=dishes.value.length ? dishes.value : (await api<{dishes:Dish[]}>('/catalog')).dishes
  const dish=menu.find(d=>d.id===id)
  if(dish && !message.value.trim()) message.value='想了解'+dish.name+'的口味、价格和余量'
}
function submitOnEnter(event:KeyboardEvent) {
  if(event.shiftKey || event.isComposing) return
  event.preventDefault()
  void ask()
}
onMounted(async()=>{
  if(token.value) {
    await work(async()=>{
      await refresh(true)
      if(requestedTable && state.value?.visit.table_code!==requestedTable) {
        token.value=''
        state.value=null
        dishes.value=[]
        return
      }
      await autoLinkMember()
      await loadHistory()
      void followChat(true)
    })
  }
  if(invite && !state.value) await join()
  if(route.query.panel==='cart' && state.value) openPanel('cart')
  if(route.query.member) void loadMember()
  void prefill().catch(()=>{})
  timer=setInterval(()=>{
    if(token.value&&!busy.value) refresh().catch(e=>{
      if(visitEnded(e)) clearClosedMeal()
    })
  },5000)
})
onUnmounted(()=>{
  clearInterval(timer)
  activeStream?.abort()
})
</script>

<template>
  <div class="order-workspace">
    <aside class="order-rail" aria-label="点餐工作区导航">
      <RouterLink to="/" class="workspace-brand" aria-label="返回一桌好菜首页">
        <span class="workspace-mark" aria-hidden="true">桌</span><span>一桌好菜</span>
      </RouterLink>
      <div class="rail-table">
        <div v-if="state"><span>当前餐桌</span><strong>{{ state.visit.display_name }}<small>{{ state.visit.guest_count }} 人</small></strong></div>
        <button v-else class="rail-join" :disabled="busy" @click="startOrdering"><span aria-hidden="true">＋</span> 开始点餐</button>
      </div>
      <nav class="rail-links" aria-label="餐桌操作">
        <button type="button" class="rail-active" @click="composer?.focus()"><span aria-hidden="true">⌘</span> 点餐助手</button>
        <RouterLink :to="menuTarget"><span aria-hidden="true">≡</span> 查看菜单</RouterLink>
        <button v-if="state" @click="openPanel('progress')"><span aria-hidden="true">◷</span> 出菜进度</button>
        <button v-if="state" @click="openPanel('settings')"><span aria-hidden="true">☷</span> 本餐偏好</button>
      </nav>
      <div class="rail-bottom">
        <span v-if="state?.bill" class="rail-rate">{{ discountName[state.bill.discount_kind] }} · {{ discountRate(state.bill) }}</span>
        <button @click="loadMember">{{ state?.visit.is_member ? '会员服务' : '会员登录' }}</button>
        <button v-if="state && !state.visit.is_member && !state.visit.phone_bound" @click="openPanel('phone')">绑定本餐手机号</button>
        <button v-if="state" @click="leave">退出本餐</button>
      </div>
    </aside>

    <main class="conversation-shell">
      <header class="conversation-head">
        <div class="conversation-title">
          <RouterLink to="/" class="mobile-brand" aria-label="返回首页"><span class="workspace-mark" aria-hidden="true">桌</span></RouterLink>
          <div><b>桌边点餐</b><small>{{ state ? state.visit.display_name+' · '+state.visit.guest_count+' 人' : '直接点餐' }}</small></div>
        </div>
        <div class="conversation-actions">
          <RouterLink :to="menuTarget" class="workspace-link mobile-menu">菜单</RouterLink>
          <button v-if="state" class="workspace-link compact-action" @click="openPanel('progress')">进度</button>
          <button v-if="state" class="workspace-link compact-action" @click="openPanel('settings')">偏好</button>
          <button v-if="state" class="workspace-button bill-entry" @click="openPanel('cart')">餐单 <span>{{ dishTotal || money(estimated) }}</span></button>
          <button v-else class="workspace-button" :disabled="busy" @click="startOrdering">{{ busy ? '正在分配餐桌…' : '开始点餐' }}</button>
        </div>
      </header>

      <section ref="dialogue" class="dialogue-scroll" aria-label="点餐对话" @scroll.passive="trackScroll">
        <div v-if="state && !chat.length && !state.visit.is_member && !state.visit.phone_bound" class="meal-binding">
          <span>本餐手机号可稍后绑定</span><button class="workspace-link" @click="openPanel('phone')">绑定手机号</button>
        </div>
        <div v-if="!chat.length" class="workspace-welcome">
          <span class="welcome-emblem" aria-hidden="true">桌</span>
          <h1>今天，想吃点什么？</h1>
          <p>告诉我你们几位、想吃什么。我也可以帮你加菜、催菜和核对账单。</p>
          <div class="workspace-starters">
            <button v-for="prompt in prompts" :key="prompt.title" @click="ask(prompt.text)" :disabled="busy">
              <b>{{ prompt.title }}</b><small>{{ prompt.hint }}</small><span aria-hidden="true">↗</span>
            </button>
          </div>
          <div class="welcome-perks">
            <template v-if="state?.bill"><strong>{{ discountName[state.bill.discount_kind] }} {{ discountRate(state.bill) }}</strong></template>
            <template v-else><span>会员 8.8 折</span><span>周二会员 7.9 折</span><span>周二顾客 9 折</span></template>
          </div>
          <div class="welcome-actions row wrap">
            <button v-if="!state?.visit.is_member" class="workspace-link" @click="loadMember">会员登录</button>
            <button v-if="profile?.taste_ids.length && state?.visit.is_member" class="workspace-link" @click="useMemberPreference">沿用上次口味</button>
            <RouterLink v-if="!state && requestedTable && (guestClosed || notice)" to="/order" class="workspace-link">开始新一餐</RouterLink>
          </div>
        </div>
        <div v-else class="dialogue-history" aria-live="polite">
          <article v-for="(line,index) in chat" :key="index" :class="['dialogue-turn',line.role]">
            <div v-if="line.role==='assistant'" class="turn-label"><span class="mini-mark" aria-hidden="true">桌</span>点餐助手</div>
            <p v-if="line.text" class="turn-text">{{ line.text }}</p>
            <template v-for="(effect,e) in line.effects" :key="e">
              <template v-if="hasSuggestion(effect)">
                <button v-if="!currentEffect(effect)" type="button" class="suggestion-recall" :aria-expanded="previousSuggestions.has(effect)" @click="togglePrevious(effect)">
                  {{ previousSuggestions.has(effect) ? '收起这轮菜品' : '查看这轮菜品' }}
                  <small v-if="suggestionDishes(effect).length">{{ suggestionDishes(effect).map(dish=>dish.name).join(' · ') }}</small>
                </button>
                <section v-if="currentEffect(effect) || previousSuggestions.has(effect)" class="order-suggestions" :aria-label="effect.tool==='recommend_table' ? '搭配建议' : '菜单查询'">
                  <div class="suggestion-head row between wrap">
                    <div>
                      <b>{{ effect.tool==='search_menu' ? '查询结果' : planOf(effect)?.items.length ? '整桌搭配' : '候选菜品' }}</b>
                      <strong v-if="planOf(effect)?.items.length">{{ money(planTotal(planOf(effect)!)) }}</strong>
                      <small v-if="planOf(effect)?.items.length">{{ currentEffect(effect) ? '预计应付' : '当时估算' }}</small>
                    </div>
                    <button v-if="planOf(effect)?.items.length && currentEffect(effect) && canAdopt(planOf(effect)!)" class="workspace-button" :disabled="busy" @click="adopt(planOf(effect)!)">采用搭配</button>
                  </div>
                  <div v-if="planOf(effect)?.items.length" class="order-plan-tags">
                    <span v-for="item in planOf(effect)?.items" :key="item.dish_id">{{ item.name }} × {{ item.quantity }}</span>
                  </div>
                  <div v-if="currentEffect(effect) && planOf(effect)?.items.length && planOf(effect)?.adoptable && !canAdopt(planOf(effect)!)" class="row wrap">
                    <span class="meta">本桌餐单或供餐情况已更新。</span>
                    <button class="workspace-link" :disabled="busy" @click="ask('按本餐最新情况重新搭配')">重新搭配</button>
                  </div>
                  <p v-if="planOf(effect)?.over_budget_fen" class="order-warning">此搭配预计超出预算 {{ money(planOf(effect)?.over_budget_fen || 0) }}</p>
                  <div v-if="planOf(effect)?.taste_coverage?.requested.length" class="taste-coverage">
                    <span v-if="planOf(effect)?.taste_coverage?.picked.length">搭配覆盖 {{ planOf(effect)?.taste_coverage?.picked.join(' · ') }}</span>
                    <span v-if="planOf(effect)?.taste_coverage?.missing.length">待补 {{ planOf(effect)?.taste_coverage?.missing.join(' · ') }}</span>
                  </div>
                  <div v-if="suggestionDishes(effect).length" class="workspace-dishes" role="region" :aria-label="effect.tool==='recommend_table' ? '推荐菜品' : '查询菜品'">
                    <DishCard v-for="(dish,pos) in suggestionDishes(effect)" :key="dish.id" :dish="liveDish(dish)"
                      :position="currentEffect(effect) ? pos+1 : undefined" :taste-groups="cardTasteGroups" compact-tastes recommended :disabled="busy"
                      @add="changeDish(dish.id,1)" @evidence="findEvidence(dish.id)" />
                  </div>
                </section>
              </template>
              <details v-if="effect.tool==='search_evidence' && effect.result" class="workspace-evidence">
                <summary>{{ (effect.result as Evidence).dish.name }} · 资料出处</summary>
                <p v-if="!(effect.result as Evidence).evidence.length">当前没有对应的公开资料。</p>
                <div v-for="record in (effect.result as Evidence).evidence" :key="record.id">
                  <a v-if="record.source_url" :href="record.source_url" target="_blank" rel="noopener noreferrer">{{ record.title }}</a>
                  <b v-else>{{ record.title }}</b><p>{{ record.summary }}<span v-if="record.evidence_ref"> · {{ record.evidence_ref }}</span></p>
                </div>
              </details>
              <section v-if="['edit_draft','apply_plan','review_order'].includes(effect.tool) && effect.result" class="assistant-result" aria-label="餐单结果">
                <div class="row between wrap">
                  <b>{{ effect.tool==='review_order' ? '订单核对' : '餐单已更新' }}</b>
                  <strong v-if="(effect.result as DraftResult).estimated_bill">{{ money((effect.result as DraftResult).estimated_bill!.payable_fen) }}</strong>
                </div>
                <div v-if="(effect.result as DraftResult).items?.length" class="order-plan-tags">
                  <span v-for="item in (effect.result as DraftResult).items" :key="item.dish_id">{{ item.name }} × {{ item.quantity }}</span>
                </div>
                <p v-else class="meta">餐单还没有待下单的菜。</p>
                <p v-if="(effect.result as DraftResult).over_budget_fen" class="order-warning">预计超出预算 {{ money((effect.result as DraftResult).over_budget_fen || 0) }}</p>
                <p v-for="(conflict,index) in (effect.result as DraftResult).conflicts" :key="index" class="order-warning">
                  {{ (effect.result as DraftResult).items.find(item=>item.dish_id===conflict.dish_id)?.name }} · {{ conflict.detail }}
                </p>
                <div class="row wrap">
                  <button v-if="effect===latestReviewEffect && (effect.result as DraftResult).can_submit && reviewMatches(effect.result as DraftResult) && draftCanSubmit" class="workspace-button" :disabled="busy" @click="submitOrder(effect.result as DraftResult)">确认下单</button>
                  <button v-if="effect===latestReviewEffect && (effect.result as DraftResult).conflicts?.length && reviewMatches(effect.result as DraftResult)" class="workspace-button pale" :disabled="busy" @click="refreshDraftQuote">更新可售菜与价格</button>
                  <button class="workspace-button pale" @click="openPanel('cart')">查看当前餐单</button>
                </div>
              </section>
              <section v-if="effect.tool==='review_checkout' && effect.result" class="assistant-result" aria-label="账单结果">
                <div class="row between wrap">
                  <b>已下单金额</b>
                  <strong>{{ money((effect.result as CheckoutResult).bill.payable_fen) }}</strong>
                </div>
                <p class="meta">{{ discountName[(effect.result as CheckoutResult).bill.discount_kind] }} · {{ discountRate((effect.result as CheckoutResult).bill) }}</p>
                <p v-if="(effect.result as CheckoutResult).draft_item_count" class="order-warning">仍有待下单菜品，请检查当前餐单。</p>
                <p v-if="(effect.result as CheckoutResult).pending_items && !checkoutPending" class="meta">本次核单时有 {{ (effect.result as CheckoutResult).pending_items }} 道待送达。</p>
                <p v-if="checkoutPending" class="meta">已通知前台来结账，请等候。</p>
                <div class="row wrap">
                  <button class="workspace-button pale" @click="openPanel('cart')">查看当前餐单</button>
                  <button v-if="canNotifyCheckout(effect)" class="workspace-button" :disabled="busy" @click="createService('CHECKOUT',undefined,effect)">通知前台结账</button>
                </div>
              </section>
              <section v-if="effect.tool==='meal_status' && effect.result" class="assistant-result" aria-label="出菜结果">
                <b>出菜进度</b>
                <div class="order-plan-tags">
                  <template v-for="batch in (effect.result as MealProgress).batches" :key="batch.id">
                    <span v-for="item in batch.items" :key="item.id">{{ item.name }} · {{ labels[item.kitchen_state] }}</span>
                  </template>
                  <span v-for="request in (effect.result as MealProgress).requests" :key="'service-'+request.id">{{ labels[request.request_kind] }} · {{ labels[request.status] }}</span>
                </div>
                <button class="workspace-button pale" @click="openPanel('progress')">看实时进度</button>
              </section>
              <section v-if="effect.tool==='suggest_service' && effect.result" class="assistant-result" aria-label="桌边服务">
                <b>{{ labels[(effect.result as ServiceProposal).request_kind] }}</b>
                <p v-if="sentServices.has(effect) || pendingService(effect.result as ServiceProposal)" class="meta">已发送给前台 · {{ pendingService(effect.result as ServiceProposal) ? '待处理' : '请查看服务进度' }}</p>
                <p v-else-if="(effect.result as ServiceProposal).evidence" class="meta">{{ (effect.result as ServiceProposal).evidence?.summary }}</p>
                <button v-if="effect===latestServiceEffect && !sentServices.has(effect) && !pendingService(effect.result as ServiceProposal)" class="workspace-button" :disabled="busy" @click="confirmSuggestedService(effect)">确认{{ labels[(effect.result as ServiceProposal).request_kind] }}</button>
                <button v-else class="workspace-button pale" @click="openPanel('progress')">查看服务进度</button>
              </section>
            </template>
          </article>
          <article v-if="busy && lastMessage" class="dialogue-turn assistant">
            <div class="turn-label"><span class="mini-mark" aria-hidden="true">桌</span>点餐助手</div>
            <p class="turn-text">{{ streamText || '正在为本桌查询…' }}</p>
          </article>
          <div ref="chatEnd"></div>
        </div>
      </section>

      <div class="workspace-composer">
        <div v-if="quickPrompts.length || !followsLatest" class="composer-shortcuts">
          <button v-for="prompt in quickPrompts" :key="prompt.title" type="button" :disabled="busy" @click="ask(prompt.text)">{{ prompt.title }}</button>
          <button v-if="!followsLatest" type="button" class="jump-latest" @click="followChat(true)">↓ 跳到最新</button>
        </div>
        <button v-if="preferencesText" type="button" class="current-preferences" @click="openPanel('settings')" :disabled="busy">
          <span>当前推荐偏好</span><b>{{ preferencesText }}</b>
        </button>
        <p v-if="notice && !panel" class="workspace-status" role="status">{{ notice }}</p>
        <form @submit.prevent="ask()" class="composer-inner">
          <textarea ref="composer" v-model="message" rows="2" maxlength="500" aria-label="输入问题"
            placeholder="想吃什么、再加一道、帮我核对餐单…" @keydown.enter="submitOnEnter"></textarea>
          <div class="composer-actions">
            <button v-if="state" class="composer-attach" type="button" @click="openPanel('settings')">本餐偏好</button>
            <RouterLink v-else :to="menuTarget" class="composer-attach">先浏览菜单</RouterLink>
            <button type="submit" class="send-meal" aria-label="发送" :disabled="busy || !message.trim()"><span aria-hidden="true">↑</span></button>
          </div>
        </form>
      </div>
    </main>
  </div>

  <dialog ref="drawer" class="workspace-drawer" aria-labelledby="workspace-panel-title" @close="panel=null" @click.self="closePanel">
    <div v-if="panel" class="drawer-content">
      <div class="drawer-head row between"><h2 id="workspace-panel-title">{{ panelLabels[panel] }}</h2><button class="workspace-icon" aria-label="关闭" @click="closePanel">×</button></div>
      <p v-if="notice" class="workspace-status" role="status">{{ notice }}</p>
      <form v-if="panel==='phone'" class="stack" @submit.prevent="bindPhone">
        <p class="meta">手机号和对话仅用于本餐，收款关台后清除。</p>
        <label>手机号<input v-model.trim="phone" required type="tel" autocomplete="tel-national" pattern="1[3-9][0-9]{9}" maxlength="11" placeholder="输入 11 位手机号"></label>
        <button class="workspace-button" type="submit" :disabled="busy">绑定手机号</button>
      </form>

      <section v-else-if="panel==='cart' && state" class="stack">
        <p v-if="!state.draft.items.length" class="meta">选中的菜会出现在这里。</p>
        <article v-for="item in state.draft.items" :key="item.dish_id" class="workspace-order-line">
          <div class="row between"><b>{{ item.name }}</b><strong>{{ money(item.price_fen*item.quantity) }}</strong></div>
          <p v-if="item.allergy_matches?.length" class="order-warning">过敏原冲突 · 涉及 {{ item.allergy_matches.join('、') }}，请移除这道菜</p>
          <p v-else-if="item.diet_matches?.length" class="order-warning">本桌忌口 · 含 {{ item.diet_matches.join('、') }}</p>
          <div class="row cart-amount">
            <button class="workspace-icon" aria-label="减一份" :disabled="busy" @click="changeDish(item.dish_id,-1)">−</button>
            <span>{{ item.quantity }} 份</span>
            <button class="workspace-icon" aria-label="加一份" :disabled="busy || !!item.allergy_matches?.length" @click="changeDish(item.dish_id,1)">＋</button>
          </div>
        </article>
        <div class="bill-summary">
          <template v-if="state.estimated_bill">
            <div class="row between meta"><span>菜品原价</span><span>{{ money(state.estimated_bill.subtotal_fen) }}</span></div>
            <div class="row between bill-discount"><span>{{ discountName[state.estimated_bill.discount_kind] }} · {{ discountRate(state.estimated_bill) }}</span><span v-if="state.estimated_bill.discount_fen">−{{ money(state.estimated_bill.discount_fen) }}</span></div>
          </template>
          <div class="row between"><span>预计应付</span><strong>{{ money(estimated) }}</strong></div>
          <div class="row between meta"><span>已下单应付金额</span><span>{{ money(state.bill?.payable_fen ?? state.confirmed_total_fen) }}</span></div>
          <div v-if="state.visit.budget_fen!==null" class="row between meta"><span>参考预算</span><span>{{ money(state.visit.budget_fen) }}</span></div>
          <p v-if="budgetOver" class="order-warning">预计超出预算 {{ money(budgetOver) }}</p>
        </div>
        <button v-if="draftNeedsReview" class="workspace-button pale" :disabled="busy" @click="refreshDraftQuote">更新可售菜与价格</button>
        <button class="workspace-button" :disabled="busy || !draftCanSubmit" @click="submitOrder()">确认下单</button>
        <button class="workspace-button pale" @click="openPanel('progress')">查看已点菜品</button>
        <div v-if="!state.visit.is_member" class="row wrap bill-account-actions">
          <button v-if="!state.visit.phone_bound" class="workspace-link" @click="openPanel('phone')">绑定本餐手机号</button>
          <button class="workspace-link" @click="loadMember">登录享会员价</button>
        </div>
      </section>

      <section v-else-if="panel==='progress' && state" class="stack">
        <p v-if="!state.batches.length && !state.requests.length" class="meta">确认下单后，菜品和服务进度会显示在这里。</p>
        <div v-for="batch in state.batches" :key="batch.id" class="workspace-order-line stack">
          <div class="row between"><b>批次 {{ batch.id }}</b><span class="badge quiet">{{ labels[batch.status] }}</span></div>
          <div v-for="item in batch.items" :key="item.id" class="progress-item">
            <div class="row between"><b>{{ item.name }} × {{ item.quantity }}</b><span>{{ money(item.price_fen*item.quantity) }}</span></div>
            <div v-if="batch.status==='CONFIRMED'" class="row between">
              <small>{{ labels[item.kitchen_state] }}</small>
              <div class="row"><button class="link" @click="findEvidence(item.dish_id,item.id)">批次来源</button>
              <button v-if="pendingItems.some(x=>x.id===item.id)" class="link" @click="createService('REMIND_DISH',item.id)">催菜</button></div>
            </div>
            <p v-if="item.resolution_reason" class="meta">{{ item.resolution_reason }}</p>
          </div>
          <p v-for="(change,index) in batch.changes" :key="change.dish_id ?? index" class="order-warning">{{ change.detail }}</p>
          <div v-if="batch.status==='RETURNED'" class="row wrap"><button class="workspace-button pale" @click="restore(batch)">保留可用菜</button><button v-if="renewable?.id===batch.id" class="workspace-button" @click="getPlan(true)">重新搭配</button></div>
        </div>
        <div v-for="request in state.requests" :key="request.id" class="row between"><span>{{ labels[request.request_kind] }} {{ request.dish_name || '' }}</span><span class="badge quiet">{{ labels[request.status] }}</span></div>
        <div class="row wrap"><button v-for="service in ['WATER','CHILD_CHAIR','SERVING_CHOPSTICKS']" :key="service" class="workspace-button pale" :disabled="busy" @click="createService(service)">{{ labels[service] }}</button></div>
      </section>

      <form v-else-if="panel==='settings'" class="stack" @submit.prevent="saveSettings">
        <div class="preference-grid">
          <label>人数<input type="number" v-model="form.people" min="1" max="20" required></label>
          <label>参考预算（元）<input type="number" v-model="form.budget" min="0" step="0.01"></label>
        </div>
        <label>聚餐场景<input v-model="form.context" maxlength="40" placeholder="如朋友聚餐、工作餐"></label>
        <fieldset class="taste-picker">
          <legend>本桌口味</legend>
          <p class="meta">可以多选，清淡和香辣都选就会分开搭配。</p>
          <div class="taste-options">
            <button v-for="group in activeTasteGroups" :key="group.id" type="button" :aria-pressed="selectedGroup(group,form.tastes)" @click="toggleTaste(group)">{{ group.name }}</button>
          </div>
          <label class="taste-less"><input type="checkbox" v-model="form.lessSpicy">少辣优先</label>
        </fieldset>
        <details class="diet-picker">
          <summary>忌口<span v-if="form.avoids.length" class="meta">已选 {{ form.avoids.length }} 项</span></summary>
          <div class="workspace-checks"><label v-for="flag in flags" :key="flag.code"><input type="checkbox" v-model="form.avoids" :value="flag.code">{{ flag.name }}</label></div>
        </details>
        <details class="diet-picker">
          <summary>过敏原声明<span v-if="form.flags.length" class="meta">已声明 {{ form.flags.length }} 项</span></summary>
          <div class="workspace-checks"><label v-for="flag in flags" :key="flag.code"><input type="checkbox" v-model="form.flags" :value="flag.code">{{ flag.name }}</label></div>
        </details>
        <button class="workspace-button" :disabled="busy">保存偏好</button>
        <div class="row wrap mobile-account-actions">
          <button type="button" class="workspace-button pale" @click="loadMember">{{ state?.visit.is_member ? '会员服务' : '会员登录' }}</button>
          <button v-if="state && !state.visit.is_member && !state.visit.phone_bound" type="button" class="workspace-button pale" @click="openPanel('phone')">绑定手机号</button>
          <button type="button" class="workspace-button pale" @click="leave">退出本餐</button>
        </div>
      </form>

      <section v-else-if="panel==='member'" class="stack">
        <div class="member-perk"><b>会员 8.8 折</b><span>周二会员 7.9 折</span></div>
        <SignIn v-if="!profile" title="会员登录" role="MEMBER" @signed-in="connectMember" />
        <template v-else>
          <p>{{ profile.taste_ids.length?'下次入桌可沿用已保存的口味。':'用餐时可保存口味，下次点餐再沿用。' }}</p>
          <button v-if="!state" class="workspace-button" :disabled="busy" @click="startOrdering">开始点餐</button>
          <button v-if="state && profile.taste_ids.length" class="workspace-button" :disabled="busy" @click="useMemberPreference">沿用上次口味</button>
          <button v-if="state" class="workspace-button pale" :disabled="busy" @click="savePreference">保存当前口味</button>
          <button class="workspace-button pale" :disabled="busy" @click="deletePreference">删除口味记忆</button>
          <RouterLink to="/login" class="link">查看历史餐单 ↗</RouterLink>
        </template>
      </section>

      <section v-else-if="panel==='evidence' && evidence" class="stack">
        <h3>{{ evidence.dish.name }}</h3>
        <p v-if="evidence.status==='PENDING'" class="order-warning">当前资料缺项，可向店员核对。</p>
        <p v-if="evidence.ingredients.length">配料 · {{ evidence.ingredients.map(item=>item.name).join('、') }}</p>
        <p v-if="evidence.allergens.length">已标记过敏原 · {{ evidence.allergens.join('、') }}</p>
        <div v-for="lot in evidence.lots" :key="lot.lot_code" class="workspace-order-line">
          <b>{{ lot.lot_code }}</b><p>{{ lot.origin_label }} · {{ lot.received_on }} · {{ lot.public_label }}</p>
        </div>
        <div v-for="record in evidence.evidence" :key="record.id" class="workspace-order-line">
          <a v-if="record.source_url" :href="record.source_url" target="_blank" rel="noopener noreferrer">{{ record.title }}</a><b v-else>{{ record.title }}</b>
          <p class="meta">{{ record.summary }}<span v-if="record.evidence_ref"> · {{ record.evidence_ref }}</span></p>
        </div>
      </section>
    </div>
  </dialog>
</template>
