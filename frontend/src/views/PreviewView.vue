<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUploadStore } from '@/stores/bank'
import { prv_getPreview, prv_confirm, type UploadResult } from '@/api/bank'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { Question, Option, QuestionType } from '@/types'

const route = useRoute()
const router = useRouter()
const uploadStore = useUploadStore()

// ── 状态 ──────────────────────────────────
const prv_bankId = ref(Number(route.params.bankId))
const prv_bankName = ref('')
const prv_questions = ref<Question[]>([])
const prv_errors = ref<Array<{ message: string; raw_text?: string | null }>>([])
const prv_loading = ref(false)
const prv_saving = ref(false)
const prv_ocrUsed = ref(false)
const prv_showOnlyIssues = ref(false)

// 编辑弹窗
const prv_editVisible = ref(false)
const prv_editingQuestion = ref<Question | null>(null)

// ── 题型选项 ─────────────────────────────
const prv_typeOptions: { value: QuestionType; label: string }[] = [
  { value: 'single_choice', label: '单选题' },
  { value: 'multi_choice', label: '多选题' },
  { value: 'true_false', label: '判断题' },
  { value: 'fill_blank', label: '填空题' },
  { value: 'short_answer', label: '简答题' },
]

// ── 初始化 ────────────────────────────────
onMounted(async () => {
  // 优先从 store 获取（上传后跳转过来的）
  if (uploadStore.uploadResult) {
    prv_bankName.value = uploadStore.uploadResult.bank_name
    prv_questions.value = uploadStore.uploadResult.questions
    prv_errors.value = uploadStore.uploadResult.errors
    prv_ocrUsed.value = !!uploadStore.uploadResult.ocr_used
    return
  }

  // 否则从 API 加载
  prv_loading.value = true
  try {
    const res = await prv_getPreview(prv_bankId.value)
    const data = (res as unknown as UploadResult)
    prv_bankName.value = data.bank_name
    prv_questions.value = data.questions
    prv_errors.value = data.errors
    prv_ocrUsed.value = !!data.ocr_used
  } catch {
    ElMessage.error('加载题库失败')
    router.push('/')
  } finally {
    prv_loading.value = false
  }
})

// ── 置信度与存疑筛选 ──────────────────────
const prv_issueCount = computed(() => {
  return prv_questions.value.filter(
    (q) => (q.issues?.length ?? 0) > 0 || (q.confidence ?? 1) < 0.8,
  ).length
})

const prv_filteredQuestions = computed(() => {
  if (!prv_showOnlyIssues.value) return prv_questions.value
  return prv_questions.value.filter(
    (q) => (q.issues?.length ?? 0) > 0 || (q.confidence ?? 1) < 0.8,
  )
})

function prv_confLevel(conf?: number): 'high' | 'mid' | 'low' | 'none' {
  if (conf == null) return 'none'
  if (conf >= 0.9) return 'high'
  if (conf >= 0.7) return 'mid'
  return 'low'
}

function prv_confTagType(conf?: number) {
  const map = { high: 'success', mid: 'warning', low: 'danger', none: 'info' }
  return map[prv_confLevel(conf)]
}

function prv_confLabel(conf?: number) {
  if (conf == null) return '—'
  const map = { high: '高', mid: '中', low: '低', none: '—' }
  return `${map[prv_confLevel(conf)]} ${conf.toFixed(2)}`
}

function prv_issueText(q: Question) {
  return (q.issues ?? []).join('；')
}

function prv_issueCountOf(q: Question) {
  return (q.issues ?? []).length
}

// ── 编辑题目 ──────────────────────────────
function prv_openEditor(question: Question) {
  const index = prv_questions.value.indexOf(question)
  prv_editingQuestion.value = JSON.parse(JSON.stringify({ ...question, _index: index }))
  prv_editVisible.value = true
}

function prv_addOption() {
  if (!prv_editingQuestion.value) return
  if (!prv_editingQuestion.value.options) {
    prv_editingQuestion.value.options = []
  }
  const label = String.fromCharCode(65 + prv_editingQuestion.value.options.length) // A, B, C...
  prv_editingQuestion.value.options.push({ label, content: '' })
}

function prv_removeOption(index: number) {
  if (!prv_editingQuestion.value?.options) return
  prv_editingQuestion.value.options.splice(index, 1)
  // 重新编号
  prv_editingQuestion.value.options.forEach((opt: Option, i: number) => {
    opt.label = String.fromCharCode(65 + i)
  })
}

function prv_saveEdit() {
  if (!prv_editingQuestion.value) return
  const idx = (prv_editingQuestion.value as Question & { _index: number })._index
  const { _index, ...clean } = prv_editingQuestion.value as Question & { _index: number }
  prv_questions.value[idx] = clean
  prv_editVisible.value = false
  ElMessage.success('题目已更新')
}

// ── 删除题目 ──────────────────────────────
async function prv_deleteQuestion(question: Question) {
  try {
    await ElMessageBox.confirm('确定删除该题目？', '确认删除', {
      type: 'warning',
    })
    const index = prv_questions.value.indexOf(question)
    if (index < 0) return
    prv_questions.value.splice(index, 1)
    ElMessage.success('已删除')
  } catch {
    // 取消
  }
}

// ── 确认导入 ──────────────────────────────
async function prv_handleConfirm() {
  if (prv_questions.value.length === 0) {
    ElMessage.warning('没有可导入的题目')
    return
  }
  prv_saving.value = true
  try {
    await prv_confirm(prv_bankId.value, prv_questions.value)
    uploadStore.clearResult()
    ElMessage.success(`导入成功，共 ${prv_questions.value.length} 道题目`)
    router.push('/')
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '导入失败')
  } finally {
    prv_saving.value = false
  }
}

// ── 题型标签颜色 ──────────────────────────
function prv_typeTagType(type: string) {
  const map: Record<string, string> = {
    single_choice: 'primary',
    multi_choice: 'success',
    true_false: 'warning',
    fill_blank: 'info',
    short_answer: '',
  }
  return map[type] || ''
}

function prv_typeLabel(type: string) {
  const option = prv_typeOptions.find((o) => o.value === type)
  return option?.label || type
}
</script>

<template>
  <div class="prv-container">
    <!-- 毛玻璃导航 -->
    <header class="cmn-header">
      <div class="cmn-header-inner">
        <el-button id="prv_backBtn" text @click="router.push('/')">← 返回</el-button>
        <span class="prv-title">解析预览 — {{ prv_bankName }}</span>
        <div class="prv-header-right">
          <span class="prv-count">共 {{ prv_questions.length }} 题</span>
          <el-button
            id="prv_confirmBtn"
            type="primary"
            size="small"
            :loading="prv_saving"
            @click="prv_handleConfirm"
          >
            确认导入
          </el-button>
        </div>
      </div>
    </header>

    <main class="prv-main">
      <!-- 解析错误提示 -->
      <el-alert
        v-if="prv_errors.length > 0"
        type="warning"
        :closable="false"
        class="prv-alert"
      >
        <template #title>
          解析过程中有 {{ prv_errors.length }} 个错误，以下题目可能需要手动补充
        </template>
      </el-alert>

      <!-- OCR 增强识别提示 -->
      <el-alert
        v-if="prv_ocrUsed"
        type="info"
        :closable="false"
        class="prv-alert"
        title="该文件为增强识别模式（PDF 文本层中文乱码）。题号、选项、答案来自 PDF 文本层，题干内容由 OCR 识别，请重点核对低置信度题目。"
      />

      <!-- 题目列表 -->
      <el-card v-loading="prv_loading" class="prv-card" shadow="never">
        <div class="prv-card-toolbar">
          <span class="prv-card-title">解析结果</span>
          <el-checkbox
            id="prv_issueFilter"
            v-model="prv_showOnlyIssues"
            class="prv-issue-filter"
          >
            只看存疑题目（{{ prv_issueCount }}）
          </el-checkbox>
        </div>

        <el-empty v-if="prv_questions.length === 0 && !prv_loading" description="未解析到题目" />

        <el-table
          v-else
          id="prv_questionTable"
          :data="prv_filteredQuestions"
          class="prv-table"
          row-class-name="prv-table-row"
        >
          <el-table-column type="index" label="#" width="50" />
          <el-table-column label="题型" width="90">
            <template #default="{ row }">
              <el-tag :type="prv_typeTagType(row.type)" size="small">
                {{ prv_typeLabel(row.type) }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="stem" label="题干" show-overflow-tooltip />
          <el-table-column prop="answer" label="答案" width="120" show-overflow-tooltip />
          <el-table-column label="置信度" width="150" sortable>
            <template #default="{ row }">
              <el-tag :type="prv_confTagType(row.confidence)" size="small">
                {{ prv_confLabel(row.confidence) }}
              </el-tag>
              <el-tooltip
                v-if="prv_issueCountOf(row) > 0"
                :content="prv_issueText(row)"
                placement="top"
              >
                <el-tag type="danger" size="small" class="prv-issue-tag">
                  存疑 {{ prv_issueCountOf(row) }}
                </el-tag>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="140" fixed="right">
            <template #default="{ row }">
              <el-button
                :id="`prv_editBtn_${row.id ?? row.sort_order}`"
                type="primary"
                link
                size="small"
                @click="prv_openEditor(row)"
              >
                编辑
              </el-button>
              <el-button
                :id="`prv_deleteBtn_${row.id ?? row.sort_order}`"
                type="danger"
                link
                size="small"
                @click="prv_deleteQuestion(row)"
              >
                删除
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </main>

    <!-- 编辑弹窗 -->
    <el-dialog
      v-model="prv_editVisible"
      id="prv_editDialog"
      title="编辑题目"
      width="680px"
      top="5vh"
      destroy-on-close
    >
      <el-form
        v-if="prv_editingQuestion"
        label-position="top"
      >
        <el-form-item label="题型">
          <el-select
            id="prv_editType"
            v-model="prv_editingQuestion.type"
          >
            <el-option
              v-for="opt in prv_typeOptions"
              :key="opt.value"
              :label="opt.label"
              :value="opt.value"
            />
          </el-select>
        </el-form-item>

        <el-form-item label="题干">
          <el-input
            id="prv_editStem"
            v-model="prv_editingQuestion.stem"
            type="textarea"
            :rows="2"
          />
        </el-form-item>

        <!-- 选项（选择题） -->
        <template v-if="['single_choice', 'multi_choice'].includes(prv_editingQuestion.type)">
          <el-form-item label="选项">
            <div
              v-for="(opt, oi) in prv_editingQuestion.options"
              :key="oi"
              class="prv-option-row"
            >
              <span class="prv-option-label">{{ opt.label }}.</span>
              <el-input
                :id="`prv_editOpt_${oi}`"
                v-model="opt.content"
                class="prv-option-input"
              />
              <el-button
                type="danger"
                :icon="'Delete'"
                circle
                size="small"
                @click="prv_removeOption(oi)"
              />
            </div>
            <el-button
              id="prv_addOptionBtn"
              type="primary"
              link
              size="small"
              @click="prv_addOption"
            >
              + 添加选项
            </el-button>
          </el-form-item>
        </template>

        <el-form-item label="正确答案">
          <el-input
            id="prv_editAnswer"
            v-model="prv_editingQuestion.answer"
          />
        </el-form-item>

        <el-form-item label="解析">
          <el-input
            id="prv_editExplanation"
            v-model="prv_editingQuestion.explanation"
            type="textarea"
            :rows="3"
          />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button id="prv_editCancelBtn" @click="prv_editVisible = false">取消</el-button>
        <el-button id="prv_editSaveBtn" type="primary" @click="prv_saveEdit">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.prv-container {
  min-height: 100vh;
  background: var(--app-bg);
}

.prv-title {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.prv-main {
  max-width: var(--app-content-width);
  margin: 0 auto;
  padding: 32px 22px 80px;
}

.prv-header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}

.prv-count {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}

.prv-issue-filter {
  font-size: 0.76rem;
}

.prv-alert {
  margin-bottom: 20px;
}

.prv-card {
  overflow-x: auto;
  border-radius: 18px;
  border: 1px solid var(--app-border-light);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.04);
}

.prv-card-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.prv-card-title {
  font-size: 1rem;
  font-weight: 600;
  color: var(--app-text-primary);
}

.prv-table {
  min-width: 680px;
}

.prv-issue-tag {
  margin-left: 6px;
}

.prv-option-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.prv-option-label {
  font-weight: 600;
  width: 24px;
  text-align: center;
}

.prv-option-input {
  flex: 1;
}
</style>
