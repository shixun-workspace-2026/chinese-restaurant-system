<script setup lang="ts">
import { money } from '../../api/client'
import type { VisitState } from '../../types/restaurant'
import { discountName, discountRate } from '../../types/restaurant'
import type { GuestPanel } from './types'

defineProps<{
  state: VisitState
  dishTotal: number
  estimated: number
  busy: boolean
}>()

const emit = defineEmits<{
  openPanel: [panel: GuestPanel]
  changeDish: [dishId: number, delta: number, ack?: boolean]
}>()
</script>

<template>
  <aside class="order-summary-rail" aria-label="本桌实时概览">
    <div class="summary-head">
      <b>{{ state.visit.display_name }} 概览</b>
      <span class="meta">{{ state.visit.guest_count }} 人</span>
    </div>
    <div class="summary-card">
      <div class="row between">
        <span>计价身份</span>
        <b>{{ discountName[state.bill.discount_kind] }} {{ discountRate(state.bill) }}</b>
      </div>
      <div v-if="state.visit.preferred_cuisine || state.visit.avoid_spicy || state.visit.taste_groups?.length || state.diet_notes?.length" class="summary-tags">
        <span v-if="state.visit.preferred_cuisine">{{ state.visit.preferred_cuisine }}</span>
        <span v-if="state.visit.avoid_spicy">少辣优先</span>
        <span v-for="t in state.visit.taste_groups" :key="t">{{ t }}</span>
        <span v-for="n in state.diet_notes" :key="n.name" class="summary-warn">{{ n.exclusion_kind==='ALLERGY' ? '过敏' : '忌口' }}·{{ n.name }}</span>
      </div>
      <p v-else class="meta">当前不限菜系与口味</p>
      <button type="button" class="link" @click="emit('openPanel', 'settings')">调整人数与口味 ↗</button>
    </div>
    <div class="summary-card">
      <div class="row between">
        <b>待下单草稿</b>
        <span class="meta">{{ dishTotal }} 份</span>
      </div>
      <p v-if="!state.draft.items.length" class="meta">从对话推荐或菜单加菜后会同步显示在这里。</p>
      <div v-for="item in state.draft.items" :key="item.dish_id" class="summary-line-wrap">
        <div class="summary-line">
          <span>{{ item.name }}</span>
          <div class="summary-stepper">
            <button type="button" aria-label="减少" :disabled="busy" @click="emit('changeDish', item.dish_id, -1)">−</button>
            <span>{{ item.quantity }}</span>
            <button type="button" aria-label="增加" :disabled="busy || (!!item.allergy_matches?.length && !item.conflict_acknowledged)" @click="emit('changeDish', item.dish_id, 1, Boolean(item.conflict_acknowledged))">＋</button>
          </div>
        </div>
        <small v-if="item.preparation_note" class="summary-note">备注：{{ item.preparation_note }}</small>
      </div>
      <div v-if="state.estimated_bill && state.estimated_bill.subtotal_fen>0" class="stack">
        <div class="summary-line meta"><span>原价</span><span>{{ money(state.estimated_bill.subtotal_fen) }}</span></div>
        <div v-if="state.estimated_bill.discount_fen" class="summary-line meta"><span>折扣已减</span><span>−{{ money(state.estimated_bill.discount_fen) }}</span></div>
        <div class="summary-line"><span>预计应付</span><strong>{{ money(estimated) }}</strong></div>
      </div>
      <button type="button" class="workspace-button" :disabled="busy || !state.draft.items.length" @click="emit('openPanel', 'cart')">核对并送厨</button>
    </div>
    <div v-if="state.batches.length" class="summary-card">
      <div class="row between">
        <b>已确认批次</b>
        <span class="meta">{{ state.batches.filter(b => b.status === 'CONFIRMED').length }} 批</span>
      </div>
      <button type="button" class="workspace-button pale" @click="emit('openPanel', 'progress')">查看制作与传菜进度</button>
    </div>
  </aside>
</template>
