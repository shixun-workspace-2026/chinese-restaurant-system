import { ref } from 'vue'
import { defineStore } from 'pinia'
import { ApiError, api, errorText } from '../api/client'
import type { MemberProfile } from '../types/restaurant'

const MEMBER_KEY = 'restaurantMember'

export const useMemberStore = defineStore('member', () => {
  const token = ref(localStorage.getItem(MEMBER_KEY) || '')
  const profile = ref<MemberProfile | null>(null)
  const loading = ref(false)
  const error = ref('')

  function setToken(value: string) {
    token.value = value
    if (value) localStorage.setItem(MEMBER_KEY, value)
    else localStorage.removeItem(MEMBER_KEY)
  }

  async function loadProfile() {
    if (!token.value) {
      profile.value = null
      return null
    }
    const activeToken = token.value
    loading.value = true
    error.value = ''
    try {
      const data = await api<MemberProfile>('/member/profile', { token: activeToken })
      if (token.value === activeToken) profile.value = data
      return data
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && token.value === activeToken) {
        setToken('')
        profile.value = null
      }
      error.value = errorText(err)
      return null
    } finally {
      loading.value = false
    }
  }

  async function login(phone: string, password: string) {
    const res = await api<{ token: string }>('/auth/member/login', {
      method: 'POST',
      body: { phone: phone.trim(), password },
    })
    setToken(res.token)
    await loadProfile()
    return res.token
  }

  async function register(phone: string, password = '') {
    const res = await api<{ token: string }>('/auth/member/register', {
      method: 'POST',
      body: { phone: phone.trim(), password },
    })
    setToken(res.token)
    await loadProfile()
    return res.token
  }

  function signOut() {
    const old = token.value
    setToken('')
    profile.value = null
    if (old) void api('/auth/logout', { method: 'POST', token: old }).catch(() => {})
  }

  return {
    token,
    profile,
    loading,
    error,
    setToken,
    loadProfile,
    login,
    register,
    signOut,
  }
})
