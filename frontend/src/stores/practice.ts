import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { Question } from '@/types'
import {
  prc_startPractice,
  prc_submitAnswer,
  prc_getSummary,
  type SubmitResult,
  type SummaryData,
} from '@/api/practice'

export const usePracticeStore = defineStore('practice', () => {
  // ── State ───────────────────────────────
  const bankId = ref(0)
  const bankName = ref('')
  const totalCount = ref(0)
  const questions = ref<Question[]>([])
  const currentIndex = ref(0)
  const answeredCount = ref(0)

  // 答题记录：key = question_id, value = SubmitResult
  const answerResults = ref<Map<number, SubmitResult>>(new Map())
  // 用户答案记录：key = question_id, value = 用户提交的答案字符串
  const userAnswers = ref<Map<number, string>>(new Map())

  const loading = ref(false)
  const submitting = ref(false)

  // 汇总数据
  const summary = ref<SummaryData | null>(null)

  // ── Getters ─────────────────────────────
  const currentQuestion = computed(() => {
    return questions.value[currentIndex.value] || null
  })

  const currentResult = computed(() => {
    if (!currentQuestion.value) return null
    return answerResults.value.get(currentQuestion.value.id) || null
  })

  const currentUserAnswer = computed(() => {
    if (!currentQuestion.value) return ''
    return userAnswers.value.get(currentQuestion.value.id) || ''
  })

  const progress = computed(() => {
    if (totalCount.value === 0) return '0 / 0'
    return `${currentIndex.value + 1} / ${totalCount.value}`
  })

  const progressPercent = computed(() => {
    if (totalCount.value === 0) return 0
    return Math.round((answeredCount.value / totalCount.value) * 100)
  })

  const hasNext = computed(() => {
    return currentIndex.value < totalCount.value - 1
  })

  const hasPrev = computed(() => {
    return currentIndex.value > 0
  })

  const isAllAnswered = computed(() => {
    return answeredCount.value >= totalCount.value
  })

  // ── Actions ─────────────────────────────
  async function startPractice(id: number, random = false) {
    loading.value = true
    answerResults.value = new Map()
    userAnswers.value = new Map()
    summary.value = null
    try {
      const res = await prc_startPractice(id, random)
      const data = res as unknown as {
        bank_id: number
        bank_name: string
        total_count: number
        questions: Question[]
        random_order: boolean
      }
      bankId.value = data.bank_id
      bankName.value = data.bank_name
      totalCount.value = data.total_count
      questions.value = data.questions
      currentIndex.value = 0
      answeredCount.value = 0
      return data
    } finally {
      loading.value = false
    }
  }

  async function submitAnswer(questionId: number, userAnswer: string) {
    submitting.value = true
    try {
      const res = await prc_submitAnswer(questionId, userAnswer)
      const result = res as unknown as SubmitResult
      answerResults.value.set(questionId, result)
      userAnswers.value.set(questionId, userAnswer)
      answeredCount.value = result.answered_count
      return result
    } finally {
      submitting.value = false
    }
  }

  function goToQuestion(index: number) {
    if (index >= 0 && index < totalCount.value) {
      currentIndex.value = index
    }
  }

  function nextQuestion() {
    if (hasNext.value) {
      currentIndex.value++
    }
  }

  function prevQuestion() {
    if (hasPrev.value) {
      currentIndex.value--
    }
  }

  async function loadSummary() {
    const res = await prc_getSummary(bankId.value)
    summary.value = res as unknown as SummaryData
    return summary.value
  }

  function reset() {
    bankId.value = 0
    bankName.value = ''
    totalCount.value = 0
    questions.value = []
    currentIndex.value = 0
    answeredCount.value = 0
    answerResults.value = new Map()
    userAnswers.value = new Map()
    summary.value = null
  }

  return {
    // state
    bankId,
    bankName,
    totalCount,
    questions,
    currentIndex,
    answeredCount,
    answerResults,
    userAnswers,
    loading,
    submitting,
    summary,
    // getters
    currentQuestion,
    currentResult,
    currentUserAnswer,
    progress,
    progressPercent,
    hasNext,
    hasPrev,
    isAllAnswered,
    // actions
    startPractice,
    submitAnswer,
    goToQuestion,
    nextQuestion,
    prevQuestion,
    loadSummary,
    reset,
  }
})
