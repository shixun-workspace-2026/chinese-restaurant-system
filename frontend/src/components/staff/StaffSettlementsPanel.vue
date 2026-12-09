<script setup lang="ts">
import { money } from '../../api/client'
import type { SettlementsResponse } from '../../types/restaurant'
import { discountName } from '../../types/restaurant'

defineProps<{
  settlementData: SettlementsResponse | null
}>()
</script>

<template>
  <section class="ops-settlements" aria-label="营收账单">
    <div v-if="settlementData" class="ops-settlement-summary">
      <div class="ops-summary-tile"><span>已关台餐次</span><strong>{{ settlementData.summary.closed_count }} 桌</strong></div>
      <div class="ops-summary-tile"><span>菜品原价合计</span><strong>{{ money(settlementData.summary.subtotal_fen) }}</strong></div>
      <div class="ops-summary-tile"><span>折扣优惠让利</span><strong>−{{ money(settlementData.summary.discount_fen) }}</strong></div>
      <div class="ops-summary-tile"><span>实收营收总额</span><strong>{{ money(settlementData.summary.payable_fen) }}</strong></div>
    </div>
    <div v-if="settlementData?.rows.length" class="ops-settlement-list">
      <article v-for="row in settlementData.rows" :key="row.session_id" class="ops-settlement-card">
        <div class="row between wrap">
          <div class="row wrap">
            <b>{{ row.display_name }}</b>
            <span class="meta">{{ row.guest_count }} 人</span>
            <span v-if="row.is_member" class="ops-member-chip">会员</span>
            <span v-if="row.discount_kind" class="ops-state">{{ discountName[row.discount_kind] }}</span>
          </div>
          <div class="row">
            <span v-if="row.closed_at" class="meta">{{ row.closed_at.slice(0, 16).replace('T', ' ') }}</span>
            <strong>{{ money(row.payable_fen) }}</strong>
          </div>
        </div>
        <p class="meta">原价 {{ money(row.subtotal_fen) }} · 优惠 {{ money(row.discount_fen) }} · 实收 {{ money(row.payable_fen) }}<span v-if="row.collected_by_name"> · 收款人 {{ row.collected_by_name }}</span></p>
        <div v-if="row.items?.length" class="tags">
          <span v-for="(item, idx) in row.items" :key="idx" class="tag">{{ item.name }} × {{ item.quantity }}</span>
        </div>
        <details v-if="row.ai_traces?.length" class="ops-disclosure">
          <summary>本餐 AI 工具与依据轨迹（{{ row.ai_traces.length }} 项 · 已脱敏）</summary>
          <div class="ops-audit" style="padding:8px 0 0">
            <p v-for="(trace, tIdx) in row.ai_traces" :key="tIdx">
              <time>{{ trace.happened_at.slice(11, 19) }}</time>
              <b>{{ trace.label }}</b>
              <span v-if="trace.dish_name">菜品：{{ trace.dish_name }}</span>
              <span v-if="trace.evidence_ref">依据/状态：{{ trace.evidence_ref }}</span>
            </p>
          </div>
        </details>
      </article>
    </div>
    <p v-else class="ops-empty">暂无已关台消费记录。</p>
  </section>
</template>
