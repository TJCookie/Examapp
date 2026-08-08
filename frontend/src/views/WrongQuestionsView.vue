<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useWrongQuestionStore } from '@/stores/wrq_wrongQuestion'
import { ElMessage } from 'element-plus'
import type { WrongQuestionItem } from '@/api/wrongQuestion'
import type { QuestionType } from '@/types'

const router = useRouter()
const store = useWrongQuestionStore()

// ── 状态 ──────────────────────────────────
const wrq_activeBanks = ref<number[]>([])  // 默认全部折叠，点击展开

// 备注编辑状态
const wrq_editingId = ref<number | null>(null)
const wrq_noteDraft = ref('')

// ── 题型选项 ─────────────────────────────
const wrq_typeOptions: { value: QuestionType; label: string }[] = [
  { value: 'single_choice', label: '单选题' },
  { value: 'multi_choice', label: '多选题' },
  { value: 'true_false', label: '判断题' },
  { value: 'fill_blank', label: '填空题' },
  { value: 'short_answer', label: '简答题' },
]

function wrq_typeLabel(type: string) {
  return wrq_typeOptions.find((o) => o.value === type)?.label || type
}

// ── 错误次数分级提醒 ──────────────────────
function wrq_level(count: number): 'low' | 'mid' | 'high' | 'severe' {
  if (count >= 5) return 'severe'
  if (count >= 3) return 'high'
  if (count >= 2) return 'mid'
  return 'low'
}

function wrq_levelTag(count: number) {
  const map = { low: 'info', mid: 'warning', high: 'danger', severe: 'danger' }
  return map[wrq_level(count)]
}

function wrq_levelText(count: number) {
  if (count >= 5) return `错误 ${count} 次 · 高频错题`
  if (count >= 3) return `错误 ${count} 次 · 需重点复习`
  if (count >= 2) return `错误 ${count} 次 · 注意`
  return `错误 ${count} 次`
}

function wrq_levelClass(count: number) {
  return {
    'wrq-card-severe': count >= 5,
    'wrq-card-high': count >= 3 && count < 5,
  }
}

// ── 时间格式化 ────────────────────────────
function wrq_formatTime(dateStr: string) {
  const d = new Date(dateStr)
  return `${d.toLocaleDateString('zh-CN')} ${d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}`
}

// ── 备注操作 ──────────────────────────────
function wrq_startEdit(item: WrongQuestionItem) {
  wrq_editingId.value = item.id
  wrq_noteDraft.value = item.note || ''
}

function wrq_cancelEdit() {
  wrq_editingId.value = null
  wrq_noteDraft.value = ''
}

async function wrq_saveNote(item: WrongQuestionItem) {
  try {
    await store.updateNote(item.id, wrq_noteDraft.value.trim())
    ElMessage.success('备注已保存')
    wrq_editingId.value = null
  } catch {
    ElMessage.error('备注保存失败')
  }
}

// ── 初始化 ────────────────────────────────
onMounted(async () => {
  try {
    await store.fetchList()
    // 默认展开第一个题库（如果有错题）
    if (store.banks.length > 0) {
      wrq_activeBanks.value = [store.banks[0].bank_id]
    }
  } catch {
    ElMessage.error('加载错题失败')
  }
})
</script>

<template>
  <div class="wrq-container">
    <!-- 毛玻璃导航 -->
    <header class="cmn-header">
      <div class="cmn-header-inner">
        <el-button id="wrq_backBtn" text @click="router.push('/')">← 返回</el-button>
        <span class="wrq-title">错题本</span>
        <span class="wrq-count">共 {{ store.totalCount }} 道错题</span>
      </div>
    </header>

    <main class="wrq-body">
      <div v-loading="store.loading">
        <el-empty
          v-if="!store.loading && store.totalCount === 0"
          description="太棒了，当前没有错题"
        />

        <!-- 按题库分组的错题 -->
        <el-collapse
          v-else
          id="wrq_bankCollapse"
          v-model="wrq_activeBanks"
          class="wrq-collapse"
        >
          <el-collapse-item
            v-for="group in store.banks"
            :key="group.bank_id"
            :name="group.bank_id"
          >
            <template #title>
              <span class="wrq-bank-name">{{ group.bank_name }}</span>
              <el-tag size="small" type="warning" class="wrq-bank-count">
                {{ group.questions.length }} 道错题
              </el-tag>
            </template>

            <div class="wrq-question-list">
              <div
                v-for="q in group.questions"
                :key="q.id"
                class="wrq-question-card"
                :class="wrq_levelClass(q.wrong_count)"
              >
              <!-- 错误次数提醒 + 题型 + 时间 -->
              <div class="wrq-question-head">
                <el-tag :type="wrq_levelTag(q.wrong_count)" effect="dark">
                  {{ wrq_levelText(q.wrong_count) }}
                </el-tag>
                <el-tag size="small">{{ wrq_typeLabel(q.type) }}</el-tag>
                <span class="wrq-last-time">最近错误：{{ wrq_formatTime(q.last_wrong_at) }}</span>
              </div>

              <!-- 题干 -->
              <div class="wrq-stem">{{ q.stem }}</div>

              <!-- 选项 -->
              <div v-if="q.options && q.options.length" class="wrq-options">
                <div v-for="opt in q.options" :key="opt.label" class="wrq-option">
                  <span class="wrq-option-label">{{ opt.label }}.</span>
                  <span class="wrq-option-content">{{ opt.content }}</span>
                </div>
              </div>

              <!-- 答案与解析 -->
              <div class="wrq-answer-line">
                <span class="wrq-answer-label">正确答案：</span>
                <span class="wrq-answer-value">{{ q.answer }}</span>
              </div>
              <div v-if="q.explanation" class="wrq-explanation">
                <span class="wrq-explain-label">📖 解析：</span>
                {{ q.explanation }}
              </div>

              <!-- 备注区 -->
              <div class="wrq-note-area">
                <template v-if="wrq_editingId === q.id">
                  <el-input
                    id="wrq_noteInput"
                    v-model="wrq_noteDraft"
                    type="textarea"
                    :rows="2"
                    placeholder="记录你的易错点、记忆口诀或心得…"
                  />
                  <div class="wrq-note-actions">
                    <el-button id="wrq_noteCancelBtn" size="small" @click="wrq_cancelEdit">
                      取消
                    </el-button>
                    <el-button
                      id="wrq_noteSaveBtn"
                      size="small"
                      type="primary"
                      :loading="store.savingNoteId === q.id"
                      @click="wrq_saveNote(q)"
                    >
                      保存备注
                    </el-button>
                  </div>
                </template>
                <template v-else>
                  <div v-if="q.note" class="wrq-note-text">
                    <span class="wrq-note-prefix">📝 备注：</span>{{ q.note }}
                  </div>
                  <el-button
                    id="wrq_noteEditBtn"
                    size="small"
                    text
                    type="primary"
                    @click="wrq_startEdit(q)"
                  >
                    {{ q.note ? '编辑备注' : '+ 添加备注' }}
                  </el-button>
                </template>
              </div>
              </div>
            </div>
          </el-collapse-item>
        </el-collapse>
      </div>
    </main>
  </div>
</template>

<style scoped>
.wrq-container {
  min-height: 100vh;
  background: var(--app-bg);
}

.wrq-title {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.wrq-count {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.wrq-body {
  max-width: var(--app-content-width);
  margin: 0 auto;
  padding: 32px 22px 80px;
}

.wrq-collapse {
  border: none;
}

.wrq-bank-name {
  font-size: 0.88rem;
  font-weight: 600;
  margin-right: 10px;
}

.wrq-bank-count {
  margin-right: 12px;
}

.wrq-question-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 4px 0 8px;
}

.wrq-question-card {
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 18px;
  padding: 20px 24px;
  background: var(--app-bg);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.03);
}

.wrq-card-high {
  border-color: var(--el-color-danger-light-5);
  background: var(--el-color-danger-light-9);
}

.wrq-card-severe {
  border-color: var(--el-color-danger);
  border-width: 2px;
  background: var(--el-color-danger-light-8);
}

.wrq-question-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 10px;
  flex-wrap: wrap;
}

.wrq-last-time {
  font-size: 0.71rem;
  color: var(--el-text-color-secondary);
  margin-left: auto;
}

.wrq-stem {
  font-size: 0.88rem;
  line-height: 1.7;
  color: var(--el-text-color-primary);
  white-space: pre-wrap;
}

.wrq-options {
  margin: 10px 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.wrq-option {
  display: flex;
  gap: 8px;
  font-size: 0.82rem;
  color: var(--el-text-color-regular);
}

.wrq-option-label {
  font-weight: 600;
  flex-shrink: 0;
}

.wrq-answer-line {
  margin: 10px 0 6px;
  font-size: 0.82rem;
}

.wrq-answer-label {
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.wrq-answer-value {
  color: var(--el-color-success);
  font-weight: 600;
}

.wrq-explanation {
  background: var(--el-color-info-light-9);
  border-radius: 6px;
  padding: 10px 12px;
  font-size: 0.76rem;
  line-height: 1.7;
  color: var(--el-text-color-regular);
}

.wrq-explain-label {
  font-weight: 600;
}

.wrq-note-area {
  margin-top: 12px;
  border-top: 1px dashed var(--el-border-color-lighter);
  padding-top: 10px;
}

.wrq-note-text {
  font-size: 0.76rem;
  color: var(--el-text-color-regular);
  line-height: 1.7;
  white-space: pre-wrap;
  margin-bottom: 6px;
}

.wrq-note-prefix {
  font-weight: 600;
  color: var(--el-text-color-secondary);
}

.wrq-note-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 8px;
}
</style>
