import { apiGet, apiPost } from './index'
import type { Option, QuestionType } from '@/types'

/** 错题本中的一条错题（含题目与所属题库信息） */
export interface WrongQuestionItem {
  id: number
  question_id: number
  wrong_count: number
  last_wrong_at: string
  note: string | null
  stem: string
  type: QuestionType
  options: Option[] | null
  answer: string
  explanation: string | null
  sort_order: number
  bank_id: number
  bank_name: string
}

/** 按题库分组的错题 */
export interface BankWrongGroup {
  bank_id: number
  bank_name: string
  questions: WrongQuestionItem[]
}

/** 获取当前用户错题列表（按题库分组所需数据） */
export function wrq_fetchList() {
  return apiGet<{ items: WrongQuestionItem[] }>('/wrong-questions')
}

/** 更新错题备注（空字符串表示清除） */
export function wrq_updateNote(wrongId: number, note: string) {
  return apiPost<{ id: number; note: string | null }>(
    `/wrong-questions/${wrongId}/note`,
    { note },
  )
}
