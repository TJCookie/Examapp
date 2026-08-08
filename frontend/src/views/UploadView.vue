<script setup lang="ts">
import { ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useUploadStore } from '@/stores/bank'
import { upl_upload, type UploadResult } from '@/api/bank'
import { ElMessage } from 'element-plus'
import type { UploadFile, UploadRawFile } from 'element-plus'

const router = useRouter()
const uploadStore = useUploadStore()

// ── 状态 ──────────────────────────────────
const upl_fileList = ref<UploadFile[]>([])
const upl_template = ref('template_a')
const upl_uploading = ref(false)

// ── 模板选项 ─────────────────────────────
const upl_templateOptions = [
  {
    value: 'template_a',
    name: 'Word / PDF 文本题库',
    typeLabel: '模板 A · 标准编号型',
    desc: '题号 + 题干 + A/B/C/D 选项 + 答案 + 解析，适合普通 Word / PDF 文档',
    fileTypes: ['.docx', '.pdf'],
  },
  {
    value: 'template_b',
    name: 'Word / PDF 表格题库',
    typeLabel: '模板 B · 表格型',
    desc: 'Word / PDF 中的表格，每行一道题',
    fileTypes: ['.docx', '.pdf'],
  },
  {
    value: 'template_c',
    name: 'Excel 题库',
    typeLabel: '模板 C · 列映射型',
    desc: 'Excel 表格，首行标题列，每行一道题',
    fileTypes: ['.xlsx'],
  },
]

// ── 当前选中模板 ─────────────────────────
const upl_currentTemplate = computed(() => {
  return upl_templateOptions.find((t) => t.value === upl_template.value) || upl_templateOptions[0]
})

// ── 文件校验 ─────────────────────────────
function upl_beforeUpload(rawFile: UploadRawFile) {
  const ext = rawFile.name.split('.').pop()?.toLowerCase()
  if (ext !== 'docx' && ext !== 'pdf' && ext !== 'xlsx') {
    ElMessage.error('仅支持 .docx、.pdf 和 .xlsx 格式的题库文件')
    return false
  }
  if (rawFile.size > 50 * 1024 * 1024) {
    ElMessage.error('文件大小不能超过 50MB')
    return false
  }
  return true
}

// ── 选择文件后：校验格式并按文件类型自动匹配模板 ──
function upl_handleFileChange(file: UploadFile) {
  const raw = file.raw
  if (!raw) return

  const ext = raw.name.split('.').pop()?.toLowerCase() || ''
  if (ext !== 'docx' && ext !== 'pdf' && ext !== 'xlsx') {
    ElMessage.error('仅支持 .docx、.pdf 和 .xlsx 格式的题库文件')
    upl_fileList.value = upl_fileList.value.filter((f) => f.uid !== file.uid)
    return
  }
  if (raw.size > 50 * 1024 * 1024) {
    ElMessage.error('文件大小不能超过 50MB')
    upl_fileList.value = upl_fileList.value.filter((f) => f.uid !== file.uid)
    return
  }

  // 自动匹配：.xlsx → Excel 题库；.docx/.pdf → 保持或回退到文本题库
  const matched = ext === 'xlsx' ? 'template_c' : (upl_template.value === 'template_c' ? 'template_a' : upl_template.value)
  if (matched !== upl_template.value) {
    upl_template.value = matched
    const tpl = upl_templateOptions.find((t) => t.value === matched)
    ElMessage.info(`已根据文件格式自动选择「${tpl?.name}」`)
  }
}

// ── 上传解析 ──────────────────────────────
async function upl_handleUpload() {
  if (upl_fileList.value.length === 0) {
    ElMessage.warning('请先选择题库文件')
    return
  }

  const file = upl_fileList.value[0].raw
  if (!file) return

  // 提交前校验：模板与文件格式必须匹配
  const ext = file.name.split('.').pop()?.toLowerCase() || ''
  const isXlsxFile = ext === 'xlsx'
  const isXlsxTemplate = upl_template.value === 'template_c'
  if (isXlsxFile !== isXlsxTemplate) {
    const target = isXlsxFile ? 'template_c' : 'template_a'
    const tpl = upl_templateOptions.find((t) => t.value === target)
    upl_template.value = target
    ElMessage.warning(`模板与文件格式不匹配，已自动切换为「${tpl?.name}」`)
  }

  upl_uploading.value = true
  try {
    const res = await upl_upload(file, upl_template.value)
    const result = (res as unknown as UploadResult)
    uploadStore.setResult(result)
    ElMessage.success(`解析完成，共识别 ${result.questions.length} 道题目`)
    router.push(`/preview/${result.bank_id}`)
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detail || '上传解析失败')
  } finally {
    upl_uploading.value = false
  }
}
</script>

<template>
  <div class="upl-container">
    <!-- 毛玻璃导航 -->
    <header class="cmn-header">
      <div class="cmn-header-inner">
        <el-button id="upl_backBtn" text @click="router.push('/')">← 返回</el-button>
        <span class="upl-nav-title">上传题库</span>
      </div>
    </header>

    <main class="upl-main">
      <section class="cmn-hero">
        <h1 class="cmn-hero-title">上传题库</h1>
        <p class="cmn-hero-sub">
          选择文件格式与解析模板，系统会自动识别题目，解析后先预览再导入。
        </p>
      </section>

      <el-card class="upl-card" shadow="never">
        <!-- 模板选择 -->
        <div class="upl-section">
          <h3 class="upl-section-title">选择题库文件格式与解析模板</h3>
          <el-select
            id="upl_templateSelect"
            v-model="upl_template"
            class="upl-template-select"
          >
            <el-option
              v-for="tpl in upl_templateOptions"
              :key="tpl.value"
              :label="tpl.name"
              :value="tpl.value"
            >
              <div class="upl-template-item">
                <div class="upl-template-name">
                  {{ tpl.name }}
                  <el-tag
                    v-for="ext in tpl.fileTypes"
                    :key="ext"
                    size="small"
                    type="primary"
                    class="upl-template-tag"
                  >
                    {{ ext }}
                  </el-tag>
                </div>
                <div class="upl-template-sub">{{ tpl.typeLabel }}</div>
                <div class="upl-template-desc">{{ tpl.desc }}</div>
              </div>
            </el-option>
          </el-select>
          <div class="upl-template-hint">
            当前模板适用于上传：
            <el-tag
              v-for="ext in upl_currentTemplate.fileTypes"
              :key="ext"
              size="small"
              type="success"
              class="upl-template-hint-tag"
            >
              {{ ext }}
            </el-tag>
            <span class="upl-template-hint-desc">{{ upl_currentTemplate.desc }}</span>
          </div>
        </div>

        <!-- 文件上传 -->
        <div class="upl-section">
          <h3 class="upl-section-title">选择题库文件</h3>
          <el-upload
            v-model:file-list="upl_fileList"
            id="upl_fileUpload"
            class="upl-upload"
            drag
            :limit="1"
            :auto-upload="false"
            :before-upload="upl_beforeUpload"
            :on-change="upl_handleFileChange"
            accept=".docx,.pdf,.xlsx"
          >
            <el-icon class="upl-upload-icon"><UploadFilled /></el-icon>
            <div class="upl-upload-text">拖拽文件到此处或点击上传</div>
            <template #tip>
              <div class="upl-upload-tip">
                支持 .docx / .pdf / .xlsx 格式，最大 50MB
              </div>
            </template>
          </el-upload>
        </div>

        <!-- 提交按钮 -->
        <el-button
          id="upl_submitBtn"
          type="primary"
          size="large"
          :loading="upl_uploading"
          class="upl-submit-btn"
          @click="upl_handleUpload"
        >
          开始解析
        </el-button>
      </el-card>
    </main>
  </div>
</template>

<style scoped>
.upl-container {
  min-height: 100vh;
  background: var(--app-bg);
}

.upl-card {
  max-width: 620px;
  margin: 0 auto 80px;
  border-radius: 18px;
  border: 1px solid var(--app-border-light);
  box-shadow: 0 8px 30px rgba(0, 0, 0, 0.06);
}

.upl-section {
  margin-bottom: 24px;
}

.upl-section-title {
  font-size: 0.94rem;
  font-weight: 600;
  margin-bottom: 14px;
  color: var(--app-text-primary);
}

.upl-template-select {
  width: 100%;
}

.upl-template-item {
  padding: 2px 0;
}

.upl-template-name {
  font-size: 0.82rem;
  line-height: 1.5;
}

.upl-template-tag {
  margin-left: 6px;
}

.upl-template-sub {
  font-size: 0.71rem;
  color: var(--el-color-primary);
  margin-top: 2px;
}

.upl-template-desc {
  font-size: 0.71rem;
  color: var(--app-text-secondary);
  margin-top: 2px;
}

.upl-template-hint {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  font-size: 0.76rem;
  color: var(--app-text-secondary);
  margin-top: 10px;
}

.upl-template-hint-tag {
  margin: 0;
}

.upl-template-hint-desc {
  color: var(--app-text-tertiary);
  font-size: 0.71rem;
}

.upl-upload {
  width: 100%;
}

.upl-upload-icon {
  font-size: 2.82rem;
  color: var(--el-color-primary);
}

.upl-upload-text {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
  margin-top: 8px;
}

.upl-upload-tip {
  font-size: 0.71rem;
  color: var(--app-text-tertiary);
  margin-top: 8px;
}

.upl-submit-btn {
  width: 100%;
  padding: 13px 24px;
  font-size: 0.94rem;
}

.upl-nav-title {
  font-size: 0.82rem;
  color: var(--app-text-secondary);
}
</style>
