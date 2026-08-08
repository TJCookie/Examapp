import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/login',
      name: 'Login',
      component: () => import('@/views/LoginView.vue'),
      meta: { requiresAuth: false },
    },
    {
      path: '/register',
      name: 'Register',
      component: () => import('@/views/RegisterView.vue'),
      meta: { requiresAuth: false },
    },
    {
      path: '/',
      name: 'Home',
      component: () => import('@/views/HomeView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/upload',
      name: 'Upload',
      component: () => import('@/views/UploadView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/preview/:bankId',
      name: 'Preview',
      component: () => import('@/views/PreviewView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/practice/:bankId',
      name: 'Practice',
      component: () => import('@/views/PracticeView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/wrong-questions',
      name: 'WrongQuestions',
      component: () => import('@/views/WrongQuestionsView.vue'),
      meta: { requiresAuth: true },
    },
    {
      path: '/settings',
      name: 'Settings',
      component: () => import('@/views/SettingsView.vue'),
      meta: { requiresAuth: true },
    },
    // 未匹配路由重定向到首页
    {
      path: '/:pathMatch(.*)*',
      redirect: '/',
    },
  ],
})

// ── 路由守卫 ────────────────────────────────
router.beforeEach((to, _from, next) => {
  const authStore = useAuthStore()

  // 尝试从缓存恢复用户状态
  if (!authStore.user && localStorage.getItem('token')) {
    authStore.restoreUser()
  }

  if (to.meta.requiresAuth && !authStore.isLoggedIn) {
    next({ name: 'Login', query: { redirect: to.fullPath } })
  } else if (!to.meta.requiresAuth && authStore.isLoggedIn && to.name !== 'Login' && to.name !== 'Register') {
    // 已登录用户访问登录/注册页 → 重定向到首页（但允许停留在非认证页面）
    next()
  } else {
    next()
  }
})

export default router
