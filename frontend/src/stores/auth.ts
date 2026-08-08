import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { UserInfo, TokenData } from '@/types'
import { ath_login, ath_register, ath_getMe } from '@/api/auth'

export const useAuthStore = defineStore('auth', () => {
  // ── State ───────────────────────────────
  const user = ref<UserInfo | null>(null)
  const token = ref<string | null>(localStorage.getItem('token'))
  const loading = ref(false)

  // ── Getters ─────────────────────────────
  const isLoggedIn = computed(() => !!token.value && !!user.value)

  // ── Actions ─────────────────────────────
  async function login(username: string, password: string) {
    loading.value = true
    try {
      // 后端直接返回 {access_token, token_type}，无外包装
      const res = await ath_login(username, password) as unknown as TokenData
      token.value = res.access_token
      localStorage.setItem('token', res.access_token)
      await fetchUser()
      return res
    } finally {
      loading.value = false
    }
  }

  async function register(username: string, password: string) {
    loading.value = true
    try {
      // 后端直接返回 {access_token, token_type}，无外包装
      const res = await ath_register(username, password) as unknown as TokenData
      token.value = res.access_token
      localStorage.setItem('token', res.access_token)
      await fetchUser()
      return res
    } finally {
      loading.value = false
    }
  }

  async function fetchUser() {
    try {
      // 后端直接返回 {id, username}，无外包装
      const res = await ath_getMe() as unknown as UserInfo
      user.value = res
      localStorage.setItem('user', JSON.stringify(res))
    } catch {
      logout()
    }
  }

  function logout() {
    token.value = null
    user.value = null
    localStorage.removeItem('token')
    localStorage.removeItem('user')
  }

  function restoreUser() {
    const cached = localStorage.getItem('user')
    if (cached) {
      try {
        user.value = JSON.parse(cached)
      } catch {
        // ignore
      }
    }
  }

  return {
    user,
    token,
    loading,
    isLoggedIn,
    login,
    register,
    fetchUser,
    logout,
    restoreUser,
  }
})
