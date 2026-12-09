export interface Taste { id: number; name: string }
export interface TasteGroup { id:number; name:string; taste_ids:number[] }
export const tasteGroupNames: Record<string,string> = {
  清淡:'清淡',清鲜:'清淡',
  咸鲜:'咸鲜',咸香:'咸鲜',咸甜:'咸鲜',腊香:'咸鲜',
  香辣:'香辣',鲜辣:'香辣',酸辣:'香辣',麻辣:'香辣',微辣:'香辣',
  酸甜:'酸甜',
  酱香:'酱香',葱香:'酱香',蒜香:'酱香',发酵香:'酱香',
  甜口:'甜口',奶香:'甜口',
  清香:'清香',茶香:'清香',果香:'清香',笋香:'清香',糟香:'清香',
}
export interface Flag { code: string; name: string }
export interface Exclusion { code: string; kind: 'ALLERGY' | 'AVOID' }
export interface RecommendationContext { cuisine: string | null; avoid_spicy:boolean; guest_count:number; budget_fen:number|null; is_member:boolean; taste_ids:number[]; exclusions:Exclusion[] }
export interface Dish {
  id: number; dish_code: string; name: string; cuisine: string; menu_category: string; meal_slot: string;
  price_fen: number; serving_unit: string; image_path: string | null; image_license: string | null;
  available_qty: number; is_listed: number | boolean; version_no: number; stock_updated_at: string | null;
  issue: string | null; composition: string; tastes: Taste[]; taste_groups?: string[]; allergens: string[]; diet_matches?: string[]; verified_recipe: boolean;
  allergy_matches?: string[];
}
export interface Item {
  id: number; dish_id: number; name: string; quantity: number; price_fen: number;
  kitchen_state: string; state_version: number; resolution_reason: string | null; diet_matches?:string[];
  allergy_matches?: string[];
}
export interface Draft { id: number | null; draft_version: number; items: Item[] }
export interface Batch { id: number; status: string; items: Item[]; return_reason: string | null; changes: {dish_id:number|null;code:string;detail:string;current_price_fen?:number;available_qty?:number}[] }
export interface RequestRow { id: number; request_kind: string; status: string; order_item_id?:number|null; dish_name?: string }
export interface Visit { id: number; table_code: string; display_name: string; business_date: string; guest_count: number; budget_fen: number | null; dining_context: string; preferred_cuisine:string|null; avoid_spicy:boolean; taste_ids: number[]; taste_groups?: string[]; exclusions: Exclusion[]; bill_version: number; is_member: boolean; phone_bound: boolean }
export interface Bill {
  subtotal_fen: number; discount_fen: number; payable_fen: number; rate_percent: number;
  discount_kind: 'GUEST' | 'GUEST_STANDARD' | 'GUEST_TUESDAY' | 'MEMBER' | 'MEMBER_TUESDAY';
}
export interface MemberHistory {
  id: number; display_name: string; total_fen: number; closed_at: string;
  bill?: Bill | null; batches?: Batch[];
}
export interface MemberProfile {
  phone?: string | null; taste_ids: number[]; history: MemberHistory[];
}
export interface AiTraceItem {
  event_code: string
  label: string
  dish_name: string | null
  evidence_ref: string | null
  happened_at: string
}
export interface StaffProfile {
  id: number
  username: string
  role: string
  staff_tier?: 'MANAGER' | 'CLERK' | string | null
  capabilities: string[]
}
export interface SettlementRow {
  session_id: number; table_code: string; display_name: string; business_date: string;
  guest_count: number; is_member: number | boolean; opened_at: string; closed_at: string;
  subtotal_fen: number; discount_fen: number; payable_fen: number; rate_percent: number;
  discount_kind: Bill['discount_kind'] | null; collected_by_name: string | null;
  items: { name: string; quantity: number; price_fen: number }[];
  ai_traces?: AiTraceItem[];
}
export interface SettlementsResponse {
  business_date: string | null;
  summary: { closed_count: number; paid_count: number; subtotal_fen: number; discount_fen: number; payable_fen: number };
  rows: SettlementRow[];
}
export const discountName: Record<Bill['discount_kind'],string> = {
  GUEST:'顾客优惠', GUEST_STANDARD:'普通顾客', GUEST_TUESDAY:'周二顾客优惠', MEMBER:'会员优惠', MEMBER_TUESDAY:'周二会员日',
}
export const discountRate = (bill: Bill) => bill.rate_percent===100 ? '原价' : (bill.rate_percent/10).toLocaleString('zh-CN',{maximumFractionDigits:1})+'折'
export const discountedFen = (subtotalFen: number, ratePercent: number) => Math.floor((subtotalFen * ratePercent + 50) / 100)
export interface VisitState { visit: Visit; diet_notes: {name:string;exclusion_kind:string}[]; draft: Draft; batches: Batch[]; requests: RequestRow[]; confirmed_total_fen: number; bill: Bill; estimated_bill: Bill; ai_traces?: AiTraceItem[] }
export interface PlanLine { dish_id: number; name: string; quantity: number; price_fen: number }
export interface Plan {
  status: string; options: (Dish & { completion?: PlanLine[] })[]; items: PlanLine[];
  suggested_total_fen: number; over_budget_fen?:number; confirmed_total_fen: number; difference_fen: number; message: string;
  estimated_bill?: Bill;
  context: RecommendationContext;
  adoptable: boolean;
  taste_coverage?: {requested:string[];picked:string[];missing:string[]};
  draft_id: number | null; draft_version: number; next_slot: string;
  changes: { before: PlanLine | null; after: PlanLine | null }[];
}
export interface Evidence {
  dish: { id: number; name: string }; status: string;
  lots: { lot_code: string; origin_label: string; received_on: string; public_label: string }[];
  ingredients: {name: string; usage_kind: string}[]; allergens: string[];
  evidence: { id: number; title: string; summary: string; source_url: string | null; evidence_ref: string | null; kind: string }[];
}
export const labels: Record<string,string> = {
  MAIN:'荤菜', VEGETABLE:'素菜', SOUP:'汤羹', COLD:'凉菜', SNACK:'小吃', DESSERT:'甜品', DRINK:'饮品', STAPLE:'主食', MEAT:'荤菜', EXTRA:'加配',
  DRAFT:'草稿', SUBMITTED:'待确认', CONFIRMED:'已确认', RETURNED:'已退回', PENDING:'待处理', DONE:'已处理',
  QUEUED:'待制作', COOKING:'制作中', READY:'待上菜', SERVED:'已上菜', CANCELLED:'已取消', ABORTED:'终止出品',
  WATER:'加水', CHILD_CHAIR:'儿童椅', SERVING_CHOPSTICKS:'公筷', REMIND_DISH:'催菜', CHECKOUT:'请求结账', OTHER:'其他服务',
  OUT_OF_STOCK:'已售罄', NOT_LISTED:'已下架', EXCLUSION_CONFLICT:'过敏原冲突', ALLERGEN_UNVERIFIED:'待店员核实',
  PRICE_CHANGED:'价格变化', STOCK_CHANGED:'供餐有变化', BUDGET_EXCEEDED:'超出预算',
}

export interface ConflictWarning {
  type: 'ALLERGY' | 'AVOID' | 'SPICY' | 'CUISINE' | string
  label: string
  detail: string
  blocking?: boolean
}

export interface ReminderEntry {
  dish_id: number
  dish_name: string
  type: string
  label: string
  detail: string
  message: string
}

export interface ModifierOption {
  id: number
  option_name: string
  price_delta_fen: number
  is_default: boolean
}

export interface ModifierGroup {
  id: number
  group_name: string
  is_required: boolean
  max_select: number
  options: ModifierOption[]
}

export interface SelectedModifier {
  option_id: number
  group_name: string
  option_name: string
  price_delta_fen: number
}

export interface Dish {
  conflict_warnings?: (ConflictWarning | string)[]
  modifier_groups?: ModifierGroup[]
}

export function stripNotePrefixes(note?: string | null): string {
  let clean = (note || '').trim()
  let prev = ''
  while (clean && clean !== prev) {
    prev = clean
    clean = clean.replace(/^\[(?:已确认提醒|规格)\][^·｜]*(?:[·｜]\s*|$)/, '').trim()
  }
  return clean
}

export interface Item {
  preparation_note?: string | null
  conflict_acknowledged?: boolean
  modifiers?: SelectedModifier[]
  modifier_option_ids?: number[]
  modifier_delta_fen?: number
}

export interface Plan {
  reminders?: (ReminderEntry | string)[]
  qa_override?: boolean
}

export interface AgentConfigStatus {
  configured: boolean
  mode: 'MODEL' | 'LOCAL'
  base_url: string
  model_name: string
  has_api_key: boolean
  source: 'runtime' | 'env' | 'none' | string
}

export interface AgentTestResult {
  ok: boolean
  latency_ms: number
  model_name: string
  reply_preview?: string
  error?: string
}
