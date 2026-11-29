from pathlib import Path

# ---------- 1) 上传接口放宽超时（AI 划分可能超过默认 30s） ----------
p = Path('D:/DSH/frontend/src/api/admin.ts')
s = p.read_text(encoding='utf-8')
old = """  const { data } = await api.post(`${base(courseId)}/textbook/upload`, form, {
    params: { divide_mode: divideMode },
    headers: { 'Content-Type': 'multipart/form-data' },
  })"""
new = """  const { data } = await api.post(`${base(courseId)}/textbook/upload`, form, {
    params: { divide_mode: divideMode },
    headers: { 'Content-Type': 'multipart/form-data' },
    // AI 划分整本教材要一两分钟，默认 30s 会先被浏览器掐断
    timeout: LONG_TIMEOUT,
  })"""
if old in s:
    s = s.replace(old, new)
    print('admin.ts: timeout ok')
else:
    print('admin.ts: already')
p.write_text(s, encoding='utf-8')

# ---------- 2) 图谱页加「导入教材」 ----------
p2 = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s2 = p2.read_text(encoding='utf-8')
done = []

if 'uploadTextbook' not in s2:
    old_imp = "import FlowSteps from '@/components/studio/FlowSteps.vue'"
    assert old_imp in s2, 'flow import'
    s2 = s2.replace(old_imp, old_imp + "\nimport { uploadTextbook } from '@/api/admin'", 1)
    done.append('import')

    old_icon = "import { BookOpen, Crosshair, Maximize2, Minus, Plus } from 'lucide-vue-next'"
    assert old_icon in s2, 'icon import'
    s2 = s2.replace(old_icon, "import { BookOpen, Crosshair, Maximize2, Minus, Loader2, Plus, Upload } from 'lucide-vue-next'", 1)
    done.append('icon')

    anchor = "const isTeacher = computed(() => userStore.role === 'teacher')"
    assert anchor in s2, 'role anchor'
    s2 = s2.replace(anchor, anchor + """

// ---------------- 教材导入 ----------------
const fileInput = ref<HTMLInputElement | null>(null)
const importing = ref(false)
const importMsg = ref('')

/** 上传教材 → 后端按章节解析并补「章 → 节」层级 → 重新拉一次图 */
async function onPickFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0]
  if (!f) return
  importing.value = true
  importMsg.value = '正在解析教材（整本书走 AI 划分时约 1~2 分钟）…'
  try {
    const r: any = await uploadTextbook(courseId.value, f)
    const h = r?.hierarchy || {}
    importMsg.value =
      `已解析 ${r?.sections_count ?? 0} 节 · 新建 ${r?.nodes_created ?? 0} 个知识点` +
      (h.chapters ? ` · 归入 ${h.chapters} 章` : '')
    await load()
  } catch (err: any) {
    importMsg.value = err?.response?.data?.detail || err?.message || '导入失败'
  } finally {
    importing.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}""", 1)
    done.append('logic')

    old_tools = """      <div class="bg-tools">
        <button type="button" title="缩小" @click="graphRef?.zoomOut()"><Minus :size="14" /></button>"""
    new_tools = """      <div class="bg-tools">
        <button
          v-if="isTeacher" type="button" title="导入教材，按章节自动生成图谱"
          class="bg-import" :disabled="importing" @click="fileInput?.click()"
        >
          <Loader2 v-if="importing" :size="14" class="spin" />
          <Upload v-else :size="14" />
          {{ importing ? '解析中' : '导入教材' }}
        </button>
        <span v-if="isTeacher" class="bg-tools-sep" />
        <button type="button" title="缩小" @click="graphRef?.zoomOut()"><Minus :size="14" /></button>"""
    assert old_tools in s2, 'tools anchor'
    s2 = s2.replace(old_tools, new_tools, 1)
    done.append('button')

    # 隐藏文件输入 + 提示条
    old_hint = """    <p v-if="error" class="bg-error">{{ error }}</p>"""
    new_hint = """    <input
      ref="fileInput" type="file" hidden
      accept=".md,.markdown,.txt,.docx,.pdf"
      @change="onPickFile"
    />
    <p v-if="importMsg" class="bg-importmsg">{{ importMsg }}</p>

    <p v-if="error" class="bg-error">{{ error }}</p>"""
    assert old_hint in s2, 'hint anchor'
    s2 = s2.replace(old_hint, new_hint, 1)
    done.append('input')

    # 样式
    old_css = ".bg-error { color: var(--danger); padding: 14px 0; }"
    new_css = """.bg-import {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 0 10px; height: 24px; margin-right: 2px;
  border: 1px solid var(--brand); border-radius: var(--r-sm);
  background: var(--brand); color: #fff;
  font-family: inherit; font-size: var(--fs-xs); cursor: pointer;
}
.bg-import:hover:not(:disabled) { background: var(--brand-deep); border-color: var(--brand-deep); }
.bg-import:disabled { opacity: 0.7; cursor: default; }
.bg-tools-sep { width: 1px; height: 16px; background: var(--paper-400); margin: 0 3px; }
.spin { animation: bg-spin 1s linear infinite; }
@keyframes bg-spin { to { transform: rotate(360deg); } }
.bg-importmsg {
  margin: 0 0 12px; padding: 8px 12px;
  border-left: 2px solid var(--brand); background: var(--brand-soft);
  font-size: var(--fs-sm); color: var(--ink-700);
}
.bg-error { color: var(--danger); padding: 14px 0; }"""
    assert old_css in s2, 'css anchor'
    s2 = s2.replace(old_css, new_css, 1)
    done.append('css')

p2.write_text(s2, encoding='utf-8')
print('page:', done if done else 'NONE')
