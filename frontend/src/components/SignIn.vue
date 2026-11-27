<script setup lang="ts">
import { computed, ref } from 'vue'
import { api, errorText } from '../api/client'
const props = defineProps<{ role: 'STAFF' | 'KITCHEN' | 'MEMBER'; title: string }>()
const emit = defineEmits<{ signedIn: [token: string] }>()
const member=computed(()=>props.role==='MEMBER')
const username=ref('')
const password=ref('')
const pending=ref(false)
const error=ref('')
async function signIn() {
  pending.value=true
  error.value=''
  try {
    const result=await api<{role:string;token:string}>(member.value ? '/auth/member/login' : '/auth/login',{
      method:'POST',body:{[member.value?'phone':'username']:username.value.trim(),password:password.value},
    })
    if (result.role!==props.role) {
      await api('/auth/logout',{method:'POST',token:result.token})
      error.value='请使用此工作区对应的账号'
      return
    }
    emit('signedIn',result.token)
    password.value=''
  } catch (e) { error.value=errorText(e) } finally { pending.value=false }
}
</script>
<template>
  <form class="panel sign-in" @submit.prevent="signIn">
    <h2>{{ title }}</h2>
    <label>{{ member ? '手机号' : '账号' }}<input v-model="username" required autocomplete="username"
      :inputmode="member ? 'tel' : undefined" :maxlength="member ? 11 : undefined" :pattern="member ? '1[3-9][0-9]{9}' : undefined"
      :placeholder="member ? '请输入手机号' : undefined"></label>
    <label>密码<input v-model="password" required type="password" autocomplete="current-password"></label>
    <p v-if="member" class="meta">初始密码为手机号后六位。</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <button class="primary" :disabled="pending">登录</button>
  </form>
</template>
