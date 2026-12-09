<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { errorText, money } from '../api/client'
import { useCatalogStore } from '../stores/catalog'
import { useTableStore } from '../stores/table'
import { discountName, labels } from '../types/restaurant'

const table = useTableStore()
const catalog = useCatalogStore()

const inviteCode = ref('')
const bindBusy = ref(false)
const actionBusy = ref(false)
const localError = ref('')
const localNotice = ref('')
const editingNoteId = ref<number | null>(null)
const draftNoteText = ref('')

const draftItems = computed(() => table.state?.draft.items || [])
const bill = computed(() => table.state?.estimated_bill || table.state?.bill)

function allergyForDish(item: (typeof draftItems.value)[number]) {
  if (item.allergy_matches?.length) return item.allergy_matches
  return catalog.dishById(item.dish_id)?.allergy_matches || []
}

function avoidForDish(item: (typeof draftItems.value)[number]) {
  if (item.diet_matches?.length) return item.diet_matches
  return catalog.dishById(item.dish_id)?.diet_matches || []
}

function conflictForDish(item: (typeof draftItems.value)[number]) {
  const matched: string[] = []
  const allergies = allergyForDish(item)
  const avoids = avoidForDish(item)
  if (allergies.length) matched.push(`过敏：${allergies.join('、')}`)
  if (avoids.length) matched.push(`忌口：${avoids.join('、')}`)
  return matched
}

async function bindTable() {
  if (!inviteCode.value.trim()) {
    localError.value = '请输入桌号（如 T01）或粘贴点餐二维码链接'
    return
  }
  bindBusy.value = true
  localError.value = ''
  localNotice.value = ''
  try {
    await table.joinByCode(inviteCode.value)
    inviteCode.value = ''
  } catch (err) {
    localError.value = errorText(err)
  } finally {
    bindBusy.value = false
  }
}

async function stepQty(dishId: number, delta: number) {
  actionBusy.value = true
  localError.value = ''
  try {
    await table.changeItemQty(dishId, delta)
  } catch (err) {
    localError.value = errorText(err)
  } finally {
    actionBusy.value = false
  }
}

async function confirmConflict(dishId: number) {
  actionBusy.value = true
  localError.value = ''
  try {
    await table.updateItemMeta(dishId, { acknowledge_conflicts: true })
    localNotice.value = '已确认忌口/过敏提醒，将通知后厨注意分盛与加工'
  } catch (err) {
    localError.value = errorText(err)
  } finally {
    actionBusy.value = false
  }
}

function startNoteEdit(dishId: number, current?: string | null) {
  editingNoteId.value = dishId
  draftNoteText.value = (current || '').replace(/^\[已确认提醒\][^·｜]*?(?:[·｜]\s*)?/, '').trim()
}

async function saveNoteEdit(dishId: number) {
  actionBusy.value = true
  localError.value = ''
  try {
    await table.updateItemMeta(dishId, { note: draftNoteText.value })
    editingNoteId.value = null
  } catch (err) {
    localError.value = errorText(err)
  } finally {
    actionBusy.value = false
  }
}

async function submitOrder() {
  if (draftItems.value.some((i) => allergyForDish(i).length && !i.conflict_acknowledged)) {
    localError.value = '请先确认过敏原提醒留选，或移除过敏原冲突菜品后再送厨'
    return
  }
  actionBusy.value = true
  localError.value = ''
  localNotice.value = ''
  try {
    await table.submitDraft()
    localNotice.value = '订单已直接送往后厨制作，可查看制作进度'
  } catch (err) {
    localError.value = errorText(err)
  } finally {
    actionBusy.value = false
  }
}
</script>

<template>
  <div v-if="table.cartDrawerOpen" class="global-cart-backdrop" @click.self="table.closeCart()">
    <aside class="global-cart-drawer" role="dialog" aria-modal="true" aria-label="本桌点餐草稿">
      <header class="gcart-head">
        <div>
          <h2>本桌点餐清单</h2>
          <small v-if="table.state">
            {{ table.state.visit.display_name }}（{{ table.state.visit.table_code }}）·
            {{ table.state.visit.guest_count }} 人 · {{ discountName[table.state.bill.discount_kind] || '标准计价' }}
          </small>
          <small v-else>绑定空桌桌号或扫描已开桌二维码，可跨页面实时选菜同步</small>
        </div>
        <button type="button" class="gcart-close" aria-label="关闭抽屉" @click="table.closeCart()">✕</button>
      </header>

      <div class="gcart-body">
        <p v-if="localError || table.error" class="gcart-alert is-error">{{ localError || table.error }}</p>
        <p v-if="localNotice" class="gcart-alert is-ok">{{ localNotice }}</p>

        <section v-if="!table.state" class="gcart-bind-box">
          <strong>当前未绑定餐桌</strong>
          <p>输入空闲桌号（如 DEMO-GUEST）可立即开台，或粘贴前厅已开桌的邀请二维码链接同桌合点。</p>
          <form class="gcart-bind-form" @submit.prevent="bindTable">
            <input v-model="inviteCode" placeholder="例如：DEMO-GUEST 或扫码链接" maxlength="200" />
            <button type="submit" :disabled="bindBusy">{{ bindBusy ? '连接中…' : '绑定餐桌' }}</button>
          </form>
          <div v-if="catalog.demoMode" class="gcart-demo-chips">
            <small>空闲演示桌快捷开台（已开桌请从前厅扫码入桌）：</small>
            <div>
              <button v-for="code in ['DEMO-GUEST', 'DEMO-G2']" :key="code" type="button" :disabled="bindBusy" @click="inviteCode = code; bindTable()">{{ code }}</button>
            </div>
          </div>
        </section>

        <template v-else>
          <div v-if="!draftItems.length" class="gcart-empty">
            <strong>餐单草稿空空如也</strong>
            <p>可以从「首页特色」、<RouterLink to="/menu" @click="table.closeCart()">「完整菜单」</RouterLink> 或与 <RouterLink to="/order" @click="table.closeCart()">「AI 助手」</RouterLink> 对话选购菜品。</p>
          </div>

          <div v-else class="gcart-list">
            <article v-for="item in draftItems" :key="item.dish_id" class="gcart-row">
              <div class="gcart-row-top">
                <RouterLink :to="`/dish/${item.dish_id}`" class="gcart-name" @click="table.closeCart()">
                  {{ item.name }}
                </RouterLink>
                <span class="gcart-price">{{ money(item.price_fen * item.quantity) }}</span>
              </div>

              <div v-if="conflictForDish(item).length" class="gcart-warning">
                <span>⚠️ 含{{ conflictForDish(item).join('、') }}</span>
                <button
                  v-if="allergyForDish(item).length && !item.conflict_acknowledged"
                  type="button"
                  :disabled="actionBusy"
                  @click="confirmConflict(item.dish_id)"
                >
                  确认提醒并留选
                </button>
                <strong v-else-if="allergyForDish(item).length" class="ack-tag">已确认分盛</strong>
              </div>

              <p v-if="item.preparation_note && editingNoteId !== item.dish_id" class="gcart-note-view">
                备注：{{ item.preparation_note }}
              </p>

              <div v-if="editingNoteId === item.dish_id" class="gcart-note-editor">
                <input v-model="draftNoteText" placeholder="例：少油少辣、分开盛放" maxlength="120" />
                <button type="button" :disabled="actionBusy" @click="saveNoteEdit(item.dish_id)">保存</button>
                <button type="button" class="pale" @click="editingNoteId = null">取消</button>
              </div>

              <div class="gcart-row-actions">
                <button type="button" class="note-btn" @click="startNoteEdit(item.dish_id, item.preparation_note)">
                  {{ item.preparation_note ? '改备注' : '+ 加备注' }}
                </button>
                <div class="qty-box">
                  <button type="button" :disabled="actionBusy" @click="stepQty(item.dish_id, -1)">−</button>
                  <span>{{ item.quantity }}</span>
                  <button type="button" :disabled="actionBusy" @click="stepQty(item.dish_id, 1)">+</button>
                </div>
              </div>
            </article>
          </div>

          <div v-if="table.confirmedCount" class="gcart-confirmed-tip">
            本桌已有 <b>{{ table.confirmedCount }}</b> 份菜品已送往后厨制作 ·
            <RouterLink to="/order" @click="table.closeCart()">查看进度与结账</RouterLink>
          </div>
        </template>
      </div>

      <footer v-if="table.state" class="gcart-foot">
        <div v-if="bill" class="gcart-total">
          <div>
            <span>含草稿预估应付（{{ labels[table.state.bill.discount_kind] || discountName[table.state.bill.discount_kind] }}）</span>
            <small v-if="bill.discount_fen">已省 {{ money(bill.discount_fen) }}</small>
          </div>
          <strong>{{ money(bill.payable_fen) }}</strong>
        </div>
        <div class="gcart-actions">
          <RouterLink to="/order" class="gcart-btn secondary" @click="table.closeCart()">进入 AI 点餐台</RouterLink>
          <button
            v-if="draftItems.length"
            type="button"
            class="gcart-btn primary"
            :disabled="actionBusy"
            @click="submitOrder"
          >
            {{ actionBusy ? '提交中…' : '立即提交下单' }}
          </button>
        </div>
      </footer>
    </aside>
  </div>
</template>
