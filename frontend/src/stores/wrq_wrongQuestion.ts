import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import {
  wrq_fetchList,
  wrq_updateNote,
  type WrongQuestionItem,
  type BankWrongGroup,
} from '@/api/wrongQuestion'

export const useWrongQuestionStore = defineStore('wrongQuestion', () => {
  // ── State ───────────────────────────────
  const items = ref<WrongQuestionItem[]>([])
  const loading = ref(false)
  const savingNoteId = ref<number | null>(null)

  // ── Getters ─────────────────────────────
  /** 按题库分组的错题（保持后端排序：错误次数降序） */
  const banks = computed<BankWrongGroup[]>(() => {
    const map = new Map<number, BankWrongGroup>()
    for (const it of items.value) {
      let group = map.get(it.bank_id)
      if (!group) {
        group = { bank_id: it.bank_id, bank_name: it.bank_name, questions: [] }
        map.set(it.bank_id, group)
      }
      group.questions.push(it)
    }
    return [...map.values()]
  })

  const totalCount = computed(() => items.value.length)

  // ── Actions ─────────────────────────────
  async function fetchList() {
    loading.value = true
    try {
      const res = await wrq_fetchList()
      items.value = (res as unknown as { items: WrongQuestionItem[] }).items || []
    } finally {
      loading.value = false
    }
  }

  async function updateNote(wrongId: number, note: string) {
    savingNoteId.value = wrongId
    try {
      const res = await wrq_updateNote(wrongId, note)
      const data = res as unknown as { id: number; note: string | null }
      const item = items.value.find((x) => x.id === data.id)
      if (item) item.note = data.note
      return data
    } finally {
      savingNoteId.value = null
    }
  }

  return {
    items,
    loading,
    savingNoteId,
    banks,
    totalCount,
    fetchList,
    updateNote,
  }
})
