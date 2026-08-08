<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { useBankStore } from '@/stores/bank'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { QuestionBank } from '@/types'

const router = useRouter()
const authStore = useAuthStore()
const bankStore = useBankStore()

// ── 状态 ──────────────────────────────────
const hom_loading = ref(false)

// ── 退出登录 ──────────────────────────────
function hom_handleLogout() {
  authStore.logout()
  ElMessage.success('已退出登录')
  router.push('/login')
}

// ── 跳转上传页 ────────────────────────────
function hom_goUpload() {
  router.push('/upload')
}

// ── 跳转错题本 ────────────────────────────
function hom_goWrongQuestions() {
  router.push('/wrong-questions')
}

// ── 跳转设置页 ────────────────────────────
function hom_goSettings() {
  router.push('/settings')
}

// ── 开始刷题 ──────────────────────────────
function hom_goPractice(bankId: number) {
  router.push(`/practice/${bankId}`)
}

// ── 删除题库 ──────────────────────────────
async function hom_handleDelete(bank: QuestionBank) {
  try {
    await ElMessageBox.confirm(
      `确定删除题库「${bank.name}」吗？该操作不可恢复。`,
      '确认删除',
      { type: 'warning' },
    )
    await bankStore.deleteBank(bank.id)
    ElMessage.success('已删除')
  } catch {
    // 取消
  }
}

// ── 格式化日期 ────────────────────────────
function hom_formatDate(dateStr: string) {
  return new Date(dateStr).toLocaleDateString('zh-CN')
}

// ── 初始化 ────────────────────────────────
onMounted(async () => {
  hom_loading.value = true
  try {
    await bankStore.fetchBanks()
  } finally {
    hom_loading.value = false
  }
})
</script>

<template>
  <div class="hom-layout">
    <!-- 毛玻璃吸顶导航 -->
    <header class="cmn-header">
      <div class="cmn-header-inner">
        <span class="hom-logo">刷题助手</span>
        <div class="hom-nav">
          <el-button
            id="hom_wrongBtn"
            text
            class="hom-nav-btn"
            @click="hom_goWrongQuestions"
          >
            错题本
          </el-button>
          <el-button
            id="hom_settingsBtn"
            text
            class="hom-nav-btn"
            @click="hom_goSettings"
          >
            设置
          </el-button>
          <span class="hom-username">{{ authStore.user?.username }}</span>
          <el-button
            id="hom_logoutBtn"
            text
            class="hom-nav-btn"
            @click="hom_handleLogout"
          >
            退出登录
          </el-button>
        </div>
      </div>
    </header>

    <!-- 主内容 -->
    <main class="hom-main">
      <!-- Hero 大标题区 -->
      <section class="cmn-hero">
        <h1 class="cmn-hero-title">我的题库</h1>
        <p class="cmn-hero-sub">
          上传题库，随时刷题。做错的题自动进入错题本，帮你逐个攻克。
        </p>
        <div class="cmn-hero-actions">
          <el-button
            id="hom_uploadBtn"
            type="primary"
            size="large"
            @click="hom_goUpload"
          >
            + 上传题库
          </el-button>
        </div>
      </section>

      <!-- 题库卡片列表 -->
      <section class="cmn-section hom-section">
        <h2 class="cmn-section-title">全部题库</h2>
        <div v-loading="hom_loading" class="hom-bank-list">
          <el-empty
            v-if="!hom_loading && bankStore.banks.length === 0"
            description="还没有题库，上传第一个吧"
          >
            <el-button id="hom_emptyUploadBtn" type="primary" @click="hom_goUpload">
              上传题库
            </el-button>
          </el-empty>

          <div
            v-for="bank in bankStore.banks"
            :id="`hom_bankCard_${bank.id}`"
            :key="bank.id"
            class="hom-bank-card"
          >
            <div class="hom-bank-info">
              <h3 class="hom-bank-name">{{ bank.name }}</h3>
              <div class="hom-bank-meta">
                <span>{{ bank.question_count }} 道题</span>
                <span class="hom-bank-dot">·</span>
                <span>{{ hom_formatDate(bank.created_at) }} 导入</span>
              </div>
            </div>
            <div class="hom-bank-actions">
              <el-button
                :id="`hom_practiceBtn_${bank.id}`"
                type="primary"
                size="small"
                @click="hom_goPractice(bank.id)"
              >
                开始刷题
              </el-button>
              <el-button
                :id="`hom_deleteBtn_${bank.id}`"
                text
                type="danger"
                size="small"
                @click="hom_handleDelete(bank)"
              >
                删除
              </el-button>
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>
</template>

<style scoped>
.hom-layout {
  min-height: 100vh;
  background: var(--app-bg);
}

.hom-logo {
  font-size: 1.24rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--app-text-primary);
}

.hom-nav {
  display: flex;
  align-items: center;
  gap: 6px;
}

.hom-nav-btn {
  font-size: 0.76rem;
  color: var(--app-text-secondary);
}

.hom-nav-btn:hover {
  color: var(--app-text-primary);
}

.hom-username {
  color: var(--app-text-secondary);
  font-size: 0.76rem;
  margin: 0 8px;
}

.hom-main {
  min-height: calc(100vh - var(--app-header-height));
}

.hom-bank-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 620px;
  margin: 0 auto;
}

.hom-section .cmn-section-title {
  text-align: center;
}

.hom-bank-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  padding: 18px 22px;
  background: var(--app-bg);
  border: 1px solid var(--app-border-light);
  border-radius: 18px;
  transition: box-shadow 0.3s ease, border-color 0.3s ease;
}

.hom-bank-card:hover {
  border-color: var(--app-border);
  box-shadow: 0 4px 20px rgba(0, 0, 0, 0.06);
}

.hom-bank-info {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.hom-bank-name {
  margin: 0;
  font-size: 0.94rem;
  font-weight: 600;
  letter-spacing: -0.01em;
  color: var(--app-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hom-bank-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.71rem;
  color: var(--app-text-secondary);
}

.hom-bank-dot {
  color: var(--app-text-tertiary);
}

.hom-bank-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  flex-shrink: 0;
}
</style>
