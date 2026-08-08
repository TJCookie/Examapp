import { apiGet, apiPost } from './index'
import type { Question } from '@/types'

/** 开始刷题：获取题库全部题目 */
export function prc_startPractice(bankId: number, random = false) {
  return apiGet<StartPracticeData>('/practice/start', { bank_id: bankId, random })
}

/** 获取单题详情 */
export function prc_getQuestion(questionId: number) {
  return apiGet<Question>(`/practice/questions/${questionId}`)
}

/** 提交答案并获取判分结果 */
export function prc_submitAnswer(questionId: number, userAnswer: string) {
  return apiPost<SubmitResult>('/practice/submit', {
    question_id: questionId,
    user_answer: userAnswer,
  })
}

/** 刷题汇总统计 */
export function prc_getSummary(bankId: number) {
  return apiGet<SummaryData>('/practice/summary', { bank_id: bankId })
}

// ── 类型定义 ───────────────────────────────

export interface StartPracticeData {
  bank_id: number
  bank_name: string
  total_count: number
  questions: Question[]
  random_order: boolean
}

export interface SubmitResult {
  question_id: number
  is_correct: boolean
  correct_answer: string
  explanation: string | null
  answered_count: number
  total_count: number
}

export interface SummaryData {
  bank_id: number
  bank_name: string
  total_count: number
  correct_count: number
  wrong_count: number
  accuracy: number
  wrong_questions: Question[]
  started_at: string | null
  finished_at: string | null
}
