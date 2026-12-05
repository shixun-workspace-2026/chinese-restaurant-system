import type { Batch, Bill, Dish, Plan, RecommendationContext, RequestRow } from '../../types/restaurant'

export type GuestPanel = 'cart' | 'progress' | 'settings' | 'member' | 'evidence' | 'phone'

export type ItemSelection = {
  dish_id: number
  quantity: number
  note?: string
  acknowledge_conflicts?: boolean
  modifier_option_ids?: number[]
}

export type Effect = {
  tool: string
  result?: unknown
  context?: RecommendationContext
  reminders?: string[]
}

export type AgentReply = { text: string; mode: string; effects: Effect[] }

export type Chat = { role: 'guest' | 'assistant'; text: string; effects?: Effect[] }

export type Profile = {
  taste_ids: number[]
  history: { id: number; display_name: string; total_fen: number; closed_at: string }[]
}

export type DraftCardResult = {
  draft_id: number
  draft_version: number
  items: {
    id: number
    dish_id: number
    name: string
    quantity: number
    price_fen: number
    kitchen_state: string
    state_version: number
    resolution_reason: string | null
    preparation_note?: string | null
    allergy_matches?: string[]
    diet_matches?: string[]
    conflict_acknowledged?: boolean
  }[]
  before?: ItemSelection[]
  is_undo?: boolean
  estimated_bill?: Bill
  over_budget_fen?: number
  can_submit?: boolean
  conflicts?: Batch['changes']
}

export type ClarifyResult = { query: string; options: Dish[] }
export type MealProgress = { batches: Batch[]; requests: RequestRow[] }
export type ServiceProposal = {
  request_kind: string
  order_item_id?: number
  evidence?: { title: string; summary: string; evidence_ref: string }
}

export type GuestPlan = Plan
