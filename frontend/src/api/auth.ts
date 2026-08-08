import { apiPost, apiGet } from './index'
import type { TokenData, UserInfo } from '@/types'

/** 注册 */
export function ath_register(username: string, password: string) {
  return apiPost<TokenData>('/auth/register', { username, password })
}

/** 登录 */
export function ath_login(username: string, password: string) {
  return apiPost<TokenData>('/auth/login', { username, password })
}

/** 获取当前用户信息 */
export function ath_getMe() {
  return apiGet<UserInfo>('/auth/me')
}
