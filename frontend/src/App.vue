<script setup lang="ts">
import { useAuthStore } from '@/stores/auth'
import { useSettingsStore } from '@/stores/set_settings'

const authStore = useAuthStore()
authStore.restoreUser()

// 应用已保存的主题与字号（夜间模式/字体大小）
const settingsStore = useSettingsStore()
settingsStore.init()
</script>

<template>
  <!-- 页面切换过场动画：所有路由跳转统一生效 -->
  <router-view v-slot="{ Component }">
    <transition name="page" mode="out-in">
      <component :is="Component" />
    </transition>
  </router-view>
</template>

<style>
/* 全局样式重置 */
*,
*::before,
*::after {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

html, body {
  height: 100%;
  font-family: "SF Pro SC", "SF Pro Text", "PingFang SC", -apple-system,
    BlinkMacSystemFont, "Helvetica Neue", "Microsoft YaHei", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

#app {
  height: 100%;
}
</style>
