<script setup lang="ts">
import { ref, reactive } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'

const router = useRouter()
const route = useRoute()
const authStore = useAuthStore()

// ── 表单 ref ──────────────────────────────
const ath_loginFormRef = ref<FormInstance>()
const ath_loading = ref(false)

const ath_loginForm = reactive({
  username: '',
  password: '',
})

const ath_rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 2, max: 50, message: '用户名长度 2-50 位', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码最少 6 位', trigger: 'blur' },
  ],
}

// ── 登录 ──────────────────────────────────
async function ath_handleLogin() {
  const valid = await ath_loginFormRef.value?.validate().catch(() => false)
  if (!valid) return

  ath_loading.value = true
  try {
    await authStore.login(ath_loginForm.username, ath_loginForm.password)
    ElMessage.success('登录成功')
    const redirect = (route.query.redirect as string) || '/'
    router.push(redirect)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '登录失败，请检查用户名和密码')
  } finally {
    ath_loading.value = false
  }
}
</script>

<template>
  <div class="ath-login-container">
    <el-card class="ath-login-card" shadow="never">
      <template #header>
        <h1 class="ath-login-title">刷题助手</h1>
        <p class="ath-login-subtitle">登录以继续</p>
      </template>

      <el-form
        ref="ath_loginFormRef"
        :model="ath_loginForm"
        :rules="ath_rules"
        label-position="top"
        @submit.prevent="ath_handleLogin"
      >
        <el-form-item label="用户名" prop="username">
          <el-input
            id="ath_usernameInput"
            v-model="ath_loginForm.username"
            placeholder="请输入用户名"
            :prefix-icon="'User'"
          />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input
            id="ath_passwordInput"
            v-model="ath_loginForm.password"
            type="password"
            placeholder="请输入密码"
            show-password
            @keyup.enter="ath_handleLogin"
          />
        </el-form-item>

        <el-form-item>
          <el-button
            id="ath_submitBtn"
            type="primary"
            :loading="ath_loading"
            class="ath-submit-btn"
            @click="ath_handleLogin"
          >
            登录
          </el-button>
        </el-form-item>
      </el-form>

      <div class="ath-register-link">
        还没有账号？<router-link to="/register">立即注册</router-link>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.ath-login-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: var(--app-bg-tertiary);
  padding: 24px;
}

.ath-login-card {
  width: 400px;
  border-radius: 18px;
  border: 1px solid var(--app-border-light);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.06);
}

.ath-login-title {
  text-align: center;
  margin: 0;
  font-size: 1.65rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--app-text-primary);
}

.ath-login-subtitle {
  text-align: center;
  margin: 6px 0 0;
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.ath-submit-btn {
  width: 100%;
  padding: 12px 24px;
  font-size: 0.94rem;
}

.ath-register-link {
  text-align: center;
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.ath-register-link a {
  color: var(--app-link);
  text-decoration: none;
}

.ath-register-link a:hover {
  text-decoration: underline;
}
</style>
