/** 题目类型枚举 */
export type QuestionType =
  | 'single_choice'
  | 'multi_choice'
  | 'true_false'
  | 'fill_blank'
  | 'short_answer'

/** 选项 */
export interface Option {
  label: string  // A / B / C / D
  content: string
}

/** 题目 */
export interface Question {
  id: number
  bank_id: number
  type: QuestionType
  stem: string
  options: Option[] | null
  answer: string
  explanation: string | null
  sort_order: number
  /** 解析置信度 0~1，越高越可信（PDF 增强识别模式会偏低） */
  confidence?: number
  /** 一致性校验发现的问题列表 */
  issues?: string[]
}

/** 题库 */
export interface QuestionBank {
  id: number
  name: string
  original_file: string
  question_count: number
  created_at: string
}

/** API 统一响应格式 */
export interface ApiResponse<T = unknown> {
  code: number
  data: T
  message: string
}

/** 登录/注册响应 */
export interface TokenData {
  access_token: string
  token_type: string
}

/** 用户信息 */
export interface UserInfo {
  id: number
  username: string
}

/** 刷题提交答案请求 */
export interface SubmitAnswerRequest {
  question_id: number
  user_answer: string
}

/** 刷题提交答案响应 */
export interface SubmitAnswerResponse {
  is_correct: boolean
  correct_answer: string
  explanation: string | null
}
