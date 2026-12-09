<script setup lang="ts">
import { ref } from 'vue'
import { money } from '../../api/client'
import { stripNotePrefixes } from '../../types/restaurant'
import type { Item, VisitState } from '../../types/restaurant'

defineProps<{
  state: VisitState
  dishTotal: number
  confirmedDishTotal: number
  hasConfirmedOrder: boolean
  estimated: number
  draftCanSubmit: boolean
  busy: boolean
}>()

const emit = defineEmits<{
  changeDish: [dishId: number, delta: number, acknowledgeConflicts?: boolean]
  updateNote: [dishId: number, note: string]
  submitOrder: []
  openPanel: [panel: 'cart' | 'progress']
  ask: [prompt: string]
}>()

const draftExpanded = ref(false)
const confirmingSubmit = ref(false)
const editingNoteDishId = ref<number | null>(null)
const editingNoteText = ref('')

function requestSubmitConfirm() {
  confirmingSubmit.value = true
}
function confirmAndSubmit() {
  confirmingSubmit.value = false
  emit('submitOrder')
}
function startEditNote(item: Item) {
  editingNoteDishId.value = item.dish_id
  editingNoteText.value = stripNotePrefixes(item.preparation_note)
}

function saveNote(dishId: number) {
  emit('updateNote', dishId, editingNoteText.value)
  editingNoteDishId.value = null
  editingNoteText.value = ''
}
</script>

<template>
  <div v-if="dishTotal || hasConfirmedOrder" class="composer-draft-bar" role="region" aria-label="实时拟点清单">
    <div class="draft-bar-head">
      <div class="draft-bar-info">
        <span class="draft-dot" :class="{ active: dishTotal > 0 }" aria-hidden="true"></span>
        <template v-if="dishTotal">
          <b>待送厨 {{ dishTotal }} 份</b>
          <div class="draft-bar-chips">
            <span v-for="item in state.draft.items.slice(0, 3)" :key="'c-' + item.dish_id">{{ item.name }} × {{ item.quantity }}</span>
            <span v-if="state.draft.items.length > 3">+{{ state.draft.items.length - 3 }} 道</span>
          </div>
          <strong>{{ money(estimated) }}</strong>
          <small v-if="hasConfirmedOrder" class="meta">含已下单</small>
        </template>
        <template v-else>
          <b>已下单 {{ confirmedDishTotal }} 份</b>
          <span class="meta">本桌统一账单应付</span>
          <strong>{{ money(state.bill.payable_fen) }}</strong>
        </template>
      </div>
      <div class="draft-bar-actions">
        <template v-if="dishTotal">
          <button type="button" class="draft-toggle" :aria-expanded="draftExpanded" @click="draftExpanded = !draftExpanded">
            {{ draftExpanded ? '收起明细 ▲' : '改份数/备注 ▾' }}
          </button>
          <button type="button" class="draft-cta pale" :disabled="busy" @click="emit('ask', '帮我核对餐单，准备下单')">AI核对</button>
          <template v-if="draftCanSubmit">
            <template v-if="confirmingSubmit">
              <button type="button" class="draft-cta" :disabled="busy" @click="confirmAndSubmit">立即送厨</button>
              <button type="button" class="draft-toggle" :disabled="busy" @click="confirmingSubmit = false">取消</button>
            </template>
            <button v-else type="button" class="draft-cta" :disabled="busy" @click="requestSubmitConfirm">一键送厨</button>
          </template>
          <button v-else type="button" class="draft-cta warn" :disabled="busy" @click="emit('openPanel', 'cart')">处理提醒</button>
        </template>
        <template v-else>
          <button type="button" class="draft-cta pale" :disabled="busy" @click="emit('openPanel', 'progress')">上菜进度</button>
          <button type="button" class="draft-cta" :disabled="busy" @click="emit('ask', '统一结算本桌账单')">统一结算</button>
        </template>
      </div>
    </div>
    <div v-if="draftExpanded && dishTotal" class="composer-draft-expanded">
      <div v-for="item in state.draft.items" :key="'ex-' + item.dish_id" class="draft-ex-row">
        <div class="draft-ex-main">
          <div>
            <b>{{ item.name }}</b>
            <small class="meta"> {{ money(item.price_fen * item.quantity) }}</small>
            <button
              v-if="item.allergy_matches?.length && !item.conflict_acknowledged"
              type="button"
              class="draft-ack-btn"
              :disabled="busy"
              @click="emit('changeDish', item.dish_id, 0, true)"
            >确认留选({{ item.allergy_matches.join('/') }})</button>
          </div>
          <div class="summary-stepper">
            <button type="button" aria-label="减少一份" :disabled="busy" @click="emit('changeDish', item.dish_id, -1)">−</button>
            <span>{{ item.quantity }}</span>
            <button
              type="button"
              aria-label="增加一份"
              :disabled="busy || (!!item.allergy_matches?.length && !item.conflict_acknowledged)"
              @click="emit('changeDish', item.dish_id, 1, Boolean(item.conflict_acknowledged))"
            >＋</button>
          </div>
        </div>
        <div v-if="editingNoteDishId === item.dish_id" class="draft-note-edit">
          <input
            v-model="editingNoteText"
            type="text"
            maxlength="40"
            placeholder="输入做法备注，如少油微辣、免香菜"
            @keydown.enter.prevent="saveNote(item.dish_id)"
          />
          <button type="button" class="draft-cta" :disabled="busy" @click="saveNote(item.dish_id)">保存</button>
          <button type="button" class="draft-toggle" @click="editingNoteDishId = null">取消</button>
        </div>
        <div v-else class="draft-ex-sub">
          <span v-if="item.preparation_note" class="draft-note-tag">备注：{{ item.preparation_note }}</span>
          <button type="button" class="draft-note-btn" :disabled="busy" @click="startEditNote(item)">
            {{ item.preparation_note ? '改做法备注' : '+ 加口味/做法备注' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
