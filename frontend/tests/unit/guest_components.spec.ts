import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { money } from '../../src/api/client'
import DraftCapsuleBar from '../../src/components/guest/DraftCapsuleBar.vue'
import CheckoutLedgerCard from '../../src/components/guest/CheckoutLedgerCard.vue'
import GuestSummaryRail from '../../src/components/guest/GuestSummaryRail.vue'
import StaffAiConfigPanel from '../../src/components/staff/StaffAiConfigPanel.vue'
import StaffSettlementsPanel from '../../src/components/staff/StaffSettlementsPanel.vue'
import { discountedFen, type VisitState } from '../../src/types/restaurant'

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

  it('requires two-step confirmation before emitting submit from draft bar', async () => {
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
    const firstSubmit = wrapper.findAll('button').find((btn) => btn.text() === '一键送厨')
    expect(firstSubmit?.exists()).toBe(true)
    await firstSubmit!.trigger('click')
    expect(wrapper.emitted('submitOrder')).toBeFalsy()
    expect(wrapper.text()).toContain('立即送厨')
    const confirmSubmit = wrapper.findAll('button').find((btn) => btn.text() === '立即送厨')
    expect(confirmSubmit?.exists()).toBe(true)
    await confirmSubmit!.trigger('click')
    expect(wrapper.emitted('submitOrder')).toHaveLength(1)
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

describe('StaffSettlementsPanel and billing parity', () => {
  it('renders anonymized AI trace disclosure and matches backend integer rounding', () => {
    expect(discountedFen(5800, 79)).toBe(4582)
    expect(discountedFen(5800, 90)).toBe(5220)
    const wrapper = mount(StaffSettlementsPanel, {
      props: {
        settlementData: {
          business_date: '2026-12-07',
          summary: { closed_count: 1, paid_count: 1, subtotal_fen: 5800, discount_fen: 1218, payable_fen: 4582 },
          rows: [
            {
              session_id: 12,
              table_code: 'T01',
              display_name: '01 桌',
              business_date: '2026-12-07',
              guest_count: 2,
              is_member: true,
              opened_at: '2026-12-07T11:00:00',
              closed_at: '2026-12-07T12:10:00',
              subtotal_fen: 5800,
              discount_fen: 1218,
              payable_fen: 4582,
              rate_percent: 79,
              discount_kind: 'MEMBER_TUESDAY',
              collected_by_name: 'staff',
              items: [{ name: '白切鸡', quantity: 1, price_fen: 5800 }],
              ai_traces: [
                {
                  event_code: 'AI_EVIDENCE_QUERY',
                  label: '核验配料/溯源证据',
                  dish_name: '白切鸡',
                  evidence_ref: 'VERIFIED',
                  happened_at: '2026-12-07T11:05:00',
                },
              ],
            },
          ],
        },
      },
    })
    expect(wrapper.text()).toContain('本餐 AI 工具与依据轨迹（1 项 · 已脱敏）')
    expect(wrapper.text()).toContain('核验配料/溯源证据')
    expect(wrapper.text()).toContain('白切鸡')
  })
})
