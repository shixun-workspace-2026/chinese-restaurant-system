import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { money } from '../../src/api/client'
import DraftCapsuleBar from '../../src/components/guest/DraftCapsuleBar.vue'
import CheckoutLedgerCard from '../../src/components/guest/CheckoutLedgerCard.vue'
import GuestSummaryRail from '../../src/components/guest/GuestSummaryRail.vue'
import StaffAiConfigPanel from '../../src/components/staff/StaffAiConfigPanel.vue'
import type { VisitState } from '../../src/types/restaurant'

const mockState: VisitState = {
  visit: {
    id: 1,
    table_code: 'T01',
    display_name: '01 桌',
    business_date: '2026-12-04',
    guest_count: 4,
    budget_fen: 20000,
    dining_context: '朋友聚餐',
    preferred_cuisine: null,
    avoid_spicy: false,
    taste_ids: [],
    exclusions: [],
    bill_version: 1,
    is_member: false,
    phone_bound: false,
  },
  diet_notes: [],
  draft: {
    id: 10,
    draft_version: 2,
    items: [
      {
        id: 1,
        dish_id: 2,
        name: '麻婆豆腐',
        quantity: 2,
        price_fen: 4400,
        kitchen_state: 'PENDING',
        state_version: 1,
        resolution_reason: null,
        preparation_note: '[规格] 大份加量(+¥12) · 少油',
      },
    ],
  },
  batches: [],
  requests: [],
  confirmed_total_fen: 0,
  bill: { subtotal_fen: 0, discount_fen: 0, payable_fen: 0, rate_percent: 100, discount_kind: 'GUEST_STANDARD' },
  estimated_bill: { subtotal_fen: 8800, discount_fen: 0, payable_fen: 8800, rate_percent: 100, discount_kind: 'GUEST_STANDARD' },
}

describe('API money helper', () => {
  it('formats cents cleanly', () => {
    expect(money(3200)).toBe('¥32')
    expect(money(4450)).toBe('¥44.5')
  })
})

describe('DraftCapsuleBar', () => {
  it('renders pending draft count, expands line items, and strips spec prefix cleanly', async () => {
    const wrapper = mount(DraftCapsuleBar, {
      props: {
        state: mockState,
        dishTotal: 2,
        confirmedDishTotal: 0,
        hasConfirmedOrder: false,
        estimated: 8800,
        draftCanSubmit: true,
        busy: false,
      },
    })
    expect(wrapper.text()).toContain('待送厨 2 份')
    expect(wrapper.text()).toContain('¥88')
    await wrapper.find('.draft-toggle').trigger('click')
    expect(wrapper.find('.composer-draft-expanded').exists()).toBe(true)
    expect(wrapper.text()).toContain('麻婆豆腐')
    await wrapper.find('.draft-note-btn').trigger('click')
    const input = wrapper.find('.draft-note-edit input')
    expect((input.element as HTMLInputElement).value).toBe('少油')
  })
})

describe('CheckoutLedgerCard', () => {
  it('displays itemized batch ledger and per-guest split reference', () => {
    const wrapper = mount(CheckoutLedgerCard, {
      props: {
        result: {
          bill: { subtotal_fen: 10000, discount_fen: 1200, payable_fen: 8800, rate_percent: 88, discount_kind: 'MEMBER' },
          items: [],
          batches: [
            {
              id: 5,
              status: 'CONFIRMED',
              return_reason: null,
              changes: [],
              items: [
                { id: 1, dish_id: 2, name: '麻婆豆腐', quantity: 2, price_fen: 5000, kitchen_state: 'SERVED', state_version: 2, resolution_reason: null },
              ],
            },
          ],
          can_checkout: true,
          pending_items: 0,
          draft_item_count: 0,
        },
        checkoutPending: false,
        canNotify: true,
        canCancel: false,
        busy: false,
        guestCount: 4,
      },
    })
    expect(wrapper.text()).toContain('第 1 批')
    expect(wrapper.text()).toContain('¥88')
    expect(wrapper.text()).toContain('AA / 人均分摊参考（4 位）')
    expect(wrapper.text()).toContain('约 ¥22 / 位')
    expect(wrapper.text()).toContain('通知前台结账')
  })
})

describe('GuestSummaryRail', () => {
  it('displays table overview, draft line items, and estimated total', () => {
    const wrapper = mount(GuestSummaryRail, {
      props: {
        state: mockState,
        dishTotal: 2,
        estimated: 8800,
        busy: false,
      },
    })
    expect(wrapper.text()).toContain('01 桌 概览')
    expect(wrapper.text()).toContain('麻婆豆腐')
    expect(wrapper.text()).toContain('预计应付')
    expect(wrapper.text()).toContain('¥88')
  })
})

describe('StaffAiConfigPanel', () => {
  it('keeps secret key blank in DOM even when stored server-side and renders online badge', () => {
    const wrapper = mount(StaffAiConfigPanel, {
      props: {
        modelValue: {
          base_url: 'https://api.deepseek.com/v1',
          model_name: 'deepseek-chat',
          api_key: '',
          keep_existing_key: true,
        },
        aiStatus: {
          configured: true,
          mode: 'MODEL',
          base_url: 'https://api.deepseek.com/v1',
          model_name: 'deepseek-chat',
          has_api_key: true,
          source: 'runtime',
        },
        aiTestResult: null,
        busy: false,
        isDemo: true,
        defaultModel: 'deepseek-chat',
      },
    })
    expect(wrapper.text()).toContain('大模型在线 (deepseek-chat)')
    const pwd = wrapper.find('input[type="password"]')
    expect((pwd.element as HTMLInputElement).value).toBe('')
  })
})
