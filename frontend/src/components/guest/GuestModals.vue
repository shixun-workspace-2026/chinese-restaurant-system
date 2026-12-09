<script setup lang="ts">
import { nextTick, ref, watch } from 'vue'
import { money } from '../../api/client'
import SignIn from '../SignIn.vue'
import type { GuestPanel, Profile } from './types'
import type { Batch, Evidence, Flag, TasteGroup, VisitState } from '../../types/restaurant'
import { discountName, discountRate, labels } from '../../types/restaurant'

const props = defineProps<{
  panel: GuestPanel | null
  panelLabels: Record<GuestPanel, string>
  notice: string
  state: VisitState | null
  busy: boolean
  dishTotal: number
  estimated: number
  budgetOver: number
  draftNeedsReview: boolean
  draftCanSubmit: boolean
  pendingItems: VisitState['batches'][number]['items']
  renewable?: Batch
  activeTasteGroups: TasteGroup[]
  flags: Flag[]
  profile: Profile | null
  evidence: Evidence | null
}>()

const phone = defineModel<string>('phone', { required: true })
const form = defineModel<{
  people: number
  budget: number
  context: string
  tastes: number[]
  lessSpicy: boolean
  flags: string[]
  avoids: string[]
}>('form', { required: true })

const emit = defineEmits<{
  close: []
  openPanel: [panel: GuestPanel]
  bindPhone: []
  changeDish: [dishId: number, delta: number, ack?: boolean]
  refreshDraftQuote: []
  submitOrder: []
  clearDraft: []
  loadMember: []
  findEvidence: [dishId: number, itemId: number]
  createService: [kind: string, itemId?: number]
  cancelService: [id: number]
  restore: [batch: Batch]
  getPlan: [redo: boolean]
  toggleTaste: [group: TasteGroup]
  saveSettings: []
  leave: []
  connectMember: [token: string]
  startOrdering: []
  useMemberPreference: []
  savePreference: []
  deletePreference: []
  unlinkMember: []
  logoutMember: []
}>()

const drawer = ref<HTMLDialogElement | null>(null)
const confirmingAction = ref<'clearDraft' | 'deletePreference' | null>(null)
const selectedGroup = (group: TasteGroup, ids: number[]) => group.taste_ids.some((id) => ids.includes(id))

watch(
  () => props.panel,
  async (value) => {
    confirmingAction.value = null
    await nextTick()
    if (value && !drawer.value?.open) drawer.value?.showModal()
    if (!value && drawer.value?.open) drawer.value?.close()
  }
)
</script>

<template>
  <dialog ref="drawer" class="workspace-drawer" aria-labelledby="workspace-panel-title" @close="emit('close')" @click.self="emit('close')">
    <div v-if="panel" class="drawer-content">
      <div class="drawer-head row between"><h2 id="workspace-panel-title">{{ panelLabels[panel] }}</h2><button class="workspace-icon" aria-label="关闭" @click="emit('close')">×</button></div>
      <p v-if="notice" class="workspace-status" role="status">{{ notice }}</p>

      <form v-if="panel==='phone'" class="stack" @submit.prevent="emit('bindPhone')">
        <p class="meta">手机号和对话仅用于本餐，收款关台后清除。</p>
        <label>手机号<input v-model.trim="phone" required type="tel" autocomplete="tel-national" pattern="1[3-9][0-9]{9}" maxlength="11" placeholder="输入 11 位手机号"></label>
        <button class="workspace-button" type="submit" :disabled="busy">绑定手机号</button>
      </form>

      <section v-else-if="panel==='cart' && state" class="stack">
        <p v-if="!state.draft.items.length" class="meta">选中的菜会出现在这里。</p>
        <article v-for="item in state.draft.items" :key="item.dish_id" class="workspace-order-line">
          <div class="row between"><b>{{ item.name }}</b><strong>{{ money(item.price_fen * item.quantity) }}</strong></div>
          <div v-if="item.allergy_matches?.length" class="order-warning row between wrap">
            <span v-if="item.conflict_acknowledged">✓ 已确认提醒（{{ item.allergy_matches.join('、') }}），将备注后厨分盛</span>
            <template v-else>
              <span>过敏原提醒 · 涉及 {{ item.allergy_matches.join('、') }}，请移除或确认后留选</span>
              <button type="button" class="workspace-button" style="min-height:28px;padding:3px 10px;font-size:.76rem" :disabled="busy" @click="emit('changeDish', item.dish_id, 0, true)">确认提醒并留选</button>
            </template>
          </div>
          <p v-else-if="item.diet_matches?.length" class="order-warning">本桌忌口 · 含 {{ item.diet_matches.join('、') }}</p>
          <p v-if="item.preparation_note" class="meta" style="margin:4px 0 0">后厨备注：{{ item.preparation_note }}</p>
          <div class="row cart-amount">
            <button class="workspace-icon" aria-label="减一份" :disabled="busy" @click="emit('changeDish', item.dish_id, -1)">−</button>
            <span>{{ item.quantity }} 份</span>
            <button class="workspace-icon" aria-label="加一份" :disabled="busy || (!!item.allergy_matches?.length && !item.conflict_acknowledged)" @click="emit('changeDish', item.dish_id, 1, Boolean(item.conflict_acknowledged))">＋</button>
          </div>
        </article>
        <div class="bill-summary">
          <template v-if="state.estimated_bill">
            <div class="row between meta"><span>菜品原价</span><span>{{ money(state.estimated_bill.subtotal_fen) }}</span></div>
            <div class="row between bill-discount"><span>{{ discountName[state.estimated_bill.discount_kind] }} · {{ discountRate(state.estimated_bill) }}</span><span v-if="state.estimated_bill.discount_fen">−{{ money(state.estimated_bill.discount_fen) }}</span></div>
          </template>
          <div class="row between"><span>预计应付</span><strong>{{ money(estimated) }}</strong></div>
          <div v-if="state.visit.guest_count>1 && estimated>0" class="row between meta"><span>AA / 人均分摊参考（{{ state.visit.guest_count }} 位）</span><span>约 {{ money(Math.round(estimated / state.visit.guest_count)) }} / 位</span></div>
          <div class="row between meta"><span>已下单应付金额</span><span>{{ money(state.bill?.payable_fen ?? state.confirmed_total_fen) }}</span></div>
          <div v-if="state.visit.budget_fen!==null" class="row between meta"><span>参考预算</span><span>{{ money(state.visit.budget_fen) }}</span></div>
          <p v-if="budgetOver" class="order-warning">预计超出预算 {{ money(budgetOver) }}</p>
        </div>
        <button v-if="draftNeedsReview" class="workspace-button pale" :disabled="busy" @click="emit('refreshDraftQuote')">更新可售菜与价格</button>
        <button class="workspace-button" :disabled="busy || !draftCanSubmit" @click="emit('submitOrder')">确认下单</button>
        <div class="row wrap">
          <button class="workspace-button pale" @click="emit('openPanel', 'progress')">查看已点菜品</button>
          <template v-if="dishTotal">
            <div v-if="confirmingAction==='clearDraft'" class="row wrap">
              <button class="workspace-button" :disabled="busy" @click="confirmingAction=null;emit('clearDraft')">确认清空草稿</button>
              <button class="workspace-link" :disabled="busy" @click="confirmingAction=null">取消</button>
            </div>
            <button v-else class="workspace-link" :disabled="busy" @click="confirmingAction='clearDraft'">清空草稿</button>
          </template>
        </div>
        <div v-if="!state.visit.is_member" class="row wrap bill-account-actions">
          <button v-if="!state.visit.phone_bound" class="workspace-link" @click="emit('openPanel', 'phone')">绑定本餐手机号</button>
          <button class="workspace-link" @click="emit('loadMember')">登录享会员价</button>
        </div>
      </section>

      <section v-else-if="panel==='progress' && state" class="stack">
        <p v-if="!state.batches.length && !state.requests.length" class="meta">确认下单后，菜品和服务进度会显示在这里。</p>
        <div v-for="batch in state.batches" :key="batch.id" class="workspace-order-line stack">
          <div class="row between"><b>批次 {{ batch.id }}</b><span class="badge quiet">{{ labels[batch.status] }}</span></div>
          <div v-for="item in batch.items" :key="item.id" class="progress-item">
            <div class="row between"><b>{{ item.name }} × {{ item.quantity }}</b><span>{{ money(item.price_fen * item.quantity) }}</span></div>
            <div v-if="batch.status==='CONFIRMED'" class="row between">
              <small>{{ labels[item.kitchen_state] }}</small>
              <div class="row"><button class="link" @click="emit('findEvidence', item.dish_id, item.id)">批次来源</button>
              <button v-if="pendingItems.some(x=>x.id===item.id)" class="link" @click="emit('createService', 'REMIND_DISH', item.id)">催菜</button></div>
            </div>
            <p v-if="item.resolution_reason" class="meta">{{ item.resolution_reason }}</p>
          </div>
          <p v-for="(change, index) in batch.changes" :key="change.dish_id ?? index" class="order-warning">{{ change.detail }}</p>
          <div v-if="batch.status==='RETURNED'" class="row wrap"><button class="workspace-button pale" @click="emit('restore', batch)">保留可用菜</button><button v-if="renewable?.id===batch.id" class="workspace-button" @click="emit('getPlan', true)">重新搭配</button></div>
        </div>
        <div v-for="request in state.requests" :key="request.id" class="row between">
          <span>{{ labels[request.request_kind] }} {{ request.dish_name || '' }}</span>
          <div class="row">
            <button v-if="request.status==='PENDING'" class="link" :disabled="busy" @click="emit('cancelService', request.id)">撤回</button>
            <span class="badge quiet">{{ labels[request.status] }}</span>
          </div>
        </div>
        <div class="row wrap"><button v-for="service in ['WATER','CHILD_CHAIR','SERVING_CHOPSTICKS']" :key="service" class="workspace-button pale" :disabled="busy" @click="emit('createService', service)">{{ labels[service] }}</button></div>
      </section>

      <form v-else-if="panel==='settings'" class="stack" @submit.prevent="emit('saveSettings')">
        <div class="preference-grid">
          <label>人数<input type="number" v-model="form.people" min="1" max="20" required></label>
          <label>参考预算（元）<input type="number" v-model="form.budget" min="0" step="0.01"></label>
        </div>
        <label>聚餐场景<input v-model="form.context" maxlength="40" placeholder="如朋友聚餐、工作餐"></label>
        <fieldset class="taste-picker">
          <legend>本桌口味</legend>
          <p class="meta">精简 7 大口味可多选，清淡和香辣都选就会分别推荐。</p>
          <div class="taste-options">
            <button v-for="group in activeTasteGroups" :key="group.id" type="button" :aria-pressed="selectedGroup(group, form.tastes)" @click="emit('toggleTaste', group)">{{ group.name }}</button>
          </div>
          <div class="row between wrap">
            <label class="taste-less"><input type="checkbox" v-model="form.lessSpicy">少辣优先</label>
            <button v-if="form.tastes.length || form.lessSpicy" type="button" class="link" @click="form.tastes=[];form.lessSpicy=false">恢复不限口味</button>
          </div>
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
          <button type="button" class="workspace-button pale" @click="emit('loadMember')">{{ state?.visit.is_member ? '会员服务' : '会员登录' }}</button>
          <button v-if="state && !state.visit.is_member && !state.visit.phone_bound" type="button" class="workspace-button pale" @click="emit('openPanel', 'phone')">绑定手机号</button>
          <button type="button" class="workspace-button pale" @click="emit('leave')">退出本餐</button>
        </div>
      </form>

      <section v-else-if="panel==='member'" class="stack">
        <div class="member-perk"><b>会员 8.8 折</b><span>周二会员 7.9 折</span></div>
        <SignIn v-if="!profile" title="会员登录" role="MEMBER" @signed-in="t => emit('connectMember', t)" />
        <template v-else>
          <p>{{ profile.taste_ids.length ? '下次入桌可沿用已保存的口味。' : '用餐时可保存口味，下次点餐再沿用。' }}</p>
          <button v-if="!state" class="workspace-button" :disabled="busy" @click="emit('startOrdering')">开始点餐</button>
          <button v-if="state && profile.taste_ids.length" class="workspace-button" :disabled="busy" @click="emit('useMemberPreference')">沿用上次口味</button>
          <button v-if="state" class="workspace-button pale" :disabled="busy" @click="emit('savePreference')">保存当前口味</button>
          <div v-if="confirmingAction==='deletePreference'" class="row wrap">
            <button class="workspace-button" :disabled="busy" @click="confirmingAction=null;emit('deletePreference')">确认删除口味记忆</button>
            <button class="workspace-link" :disabled="busy" @click="confirmingAction=null">取消</button>
          </div>
          <button v-else class="workspace-button pale" :disabled="busy" @click="confirmingAction='deletePreference'">删除口味记忆</button>
          <button v-if="state?.visit.is_member" class="workspace-button pale" :disabled="busy" @click="emit('unlinkMember')">解除本桌会员绑定</button>
          <div class="row between wrap">
            <RouterLink to="/login" class="link">查看历史餐单 ↗</RouterLink>
            <button type="button" class="link" :disabled="busy" @click="emit('logoutMember')">退出当前会员账号</button>
          </div>
        </template>
      </section>

      <section v-else-if="panel==='evidence' && evidence" class="stack">
        <h3>{{ evidence.dish.name }}</h3>
        <p v-if="evidence.status==='PENDING'" class="order-warning">当前资料缺项，可向店员核对。</p>
        <p v-if="evidence.ingredients.length">配料 · {{ evidence.ingredients.map(item => item.name).join('、') }}</p>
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
