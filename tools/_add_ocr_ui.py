# -*- coding: utf-8 -*-
"""知识图谱页接入 OCR：整本识别 → 进度 → 自动建图。"""
from pathlib import Path

p = Path("frontend/src/views/BookGraphView.vue")
s = p.read_text(encoding="utf-8")


def rep(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, f"count={s.count(a)} for {a[:60]!r}"
    s = s.replace(a, b)


# ---------------- 1) import ----------------
rep(
    "import { getMaterialMeta, pageFromUrl, type MaterialMeta } from '@/api/material'",
    """import {
  buildGraph,
  cancelOcr,
  getMaterialMeta,
  getOcrStatus,
  getStructure,
  pageFromUrl,
  startOcr,
  type MaterialMeta,
  type OcrState,
} from '@/api/material'""",
)

rep(
    "import { BookOpen, FileText, Loader2, Maximize2, Upload } from 'lucide-vue-next'",
    "import { BookOpen, FileText, Loader2, ScanText, Upload } from 'lucide-vue-next'",
)

# ---------------- 2) 状态与逻辑 ----------------
rep(
    """function openReader(page = 1) {
  readerPage.value = page
  readerOpen.value = true
}""",
    """function openReader(page = 1) {
  readerPage.value = page
  readerOpen.value = true
}

// ---------------- 扫描版 OCR ----------------
/**
 * 整本识别是 25~30 分钟的作业，所以这里必须"起作业 + 轮询"。
 * 任何"点一下等结果"的写法都会在 30 秒超时，得到一句假的"失败"。
 */
const ocr = ref<OcrState | null>(null)
const ocrBusy = ref(false)
const structCount = ref(0)
let ocrTimer: number | null = null

const ocrRunning = computed(() => ocr.value?.status === 'running')
const ocrPct = computed(() => ocr.value?.percent ?? 0)

async function refreshOcr() {
  try {
    ocr.value = await getOcrStatus(courseId.value)
  } catch {
    /* 忽略：轮询失败不该打断页面 */
  }
}

function stopPolling() {
  if (ocrTimer !== null) {
    window.clearInterval(ocrTimer)
    ocrTimer = null
  }
}

/** 轮询到 done 就自动建图；error 就停下并把原因摆出来 */
function pollOcr() {
  stopPolling()
  ocrTimer = window.setInterval(async () => {
    await refreshOcr()
    const st = ocr.value
    if (!st) return
    if (st.status === 'done') {
      stopPolling()
      ocrBusy.value = false
      await applyStructure()
    } else if (st.status === 'error' || st.status === 'cancelled' || st.status === 'interrupted') {
      stopPolling()
      ocrBusy.value = false
    }
  }, 2000)
}

async function startOcrFlow(pages?: string) {
  if (ocrBusy.value) return
  const tip = pages
    ? `只识别 ${pages} 页（用于先看效果）？`
    : `整本识别大约需要 25~30 分钟（584 页），期间可以关掉这个页面，进度会保留。继续？`
  if (!window.confirm(tip)) return
  ocrBusy.value = true
  try {
    ocr.value = await startOcr(courseId.value, pages)
    pollOcr()
  } catch (e: any) {
    ocrBusy.value = false
    importMsg.value = e?.response?.data?.detail || e?.message || 'OCR 启动失败'
  }
}

async function stopOcrFlow() {
  try {
    ocr.value = await cancelOcr(courseId.value)
  } catch {
    /* 忽略 */
  }
  stopPolling()
  ocrBusy.value = false
}

/** 识别完成 → 把章节结构写进课程图谱 → 重新拉图 */
async function applyStructure() {
  try {
    const st = await getStructure(courseId.value)
    structCount.value = st.count || 0
    if (!st.count) {
      importMsg.value = '识别完成，但没能从正文里定位到章节标题（这本可能是纯图册或目录缺失）'
      return
    }
    const r = await buildGraph(courseId.value, { apply: true, replaceExisting: true })
    importMsg.value = `已按教材生成 ${r?.nodes_added ?? 0} 个节点（${st.count} 章 / ${st.sections} 节）`
    await load()
  } catch (e: any) {
    importMsg.value = e?.response?.data?.detail || e?.message || '建图失败'
  }
}""",
)

# ---------------- 3) onMounted：进入页面先探一次 OCR 状态 ----------------
rep(
    """onMounted(() => {
  syncH()
  window.addEventListener('resize', syncH)
  load()
  loadMaterial()
})""",
    """onMounted(async () => {
  syncH()
  window.addEventListener('resize', syncH)
  load()
  await loadMaterial()
  await refreshOcr()
  // 上次识别到一半（或正在跑）时继续轮询，用户回来还能看到进度
  if (ocr.value?.status === 'running') {
    ocrBusy.value = true
    pollOcr()
  }
})""",
)

# ---------------- 4) 工具栏：扫描版才出现的「识别整本」 ----------------
rep(
    """        <button
          v-if="materialMeta?.pages" type="button" title="打开教材原文"
          class="bg-import bg-ghost" @click="openReader(1)"
        >
          <FileText :size="14" /> 教材
        </button>""",
    """        <button
          v-if="materialMeta?.pages" type="button" title="打开教材原文"
          class="bg-import bg-ghost" @click="openReader(1)"
        >
          <FileText :size="14" /> 教材
        </button>
        <!-- 扫描版（没有文字层）才需要 OCR；文字版直接解析更快 -->
        <button
          v-if="isTeacher && materialMeta?.pages && (materialMeta.has_text === false || ocr?.status === 'running')"
          type="button" title="逐页识别扫描件，自动分章建图"
          class="bg-import bg-ghost" :disabled="ocrRunning"
          @click="startOcrFlow()"
        >
          <Loader2 v-if="ocrRunning" :size="14" class="spin" />
          <ScanText v-else :size="14" />
          {{ ocrRunning ? `${ocrPct}%` : '识别整本' }}
        </button>""",
)

# ---------------- 5) 空态：换成识别引导 + 进度条 ----------------
rep(
    """        <div v-if="!rawNodes.length" class="bg-empty">
          <BookOpen :size="26" :stroke-width="1.6" />
          <p>这门课还没有知识结构</p>
          <span v-if="materialMeta?.pages">
            教材已导入（{{ materialMeta.pages }} 页）。{{
              materialMeta.has_text === false
                ? '这是扫描版，没有文字层，暂时无法自动分章；可先在线翻阅，或提供文字版教材。'
                : '点右上角「导入教材」重新解析，或到建课工作台按章节生成。'
            }}
          </span>
          <span v-else>到建课工作台导入教材，系统会按章节自动生成这张图。</span>
          <button v-if="materialMeta?.pages" class="bg-d-read" type="button" @click="openReader(1)">
            先翻一翻教材
          </button>
        </div>""",
    """        <div v-if="!rawNodes.length" class="bg-empty">
          <BookOpen :size="26" :stroke-width="1.6" />

          <!-- 扫描版：给一条"识别 → 分章 → 建图"的路，而不是只说"做不了" -->
          <template v-if="materialMeta?.pages && (materialMeta.has_text === false || ocr?.status === 'running')">
            <p>这是一份扫描教材（{{ materialMeta.pages }} 页，没有文字层）</p>
            <span>
              用视觉模型逐页识别，能自动读出「第几章 / 第几节」和页码，再据此生成知识图谱。
            </span>

            <div v-if="ocr && ocr.status !== 'idle'" class="bg-ocr">
              <div class="bg-ocr-head">
                <span>{{ ocrRunning ? '正在识别' : ocr.status === 'done' ? '识别完成' : '已停止' }}</span>
                <b>{{ ocrPct }}%</b>
              </div>
              <div class="bg-ocr-bar"><i :style="{ width: ocrPct + '%' }" /></div>
              <p class="bg-ocr-msg">{{ ocr.msg }}</p>
              <div class="bg-ocr-acts">
                <button v-if="ocrRunning" class="bg-d-read bg-ghostbtn" type="button" @click="stopOcrFlow">
                  暂停
                </button>
                <button
                  v-else-if="ocr.status !== 'done'" class="bg-d-read"
                  type="button" @click="startOcrFlow()"
                >
                  继续识别
                </button>
                <button
                  v-else-if="!rawNodes.length" class="bg-d-read"
                  type="button" @click="applyStructure()"
                >
                  生成图谱
                </button>
              </div>
            </div>

            <div v-else class="bg-ocr-acts">
              <button class="bg-d-read" type="button" @click="startOcrFlow()">整本识别</button>
              <button class="bg-d-read bg-ghostbtn" type="button" @click="startOcrFlow('1-60')">
                先试前 60 页
              </button>
            </div>
            <span class="bg-ocr-hint">
              整本约 25~30 分钟，按页落盘，中断后可续跑；识别过程中可以正常关掉页面。
            </span>
          </template>

          <template v-else>
            <p>这门课还没有知识结构</p>
            <span v-if="materialMeta?.pages">
              点右上角「导入教材」重新解析，或到建课工作台按章节生成。
            </span>
            <span v-else>到建课工作台导入教材，系统会按章节自动生成这张图。</span>
          </template>

          <button v-if="materialMeta?.pages" class="bg-d-read bg-ghostbtn" type="button" @click="openReader(1)">
            先翻一翻教材
          </button>
        </div>""",
)

# ---------------- 6) 样式 ----------------
anchor = ".bg-d-read {"
assert anchor in s
css = """/* OCR 进度块：空态里最重要的一块，给足宽度和对比度 */
.bg-ocr {
  width: min(520px, 92%);
  margin: 4px 0 2px;
  padding: 13px 15px 12px;
  border: 1px solid var(--paper-400);
  border-radius: var(--r-sm);
  background: var(--paper-50);
  text-align: left;
}
.bg-ocr-head {
  display: flex; align-items: baseline; justify-content: space-between;
  font-size: 12px; color: var(--ink-700); margin-bottom: 8px;
}
.bg-ocr-head b {
  font-size: 15px; color: var(--brand);
  font-variant-numeric: tabular-nums;
}
.bg-ocr-bar {
  height: 5px; border-radius: var(--r-pill);
  background: var(--paper-300); overflow: hidden;
}
.bg-ocr-bar i {
  display: block; height: 100%; border-radius: var(--r-pill);
  background: var(--brand);
  transition: width 0.6s var(--ease-out);
}
.bg-ocr-msg {
  margin: 8px 0 0; font-size: 11.5px; line-height: 1.6; color: var(--ink-500);
}
.bg-ocr-acts { display: flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
.bg-ocr-hint { font-size: 11px; color: var(--ink-400); line-height: 1.6; margin-top: 4px; }
/* 次级按钮：同一形制、不填充，避免两个实心按钮抢焦点 */
.bg-ghostbtn {
  background: transparent !important;
  border-color: var(--paper-400) !important;
  color: var(--ink-700) !important;
}
.bg-ghostbtn:hover { border-color: var(--brand) !important; color: var(--brand) !important; }
""" + anchor
s = s.replace(anchor, css, 1)

p.write_text(s, encoding="utf-8")
print("bookgraph ok, lines:", len(s.splitlines()))
