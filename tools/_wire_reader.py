from pathlib import Path

p = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 引入 ----------
if 'BookReader' not in s:
    anchor = "import ForceGraph, { type FGEdge, type FGNode } from '@/components/graph/ForceGraph.vue'"
    assert anchor in s, 'fg import'
    s = s.replace(anchor, anchor + "\nimport BookReader from '@/components/material/BookReader.vue'\nimport { getMaterialMeta, pageFromUrl, type MaterialMeta } from '@/api/material'", 1)
    done.append('import')

    icon = "import { BookOpen, Crosshair, Maximize2, Minus, Loader2, Plus, Upload } from 'lucide-vue-next'"
    assert icon in s, 'icon import'
    s = s.replace(icon, "import { BookOpen, Crosshair, FileText, Loader2, Maximize2, Minus, Plus, Upload } from 'lucide-vue-next'", 1)
    done.append('icon')

# ---------- 2) 状态与逻辑 ----------
anchor2 = "/** 画布高度跟着视口走"
if 'materialMeta' not in s:
    assert anchor2 in s, 'graphH anchor'
    s = s.replace(anchor2, """// ---------------- 教材 ----------------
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

/** 选中节点如果挂了教材资源（url 里带 #page=N），就能直接翻到那一页 */
const pickedPage = computed(() => {
  const res = (picked.value?.meta?.resources ?? []) as any[]
  for (const r of res) {
    const n = pageFromUrl(r?.url)
    if (n) return n
  }
  return null
})

""" + anchor2, 1)
    done.append('state')

# ---------- 3) 挂载时拉教材 ----------
old_mount = """onMounted(() => {
  syncH()
  window.addEventListener('resize', syncH)
  load()
})"""
new_mount = """onMounted(() => {
  syncH()
  window.addEventListener('resize', syncH)
  load()
  loadMaterial()
})"""
if old_mount in s:
    s = s.replace(old_mount, new_mount, 1)
    done.append('mount')

# ---------- 4) 工具栏：教材按钮 ----------
old_tools = """        <span v-if="isTeacher" class="bg-tools-sep" />"""
new_tools = """        <button
          v-if="materialMeta?.pages" type="button" title="打开教材原文"
          class="bg-import bg-ghost" @click="openReader(1)"
        >
          <FileText :size="14" /> 教材
        </button>
        <span v-if="isTeacher" class="bg-tools-sep" />"""
if old_tools in s:
    s = s.replace(old_tools, new_tools, 1)
    done.append('toolbar')

# ---------- 5) 详情面板：跳到教材对应页 ----------
old_res = """          <div v-if="(pickedNode.resources || []).length" class="bg-d-res">
            <div class="bg-d-res-head">教材资料 · {{ pickedNode.resources.length }}</div>"""
new_res = """          <button v-if="pickedPage" class="bg-d-read" type="button" @click="openReader(pickedPage)">
            <FileText :size="13" /> 查看教材原文 · 第 {{ pickedPage }} 页
          </button>

          <div v-if="(pickedNode.resources || []).length" class="bg-d-res">
            <div class="bg-d-res-head">教材资料 · {{ pickedNode.resources.length }}</div>"""
if old_res in s:
    s = s.replace(old_res, new_res, 1)
    done.append('detail')

# ---------- 6) 空态：有教材但没结构时给出下一步 ----------
old_empty = """        <div v-if="!rawNodes.length" class="bg-empty">
          <BookOpen :size="26" :stroke-width="1.6" />
          <p>这门课还没有知识结构</p>
          <span>到建课工作台导入教材，系统会按章节自动生成这张图。</span>
        </div>"""
new_empty = """        <div v-if="!rawNodes.length" class="bg-empty">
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
        </div>"""
if old_empty in s:
    s = s.replace(old_empty, new_empty, 1)
    done.append('empty')

# ---------- 7) 阅读器挂载 ----------
old_tail = """      <aside class="bg-detail" :style="{ minHeight: graphH + 'px' }">"""
if 'BookReader' in s and '<BookReader' not in s:
    # 放在 main 之后
    idx = s.rindex('</main>')
    s = s[:idx] + """</main>

    <BookReader
      v-if="readerOpen"
      :course-id="courseId"
      :page="readerPage"
      @close="readerOpen = false"
    />""" + s[idx + len('</main>'):]
    done.append('reader')

# ---------- 8) 样式 ----------
old_css = ".bg-tools-sep { width: 1px; height: 16px; background: var(--paper-400); margin: 0 3px; }"
new_css = """.bg-tools-sep { width: 1px; height: 16px; background: var(--paper-400); margin: 0 3px; }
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
.bg-d-read:hover { border-color: var(--brand); background: var(--brand-soft); }"""
if old_css in s:
    s = s.replace(old_css, new_css, 1)
    done.append('css')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
