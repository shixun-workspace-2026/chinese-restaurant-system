<script setup lang="ts">
import { money } from '../../api/client'
import DishCard from '../DishCard.vue'
import CheckoutLedgerCard, { type CheckoutResult } from './CheckoutLedgerCard.vue'
import type { Chat, ClarifyResult, DraftCardResult, Effect, MealProgress, ServiceProposal } from './types'
import type { Dish, Evidence, Plan, RequestRow, VisitState } from '../../types/restaurant'
import { labels } from '../../types/restaurant'

const props = defineProps<{
  line: Chat
  state: VisitState | null
  busy: boolean
  draftCanSubmit: boolean
  latestCardEffect?: Effect
  latestServiceEffect?: Effect
  latestReviewEffect?: Effect
  latestCheckoutEffect?: Effect
  previousSuggestions: Set<Effect>
  sentServices: Set<Effect>
  pendingCheckoutRequest?: RequestRow
  checkoutPending: boolean
  cardTasteGroups: Record<string, string>
  prepPresets: readonly string[]
  activePrepNote: string
  matchesContext: (effect: Effect) => boolean
  canAdopt: (plan: Plan) => boolean
  reviewMatches: (review: DraftCardResult) => boolean
  canRevertDraftEffect: (effect: Effect) => boolean
  canNotifyCheckout: (effect: Effect) => boolean
  pendingService: (proposal: ServiceProposal) => RequestRow | undefined
  liveDish: (dish: Dish) => Dish
  draftQtyOf: (dishId: number) => number
}>()

const selectedPrepNote = defineModel<string>('selectedPrepNote', { required: true })
const customPrepInput = defineModel<string>('customPrepInput', { required: true })

const emit = defineEmits<{
  togglePrevious: [effect: Effect]
  togglePrepPreset: [tag: string]
  adopt: [plan: Plan]
  ask: [prompt: string]
  changeDish: [dishId: number, delta: number, ack?: boolean]
  findEvidence: [dishId: number]
  submitOrder: [review: DraftCardResult]
  refreshDraftQuote: []
  revertDraftEffect: [effect: Effect]
  openPanel: [panel: 'cart' | 'progress']
  focusComposer: []
  createCheckout: [effect: Effect]
  cancelService: [id: number, effect: Effect]
  confirmService: [effect: Effect]
}>()

function planOf(effect: Effect) {
  return effect.tool === 'recommend_table' ? (effect.result as Plan | undefined) : undefined
}
function suggestionDishes(effect: Effect) {
  const candidates = planOf(effect)?.options || (effect.tool === 'search_menu' && Array.isArray(effect.result) ? (effect.result as Dish[]) : [])
  return candidates.slice(0, 6)
}
function effectReminders(effect: Effect) {
  const plan = planOf(effect)
  if (plan?.reminders?.length) return plan.reminders.map((r) => (typeof r === 'string' ? r : r.message))
  return effect.reminders || []
}
function hasSuggestion(effect: Effect) {
  return Boolean(planOf(effect)?.items?.length || suggestionDishes(effect).length)
}
function isCurrentEffect(effect: Effect) {
  return effect === props.latestCardEffect && props.matchesContext(effect)
}
function planTotal(plan: Plan) {
  return plan.estimated_bill?.payable_fen ?? plan.suggested_total_fen + plan.confirmed_total_fen
}
</script>

<template>
  <article :class="['dialogue-turn', line.role]">
    <div v-if="line.role==='assistant'" class="turn-label"><span class="mini-mark" aria-hidden="true">桌</span>点餐助手</div>
    <p v-if="line.text" class="turn-text">{{ line.text }}</p>
    <template v-for="(effect, e) in line.effects" :key="e">
      <template v-if="hasSuggestion(effect)">
        <button v-if="!isCurrentEffect(effect)" type="button" class="suggestion-recall" :aria-expanded="previousSuggestions.has(effect)" @click="emit('togglePrevious', effect)">
          {{ previousSuggestions.has(effect) ? '收起这轮菜品' : '查看这轮菜品' }}
          <small v-if="suggestionDishes(effect).length">{{ suggestionDishes(effect).map(dish => dish.name).join(' · ') }}</small>
        </button>
        <section v-if="isCurrentEffect(effect) || previousSuggestions.has(effect)" class="order-suggestions" :aria-label="effect.tool==='recommend_table' ? '搭配建议' : '菜单查询'">
          <div class="suggestion-head row between wrap">
            <div>
              <b>{{ effect.tool==='search_menu' ? '查询结果' : planOf(effect)?.items.length ? '整桌搭配' : '候选菜品' }}</b>
              <strong v-if="planOf(effect)?.items.length">{{ money(planTotal(planOf(effect)!)) }}</strong>
              <small v-if="planOf(effect)?.items.length">{{ isCurrentEffect(effect) ? '预计应付' : '当时估算' }}</small>
            </div>
            <button v-if="planOf(effect)?.items.length && isCurrentEffect(effect) && canAdopt(planOf(effect)!)" class="workspace-button" :disabled="busy" @click="emit('adopt', planOf(effect)!)">采用搭配</button>
          </div>
          <div v-if="planOf(effect)?.items.length" class="order-plan-tags">
            <span v-for="item in planOf(effect)?.items" :key="item.dish_id">{{ item.name }} × {{ item.quantity }}</span>
          </div>
          <div v-if="isCurrentEffect(effect) && planOf(effect)?.items.length && planOf(effect)?.adoptable && !canAdopt(planOf(effect)!)" class="row wrap">
            <span class="meta">本桌餐单或供餐情况已更新。</span>
            <button class="workspace-link" :disabled="busy" @click="emit('ask', '按本餐最新情况重新搭配')">重新搭配</button>
          </div>
          <div v-if="effectReminders(effect).length" class="order-warning">
            <strong>⚠️ 饮食与限制提醒（以下菜品照常为您保留对比与选用）：</strong>
            <div v-for="(r, idx) in effectReminders(effect)" :key="idx">{{ r }}</div>
          </div>
          <p v-if="planOf(effect)?.over_budget_fen" class="order-warning">此搭配预计超出预算 {{ money(planOf(effect)?.over_budget_fen || 0) }}</p>
          <div v-if="planOf(effect)?.taste_coverage?.requested.length" class="taste-coverage">
            <span v-if="planOf(effect)?.taste_coverage?.picked.length">搭配覆盖 {{ planOf(effect)?.taste_coverage?.picked.join(' · ') }}</span>
            <span v-if="planOf(effect)?.taste_coverage?.missing.length">待补 {{ planOf(effect)?.taste_coverage?.missing.join(' · ') }}</span>
          </div>
          <div v-if="isCurrentEffect(effect) && state && suggestionDishes(effect).length" class="inline-spec-bar" aria-label="快捷做法微调">
            <span class="spec-label">点菜备注</span>
            <button v-for="tag in prepPresets" :key="tag" type="button" class="spec-chip" :aria-pressed="activePrepNote===tag" @click="emit('togglePrepPreset', tag)">{{ tag }}</button>
            <input v-model="customPrepInput" type="text" maxlength="20" class="spec-custom" placeholder="自定义如免香菜" aria-label="自定义做法备注">
            <button v-if="activePrepNote" type="button" class="spec-clear" @click="selectedPrepNote='';customPrepInput=''">清除</button>
          </div>
          <div v-if="suggestionDishes(effect).length" class="workspace-dishes" role="region" :aria-label="effect.tool==='recommend_table' ? '推荐菜品' : '查询菜品'">
            <DishCard
              v-for="(dish, pos) in suggestionDishes(effect)"
              :key="dish.id"
              :dish="liveDish(dish)"
              :position="isCurrentEffect(effect) ? pos + 1 : undefined"
              :draft-qty="draftQtyOf(dish.id)"
              :taste-groups="cardTasteGroups"
              compact-tastes
              recommended
              :disabled="busy"
              show-detail-link
              @add="emit('changeDish', dish.id, 1)"
              @ack-add="emit('changeDish', dish.id, 1, true)"
              @remove="emit('changeDish', dish.id, -1)"
              @evidence="emit('findEvidence', dish.id)"
            />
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

      <section v-if="effect.tool==='confirm_action' && effect.result" class="assistant-result" aria-label="确认操作">
        <b>敏感操作二次确认</b>
        <p class="meta">
          将清空待下单草稿共 {{ (effect.result as { count?: number }).count || 0 }} 份菜品（{{ ((effect.result as { names?: string[] }).names || []).join('、') || '全部未送厨菜品' }}）。
        </p>
        <div class="row wrap">
          <button
            v-if="state?.draft.items.length"
            type="button"
            class="workspace-button"
            :disabled="busy"
            @click="emit('ask', '确认清空草稿')"
          >确认清空草稿</button>
          <button type="button" class="workspace-link" :disabled="busy" @click="emit('focusComposer')">暂不清空</button>
        </div>
      </section>

      <section v-if="['edit_draft','apply_plan','review_order'].includes(effect.tool) && effect.result" class="assistant-result" aria-label="餐单结果">
        <div class="row between wrap">
          <b>{{ effect.tool==='review_order' ? '订单核对' : '餐单已更新' }}</b>
          <strong v-if="(effect.result as DraftCardResult).estimated_bill">{{ money((effect.result as DraftCardResult).estimated_bill!.payable_fen) }}</strong>
        </div>
        <div v-if="(effect.result as DraftCardResult).items?.length" class="order-plan-tags">
          <span v-for="item in (effect.result as DraftCardResult).items" :key="item.dish_id">{{ item.name }} × {{ item.quantity }}</span>
        </div>
        <p v-else class="meta">餐单还没有待下单的菜。</p>
        <div v-if="(effect.result as DraftCardResult).items?.some(i=>i.preparation_note)" class="draft-note-list">
          <small v-for="item in (effect.result as DraftCardResult).items.filter(i=>i.preparation_note)" :key="'n-'+item.dish_id">
            备注 · {{ item.name }}：{{ item.preparation_note }}
          </small>
        </div>
        <p v-if="(effect.result as DraftCardResult).over_budget_fen" class="order-warning">预计超出预算 {{ money((effect.result as DraftCardResult).over_budget_fen || 0) }}</p>
        <p v-for="(conflict, index) in (effect.result as DraftCardResult).conflicts" :key="index" class="order-warning">
          {{ (effect.result as DraftCardResult).items.find(item=>item.dish_id===conflict.dish_id)?.name }} · {{ conflict.detail }}
        </p>
        <div class="row wrap">
          <button v-if="effect===latestReviewEffect && (effect.result as DraftCardResult).can_submit && reviewMatches(effect.result as DraftCardResult) && draftCanSubmit" class="workspace-button" :disabled="busy" @click="emit('submitOrder', effect.result as DraftCardResult)">确认下单</button>
          <button v-if="effect===latestReviewEffect && (effect.result as DraftCardResult).conflicts?.length && reviewMatches(effect.result as DraftCardResult)" class="workspace-button pale" :disabled="busy" @click="emit('refreshDraftQuote')">更新可售菜与价格</button>
          <button v-if="canRevertDraftEffect(effect)" class="workspace-button pale" :disabled="busy" @click="emit('revertDraftEffect', effect)">撤回这步</button>
          <button class="workspace-button pale" @click="emit('openPanel', 'cart')">查看当前餐单</button>
          <button v-if="effect===latestReviewEffect && (effect.result as DraftCardResult).can_submit" class="workspace-link" @click="emit('focusComposer')">先不下单，继续挑</button>
        </div>
      </section>

      <section v-if="effect.tool==='clarify_selection' && effect.result" class="order-suggestions" aria-label="菜品选择确认">
        <div class="suggestion-head row between wrap">
          <div><b>请明确选择「{{ (effect.result as ClarifyResult).query }}」菜品</b></div>
        </div>
        <div class="workspace-dishes" role="region" aria-label="澄清候选菜品">
          <DishCard
            v-for="(dish, pos) in (effect.result as ClarifyResult).options"
            :key="'cl-'+dish.id"
            :dish="liveDish(dish)"
            :position="pos + 1"
            :draft-qty="draftQtyOf(dish.id)"
            :taste-groups="cardTasteGroups"
            compact-tastes
            recommended
            :disabled="busy"
            show-detail-link
            @add="emit('changeDish', dish.id, 1)"
            @ack-add="emit('changeDish', dish.id, 1, true)"
            @remove="emit('changeDish', dish.id, -1)"
            @evidence="emit('findEvidence', dish.id)"
          />
        </div>
      </section>

      <CheckoutLedgerCard
        v-if="effect.tool==='review_checkout' && effect.result"
        :result="(effect.result as CheckoutResult)"
        :checkout-pending="checkoutPending"
        :can-notify="Boolean(canNotifyCheckout(effect))"
        :can-cancel="Boolean(effect===latestCheckoutEffect && pendingCheckoutRequest)"
        :busy="busy"
        :guest-count="state?.visit.guest_count"
        @open-cart="emit('openPanel', 'cart')"
        @notify-checkout="emit('createCheckout', effect)"
        @cancel-checkout="emit('cancelService', pendingCheckoutRequest!.id, effect)"
      />

      <section v-if="effect.tool==='meal_status' && effect.result" class="assistant-result" aria-label="出菜结果">
        <b>出菜进度</b>
        <div class="order-plan-tags">
          <template v-for="batch in (effect.result as MealProgress).batches" :key="batch.id">
            <span v-for="item in batch.items" :key="item.id">{{ item.name }} · {{ labels[item.kitchen_state] }}</span>
          </template>
          <span v-for="request in (effect.result as MealProgress).requests" :key="'service-'+request.id">{{ labels[request.request_kind] }} · {{ labels[request.status] }}</span>
        </div>
        <button class="workspace-button pale" @click="emit('openPanel', 'progress')">看实时进度</button>
      </section>

      <section v-if="effect.tool==='suggest_service' && effect.result" class="assistant-result" aria-label="桌边服务">
        <b>{{ labels[(effect.result as ServiceProposal).request_kind] }}</b>
        <p v-if="sentServices.has(effect) || pendingService(effect.result as ServiceProposal)" class="meta">已发送给前台 · {{ pendingService(effect.result as ServiceProposal) ? '待处理' : '请查看服务进度' }}</p>
        <p v-else-if="(effect.result as ServiceProposal).evidence" class="meta">{{ (effect.result as ServiceProposal).evidence?.summary }}</p>
        <div class="row wrap">
          <button v-if="effect===latestServiceEffect && !sentServices.has(effect) && !pendingService(effect.result as ServiceProposal)" class="workspace-button" :disabled="busy" @click="emit('confirmService', effect)">确认{{ labels[(effect.result as ServiceProposal).request_kind] }}</button>
          <button v-if="pendingService(effect.result as ServiceProposal)" class="workspace-button pale" :disabled="busy" @click="emit('cancelService', pendingService(effect.result as ServiceProposal)!.id, effect)">撤回请求</button>
          <button v-if="sentServices.has(effect) || pendingService(effect.result as ServiceProposal)" class="workspace-button pale" @click="emit('openPanel', 'progress')">查看服务进度</button>
        </div>
      </section>
    </template>
  </article>
</template>
