<script setup lang="ts">
import { money } from '../../api/client'
import type { Batch, Bill, Item } from '../../types/restaurant'
import { discountName, discountRate } from '../../types/restaurant'

export interface CheckoutResult {
  bill: Bill
  items: Item[]
  batches?: Batch[]
  can_checkout: boolean
  pending_items: number
  draft_item_count: number
}

defineProps<{
  result: CheckoutResult
  checkoutPending: boolean
  canNotify: boolean
  canCancel: boolean
  busy: boolean
  guestCount?: number
}>()

defineEmits<{
  openCart: []
  notifyCheckout: []
  cancelCheckout: []
}>()
</script>

<template>
  <section class="assistant-result checkout-receipt" aria-label="账单结果">
    <div class="row between wrap">
      <b>已下单金额</b>
      <strong>{{ money(result.bill.payable_fen) }}</strong>
    </div>
    <p class="meta">{{ discountName[result.bill.discount_kind] }} · {{ discountRate(result.bill) }}</p>
    <div v-if="result.batches?.length || result.items?.length" class="checkout-ledger">
      <template v-if="result.batches?.length">
        <div v-for="(batch, bIdx) in result.batches" :key="batch.id" class="ledger-batch">
          <div class="ledger-batch-title">第 {{ bIdx + 1 }} 批 · 堂食统一记账</div>
          <div v-for="item in batch.items" :key="`${batch.id}-${item.dish_id}`" class="ledger-row">
            <span>{{ item.name }} × {{ item.quantity }}</span>
            <span>{{ money(item.price_fen * item.quantity) }}</span>
          </div>
        </div>
      </template>
      <template v-else>
        <div v-for="item in result.items" :key="item.dish_id" class="ledger-row">
          <span>{{ item.name }} × {{ item.quantity }}</span>
          <span>{{ money(item.price_fen * item.quantity) }}</span>
        </div>
      </template>
      <div class="ledger-totals">
        <div class="ledger-row meta"><span>菜品原价合计</span><span>{{ money(result.bill.subtotal_fen) }}</span></div>
        <div v-if="result.bill.discount_fen" class="ledger-row ledger-discount">
          <span>优惠减免</span><span>−{{ money(result.bill.discount_fen) }}</span>
        </div>
        <div class="ledger-row ledger-payable"><span>本桌统一应付</span><b>{{ money(result.bill.payable_fen) }}</b></div>
        <div v-if="guestCount && guestCount > 1 && result.bill.payable_fen > 0" class="ledger-row meta">
          <span>AA / 人均分摊参考（{{ guestCount }} 位）</span>
          <span>约 {{ money(Math.round(result.bill.payable_fen / guestCount)) }} / 位</span>
        </div>
      </div>
    </div>
    <p v-if="result.draft_item_count" class="order-warning">仍有待下单菜品，请检查当前餐单。</p>
    <p v-if="result.pending_items && !checkoutPending" class="meta">本次核单时有 {{ result.pending_items }} 道待送达。</p>
    <p v-if="checkoutPending" class="meta">已通知前台来结账，请等候。</p>
    <div class="row wrap">
      <button class="workspace-button pale" @click="$emit('openCart')">查看当前餐单</button>
      <button v-if="canNotify" class="workspace-button" :disabled="busy" @click="$emit('notifyCheckout')">通知前台结账</button>
      <button v-if="canCancel" class="workspace-button pale" :disabled="busy" @click="$emit('cancelCheckout')">取消结账通知</button>
    </div>
  </section>
</template>
