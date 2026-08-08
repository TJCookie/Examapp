<script setup lang="ts">
import { ref, reactive } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'

const router = useRouter()
const authStore = useAuthStore()

// ── 表单 ref ──────────────────────────────
const ath_registerFormRef = ref<FormInstance>()
const ath_loading = ref(false)

const ath_registerForm = reactive({
  username: '',
  password: '',
  confirmPassword: '',
})

const ath_validateConfirmPassword = (_rule: unknown, value: string, callback: (err?: Error) => void) => {
  if (value !== ath_registerForm.password) {
    callback(new Error('两次输入的密码不一致'))
  } else {
    callback()
  }
}

const ath_rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { min: 2, max: 50, message: '用户名长度 2-50 位', trigger: 'blur' },
  ],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 6, message: '密码最少 6 位', trigger: 'blur' },
    {
      pattern: /^(?=.*[a-zA-Z])(?=.*\d)/,
      message: '密码必须包含字母和数字',
      trigger: 'blur',
    },
  ],
  confirmPassword: [
    { required: true, message: '请确认密码', trigger: 'blur' },
    { validator: ath_validateConfirmPassword, trigger: 'blur' },
  ],
}

// ── 注册 ──────────────────────────────────
async function ath_handleRegister() {
  const valid = await ath_registerFormRef.value?.validate().catch(() => false)
  if (!valid) return

  ath_loading.value = true
  try {
    await authStore.register(ath_registerForm.username, ath_registerForm.password)
    ElMessage.success('注册成功')
    router.push('/')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '注册失败，请稍后重试')
  } finally {
    ath_loading.value = false
  }
}
</script>

<template>
  <div class="ath-register-container">
    <el-card class="ath-register-card" shadow="never">
      <template #header>
        <h1 class="ath-register-title">创建账号</h1>
        <p class="ath-register-subtitle">注册后即可上传题库开始刷题</p>
      </template>

      <el-form
        ref="ath_registerFormRef"
        :model="ath_registerForm"
        :rules="ath_rules"
        label-position="top"
        @submit.prevent="ath_handleRegister"
      >
        <el-form-item label="用户名" prop="username">
          <el-input
            id="ath_regUsernameInput"
            v-model="ath_registerForm.username"
            placeholder="2-50 位字符"
          />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input
            id="ath_regPasswordInput"
            v-model="ath_registerForm.password"
            type="password"
            placeholder="至少 6 位，需包含字母和数字"
            show-password
          />
        </el-form-item>

        <el-form-item label="确认密码" prop="confirmPassword">
          <el-input
            id="ath_regConfirmInput"
            v-model="ath_registerForm.confirmPassword"
            type="password"
            placeholder="请再次输入密码"
            show-password
            @keyup.enter="ath_handleRegister"
          />
        </el-form-item>

        <el-form-item>
          <el-button
            id="ath_regSubmitBtn"
            type="primary"
            :loading="ath_loading"
            class="ath-submit-btn"
            @click="ath_handleRegister"
          >
            注册
          </el-button>
        </el-form-item>
      </el-form>

      <div class="ath-login-link">
        已有账号？<router-link to="/login">去登录</router-link>
      </div>
    </el-card>
  </div>
</template>

<style scoped>
.ath-register-container {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 100vh;
  background: var(--app-bg-tertiary);
  padding: 24px;
}

.ath-register-card {
  width: 400px;
  border-radius: 18px;
  border: 1px solid var(--app-border-light);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.06);
}

.ath-register-title {
  text-align: center;
  margin: 0;
  font-size: 1.65rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--app-text-primary);
}

.ath-register-subtitle {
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

.ath-login-link {
  text-align: center;
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.ath-login-link a {
  color: var(--app-link);
  text-decoration: none;
}

.ath-login-link a:hover {
  text-decoration: underline;
}
</style>
