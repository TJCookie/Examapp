import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { QuestionBank, Question } from '@/types'
import { hom_fetchBanks, hom_deleteBank } from '@/api/bank'

export const useBankStore = defineStore('bank', () => {
  // ── State ───────────────────────────────
  const banks = ref<QuestionBank[]>([])
  const loading = ref(false)

  // ── Getters ─────────────────────────────
  const bankCount = computed(() => banks.value.length)

  // ── Actions ─────────────────────────────
  async function fetchBanks() {
    loading.value = true
    try {
      const res = await hom_fetchBanks()
      banks.value = (res as unknown as { banks: QuestionBank[] }).banks || []
    } finally {
      loading.value = false
    }
  }

  async function deleteBank(bankId: number) {
    await hom_deleteBank(bankId)
    banks.value = banks.value.filter((b) => b.id !== bankId)
  }

  return {
    banks,
    loading,
    bankCount,
    fetchBanks,
    deleteBank,
  }
})

/** 上传/预览临时状态（不持久化） */
export const useUploadStore = defineStore('upload', () => {
  const uploadResult = ref<{
    bank_id: number | null
    bank_name: string
    questions: Question[]
    errors: Array<{ message: string; raw_text?: string | null }>
    template_name: string
    ocr_used?: boolean
  } | null>(null)

  const uploading = ref(false)

  function setResult(result: typeof uploadResult.value) {
    uploadResult.value = result
  }

  function clearResult() {
    uploadResult.value = null
  }

  return {
    uploadResult,
    uploading,
    setResult,
    clearResult,
  }
})
