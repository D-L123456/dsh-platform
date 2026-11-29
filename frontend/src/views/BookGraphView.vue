<script setup lang="ts">
/**
 * 教材知识图谱（书页式）。
 *
 * 与「能力图谱」的区别：
 *   - 能力图谱是**编辑结构**（两级放射 + 权重连线），用来配课；
 *   - 这一页是**读结构**（力导向 + 按章分色 + 关系标签），用来"看这本书长什么样"。
 *   两者共用 knowledge.nodes / edges 这份数据，只是呈现方式不同。
 *
 * 分组口径：一级节点 = 章。整章同色，章内小节跟随章色，
 * 这样图上一眼能看出"哪几簇属于同一章"，而不是 20 个同色圆点。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSubjectPack } from '@/composables/useSubjectPack'
import RadialTree from '@/components/graph/RadialTree.vue'
import type { FGEdge, FGNode } from '@/components/graph/ForceGraph.vue'
import BookReader from '@/components/material/BookReader.vue'
import {
  cancelOcr,
  getMaterialMeta,
  getOcrStatus,
  getStructure,
  pageFromUrl,
  purgeTextbookNodes,
  saveStructure,
  startOcr,
  type MaterialMeta,
  type OcrState,
} from '@/api/material'
import { getKbStats, type KbStats } from '@/api/kb'
import { BookOpen, Check, FileText, Loader2, Pencil, ScanText, Search, Sparkles, Trash2, Upload } from 'lucide-vue-next'
import FlowSteps from '@/components/studio/FlowSteps.vue'
import ImportProgress from '@/components/studio/ImportProgress.vue'
import {
  getTextbookImport,
  startTextbookImport,
  type ImportJob,
} from '@/api/admin'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const { manifest, loading, error, load, currentCourseId } = useSubjectPack()
const userStore = useUserStore()
/** 教师端走建课流程（顶部带流程条）；学生只看图，用返回按钮 */
const isTeacher = computed(() => userStore.role === 'teacher')

// ---------------- 教材导入 ----------------
const fileInput = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const importMsg = ref('')
/** 导入作业：有它就挂进度浮层，老师能看见 AI 跑到哪一步 */
const importJob = ref<ImportJob | null>(null)

/** 作业结束：拉一遍图谱/教材信息，把结果写成一行提示 */
async function finishImport(job: ImportJob) {
  importing.value = false
  if (job.status === 'error') {
    importMsg.value = job.error || '导入失败'
    return
  }
  const r: any = job.result || {}
  const h = r.hierarchy || {}
  importMsg.value =
    `已解析 ${r.sections_count ?? 0} 节 · 新建 ${r.nodes_created ?? 0} 个知识点` +
    (h.chapters ? ` · 归入 ${h.chapters} 章` : '') +
    (r.material_note ? ` · ${r.material_note}` : '')
  // 图读的是教材结构（不是知识点），必须重新拉一次，否则导入完画布还是空的
  await load()
  await loadStruct()
  await loadMaterial()
}

/**
 * 轮询导入进度。
 *
 * 用「上一轮结束再排下一轮」而不是 setInterval：网络慢的时候 setInterval 会把
 * 请求堆起来（每次 900ms 发一个，前面还没回），越堆越慢，进度反而更迟钝。
 */
let pollTimer: number | null = null

function stopImportPoll() {
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer)
    pollTimer = null
  }
}

function schedulePoll(delay = 900) {
  if (pollTimer !== null) window.clearTimeout(pollTimer)
  pollTimer = window.setTimeout(runPoll, delay)
}

async function runPoll() {
  const cur = importJob.value
  if (!cur) return stopImportPoll()
  if (cur.status !== 'running') return stopImportPoll()
  try {
    const r = await getTextbookImport(courseId.value, cur.id)
    if (r?.state) importJob.value = r.state
    if (r?.state && r.state.status !== 'running') {
      await finishImport(r.state)
      return stopImportPoll()
    }
  } catch {
    // 网络抖一下就跳过这一轮，下一轮接着来，别把面板直接抹掉
  }
  if (importJob.value?.status === 'running') schedulePoll()
}

function pollImport() {
  stopImportPoll()
  schedulePoll(600)
}

/** 选好文件 → 起一个导入作业 → 开始轮询（上传本身只花几百毫秒） */
async function onPickFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  importing.value = true
  // 上传阶段还没有作业可看（185MB 的 PDF 要走十几秒），先给一句确定的提示，
  // 别让老师以为点了没反应
  importMsg.value = `正在上传《${f.name}》（${(f.size / 1024 / 1024).toFixed(1)} MB）…`
  try {
    const r = await startTextbookImport(courseId.value, f)
    importMsg.value = ''
    importJob.value = r.state
    pollImport()
  } catch (err: any) {
    importing.value = false
    importMsg.value = err?.response?.data?.detail || err?.message || '导入失败'
  } finally {
    if (fileInput.value) fileInput.value.value = ''
  }
}

/**
 * 进页面时接管"上一次没看完的导入"。
 *
 * 老师可能导完就切走了、或者刷新了一下 —— 作业在后端还在跑，
 * 这里重新挂上轮询，进度条接着走，而不是从零开始看不见。
 */
async function resumeImport() {
  try {
    const r = await getTextbookImport(courseId.value)
    if (r?.state?.status === 'running') {
      importJob.value = r.state
      importing.value = true
      pollImport()
    }
  } catch {
    // 没有作业 / 接口不可用都正常，安静跳过
  }
}

const courseId = computed(() => String(route.params.courseId || currentCourseId.value || ''))
const courseName = computed(() => (manifest.value as any)?.course?.name || '课程')
const courseDesc = computed(() => (manifest.value as any)?.course?.description || '')

const REL_LABEL: Record<string, string> = {
  prerequisite: '前置',
  related: '相关',
  part_of: '属于',
  extends: '延伸',
}

const picked = ref<FGNode | null>(null)
// ---------------- 教材 ----------------
const materialMeta = ref<MaterialMeta | null>(null)
const readerOpen = ref(false)
const readerPage = ref(1)

/** 拉一次教材概况：决定是否显示「教材」按钮、空态文案要不要引导导入 */
async function loadMaterial() {
  try {
    materialMeta.value = await getMaterialMeta(courseId.value)
  } catch {
    materialMeta.value = null
  }
}

function openReader(page = 1) {
  readerPage.value = page
  readerOpen.value = true
}

/** 详情卡的补充资料：教材小节同样要带 token 才能读，不能 <a target="_blank">。
 *  这里直接在本页选中该节 / 打开原文对应页；静态文件与外链才新标签打开。 */
function openPickedResource(r: any) {
  const url = String(r?.url || '')
  if (!url) return
  if (/\/textbook\//.test(url)) {
    const sid = decodeURIComponent(url.split('/textbook/')[1] || '')
    if (sid && rawNodes.value.some((n: any) => String(n.id) === sid)) {
      pickId(sid)
      nextTick(() => treeRef.value?.focus?.(sid))
    }
    const page = Number(r.page || pickedPage.value || 0)
    if (page > 0 && materialMeta.value?.pages) openReader(page)
    return
  }
  window.open(url, '_blank', 'noopener')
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

/** 只有"没有文字层的 PDF"才走 OCR：Word 没有页图，点了也只会报错 */
const isScanPdf = computed(
  () => !!materialMeta.value?.pages
    && materialMeta.value.kind !== 'text'
    && (materialMeta.value.has_text === false || ocr.value?.status === 'running'),
)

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

/** 识别完成 → 载入教材章节结构（结构存在教材库 sidecar，不碰能力图谱） */
async function applyStructure() {
  try {
    await loadStruct()
    const n = rawNodes.value.length
    if (!n) {
      importMsg.value = '识别完成，但没能从正文里定位到章节标题（这本可能是纯图册或目录缺失）'
      return
    }
    const secs = rawNodes.value.filter((x) => x.parent).length
    importMsg.value = `已载入教材结构：${structCount.value} 章 / ${secs} 节`
  } catch (e: any) {
    importMsg.value = e?.response?.data?.detail || e?.message || '载入失败'
  }
}

/** 选中节点如果带页码（教材结构节点）或挂了教材资源，就能直接翻到那一页 */
const pickedPage = computed<number | null>(() => {
  const meta = picked.value?.meta as any
  if (meta?.page) return Number(meta.page)
  const res = (meta?.resources ?? []) as any[]
  for (const r of res) {
    const n = pageFromUrl(r?.url)
    if (n) return n
  }
  return null
})

/** 画布高度跟着视口走：写死 640 时，高屏下整页下半截全是空白 */
const graphH = ref(640)
const stageRef = ref<HTMLElement | null>(null)
let stageRO: ResizeObserver | null = null
/** 画布高度 = 舞台真实高度（而不是 innerHeight 减一个猜出来的页头高度） */
function measureStage() {
  const el = stageRef.value
  if (!el) return
  const h = Math.round(el.clientHeight)
  if (h > 200 && Math.abs(h - graphH.value) > 1) graphH.value = h
}

/**
 * 教材知识图谱的数据源 = 教材库的章节结构（OCR 产物），
 * **不是** pack.knowledge —— 那是能力图谱（老师按岗位能力手编）的领地。
 * 两者概念不同、存储不同、页面不同；混用会把老师的 Ability 图冲成书的目录。
 */
const struct = ref<{ chapters: Array<{ title: string; page: number; sections: Array<{ title: string; page: number }> }> } | null>(null)
const structLoaded = ref(false)

/**
 * 知识库规模：教材切块 + 能力点 + 章节。
 * 它决定"AI 助学回答时能引用到多少东西"，放在页头是给老师一个明确反馈：
 * 这本书导进来不是只能看看图，它已经变成 AI 的资料库了。
 */
const kbStats = ref<KbStats | null>(null)

async function loadKb() {
  try {
    kbStats.value = await getKbStats(courseId.value)
  } catch {
    kbStats.value = null
  }
}

async function loadStruct() {
  try {
    const st = await getStructure(courseId.value)
    struct.value = st
    structCount.value = st.count || 0
  } catch {
    struct.value = null
  } finally {
    structLoaded.value = true
  }
}

// ---------------- 老师编辑结构 ----------------
/**
 * OCR 出来的目录一定会有错字、漏节、多出来的"彩图/图版"。
 * 所以这张图不能只是"读"的产物：老师必须能改。
 *
 * 编辑走**草稿**：`draft` 是服务端结构的深拷贝，编辑期间图直接读草稿
 * （所见即所改），保存才 PUT 整棵树；取消则草稿丢弃，服务端那份一个字没动。
 */
interface ESec { title: string; page: number }
interface EChap { title: string; page: number; part?: string; sections: ESec[] }

const editing = ref(false)
const draft = ref<EChap[]>([])
const saving = ref(false)
const editMsg = ref('')
/** 删除章时勾了"连带删知识点"的章标题，保存结构后统一调 purge（只删导入产物） */
const pendingPurge = ref<string[]>([])
const clearing = ref(false)

/** 编辑时读草稿，否则读服务端那份 */
const liveChapters = computed<EChap[]>(() =>
  editing.value ? draft.value : ((struct.value?.chapters as unknown as EChap[]) || []),
)

function cloneChapters(src: any[]): EChap[] {
  return (src || []).map((c) => ({
    title: String(c.title || ''),
    page: Number(c.page || 0),
    part: String(c.part || ''),
    sections: (c.sections || []).map((s: any) => ({
      title: String(s.title || ''),
      page: Number(s.page || 0),
    })),
  }))
}

function startEdit() {
  if (!rawNodes.value.length) return
  draft.value = cloneChapters(struct.value?.chapters || [])
  editing.value = true
  picked.value = null
  editMsg.value = ''
}

function cancelEdit() {
  if (saving.value) return
  editing.value = false
  draft.value = []
  picked.value = null
  editMsg.value = ''
}

/** 结构变了（增/删/移章）→ 节点 id 会整体错位，展开状态和视图都得复位 */
function resetTree() {
  treeRef.value?.reset?.()
}

/** 当前选中的是第几章第几节（id 是 ch-3 / ch-3-2 这种位置编码） */
const sel = computed(() => {
  const m = /^ch-(\d+)(?:-(\d+))?$/.exec(picked.value?.id || '')
  if (!m) return null
  const ci = Number(m[1]) - 1
  const si = m[2] ? Number(m[2]) - 1 : -1
  const ch = draft.value[ci]
  if (!ch) return null
  // 只选中章时给个空壳，避免模板里到处写可选链（si>=0 才渲染节编辑器）
  const sec: ESec = (si >= 0 && ch.sections[si]) || { title: '', page: 0 }
  return { ci, si, ch, sec }
})

function pickId(id: string) {
  picked.value = { id } as unknown as FGNode
}

function addChapter() {
  const n = draft.value.length
  const last = draft.value[n - 1]
  draft.value.push({
    title: `第 ${n + 1} 章`,
    page: last ? last.page : 1,
    part: '',
    sections: [],
  })
  pickId(`ch-${n + 1}`)
  resetTree()
  editMsg.value = ''
}

function addSection(ci: number) {
  const ch = draft.value[ci]
  if (!ch) return
  const k = ch.sections.length
  const last = ch.sections[k - 1]
  ch.sections.push({ title: `第 ${k + 1} 节`, page: last ? last.page : ch.page })
  pickId(`ch-${ci + 1}-${k + 1}`)
  editMsg.value = ''
}

function moveChapter(ci: number, dir: number) {
  const j = ci + dir
  if (j < 0 || j >= draft.value.length) return
  const arr = draft.value
  const tmp = arr[ci]
  arr[ci] = arr[j]
  arr[j] = tmp
  pickId(`ch-${j + 1}`)
  resetTree()
}

function moveSection(ci: number, si: number, dir: number) {
  const ch = draft.value[ci]
  if (!ch) return
  const j = si + dir
  if (j < 0 || j >= ch.sections.length) return
  const tmp = ch.sections[si]
  ch.sections[si] = ch.sections[j]
  ch.sections[j] = tmp
  pickId(`ch-${ci + 1}-${j + 1}`)
}

function removeChapter(ci: number) {
  const ch = draft.value[ci]
  if (!ch) return
  const last = draft.value.length <= 1
  // 「至少保留一章」的限制已放开：导入错了想清空整本，就该能删到 0 章（后端 allow_empty）
  if (last && !confirm('这是最后一章，删除后这本书的结构就空了（可以重新导入教材）。确定删除？')) return
  // 导入生成的知识点一并删，画布上才会真的消失；老师手编的节点不受影响
  if (
    ch.title.trim() &&
    confirm(
      `同时删除「${ch.title.trim()}」在图谱里生成的知识点吗？\n` +
      '只删教材导入产生的节点（含连线和任务引用）。\n点「保存结构」后才生效。'
    )
  ) {
    if (!pendingPurge.value.includes(ch.title.trim())) pendingPurge.value.push(ch.title.trim())
  }
  draft.value.splice(ci, 1)
  picked.value = null
  resetTree()
  editMsg.value = last ? '结构将为空，保存后可重新导入教材' : ''
}

function removeSection(ci: number, si: number) {
  const ch = draft.value[ci]
  if (!ch) return
  ch.sections.splice(si, 1)
  const next = Math.min(si, ch.sections.length - 1)
  pickId(next >= 0 ? `ch-${ci + 1}-${next + 1}` : `ch-${ci + 1}`)
  editMsg.value = ''
}

/** 空标题是唯一会写坏数据的情况，本地先拦一道，别等后端 422 */
function validateDraft(): string {
  for (let i = 0; i < draft.value.length; i++) {
    const c = draft.value[i]
    if (!c.title.trim()) return `第 ${i + 1} 章 的标题还没填`
    for (let j = 0; j < c.sections.length; j++) {
      if (!c.sections[j].title.trim()) return `第 ${i + 1} 章 第 ${j + 1} 节 的标题还没填`
    }
  }
  return ''
}

async function saveEdits() {
  if (saving.value) return
  const bad = validateDraft()
  if (bad) {
    editMsg.value = bad
    return
  }
  saving.value = true
  editMsg.value = ''
  try {
    const payload = draft.value.map((c) => ({
      title: c.title.trim(),
      page: Number(c.page) || 0,
      part: c.part || '',
      sections: c.sections.map((s) => ({
        title: s.title.trim(),
        page: Number(s.page) || 0,
      })),
    }))
    const r = await saveStructure(courseId.value, payload, draft.value.length === 0)
    struct.value = { ...(struct.value || {}), chapters: r.chapters } as any
    structCount.value = r.count
    editing.value = false
    draft.value = []
    picked.value = null
    // 保存完结构，把删章时勾选的知识点一并从图谱清掉
    let purgeNote = ''
    const purges = [...pendingPurge.value]
    pendingPurge.value = []
    if (purges.length) {
      try {
        const pr = await purgeTextbookNodes(courseId.value, purges)
        purgeNote = `，已删除 ${pr.removed} 个导入知识点`
        await load()
      } catch (e: any) {
        purgeNote = `；知识点删除失败：${e?.response?.data?.detail || e?.message || '未知错误'}`
      }
    }
    importMsg.value = `结构已保存：${r.count} 章 / ${r.sections} 节${purgeNote}`
    resetTree()
  } catch (e: any) {
    editMsg.value = e?.response?.data?.detail || e?.message || '保存失败'
  } finally {
    saving.value = false
  }
}

/** 一键清空本次导入：所有「来自教材」的知识点 + 整份章节结构，重来。
 *  只动导入产物（老师手编的能力/知识点不受影响），双重确认后才执行。 */
async function clearImported() {
  const hasStruct = structCount.value > 0
  if (
    !confirm(
      '清空本次导入的全部内容？\n\n' +
      '· 图谱里教材生成的知识点（含连线和任务引用）\n' +
      (hasStruct ? '· 章节结构（编辑抽屉里那棵树）\n' : '') +
      '\n老师手编的能力节点不受影响。导入错的教材用这个重来最干净。'
    )
  )
    return
  if (!confirm('再次确认：真的清空吗？此操作保存后不可恢复。')) return
  clearing.value = true
  try {
    const pr = await purgeTextbookNodes(courseId.value, [])
    if (hasStruct) {
      await saveStructure(courseId.value, [], true)
      struct.value = { ...(struct.value || {}), chapters: [] } as any
      structCount.value = 0
    }
    await load()
    resetTree()
    picked.value = null
    importMsg.value = `已清空本次导入：删除 ${pr.removed} 个知识点` + (hasStruct ? '，结构已重置' : '')
  } catch (e: any) {
    importMsg.value = e?.response?.data?.detail || e?.message || '清空失败'
  } finally {
    clearing.value = false
  }
}

/** 结构 → 扁平节点（RadialTree / 搜索共用）。章节点带 secs，给图"篇幅呼吸"用 */
const rawNodes = computed<any[]>(() => {
  const chs = liveChapters.value
  const out: any[] = []
  chs.forEach((c, i) => {
    const cid = `ch-${i + 1}`
    const secs = (c.sections || []).length
    out.push({
      id: cid,
      name: c.title,
      parent: null,
      chapter: i + 1,
      page: c.page,
      secs,
      description: `教材章节 · ${secs} 节` + (c.page ? `（第 ${c.page} 页起）` : ''),
    })
    ;(c.sections || []).forEach((sec, j) => {
      out.push({
        id: `${cid}-${j + 1}`,
        name: sec.title,
        parent: cid,
        chapter: i + 1,
        page: sec.page,
        // 不再拼"教材原文 · 第 N 页"：详情卡上已经有同名的翻页按钮，
        // 两行一模一样的字只会让人以为在说两件事（悬停提示里本来就带页码）
      })
    })
  })
  return out
})

const chapterOf = computed(() => {
  const map = new Map<string, string>()
  const parent = new Map(rawNodes.value.map((n) => [n.id, n.parent || '']))
  const rootOf = (id: string) => {
    let cur = id
    const seen = new Set<string>()
    while (parent.get(cur) && !seen.has(cur)) {
      seen.add(cur)
      cur = parent.get(cur) as string
    }
    return cur
  }
  for (const n of rawNodes.value) map.set(n.id, rootOf(n.id))
  return map
})

/** 分组键：优先用章号（真正的"第几章"），没有章号的课退回按一级节点分组 */
const groupKeyOf = (n: any): string =>
  n.chapter != null ? 'ch-' + n.chapter : chapterOf.value.get(n.id) || n.id

/** 组名："第 1 章 · 集合"。只写"第 1 章"太干，只写章名又看不出顺序 */
function groupNameOf(key: string): string {
  if (key.startsWith('ch-')) {
    const no = key.slice(3)
    const head = rawNodes.value.find((x) => !x.parent && String(x.chapter) === no)
    if (!head) return '第 ' + no + ' 章'
    // 教材导入的章节点名往往已经是"第1章 线性表"，再拼一次就成"第1章 · 第1章 线性表"
    // 中文数字也算：教材标题多是"第十五章 艾美耳科…"，只去阿拉伯数字会得到
    // "第 15 章 · 第十五章 艾美耳科…"，同一个章号说两遍。
    const bare = head.name
      .replace(/^第\s*[一二三四五六七八九十百千零〇\d]+\s*章\s*/, '')
      .replace(/^Chapter\s*\d+\s*/i, '')
    return bare ? '第 ' + no + ' 章 · ' + bare : head.name
  }
  return rawNodes.value.find((x) => x.id === key)?.name || key
}

/** 六个套色，偏印刷品，不用荧光色 —— 这是书的目录，不是游戏地图 */
const PALETTE = ['#3b6ea5', '#4f8a5b', '#a8763e', '#6b5b95', '#a5544b', '#3f7d7a']

const groups = computed(() => {
  const out: { key: string; label: string; count: number; color: string }[] = []
  const seen = new Map<string, any>()
  for (const n of rawNodes.value) {
    const key = groupKeyOf(n)
    if (!seen.has(key)) {
      const g = { key, label: groupNameOf(key), count: 0, color: PALETTE[seen.size % PALETTE.length] }
      seen.set(key, g)
      out.push(g)
    }
    seen.get(key).count++
  }
  return out
})

const colors = computed<Record<string, string>>(() => {
  const out: Record<string, string> = { __root__: '#1d3557' }
  for (const g of groups.value) out[g.key] = g.color
  return out
})

const legend = computed(() => groups.value)

const nodes = computed<FGNode[]>(() => {
  const out: FGNode[] = []
  if (!rawNodes.value.length) return out

  for (const n of rawNodes.value) {
    const chap = groupKeyOf(n)
    const isChapter = !n.parent
    out.push({
      id: n.id,
      name: n.name,
      group: chap,
      level: isChapter ? 1 : 2,
      // 径向树靠 parent 决定"谁在谁旁边展开"，必须带出来
      parent: n.parent || null,
      r: isChapter ? 30 : 19,
      meta: { ...n, kind: isChapter ? 'chapter' : 'point' },
    })
  }
  return out
})

// ---------------- 闯关页带 ?task= 进来：高亮本任务涉及的章节 ----------------
/**
 * 任务挂的是能力图谱里的知识节点（章节点或知识点），这里要映射回教材结构的章标题：
 * 沿 parent 上溯，取第一个名字与结构里某章标题一致的节点，避免把两套 id 写死。
 */
const focusTaskId = computed(() => (typeof route.query.task === 'string' ? route.query.task : ''))

const focusChapterNames = computed<string[]>(() => {
  if (!focusTaskId.value || !manifest.value || !structLoaded.value) return []
  const p: any = manifest.value
  const knodes: any[] = p.knowledge?.nodes ?? []
  const byId = new Map(knodes.map((n: any) => [n.id, n]))
  const tmap: Record<string, string[]> = p.knowledge?.task_node_map ?? {}
  let ids: string[] = Object.keys(tmap).length ? (tmap[focusTaskId.value] ?? []) : []
  if (!ids.length) {
    for (const lv of p.levels ?? []) {
      for (const t of lv.tasks ?? []) if (t.id === focusTaskId.value) ids = t.knowledge_nodes ?? []
    }
  }
  const chapterTitles = new Set(
    ((struct.value?.chapters as any[]) ?? []).map((c) => String(c.title || '').trim()),
  )
  const out = new Set<string>()
  for (const id of ids) {
    let n: any = byId.get(id)
    const seen = new Set<string>()
    while (n && !seen.has(n.id)) {
      seen.add(n.id)
      const nm = String(n.name || '').trim()
      if (nm && chapterTitles.has(nm)) { out.add(nm); break }
      n = n.parent ? byId.get(n.parent) : null
    }
  }
  return [...out]
})

const focusIds = computed(() =>
  rawNodes.value
    .filter((n: any) => focusChapterNames.value.includes(String(n.name || '').trim()))
    .map((n: any) => String(n.id)),
)

// 结构异步加载完再选中并滚动到第一个相关章；任务切换时同样重新定位
watch(
  [focusIds, structLoaded],
  ([ids, ok]) => {
    if (!ok || !ids.length) return
    pickId(String(ids[0]))
    nextTick(() => treeRef.value?.focus?.(String(ids[0])))
  },
)

const edges = computed<FGEdge[]>(() => {
  const out: FGEdge[] = []
  const has = new Set<string>()

  for (const n of rawNodes.value) {
    if (!n.parent) continue
    const key = `${n.parent}>${n.id}`
    if (has.has(key)) continue
    has.add(key)
    out.push({ source: n.parent, target: n.id, kind: 'tree' })
  }
  return out
})

const pickedNode = computed(() => picked.value?.meta ?? null)
/** 中文数字转阿拉伯数字（"十五" → 15），够用到百位，解析失败返回 null */
function cnNum(raw: string): number | null {
  if (!raw) return null
  if (/^\d+$/.test(raw)) return Number(raw)
  const digit: Record<string, number> = {
    零: 0, 〇: 0, 一: 1, 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9,
  }
  let total = 0
  let cur = 0
  for (const ch of raw) {
    if (ch in digit) cur = digit[ch]
    else if (ch === '十') { total += (cur || 1) * 10; cur = 0 }
    else if (ch === '百') { total += (cur || 1) * 100; cur = 0 }
    else return null
  }
  return total + cur
}

/**
 * 选中节点在本章里的位置。
 * 这张卡只有"节"会弹（点章是就地展开、换编辑器），所以不报"下辖 0 节"，
 * 报"第 5 节 / 共 14 节"——这个才是看的人想知道的信息。
 *
 * 序号优先取标题里的"第X节"：OCR 会漏节（第十五章就是从"第二节"开始的），
 * 拿数组下标去编号会出现"标题写第五节、这里写第 4 节"这种自相矛盾。
 */
const pickedPos = computed(() => {
  const m = /^ch-(\d+)-(\d+)$/.exec(picked.value?.id || '')
  if (!m) return null
  const ci = Number(m[1]) - 1
  const si = Number(m[2]) - 1
  const ch = liveChapters.value[ci]
  const sec = ch?.sections?.[si]
  if (!ch || !sec) return null
  const fromTitle = cnNum(/^第\s*([一二三四五六七八九十百零〇\d]+)\s*节/.exec(sec.title)?.[1] || '')
  return { ord: fromTitle ?? si + 1, total: (ch.sections || []).length }
})

const pickedChapter = computed(() => {
  if (!picked.value) return ''
  if (picked.value.group === '__root__') return '教材'
  // group 在 FGNode 里是可选的（拖动/展开产生的临时节点没有分组），缺了就当教材根
  return groupNameOf(picked.value.group || '')
})

const stats = computed(() => ({
  chapters: groups.value.length,
  points: rawNodes.value.filter((n) => n.parent).length,
  relations: edges.value.length,
}))

function onSelect(n: FGNode | null) {
  picked.value = n
}

// ---------------- 原地展开（不再换页） ----------------
/**
 * 旧版是"下钻"：点章 → 整页只剩这一章，配一条面包屑返回。
 * 现在改成**原地展开**：章节点不动，它的节在它周围长出来，
 * 同时视图推开让这个章落在屏幕正中——位置记忆不丢，也就没有"返回"这一步。
 */
const treeRef = ref<any>(null)

// ---------------- 搜索直达 ----------------
const kw = ref('')
const searching = computed(() => kw.value.trim().length > 0)

const searchResults = computed(() => {
  const key = kw.value.trim()
  if (!key) return []
  const out: Array<{ node: any; chapterName: string }> = []
  for (const n of rawNodes.value) {
    const hit = n.name.includes(key) || (n.description || '').includes(key)
    if (!hit) continue
    out.push({
      node: n,
      chapterName: n.parent
        ? rawNodes.value.find((c) => c.id === n.parent)?.name || ''
        : '章 · ' + rawNodes.value.filter((x) => x.parent === n.id).length + ' 节',
    })
    if (out.length >= 8) break
  }
  return out
})

/** 搜索：把目标所在分支展开，并把父节点摆到屏幕正中 */
function goResult(item: { node: any }) {
  const n = item.node
  kw.value = ''
  const target = nodes.value.find((x) => x.id === n.id) || null
  if (editing.value) {
    // 编辑态下搜索就是"跳到那个节点去改它"
    picked.value = target
  } else {
    const isChapter = rawNodes.value.some((x) => x.parent === n.id)
    picked.value = isChapter ? null : target
  }
  treeRef.value?.focus?.(n.id)
}

function onSearchKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && searchResults.value.length) {
    goResult(searchResults.value[0])
  } else if (e.key === 'Escape') {
    kw.value = ''
  }
}

/**
 * 点节点：章 → 就地展开（径向树内部处理）；
 * 节 → 弹详情（教材原文跳转在这里）。
 * 编辑态下不走这套：章和节都只是"选中"，选中的那个进右侧编辑器。
 */
function onSelectDrill(n: FGNode | null) {
  if (!n) {
    picked.value = null
    return
  }
  if (editing.value) {
    picked.value = n
    return
  }
  const hasKids = rawNodes.value.some((x) => x.parent === n.id)
  picked.value = hasKids ? null : n
}

function back() {
  router.back()
}

onMounted(async () => {
  // 尺寸变化用 ResizeObserver 跟：页头有横幅/提示时高度也会变，
  // 只监听 window.resize 会漏掉这些情况。
  if (stageRef.value && typeof ResizeObserver !== 'undefined') {
    stageRO = new ResizeObserver(measureStage)
    stageRO.observe(stageRef.value)
  }
  measureStage()
  // 必须带路由里的课程 id：不带就用 localStorage 记的"当前学科包"，
  // 从别的课（比如数据结构）跳过来时，标题和书心会显示成那门课的名字，
  // 而下面的章节结构是这门课的 —— 数据和标题对不上。
  // 首屏只等必需的三条：课程清单 / 教材概况 / 章节结构
  await Promise.all([load(courseId.value), loadMaterial(), loadStruct()])
  // AI 知识库统计冷启动要重建向量索引（后端已后台预热，这里再错开 1.2 秒），
  // 只更新页头徽标，绝不挡住图谱与状态恢复
  setTimeout(() => loadKb(), 1200)
  await refreshOcr()
  await resumeImport()
  // 上次识别到一半（或正在跑）时继续轮询，用户回来还能看到进度
  if (ocr.value?.status === 'running') {
    ocrBusy.value = true
    pollOcr()
  } else if (ocr.value?.status === 'done' && rawNodes.value.length) {
    // 已经出图了，就别再挂一条"识别完成"的横幅；失败页数仍可在教材概况里查
    ocr.value = null
  }
  // 从能力图谱的「在教材中查看」跳来：定位该小节，并打开教材原文对应页。
  // 别的新课 section id 未必等于结构节点 id，找不到就只按页码打开阅读器。
  const secId = typeof route.query.section === 'string' ? route.query.section : ''
  const pageHint = Number(route.query.page || 0)
  if (secId && rawNodes.value.some((n: any) => String(n.id) === secId)) {
    pickId(secId)
    await nextTick()
    treeRef.value?.focus?.(secId)
  }
  if (pageHint > 0 && materialMeta.value?.pages) openReader(pageHint)
})
watch(courseId, () => {
  load(courseId.value)
  loadStruct()
  loadKb()
})

onBeforeUnmount(() => {
  stageRO?.disconnect()
  stageRO = null
  stopImportPoll()
})
</script>

<template>
  <div class="bg">
    <!-- 教师端：和能力图谱共用同一条流程条，知识图谱是第 1 步 -->
    <div v-if="isTeacher" class="bg-flow">
      <FlowSteps current="book" />
    </div>

    <header class="bg-head">
      <button v-if="!isTeacher" class="bg-back" type="button" @click="back()">← 返回</button>
      <div class="bg-title">
        <h1>{{ courseName }} · 知识图谱</h1>
        <p>
          按章节组织 · {{ stats.chapters }} 章 / {{ stats.points }} 个知识点 / {{ stats.relations }} 条关系
          <span
            v-if="kbStats?.ready"
            class="bg-kb"
            title="AI 助学回答时会检索这些内容并标注出处，点引用可直接翻到对应页"
          >
            <Sparkles :size="11" /> AI 知识库 · {{ kbStats.textbook_chunks }} 段 / {{ kbStats.chapters }} 章
          </span>
        </p>
      </div>

      <!-- 搜索直达：知识点多了以后，这是唯一可扩展的"找"的路径 -->
      <div v-if="rawNodes.length" class="bg-search">
        <Search :size="14" class="bg-search-ico" />
        <input
          v-model="kw"
          class="bg-search-input"
          type="text"
          placeholder="搜索知识点，回车直达"
          @keydown="onSearchKey"
        />
        <div v-if="searching && searchResults.length" class="bg-search-dd">
          <button
            v-for="r in searchResults"
            :key="r.node.id"
            type="button"
            class="bg-search-item"
            @click="goResult(r)"
          >
            <b>{{ r.node.name }}</b>
            <span>{{ r.chapterName }}</span>
          </button>
        </div>
        <div v-else-if="searching" class="bg-search-dd">
          <span class="bg-search-none">没有匹配的知识点</span>
        </div>
      </div>

      <div class="bg-tools">
        <!-- 编辑态：只留"保存 / 取消"，其它会重建结构的入口全部收起来，
             免得老师改到一半又点了一次「识别整本」，把草稿冲掉 -->
        <template v-if="editing">
          <button type="button" class="bg-import" :disabled="saving" @click="saveEdits">
            <Loader2 v-if="saving" :size="14" class="spin" />
            <Check v-else :size="14" />
            {{ saving ? '保存中' : '保存' }}
          </button>
          <button type="button" class="bg-import bg-ghost" :disabled="saving" @click="cancelEdit">
            取消
          </button>
        </template>

        <template v-else>
          <button
            v-if="isTeacher && rawNodes.length" type="button"
            title="手动校正章节标题、页码、层级（OCR 结果常有错字和漏节）"
            class="bg-import bg-ghost" @click="startEdit"
          >
            <Pencil :size="14" /> 编辑结构
          </button>
          <button
            v-if="isTeacher && rawNodes.length" type="button"
            title="导入教材（PDF / Word / Markdown / TXT），按章节自动生成图谱"
            class="bg-import" :disabled="importing" @click="fileInput?.click()"
          >
            <Loader2 v-if="importing" :size="14" class="spin" />
            <Upload v-else :size="14" />
            {{ importing ? '解析中' : '导入教材' }}
          </button>
          <button
            v-if="materialMeta?.pages" type="button" title="打开教材原文"
            class="bg-import bg-ghost" @click="openReader(1)"
          >
            <FileText :size="14" /> 教材
          </button>
          <!-- 扫描版（没有文字层）才需要 OCR；文字版直接解析更快 -->
          <button
            v-if="isTeacher && isScanPdf"
            type="button" title="逐页识别扫描件，自动分章建图"
            class="bg-import bg-ghost" :disabled="ocrRunning"
            @click="startOcrFlow()"
          >
            <Loader2 v-if="ocrRunning" :size="14" class="spin" />
            <ScanText v-else :size="14" />
            {{ ocrRunning ? `${ocrPct}%` : '识别整本' }}
          </button>
          <!-- 换序后的显式下一步：导完教材，老师最常问的是"接下来去哪配能力" -->
          <router-link
            v-if="isTeacher && rawNodes.length"
            :to="`/studio/${courseId}`"
            class="bg-import"
            title="去能力图谱：写能力、把知识点挂到能力下并配权重"
          >下一步：能力图谱 →</router-link>
          <!-- 导入错了的重来键：清掉教材生成的知识点和章节结构，手编的能力/知识点不动 -->
          <button
            v-if="isTeacher" type="button"
            title="清空本次导入：删除教材生成的知识点（含连线和任务引用）与章节结构，重新导入即可"
            class="bg-import bg-ghost" :disabled="clearing" @click="clearImported"
          >
            <Loader2 v-if="clearing" :size="14" class="spin" />
            <Trash2 v-else :size="14" />
            {{ clearing ? '清空中' : '清除本次导入' }}
          </button>
        </template>
      </div>
    </header>

    <input
      ref="fileInput" type="file" hidden
      accept=".pdf,.docx,.doc,.md,.markdown,.txt"
      @change="onPickFile"
    />
    <p v-if="importMsg" class="bg-importmsg">{{ importMsg }}</p>
    <p v-if="focusChapterNames.length" class="bg-taskhint">
      本任务涉及的章节已高亮：{{ focusChapterNames.join('、') }}
      <button type="button" @click="router.replace({ path: route.path })">清除</button>
    </p>

    <!-- 导入进度：右下角常驻浮层，逐步显示 AI 在做什么（解析 / 切分 / 划分 / 挂资源 / 落结构） -->
    <ImportProgress v-if="importJob" :job="importJob" @close="importJob = null" />

    <!-- 识别进度：常驻在页头下方。已有的图谱不该把进度条顶掉，
         老师点完"识别整本"要随时能看到跑到哪儿了。 -->
    <div v-if="ocr && ocr.status !== 'idle'" class="bg-banner" :class="'is-' + ocr.status">
      <div class="bg-banner-main">
        <span class="bg-banner-label">
          {{ ocrRunning ? '正在识别教材' : ocr.status === 'done' ? '教材识别完成' : '识别已停止' }}
        </span>
        <span class="bg-banner-msg">{{ ocr.msg }}</span>
      </div>
      <div class="bg-banner-bar"><i :style="{ width: ocrPct + '%' }" /></div>
      <b class="bg-banner-pct">{{ ocrPct }}%</b>
      <button v-if="ocrRunning" class="bg-banner-btn" type="button" @click="stopOcrFlow">暂停</button>
      <button
        v-else-if="ocr.status !== 'done'"
        class="bg-banner-btn" type="button" @click="startOcrFlow()"
      >继续</button>
      <button
        v-else-if="!rawNodes.length"
        class="bg-banner-btn is-primary" type="button" @click="applyStructure()"
      >生成图谱</button>
      <button v-else class="bg-banner-x" type="button" title="收起" @click="ocr = null">×</button>
    </div>

    <p v-if="error" class="bg-error">{{ error }}</p>
    <div v-else-if="loading" class="bg-loading">正在加载图谱…</div>

    <main v-else class="bg-body">
      <section ref="stageRef" class="bg-stage">
        <div v-if="!rawNodes.length" class="bg-empty">
          <div class="bg-empty-card">
          <BookOpen :size="30" :stroke-width="1.6" />

          <!-- 扫描版：给一条"识别 → 分章 → 建图"的路，而不是只说"做不了" -->
          <template v-if="isScanPdf">
            <p>这是一份扫描教材（{{ materialMeta.pages }} 页，没有文字层）</p>
            <span>
              用视觉模型逐页识别，能自动读出「第几章 / 第几节」和页码，再据此生成知识图谱。
            </span>

            <div v-if="!ocr || ocr.status === 'idle'" class="bg-ocr-acts">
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
            <span v-else>导入教材（PDF / Word / Markdown / TXT），自动识别章 / 节（PDF 连页码一起读），生成可缩放的径向知识图谱。</span>
          </template>

          <button v-if="isTeacher && !materialMeta?.pages" class="bg-d-read" type="button" :disabled="importing" @click="fileInput?.click()">
            {{ importing ? '解析中…' : '导入教材' }}
          </button>
          <button v-if="materialMeta?.pages" class="bg-d-read bg-ghostbtn" type="button" @click="openReader(1)">
            先翻一翻教材
          </button>
          </div>
        </div>

        <RadialTree
          v-else
          ref="treeRef"
          :nodes="nodes"
          :colors="colors"
          :center="courseName"
          :center-sub="`${stats.chapters} 章 · ${stats.points} 个知识点`"
          :width="1600"
          :height="graphH"
          :picked-id="picked?.id || ''"
          :focus-ids="focusIds"
          @select="onSelectDrill"
        />
      </section>

      <!-- 编辑态：右侧是结构编辑器（选中哪个节点就编辑哪个） -->
      <aside v-if="editing" class="bg-edit">
        <header class="bg-e-head">
          <b>编辑结构</b>
          <span>{{ stats.chapters }} 章 · {{ stats.points }} 节</span>
        </header>

        <div v-if="editMsg" class="bg-e-msg">{{ editMsg }}</div>

        <div v-if="!sel" class="bg-e-empty">
          <p>点图上的章或节点，在这里改它</p>
          <span>点章 → 可以改章名、页码，增删它下面的节</span>
          <button class="bg-e-btn" type="button" @click="addChapter">＋ 追加一章</button>
        </div>

        <!-- 章 -->
        <div v-else-if="sel.si < 0" class="bg-e-body">
          <div class="bg-e-kicker">第 {{ sel.ci + 1 }} 章</div>
          <input v-model="sel.ch.title" class="bg-e-input is-title" placeholder="章标题" />
          <div class="bg-e-line">
            <label>起始页</label>
            <input v-model.number="sel.ch.page" class="bg-e-input is-page" type="number" min="0" />
            <span class="bg-e-count">{{ sel.ch.sections.length }} 节</span>
          </div>
          <div class="bg-e-acts">
            <button type="button" :disabled="sel.ci === 0" @click="moveChapter(sel.ci, -1)">↑ 上移</button>
            <button
              type="button" :disabled="sel.ci >= draft.length - 1"
              @click="moveChapter(sel.ci, 1)"
            >↓ 下移</button>
            <button type="button" class="is-danger" :disabled="draft.length <= 1" @click="removeChapter(sel.ci)">
              删除本章
            </button>
          </div>

          <div class="bg-e-secs">
            <div v-for="(s, j) in sel.ch.sections" :key="j" class="bg-e-sec">
              <span class="bg-e-no">{{ String(j + 1).padStart(2, '0') }}</span>
              <input v-model="s.title" class="bg-e-input" placeholder="节标题" />
              <input v-model.number="s.page" class="bg-e-input is-page" type="number" min="0" />
              <button
                type="button" class="bg-e-x" title="删除这一节"
                @click="removeSection(sel.ci, j)"
              >×</button>
            </div>
            <button class="bg-e-add" type="button" @click="addSection(sel.ci)">＋ 添加一节</button>
          </div>
        </div>

        <!-- 节 -->
        <div v-else class="bg-e-body">
          <div class="bg-e-kicker">
            第 {{ sel.ci + 1 }} 章 · 第 {{ sel.si + 1 }} 节
          </div>
          <input v-model="sel.sec.title" class="bg-e-input is-title" placeholder="节标题" />
          <div class="bg-e-line">
            <label>页码</label>
            <input v-model.number="sel.sec.page" class="bg-e-input is-page" type="number" min="0" />
          </div>
          <p class="bg-e-hint">所属：{{ sel.ch.title }}</p>
          <div class="bg-e-acts">
            <button type="button" :disabled="sel.si === 0" @click="moveSection(sel.ci, sel.si, -1)">↑ 上移</button>
            <button
              type="button" :disabled="sel.si >= sel.ch.sections.length - 1"
              @click="moveSection(sel.ci, sel.si, 1)"
            >↓ 下移</button>
            <button type="button" class="is-danger" @click="removeSection(sel.ci, sel.si)">删除本节</button>
          </div>
          <button class="bg-e-btn" type="button" @click="pickId(`ch-${sel.ci + 1}`)">
            回到这一章
          </button>
        </div>

        <footer class="bg-e-foot">
          <button class="bg-e-btn is-primary" type="button" :disabled="saving" @click="saveEdits">
            {{ saving ? '保存中…' : '保存结构' }}
          </button>
          <button class="bg-e-btn" type="button" :disabled="saving" @click="cancelEdit">取消</button>
        </footer>
      </aside>

      <aside v-else-if="rawNodes.length && pickedNode" class="bg-detail">
        <template v-if="pickedNode">
          <div class="bg-d-chap">{{ pickedChapter }}</div>
          <h2 class="bg-d-name">{{ pickedNode.name }}</h2>
          <p v-if="pickedNode.description" class="bg-d-desc">{{ pickedNode.description }}</p>

          <dl v-if="pickedPos || pickedNode.goal" class="bg-d-meta">
            <div v-if="pickedPos"><dt>位置</dt><dd>第 {{ pickedPos.ord }} 节 / 共 {{ pickedPos.total }} 节</dd></div>
            <div v-if="pickedNode.goal"><dt>目标</dt><dd>{{ pickedNode.goal }}</dd></div>
          </dl>

          <button v-if="pickedPage" class="bg-d-read" type="button" @click="openReader(pickedPage)">
            <FileText :size="13" /> 查看教材原文 · 第 {{ pickedPage }} 页
          </button>

          <div v-if="(pickedNode.resources || []).length" class="bg-d-res">
            <div class="bg-d-res-head">补充资料 · {{ pickedNode.resources.length }}</div>
            <button
              v-for="(r, i) in pickedNode.resources"
              :key="i"
              class="bg-d-res-item"
              type="button"
              :title="`打开：${r.title || r.url}`"
              @click="openPickedResource(r)"
            >{{ r.title || r.url }}</button>
          </div>
          <!-- 有页码就一定有正文可看（上面那个按钮就是入口），这里只说"真的没有"的情况。
               原来这行是无条件显示的，和"查看教材原文 · 第 182 页"直接打架。 -->
          <p v-else-if="!pickedPage" class="bg-d-hint">
            这一节在教材里还没有定位到页码{{ isTeacher ? '，可以点上方「编辑结构」补上' : '' }}。
          </p>
        </template>
      </aside>
    </main>

    <BookReader
      v-if="readerOpen"
      :course-id="courseId"
      :page="readerPage"
      @close="readerOpen = false"
    />
  </div>
</template>

<style scoped>
.bg {
  /* 纵向 flex：内容区吃掉"视口 - 页头"剩下的全部高度。
     不这么写的话，画布高度会退化成 SVG 的宽高比反算值（宽 × 526/1600），
     宽屏下只剩 400 多 px，下面白出一大片。 */
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--ink-900);
  font-family: var(--font-sans);
  padding: 0 clamp(14px, 3vw, 36px) 28px;
}
.bg-flow {
  margin: 0 calc(clamp(14px, 3vw, 36px) * -1) 14px;
}
.bg-head {
  display: flex; align-items: center; gap: 16px;
  margin: 0 calc(clamp(14px, 3vw, 36px) * -1) 16px;
  padding: 12px clamp(14px, 3vw, 36px);
  background: var(--paper-50);
  border-bottom: 1px solid var(--paper-400);
}
.bg-back {
  border: 1px solid var(--paper-400); background: var(--paper-50);
  border-radius: var(--r-sm); padding: 6px 11px;
  font-size: var(--fs-sm); color: var(--ink-700); cursor: pointer; font-family: inherit;
}
.bg-back:hover { border-color: var(--brand); color: var(--brand); }
.bg-kb {
  display: inline-flex; align-items: center; gap: 4px;
  margin-left: 8px; padding: 1px 7px;
  border: 1px solid rgba(154, 107, 34, 0.32); border-radius: 2px;
  background: rgba(154, 107, 34, 0.06); color: #8a5f1d;
  font-size: 11px; line-height: 17px; white-space: nowrap;
}
.bg-title h1 { margin: 0; font-size: var(--fs-h2); font-weight: 600; }
.bg-title p { margin: 3px 0 0; font-size: var(--fs-xs); color: var(--ink-400); }
.bg-tools { margin-left: auto; display: flex; align-items: center; gap: 2px; padding: 3px; border: 1px solid var(--paper-400); border-radius: var(--r-sm); flex-wrap: nowrap; }
/* 只约束纯图标按钮。原来这条会命中 .bg-import（带文字的按钮），
   把它们压成 28px 宽，"导入教材"被挤成竖排四行。 */
.bg-tools button:not(.bg-import) {
  width: 28px; height: 24px; display: grid; place-items: center;
  border: none; background: transparent; border-radius: var(--r-sm);
  color: var(--ink-700); cursor: pointer;
}
.bg-tools button:not(.bg-import):hover { background: var(--brand-soft); color: var(--brand); }

.bg-import {
  display: inline-flex; align-items: center; gap: 5px;
  flex: 0 0 auto;        /* 不加会被 flex 容器压扁成一个色块 */
  width: auto; min-width: 0;
  padding: 0 10px; height: 24px; margin-right: 2px;
  white-space: nowrap;
  border: 1px solid var(--brand); border-radius: var(--r-sm);
  background: var(--brand); color: #fff;
  font-family: inherit; font-size: var(--fs-xs); cursor: pointer;
}
.bg-import:hover:not(:disabled) { background: var(--brand-deep); border-color: var(--brand-deep); }
.bg-import:disabled { opacity: 0.7; cursor: default; }
.bg-tools-sep { width: 1px; height: 16px; background: var(--paper-400); margin: 0 3px; }
/* 次级工具按钮：描边、不填充，和「导入教材」的主按钮分开 */
.bg-ghost { background: var(--paper-50); color: var(--ink-700); border-color: var(--paper-400); }
.bg-ghost:hover:not(:disabled) { background: var(--brand-soft); color: var(--brand); border-color: var(--brand); }
/* 详情里的跳转：一条带图标的小按钮，不做成实心 */
/* OCR 顶部横幅：一行信息 + 一条细进度 + 一个动作 */
.bg-banner {
  display: flex; align-items: center; gap: 12px;
  margin: 0 0 10px; padding: 9px 14px;
  border: 1px solid var(--paper-400);
  border-left: 3px solid var(--brand);
  border-radius: var(--r-sm);
  background: var(--paper-50);
  font-size: 12px;
}
.bg-banner.is-done { border-left-color: var(--ok); }
.bg-banner.is-error { border-left-color: var(--danger); }
.bg-banner-main { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.bg-banner-label { font-weight: 600; color: var(--ink-900); white-space: nowrap; }
.bg-banner-msg {
  color: var(--ink-500); font-size: 11.5px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.bg-banner-bar {
  flex: 1 1 120px; min-width: 80px; height: 4px;
  background: var(--paper-300); border-radius: var(--r-pill); overflow: hidden;
}
.bg-banner-bar i {
  display: block; height: 100%; background: var(--brand);
  border-radius: var(--r-pill); transition: width 0.6s var(--ease-out);
}
.bg-banner-pct {
  font-size: 12.5px; color: var(--brand); font-variant-numeric: tabular-nums;
  min-width: 34px; text-align: right;
}
.bg-banner-btn {
  padding: 4px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-50);
  color: var(--ink-700); font-family: inherit; font-size: 12px;
}
.bg-banner-btn:hover { border-color: var(--brand); color: var(--brand); }
.bg-banner-btn.is-primary {
  background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600;
}
.bg-banner-x {
  border: none; background: transparent; cursor: pointer;
  color: var(--ink-400); font-size: 16px; line-height: 1; padding: 0 2px;
}

/* OCR 进度块：空态里最重要的一块，给足宽度和对比度 */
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
.bg-d-read {
  display: inline-flex; align-items: center; gap: 5px;
  margin: 0 0 12px; padding: 6px 11px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--brand);
  font-family: inherit; font-size: var(--fs-sm); cursor: pointer;
}
.bg-d-read:hover { border-color: var(--brand); background: var(--brand-soft); }
/* 次级工具按钮：描边、不填充，和「导入教材」的主按钮分开 */
.bg-ghost { background: var(--paper-50); color: var(--ink-700); border-color: var(--paper-400); }
.bg-ghost:hover:not(:disabled) { background: var(--brand-soft); color: var(--brand); border-color: var(--brand); }
/* 详情里的跳转：一条带图标的小按钮，不做成实心 */
.bg-d-read {
  display: inline-flex; align-items: center; gap: 5px;
  margin: 0 0 12px; padding: 6px 11px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--brand);
  font-family: inherit; font-size: var(--fs-sm); cursor: pointer;
}
.bg-d-read:hover { border-color: var(--brand); background: var(--brand-soft); }
.spin { animation: bg-spin 1s linear infinite; }
@keyframes bg-spin { to { transform: rotate(360deg); } }
.bg-importmsg {
  margin: 0 0 12px; padding: 8px 12px;
  border-left: 2px solid var(--brand); background: var(--brand-soft);
  font-size: var(--fs-sm); color: var(--ink-700);
}
.bg-taskhint {
  margin: 0 0 12px; padding: 7px 12px;
  border-left: 2px solid var(--seal); background: var(--paper-100);
  border-radius: var(--r-sm);
  font-size: var(--fs-sm); color: var(--ink-700);
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
}
.bg-taskhint button {
  font: inherit; font-size: var(--fs-xs); color: var(--ink-500);
  background: transparent; border: 1px solid var(--paper-400);
  border-radius: var(--r-sm); padding: 2px 8px; cursor: pointer;
}
.bg-taskhint button:hover { border-color: var(--brand); color: var(--brand); }
.bg-error { color: var(--danger); padding: 14px 0; }
.bg-loading { padding: 40px 0; color: var(--ink-500); font-size: var(--fs-sm); }

/* 单列：图必须占满可用宽度。
   三栏时图例 200 + 详情 268 会把画布挤到 660px，
   1240 逻辑宽的概念图缩下来节点只有 19px，字全糊。 */
/* 内容区必须是 flex：块级子元素写 height:100% 在"高度由 flex 撑出来"的父级上
   解析不出确定值，会退回 auto —— 画布就按 SVG 宽高比缩成一条，下面留白。 */
.bg-body { position: relative; display: flex; flex-direction: column; flex: 1 1 auto; min-height: 0; }

/* 图例 */
/* 图例横排成一行 chip，不再独占一列 */
.bg-legend {
  display: flex; flex-direction: row; flex-wrap: wrap;
  align-items: center; gap: 4px; margin-bottom: 8px;
}
.bg-legend-title {
  font-size: var(--fs-xs); color: var(--ink-400);
  padding-right: 6px; margin-right: 2px;
  border-right: 1px solid var(--paper-400);
}
.bg-lg {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 9px 3px 7px;
  border: 1px solid var(--paper-400); border-radius: var(--r-pill);
  background: var(--paper-50); cursor: pointer; font-family: inherit;
}
.bg-lg:hover { background: var(--paper-100); }
.bg-lg.on { background: var(--brand-soft); }
.bg-sw { width: 9px; height: 9px; border-radius: 50%; }
.bg-lg-name {
  font-size: var(--fs-sm); color: var(--ink-700);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.bg-lg-count { font-size: var(--fs-xs); color: var(--ink-400); font-variant-numeric: tabular-nums; }

/* 面包屑 */
/* 搜索直达 */
.bg-search {
  position: relative;
  margin-left: auto;
  display: flex; align-items: center; gap: 6px;
  width: min(300px, 32vw);
  padding: 0 10px; height: 30px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50);
}
.bg-search:focus-within { border-color: var(--brand); }
.bg-search-ico { color: var(--ink-400); flex: 0 0 auto; }
.bg-search-input {
  flex: 1 1 auto; min-width: 0;
  border: none; outline: none; background: transparent;
  font-family: inherit; font-size: 12.5px; color: var(--ink-900);
}
.bg-search-input::placeholder { color: var(--ink-400); }
.bg-search-dd {
  position: absolute; top: 34px; left: 0; right: 0; z-index: 20;
  max-height: 300px; overflow-y: auto;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); box-shadow: var(--shadow-2);
}
.bg-search-item {
  display: flex; align-items: baseline; gap: 8px;
  width: 100%; padding: 8px 12px;
  border: none; border-bottom: 1px solid var(--paper-300);
  background: transparent; cursor: pointer; text-align: left; font-family: inherit;
}
.bg-search-item:last-child { border-bottom: none; }
.bg-search-item:hover { background: var(--brand-soft); }
.bg-search-item b {
  font-size: 12.5px; font-weight: 500; color: var(--ink-900);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.bg-search-item span {
  margin-left: auto; flex: 0 0 auto; max-width: 46%;
  font-size: 11px; color: var(--ink-400); white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.bg-search-none { display: block; padding: 10px 12px; font-size: 12px; color: var(--ink-400); }

.bg-stage { min-width: 0; flex: 1 1 auto; min-height: 420px; display: flex; flex-direction: column; }
.bg-stage > * { flex: 1 1 auto; min-height: 0; }
/* 画布高度跟视口走：概念图铺满宽度后按 1240:780 比例会有 960px 高，
   1000 高的屏幕直接被截掉第三行。给个上限，SVG 自己按 meet 缩放。 */
.bg-stage :deep(.cg) { height: calc(100vh - 250px); min-height: 460px; }
.bg-stage :deep(.cg-svg) { height: 100%; }
/* 画布高度跟视口走：概念图铺满宽度后按 1240:780 比例会有 960px 高，
   1000 高的屏幕直接被截掉第三行。给个上限，SVG 自己按 meet 缩放。 */
.bg-stage :deep(.cg) { height: calc(100vh - 250px); min-height: 460px; }
.bg-stage :deep(.cg-svg) { height: 100%; }
.bg-empty {
  /* 不写死高度：图例/详情隐藏后，这里应该撑满画布区，而不是留一条灰带 */
  height: 100%; min-height: 380px; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 8px;
  background: transparent; border: 0; color: var(--ink-400);
}
/* 空态收成一张引导卡，而不是整屏白底 + 中间一行小字 */
.bg-empty-card {
  width: min(430px, 88%); padding: 32px 30px;
  display: flex; flex-direction: column; align-items: center; gap: 10px;
  text-align: center;
  background: var(--paper-50); border: 1px solid var(--paper-400);
  border-radius: var(--r-md); box-shadow: var(--shadow-2);
}
.bg-empty-card > svg { color: var(--brand); margin-bottom: 2px; }
/* 空态里的主行动必须是明确的主按钮，不是灰边幽灵按钮 */
.bg-empty-card .bg-d-read {
  margin-top: 6px; padding: 8px 22px;
  background: var(--brand); color: #fff; border-color: var(--brand);
  border-radius: var(--r-sm); font-size: 13px; font-weight: 600; cursor: pointer;
}
.bg-empty-card .bg-d-read:hover:not(:disabled) { background: var(--brand-deep); }
.bg-empty-card .bg-d-read:disabled { opacity: 0.6; cursor: default; }
.bg-empty p { margin: 0; font-size: var(--fs-h3); color: var(--ink-700); }
.bg-empty span { font-size: var(--fs-sm); }

/* 详情 */
/* 详情浮在图的右下角：既不挤占画布，选中节点时又一眼能看到 */
.bg-detail {
  position: absolute; right: 12px; bottom: 12px; z-index: 5;
  width: 272px; max-height: 60%;
  overflow: auto;
  padding: 12px 14px;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-2);
}
.bg-d-chap { font-size: var(--fs-xs); color: var(--accent); letter-spacing: 0.04em; }
.bg-d-name { margin: 5px 0 8px; font-size: var(--fs-h2); font-weight: 600; line-height: 1.4; }
.bg-d-desc { margin: 0 0 12px; font-size: var(--fs-sm); line-height: 1.7; color: var(--ink-500); }
.bg-d-meta { margin: 0 0 12px; display: flex; flex-direction: column; gap: 7px; }
.bg-d-meta div { display: grid; grid-template-columns: 40px minmax(0, 1fr); gap: 8px; }
.bg-d-meta dt { font-size: var(--fs-xs); color: var(--ink-400); }
.bg-d-meta dd { margin: 0; font-size: var(--fs-sm); color: var(--ink-700); }
.bg-d-res-head { font-size: var(--fs-xs); color: var(--ink-400); padding-bottom: 6px; border-bottom: 1px solid var(--paper-300); margin-bottom: 6px; }
.bg-d-res-item {
  display: block; width: 100%; text-align: left; font: inherit; font-size: var(--fs-sm);
  color: var(--brand); background: none; border: none;
  border-bottom: 1px solid var(--paper-100); padding: 5px 0; cursor: pointer;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.bg-d-res-item:hover { text-decoration: underline; }
.bg-d-hint { font-size: var(--fs-sm); color: var(--ink-400); margin: 0; }


/* ---------------- 结构编辑器（老师手改 OCR 目录） ---------------- */
.bg-edit {
  position: absolute; right: 12px; top: 0; bottom: 12px; z-index: 6;
  width: 340px;
  display: flex; flex-direction: column;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-2);
}
.bg-e-head {
  display: flex; align-items: baseline; justify-content: space-between;
  padding: 11px 14px 9px;
  border-bottom: 1px solid var(--paper-300);
}
.bg-e-head b { font-size: var(--fs-h3); color: var(--ink-900); font-weight: 600; }
.bg-e-head span { font-size: 11px; color: var(--ink-400); font-variant-numeric: tabular-nums; }

.bg-e-msg {
  margin: 10px 14px 0; padding: 7px 10px;
  border-left: 2px solid var(--accent);
  background: var(--paper-100);
  font-size: 11.5px; line-height: 1.6; color: var(--ink-700);
}

.bg-e-empty {
  flex: 1 1 auto; display: flex; flex-direction: column; align-items: center;
  justify-content: center; gap: 6px; padding: 20px 22px; text-align: center;
  color: var(--ink-400);
}
.bg-e-empty p { margin: 0; font-size: var(--fs-sm); color: var(--ink-700); }
.bg-e-empty span { font-size: 11.5px; line-height: 1.7; }
.bg-e-empty .bg-e-btn { margin-top: 10px; }

.bg-e-body {
  flex: 1 1 auto; min-height: 0; overflow-y: auto;
  padding: 12px 14px 14px;
}
.bg-e-kicker {
  font-size: 11px; letter-spacing: 0.06em; color: var(--accent);
  margin-bottom: 7px;
}
.bg-e-input {
  width: 100%; box-sizing: border-box;
  padding: 5px 8px; height: 27px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: #fff; color: var(--ink-900);
  font-family: inherit; font-size: 12.5px; line-height: 1.4;
}
.bg-e-input:focus { outline: none; border-color: var(--brand); }
.bg-e-input.is-title { font-size: 13px; font-weight: 500; }
.bg-e-input.is-page { width: 64px; text-align: right; font-variant-numeric: tabular-nums; }

/* 页码框只有 56px，原生步进箭头会把三位数挤掉一半 */
.bg-e-input[type='number']::-webkit-outer-spin-button,
.bg-e-input[type='number']::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
.bg-e-input[type='number'] { -moz-appearance: textfield; appearance: textfield; }

.bg-e-line {
  display: flex; align-items: center; gap: 8px; margin-top: 8px;
}
.bg-e-line label { font-size: 11.5px; color: var(--ink-400); }
.bg-e-count {
  margin-left: auto; font-size: 11px; color: var(--ink-400);
  font-variant-numeric: tabular-nums;
}

.bg-e-acts { display: flex; gap: 5px; flex-wrap: wrap; margin: 10px 0 4px; }
.bg-e-acts button, .bg-e-btn {
  padding: 4px 10px; height: 25px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700);
  font-family: inherit; font-size: 11.5px; cursor: pointer;
}
.bg-e-acts button:hover:not(:disabled), .bg-e-btn:hover:not(:disabled) {
  border-color: var(--brand); color: var(--brand);
}
.bg-e-acts button:disabled, .bg-e-btn:disabled { opacity: 0.4; cursor: default; }
.bg-e-acts .is-danger:hover:not(:disabled) { border-color: var(--danger); color: var(--danger); }
.bg-e-btn.is-primary {
  background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600;
}
.bg-e-btn.is-primary:hover:not(:disabled) { background: var(--brand-deep); border-color: var(--brand-deep); }

.bg-e-secs {
  margin-top: 12px; padding-top: 10px;
  border-top: 1px solid var(--paper-300);
  display: flex; flex-direction: column; gap: 5px;
}
.bg-e-sec { display: flex; align-items: center; gap: 5px; }
.bg-e-no {
  flex: 0 0 18px; font-size: 10.5px; color: var(--ink-400);
  font-variant-numeric: tabular-nums;
}
.bg-e-sec .bg-e-input { flex: 1 1 auto; min-width: 0; height: 25px; font-size: 12px; }
.bg-e-sec .bg-e-input.is-page { flex: 0 0 56px; width: 56px; }
.bg-e-x {
  flex: 0 0 20px; width: 20px; height: 22px; padding: 0;
  border: none; border-radius: var(--r-sm); background: transparent;
  color: var(--ink-400); font-size: 15px; line-height: 1; cursor: pointer;
}
.bg-e-x:hover { background: var(--paper-100); color: var(--danger); }
.bg-e-add {
  margin-top: 3px; padding: 5px 0;
  border: 1px dashed var(--paper-400); border-radius: var(--r-sm);
  background: transparent; color: var(--ink-500);
  font-family: inherit; font-size: 11.5px; cursor: pointer;
}
.bg-e-add:hover { border-color: var(--brand); color: var(--brand); }
.bg-e-hint { margin: 9px 0 0; font-size: 11.5px; line-height: 1.6; color: var(--ink-400); }

.bg-e-foot {
  flex: 0 0 auto; display: flex; gap: 6px;
  padding: 10px 14px; border-top: 1px solid var(--paper-300);
  background: var(--paper-100);
  border-radius: 0 0 var(--r-md) var(--r-md);
}
.bg-e-foot .bg-e-btn { flex: 1 1 auto; height: 28px; }

</style>
