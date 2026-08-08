import { defineStore } from 'pinia'
import { ref } from 'vue'

export type AppTheme = 'light' | 'dark'
export type FontSizeKey = 'small' | 'standard' | 'large' | 'xlarge'

const SET_THEME_KEY = 'examapp_theme'
const SET_FONT_KEY = 'examapp_font_size'

function applyTheme(theme: AppTheme) {
  document.documentElement.setAttribute('data-theme', theme)
}

function applyFontSize(size: FontSizeKey) {
  document.documentElement.setAttribute('data-font-size', size)
}

export const useSettingsStore = defineStore('settings', () => {
  // ── State ───────────────────────────────
  const theme = ref<AppTheme>(
    (localStorage.getItem(SET_THEME_KEY) as AppTheme) || 'light',
  )
  const fontSize = ref<FontSizeKey>(
    (localStorage.getItem(SET_FONT_KEY) as FontSizeKey) || 'standard',
  )

  // ── Actions ─────────────────────────────
  /** 应用启动时调用：把已保存的主题/字号写到 <html> 上 */
  function init() {
    applyTheme(theme.value)
    applyFontSize(fontSize.value)
  }

  function setTheme(t: AppTheme) {
    theme.value = t
    localStorage.setItem(SET_THEME_KEY, t)
    applyTheme(t)
  }

  function setFontSize(s: FontSizeKey) {
    fontSize.value = s
    localStorage.setItem(SET_FONT_KEY, s)
    applyFontSize(s)
  }

  return {
    theme,
    fontSize,
    init,
    setTheme,
    setFontSize,
  }
})
