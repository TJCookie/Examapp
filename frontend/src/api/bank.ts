import { apiPost, apiGet, apiDelete } from './index'
import type { QuestionBank, Question } from '@/types'

/** 上传题库文件并获取解析预览 */
export function upl_upload(file: File, template: string) {
  const formData = new FormData()
  formData.append('file', file)
  formData.append('template', template)
  return apiPost<UploadResult>('/banks/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300000, // PDF 增强识别可能较慢，放宽到 5 分钟
  })
}

/** 获取题库解析预览 */
export function prv_getPreview(bankId: number) {
  return apiGet<UploadResult>(`/banks/${bankId}/preview`)
}

/** 确认导入（提交修正后的题目）。
 *  注意：后端期望 body 为数组 `[...]`，非 `{ questions: [...] }`。
 */
export function prv_confirm(bankId: number, questions: Question[]) {
  return apiPost<{ bank_id: number; question_count: number }>(
    `/banks/${bankId}/confirm`,
    questions,
  )
}

/** 获取题库列表 */
export function hom_fetchBanks() {
  return apiGet<{ banks: QuestionBank[] }>('/banks')
}

/** 删除题库 */
export function hom_deleteBank(bankId: number) {
  return apiDelete(`/banks/${bankId}`)
}

/** 上传解析结果类型 */
export interface UploadResult {
  bank_id: number | null
  bank_name: string
  questions: Question[]
  errors: Array<{ message: string; raw_text?: string | null }>
  template_name: string
  /** 是否使用了 OCR 增强识别（PDF 文本层乱码时） */
  ocr_used?: boolean
}
