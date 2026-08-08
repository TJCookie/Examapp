<script setup lang="ts">
import { useRouter } from 'vue-router'
import { useSettingsStore, type FontSizeKey } from '@/stores/set_settings'
import { ElMessage } from 'element-plus'

const router = useRouter()
const settingsStore = useSettingsStore()

// ── 字体大小选项 ──────────────────────────
const set_fontOptions: { value: FontSizeKey; label: string; desc: string }[] = [
  { value: 'small', label: '小', desc: '适合信息密度较高的场景' },
  { value: 'standard', label: '标准', desc: '默认字号，阅读最舒适' },
  { value: 'large', label: '大', desc: '文字更大，久看不累' },
  { value: 'xlarge', label: '特大', desc: '适合视力需要放大的用户' },
]

function set_handleThemeChange(val: string | number | boolean) {
  settingsStore.setTheme(val ? 'dark' : 'light')
  ElMessage.success(val ? '已切换到夜间模式' : '已切换到白天模式')
}

function set_handleFontChange(val: FontSizeKey) {
  settingsStore.setFontSize(val)
}
</script>

<template>
  <div class="set-container">
    <!-- 毛玻璃导航 -->
    <header class="cmn-header">
      <div class="cmn-header-inner">
        <el-button id="set_backBtn" text @click="router.push('/')">← 返回</el-button>
        <span class="set-title">设置</span>
        <span class="set-spacer" />
      </div>
    </header>

    <main class="set-main">
      <section class="cmn-hero set-hero">
        <h1 class="cmn-hero-title">个性化设置</h1>
        <p class="cmn-hero-sub">调整显示效果，让刷题更舒适。</p>
      </section>

      <div class="set-card-list">
        <!-- 外观设置 -->
        <el-card class="set-card" shadow="never">
          <div class="set-card-title">外观</div>

          <div class="set-row">
            <div class="set-row-info">
              <div class="set-row-name">夜间模式</div>
              <div class="set-row-desc">深色背景更适合夜间使用，减少眩光</div>
            </div>
            <el-switch
              id="set_themeSwitch"
              :model-value="settingsStore.theme === 'dark'"
              inline-prompt
              active-text="🌙"
              inactive-text="☀️"
              @change="set_handleThemeChange"
            />
          </div>
        </el-card>

        <!-- 字体大小设置 -->
        <el-card class="set-card" shadow="never">
          <div class="set-card-title">文字大小</div>

          <el-radio-group
            id="set_fontGroup"
            :model-value="settingsStore.fontSize"
            class="set-font-group"
            @change="set_handleFontChange"
          >
            <el-radio-button
              v-for="opt in set_fontOptions"
              :key="opt.value"
              :value="opt.value"
            >
              {{ opt.label }}
            </el-radio-button>
          </el-radio-group>

          <div class="set-font-desc">
            {{ set_fontOptions.find((o) => o.value === settingsStore.fontSize)?.desc }}
          </div>

          <!-- 字号预览 -->
          <div class="set-preview">
            <div class="set-preview-title">预览</div>
            <div class="set-preview-stem">以下哪项属于大数据的基本特征？</div>
            <div class="set-preview-option">A. 海量数据</div>
            <div class="set-preview-option">B. 数据多样性</div>
            <div class="set-preview-meta">题目 · 选项 · 辅助文字都会随设置缩放</div>
          </div>
        </el-card>
      </div>
    </main>
  </div>
</template>

<style scoped>
.set-container {
  min-height: 100vh;
  background: var(--app-bg);
}

.set-title {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.set-spacer {
  width: 56px;
}

.set-main {
  max-width: 640px;
  margin: 0 auto;
  padding-bottom: 80px;
}

.set-hero {
  padding: 64px 0 40px;
}

.set-card-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.set-card {
  border-radius: 18px;
  border: 1px solid var(--app-border-light);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.04);
}

.set-card-title {
  font-size: 1.12rem;
  font-weight: 600;
  color: var(--app-text-primary);
  margin-bottom: 8px;
}

.set-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 10px 0 4px;
}

.set-row-info {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.set-row-name {
  font-size: 1rem;
  font-weight: 500;
  color: var(--app-text-primary);
}

.set-row-desc {
  font-size: 0.76rem;
  color: var(--app-text-secondary);
}

.set-font-group {
  margin-top: 10px;
}

.set-font-desc {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
  margin-top: 10px;
}

.set-preview {
  margin-top: 18px;
  padding: 16px 18px;
  background: var(--app-bg-tertiary);
  border-radius: 14px;
}

.set-preview-title {
  font-size: 0.71rem;
  font-weight: 600;
  color: var(--app-text-tertiary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
  margin-bottom: 10px;
}

.set-preview-stem {
  font-size: 0.94rem;
  line-height: 1.7;
  color: var(--app-text-primary);
}

.set-preview-option {
  font-size: 0.88rem;
  color: var(--app-text-secondary);
  margin-top: 6px;
}

.set-preview-meta {
  font-size: 0.71rem;
  color: var(--app-text-tertiary);
  margin-top: 12px;
}
</style>
