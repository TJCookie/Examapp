<script setup lang="ts">
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { usePracticeStore } from '@/stores/practice'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { Question, QuestionType } from '@/types'

const route = useRoute()
const router = useRouter()
const store = usePracticeStore()

// ── 状态 ──────────────────────────────────
const prc_loading = computed(() => store.loading)
const prc_submitting = computed(() => store.submitting)

// 单题作答状态
const prc_selectedRadio = ref('')       // 单选/判断
const prc_selectedCheck = ref<string[]>([])  // 多选
const prc_textAnswer = ref('')          // 填空/简答

// 是否已展示本次作答结果
const prc_showResult = ref(false)

// ── 当前题目与结果 ────────────────────────
const prc_question = computed(() => store.currentQuestion)
const prc_result = computed(() => store.currentResult)
const prc_userAnswer = computed(() => store.currentUserAnswer)
const prc_progress = computed(() => store.progress)
const prc_progressPercent = computed(() => store.progressPercent)
const prc_hasNext = computed(() => store.hasNext)
const prc_hasPrev = computed(() => store.hasPrev)
const prc_isAllAnswered = computed(() => store.isAllAnswered)

// ── 题型选项 ─────────────────────────────
const prc_typeOptions: { value: QuestionType; label: string }[] = [
  { value: 'single_choice', label: '单选题' },
  { value: 'multi_choice', label: '多选题' },
  { value: 'true_false', label: '判断题' },
  { value: 'fill_blank', label: '填空题' },
  { value: 'short_answer', label: '简答题' },
]

// ── 初始化 ────────────────────────────────
onMounted(async () => {
  const bankId = Number(route.params.bankId)
  if (!bankId) {
    ElMessage.error('题库 ID 无效')
    router.push('/')
    return
  }
  try {
    await store.startPractice(bankId)
    prc_restoreCurrentAnswer()
  } catch {
    ElMessage.error('加载题库失败')
    router.push('/')
  }
})

onBeforeUnmount(() => {
  store.reset()
})

// ── 题型标签颜色 ──────────────────────────
function prc_typeTagType(type: string) {
  const map: Record<string, string> = {
    single_choice: '',
    multi_choice: 'success',
    true_false: 'warning',
    fill_blank: 'info',
    short_answer: '',
  }
  return map[type] || ''
}

function prc_typeLabel(type: string) {
  const option = prc_typeOptions.find((o) => o.value === type)
  return option?.label || type
}

// ── 恢复当前题目的作答状态 ────────────────
function prc_restoreCurrentAnswer() {
  prc_showResult.value = false
  prc_selectedRadio.value = ''
  prc_selectedCheck.value = []
  prc_textAnswer.value = ''

  const q = prc_question.value
  const r = prc_result.value
  if (!q || !r) return

  // 已作答：恢复用户选择并显示结果
  prc_showResult.value = true
  const ua = prc_userAnswer.value || ''
  if (q.type === 'single_choice') {
    prc_selectedRadio.value = ua
  } else if (q.type === 'multi_choice') {
    prc_selectedCheck.value = ua.split('').filter(Boolean)
  } else if (q.type === 'true_false') {
    prc_selectedRadio.value = ua
  } else {
    prc_textAnswer.value = ua
  }
}

// ── 构建用户答案字符串 ────────────────────
function prc_getUserAnswer(): string {
  const q = prc_question.value
  if (!q) return ''
  if (q.type === 'single_choice' || q.type === 'true_false') {
    return prc_selectedRadio.value
  }
  if (q.type === 'multi_choice') {
    // 按字母排序拼接
    return [...prc_selectedCheck.value].sort().join('')
  }
  return prc_textAnswer.value
}

// ── 提交答案 ──────────────────────────────
async function prc_handleSubmit() {
  const q = prc_question.value
  if (!q) return

  const userAnswer = prc_getUserAnswer()

  // 基本校验
  if ((q.type === 'single_choice' || q.type === 'true_false') && !userAnswer) {
    ElMessage.warning('请选择一个选项')
    return
  }
  if (q.type === 'multi_choice' && prc_selectedCheck.value.length === 0) {
    ElMessage.warning('请至少选择一个选项')
    return
  }

  try {
    await store.submitAnswer(q.id, userAnswer)
    prc_showResult.value = true
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '提交失败')
  }
}

// ── 翻题 ──────────────────────────────────
function prc_goPrev() {
  store.prevQuestion()
  prc_restoreCurrentAnswer()
}

function prc_goNext() {
  store.nextQuestion()
  prc_restoreCurrentAnswer()
}

// ── 跳转题目 ──────────────────────────────
function prc_goToIndex(index: number) {
  store.goToQuestion(index)
  prc_restoreCurrentAnswer()
}

// ── 查看结果 ──────────────────────────────
async function prc_handleFinish() {
  if (!prc_isAllAnswered.value) {
    try {
      await ElMessageBox.confirm(
        `还有 ${store.totalCount - store.answeredCount} 道题未作答，确定要结束吗？`,
        '确认结束',
        { type: 'warning' },
      )
    } catch {
      return
    }
  }
  prc_resultVisible.value = true
}

// ── 刷题结果弹窗 ──────────────────────────
const prc_resultVisible = ref(false)

// 本次刷题统计（基于本次会话的答题记录）
const prc_sessionAnswered = computed(() => store.answerResults.size)
const prc_sessionCorrect = computed(() => {
  let n = 0
  for (const r of store.answerResults.values()) {
    if (r.is_correct) n += 1
  }
  return n
})
const prc_sessionWrong = computed(() =>
  Math.max(0, prc_sessionAnswered.value - prc_sessionCorrect.value),
)
const prc_sessionAccuracy = computed(() => {
  if (prc_sessionAnswered.value === 0) return 0
  return Math.round((prc_sessionCorrect.value / prc_sessionAnswered.value) * 100)
})
const prc_sessionWrongQuestions = computed(() => {
  return store.questions.filter((q) => {
    const r = store.answerResults.get(q.id)
    return r !== undefined && !r.is_correct
  })
})

const prc_accuracyColor = computed(() => {
  if (prc_sessionAccuracy.value >= 80) return '#67C23A'
  if (prc_sessionAccuracy.value >= 60) return '#E6A23C'
  return '#F56C6C'
})

const prc_accuracyRemark = computed(() => {
  const v = prc_sessionAccuracy.value
  if (v >= 90) return '优秀，继续保持！'
  if (v >= 80) return '良好，再接再厉！'
  if (v >= 60) return '及格，还需加强'
  return '正确率偏低，建议复习错题'
})

function prc_wrongIndex(q: Question) {
  return store.questions.findIndex((x) => x.id === q.id) + 1
}

function prc_jumpToWrong(q: Question) {
  const idx = store.questions.findIndex((x) => x.id === q.id)
  if (idx >= 0) {
    prc_goToIndex(idx)
    prc_resultVisible.value = false
  }
}

// ── 判断题选项 ────────────────────────────
const prc_trueFalseOptions = [
  { label: '正确', value: '正确' },
  { label: '错误', value: '错误' },
]
</script>

<template>
  <div class="prc-container">
    <!-- 毛玻璃顶栏 -->
    <header class="cmn-header">
      <div class="cmn-header-inner">
        <el-button id="prc_backBtn" text @click="router.push('/')">← 返回</el-button>
        <div class="prc-topbar-center">
          <span class="prc-bank-name">{{ store.bankName }}</span>
          <span class="prc-progress-text">{{ prc_progress }}</span>
        </div>
        <el-button
          id="prc_finishBtn"
          type="warning"
          plain
          size="small"
          @click="prc_handleFinish"
        >
          结束刷题
        </el-button>
      </div>
    </header>

    <!-- 进度条 -->
    <div class="prc-progress-wrap">
      <div class="prc-progress-bar-wrapper">
        <el-progress
          :percentage="prc_progressPercent"
          :stroke-width="4"
          :show-text="false"
        />
      </div>
    </div>

    <!-- 加载中 -->
    <div v-if="prc_loading" class="prc-loading">
      <el-icon class="prc-loading-icon is-loading"><Loading /></el-icon>
      <span>加载题库中...</span>
    </div>

    <!-- 题目内容 -->
    <div v-else-if="prc_question" class="prc-body">
      <el-card class="prc-question-card">
        <!-- 题型标签 + 题号 -->
        <div class="prc-question-header">
          <el-tag :type="prc_typeTagType(prc_question.type)" size="small">
            {{ prc_typeLabel(prc_question.type) }}
          </el-tag>
          <span class="prc-question-index">第 {{ store.currentIndex + 1 }} 题</span>
        </div>

        <!-- 题干 -->
        <div class="prc-stem">{{ prc_question.stem }}</div>

        <!-- 选项区域 -->
        <div class="prc-options">
          <!-- 单选题 -->
          <template v-if="prc_question.type === 'single_choice' && prc_question.options">
            <el-radio-group
              v-model="prc_selectedRadio"
              :disabled="prc_showResult"
              class="prc-radio-group"
            >
              <el-radio
                v-for="opt in prc_question.options"
                :key="opt.label"
                :value="opt.label"
                :id="`prc_option_${opt.label}`"
                class="prc-radio-item"
                size="large"
              >
                <span class="prc-opt-label">{{ opt.label }}.</span>
                <span class="prc-opt-content">{{ opt.content }}</span>
              </el-radio>
            </el-radio-group>
          </template>

          <!-- 多选题 -->
          <template v-if="prc_question.type === 'multi_choice' && prc_question.options">
            <el-checkbox-group
              v-model="prc_selectedCheck"
              :disabled="prc_showResult"
              class="prc-checkbox-group"
            >
              <el-checkbox
                v-for="opt in prc_question.options"
                :key="opt.label"
                :label="opt.label"
                :id="`prc_option_${opt.label}`"
                class="prc-checkbox-item"
                size="large"
              >
                <span class="prc-opt-label">{{ opt.label }}.</span>
                <span class="prc-opt-content">{{ opt.content }}</span>
              </el-checkbox>
            </el-checkbox-group>
          </template>

          <!-- 判断题 -->
          <template v-if="prc_question.type === 'true_false'">
            <el-radio-group
              v-model="prc_selectedRadio"
              :disabled="prc_showResult"
              class="prc-radio-group"
            >
              <el-radio
                v-for="opt in prc_trueFalseOptions"
                :key="opt.value"
                :value="opt.value"
                :id="`prc_tf_${opt.value}`"
                class="prc-radio-item"
                size="large"
              >
                {{ opt.label }}
              </el-radio>
            </el-radio-group>
          </template>

          <!-- 填空题 -->
          <template v-if="prc_question.type === 'fill_blank'">
            <el-input
              id="prc_fillInput"
              v-model="prc_textAnswer"
              :disabled="prc_showResult"
              placeholder="请输入答案"
              size="large"
              clearable
              @keyup.enter="!prc_showResult && prc_handleSubmit()"
            />
          </template>

          <!-- 简答题 -->
          <template v-if="prc_question.type === 'short_answer'">
            <el-input
              id="prc_shortInput"
              v-model="prc_textAnswer"
              :disabled="prc_showResult"
              type="textarea"
              :rows="5"
              placeholder="请输入你的回答"
              resize="vertical"
            />
          </template>
        </div>

        <!-- 提交按钮 -->
        <div v-if="!prc_showResult" class="prc-submit-area">
          <el-button
            id="prc_submitBtn"
            type="primary"
            size="large"
            :loading="prc_submitting"
            @click="prc_handleSubmit"
          >
            提交答案
          </el-button>
        </div>

        <!-- 判分结果 -->
        <div v-if="prc_showResult && prc_result" class="prc-result-area">
          <el-divider />
          <div class="prc-result-header">
            <el-tag
              :type="prc_result.is_correct ? 'success' : 'danger'"
              size="large"
              effect="dark"
            >
              {{ prc_result.is_correct ? '✅ 回答正确' : '❌ 回答错误' }}
            </el-tag>
          </div>
          <div v-if="!prc_result.is_correct" class="prc-correct-answer">
            <span class="prc-label">正确答案：</span>
            <span class="prc-value">{{ prc_result.correct_answer }}</span>
          </div>
          <div v-if="prc_result.explanation" class="prc-explanation">
            <span class="prc-label">📖 解析：</span>
            <span class="prc-value">{{ prc_result.explanation }}</span>
          </div>
        </div>
      </el-card>

      <!-- 底部导航 -->
      <div class="prc-nav">
        <el-button
          id="prc_prevBtn"
          :disabled="!prc_hasPrev"
          size="large"
          @click="prc_goPrev"
        >
          ← 上一题
        </el-button>

        <!-- 题号快捷跳转 -->
        <div class="prc-nav-center">
          <span class="prc-nav-progress">
            {{ store.currentIndex + 1 }} / {{ store.totalCount }}
          </span>
        </div>

        <el-button
          id="prc_nextBtn"
          :disabled="!prc_hasNext"
          type="primary"
          size="large"
          @click="prc_goNext"
        >
          下一题 →
        </el-button>
      </div>
    </div>

    <!-- 空状态 -->
    <el-empty v-else description="暂无题目" />

    <!-- 刷题结果弹窗 -->
    <el-dialog
      v-model="prc_resultVisible"
      id="prc_resultDialog"
      title="刷题结果"
      width="480px"
      top="8vh"
      :close-on-click-modal="false"
      :close-on-press-escape="false"
    >
      <div class="prc-result-body">
        <div class="prc-result-ring">
          <el-progress
            type="dashboard"
            :percentage="prc_sessionAccuracy"
            :width="170"
            :stroke-width="14"
            :color="prc_accuracyColor"
          >
            <template #default="{ percentage }">
              <div class="prc-ring-text">
                <div class="prc-ring-percent">{{ percentage }}%</div>
                <div class="prc-ring-label">正确率</div>
              </div>
            </template>
          </el-progress>
        </div>

        <div class="prc-result-stats">
          <div class="prc-stat-item">
            <div class="prc-stat-num prc-stat-correct">{{ prc_sessionCorrect }}</div>
            <div class="prc-stat-label">答对</div>
          </div>
          <div class="prc-stat-item">
            <div class="prc-stat-num prc-stat-wrong">{{ prc_sessionWrong }}</div>
            <div class="prc-stat-label">答错</div>
          </div>
          <div class="prc-stat-item">
            <div class="prc-stat-num">{{ prc_sessionAnswered }}</div>
            <div class="prc-stat-label">已答</div>
          </div>
        </div>

        <div class="prc-result-remark">{{ prc_accuracyRemark }}</div>

        <div v-if="prc_sessionWrongQuestions.length > 0" class="prc-wrong-box">
          <div class="prc-wrong-title">
            本次错题（{{ prc_sessionWrongQuestions.length }}）— 点击可跳转查看
          </div>
          <div class="prc-wrong-list">
            <div
              v-for="q in prc_sessionWrongQuestions"
              :key="q.id"
              class="prc-wrong-item"
              @click="prc_jumpToWrong(q)"
            >
              <span class="prc-wrong-idx">第 {{ prc_wrongIndex(q) }} 题</span>
              <span class="prc-wrong-stem">{{ q.stem }}</span>
            </div>
          </div>
        </div>
        <div v-else class="prc-perfect">🎉 全部答对，太棒了！</div>
      </div>

      <template #footer>
        <el-button id="prc_resultHomeBtn" @click="prc_resultVisible = false; router.push('/')">
          返回首页
        </el-button>
        <el-button id="prc_resultCloseBtn" type="primary" @click="prc_resultVisible = false">
          继续浏览
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.prc-container {
  min-height: 100vh;
  background: var(--app-bg-tertiary);
  padding-bottom: 40px;
}

.prc-topbar-center {
  display: flex;
  flex-direction: row;
  align-items: center;
  gap: 12px;
}

.prc-bank-name {
  font-size: 0.82rem;
  font-weight: 600;
  color: var(--app-text-primary);
  max-width: 42vw;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prc-progress-text {
  font-size: 0.71rem;
  color: var(--app-text-secondary);
  font-variant-numeric: tabular-nums;
}

/* ── 进度条 ─────────────────────────────── */
.prc-progress-wrap {
  max-width: var(--app-content-width);
  margin: 0 auto;
  padding: 24px 22px 0;
}

.prc-progress-bar-wrapper {
  background: var(--app-bg);
  border-radius: 980px;
  padding: 2px;
}

/* ── 加载中 ─────────────────────────────── */
.prc-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 80px 0;
  color: var(--app-text-secondary);
  font-size: 0.88rem;
}

.prc-loading-icon {
  font-size: 1.41rem;
}

/* ── 题目主体 ───────────────────────────── */
.prc-body {
  max-width: var(--app-content-width);
  margin: 0 auto;
  padding: 24px 22px 0;
}

.prc-question-card {
  border-radius: 18px;
  border: 1px solid var(--app-border-light);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.04);
  padding: 24px;
}

.prc-question-header {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 20px;
}

.prc-question-index {
  font-size: 0.76rem;
  color: var(--el-text-color-placeholder);
}

/* ── 题干 ───────────────────────────────── */
.prc-stem {
  font-size: 0.94rem;
  line-height: 1.8;
  color: var(--el-text-color-primary);
  margin-bottom: 24px;
  white-space: pre-wrap;
  word-break: break-word;
}

/* ── 选项 ───────────────────────────────── */
.prc-options {
  margin-bottom: 8px;
}

.prc-radio-group,
.prc-checkbox-group {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.prc-radio-item,
.prc-checkbox-item {
  display: flex;
  align-items: center;
  margin-right: 0;
  padding: 12px 16px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 8px;
  transition: border-color 0.2s, background-color 0.2s;
}

.prc-radio-item:hover,
.prc-checkbox-item:hover {
  border-color: var(--el-color-primary-light-5);
  background: var(--el-color-primary-light-9);
}

.prc-opt-label {
  font-weight: 600;
  margin-right: 6px;
  color: var(--el-color-primary);
}

.prc-opt-content {
  color: var(--el-text-color-regular);
}

/* ── 提交按钮 ───────────────────────────── */
.prc-submit-area {
  margin-top: 24px;
  text-align: center;
}

/* ── 判分结果 ───────────────────────────── */
.prc-result-area {
  margin-top: 8px;
}

.prc-result-header {
  margin-bottom: 12px;
}

.prc-correct-answer {
  margin-bottom: 8px;
  line-height: 1.7;
}

.prc-explanation {
  padding: 12px 16px;
  background: var(--el-color-info-light-9);
  border-radius: 6px;
  line-height: 1.7;
  margin-top: 8px;
}

.prc-label {
  font-weight: 600;
  color: var(--el-text-color-secondary);
  font-size: 0.82rem;
}

.prc-value {
  font-size: 0.82rem;
  color: var(--el-text-color-regular);
}

/* ── 底部导航 ───────────────────────────── */
.prc-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 24px;
  padding-bottom: 8px;
}

.prc-nav-center {
  display: flex;
  align-items: center;
}

.prc-nav-progress {
  font-size: 0.82rem;
  color: var(--el-text-color-secondary);
  font-variant-numeric: tabular-nums;
}

/* ── 刷题结果弹窗 ───────────────────────── */
.prc-result-body {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.prc-result-ring {
  margin-bottom: 8px;
}

.prc-ring-text {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.prc-ring-percent {
  font-size: 1.65rem;
  font-weight: 700;
  color: var(--el-text-color-primary);
}

.prc-ring-label {
  font-size: 0.71rem;
  color: var(--el-text-color-secondary);
  margin-top: 2px;
}

.prc-result-stats {
  display: flex;
  gap: 36px;
  margin: 10px 0 4px;
}

.prc-stat-item {
  text-align: center;
}

.prc-stat-num {
  font-size: 1.41rem;
  font-weight: 700;
  color: var(--el-text-color-primary);
  font-variant-numeric: tabular-nums;
}

.prc-stat-correct {
  color: var(--el-color-success);
}

.prc-stat-wrong {
  color: var(--el-color-danger);
}

.prc-stat-label {
  font-size: 0.71rem;
  color: var(--el-text-color-secondary);
  margin-top: 2px;
}

.prc-result-remark {
  font-size: 0.82rem;
  color: var(--el-text-color-secondary);
  margin: 6px 0 12px;
}

.prc-wrong-box {
  width: 100%;
}

.prc-wrong-title {
  font-size: 0.76rem;
  color: var(--el-text-color-secondary);
  margin-bottom: 6px;
}

.prc-wrong-list {
  max-height: 220px;
  overflow-y: auto;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  padding: 4px 10px;
}

.prc-wrong-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 2px;
  font-size: 0.76rem;
  cursor: pointer;
  border-bottom: 1px dashed var(--el-border-color-lighter);
}

.prc-wrong-item:last-child {
  border-bottom: none;
}

.prc-wrong-item:hover {
  background: var(--el-fill-color-light);
}

.prc-wrong-idx {
  color: var(--el-color-danger);
  font-weight: 600;
  flex-shrink: 0;
}

.prc-wrong-stem {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prc-perfect {
  font-size: 0.88rem;
  color: var(--el-color-success);
  margin-top: 8px;
}
</style>
