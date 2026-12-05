<script setup lang="ts">
import { ref } from 'vue'
import { money } from '../../api/client'

export interface CheckoutModalData {
  visitId: number
  version: number
  tableName: string
  payable: number
  subtotal: number
  discount: number
  discountLabel: string
  discountRateLabel: string
  items: { name: string; quantity: number; price_fen: number }[]
}

export interface ActionPromptData {
  title: string
  description: string
  requireReason: boolean
  confirmLabel: string
  placeholder?: string
}

const props = defineProps<{
  qr: { tableCode: string; sessionId: number; url: string; image: string } | null
  qrFeedback: string
  isLocalOrigin: boolean
  checkout: CheckoutModalData | null
  checkoutFeedback: string
  actionPrompt: ActionPromptData | null
  busy: boolean
}>()

const emit = defineEmits<{
  closeQr: []
  copyLink: []
  closeCheckout: []
  settle: []
  closeActionPrompt: []
  submitActionPrompt: [reason: string]
}>()

const checkoutDialog = ref<HTMLDialogElement | null>(null)
const actionDialog = ref<HTMLDialogElement | null>(null)
const promptReason = ref('')

function showCheckoutModal() {
  checkoutDialog.value?.showModal()
}
function closeCheckoutModal() {
  checkoutDialog.value?.close()
}
function isCheckoutOpen() {
  return Boolean(checkoutDialog.value?.open)
}
function showActionPromptModal() {
  promptReason.value = ''
  actionDialog.value?.showModal()
}
function closeActionPromptModal() {
  actionDialog.value?.close()
  promptReason.value = ''
}
function confirmPrompt() {
  if (props.actionPrompt?.requireReason && !promptReason.value.trim()) return
  emit('submitActionPrompt', promptReason.value.trim())
}
defineExpose({ showCheckoutModal, closeCheckoutModal, isCheckoutOpen, showActionPromptModal, closeActionPromptModal })
</script>

<template>
  <dialog v-if="qr" open class="modal" aria-labelledby="ops-qr-title" @keydown.esc="emit('closeQr')">
    <div class="panel ops-qr">
      <div class="row between"><h2 id="ops-qr-title">{{ qr.tableCode }} 入桌二维码</h2><button class="secondary small" @click="emit('closeQr')">关闭</button></div>
      <img class="table-qr" :src="qr.image" :alt="qr.tableCode + ' 入桌二维码'" width="210" height="210">
      <p>顾客扫描二维码即可进入这桌点餐。</p>
      <p v-if="isLocalOrigin" class="meta">如需同 Wi-Fi 手机真机扫码，请用局域网 IP 访问本页生成二维码。</p>
      <div class="ops-qr-actions"><a :href="qr.url" target="_blank" rel="noopener noreferrer">打开点餐页</a><button class="secondary small" @click="emit('copyLink')">复制入口</button></div>
      <p v-if="qrFeedback" role="status">{{ qrFeedback }}</p>
    </div>
  </dialog>

  <dialog ref="checkoutDialog" class="ops-checkout-dialog" aria-labelledby="ops-checkout-title" @close="emit('closeCheckout')">
    <div v-if="checkout" class="ops-checkout-content">
      <h2 id="ops-checkout-title">{{ checkout.tableName }} · 结账</h2>
      <div v-if="checkout.items.length" class="ops-receipt-lines">
        <div v-for="(item, idx) in checkout.items" :key="idx" class="row between">
          <span>{{ item.name }} × {{ item.quantity }}</span>
          <span>{{ money(item.price_fen * item.quantity) }}</span>
        </div>
        <div class="row between meta"><span>菜品原价</span><span>{{ money(checkout.subtotal) }}</span></div>
        <div v-if="checkout.discount > 0" class="row between meta">
          <span>{{ checkout.discountLabel }} · {{ checkout.discountRateLabel }}</span>
          <span>−{{ money(checkout.discount) }}</span>
        </div>
      </div>
      <div class="ops-checkout-value"><span>本餐应收</span><strong>{{ money(checkout.payable) }}</strong></div>
      <p v-if="checkout.payable > 0">请在现场收到这笔款项后确认关台。</p>
      <p v-else>本餐应收为零，可以直接关台。</p>
      <p v-if="checkoutFeedback" class="notice" role="alert">{{ checkoutFeedback }}</p>
      <div class="ops-checkout-actions">
        <button class="secondary" :disabled="busy" autofocus @click="closeCheckoutModal">取消</button>
        <button class="primary" :disabled="busy" @click="emit('settle')">{{ checkout.payable > 0 ? '确认已收款并关台' : '确认关台' }}</button>
      </div>
    </div>
  </dialog>

  <dialog ref="actionDialog" class="ops-checkout-dialog" aria-labelledby="ops-action-title" @close="emit('closeActionPrompt')">
    <form v-if="actionPrompt" class="ops-checkout-content" @submit.prevent="confirmPrompt">
      <h2 id="ops-action-title">{{ actionPrompt.title }}</h2>
      <p class="meta">{{ actionPrompt.description }}</p>
      <label v-if="actionPrompt.requireReason">
        操作原因
        <input v-model.trim="promptReason" required maxlength="120" :placeholder="actionPrompt.placeholder || '请填写变更原因'" autofocus />
      </label>
      <div class="ops-checkout-actions">
        <button type="button" class="secondary" :disabled="busy" @click="closeActionPromptModal">取消</button>
        <button type="submit" class="primary" :disabled="busy || (actionPrompt.requireReason && !promptReason.trim())">{{ actionPrompt.confirmLabel }}</button>
      </div>
    </form>
  </dialog>
</template>
