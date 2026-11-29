<script setup lang="ts">
/**
 * 教材阅读器（右侧抽屉）。
 *
 * 为什么渲染页图而不是直接 iframe 原 PDF：
 *   原 PDF 交给浏览器内置阅读器也行，但它不听我们的（翻到第几页、样式、深浅色都不受控），
 *   而且 186MB 的扫描版在部分浏览器里首屏要等很久。页图按需取，第一页 1.5s 出来，
 *   翻页走缓存 0.1s。图片本身（教材插图）本来就是页图的一部分，天然包含。
 */
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ChevronLeft, ChevronRight, Loader2, X } from 'lucide-vue-next'
import { fetchPageBlobUrl, getMaterialMeta, getMaterialText, type MaterialMeta, type MaterialSection } from '@/api/material'

const props = defineProps<{
  courseId: string
  /** 初始页（1 起） */
  page?: number
}>()

const emit = defineEmits<{ (e: 'close'): void }>()

const meta = ref<MaterialMeta | null>(null)
const cur = ref(props.page && props.page > 0 ? props.page : 1)
const imgUrl = ref('')
const loading = ref(false)
const err = ref('')
/* Word / Markdown 教材没有页图：直接读解析出来的章节正文 */
const sections = ref<MaterialSection[]>([])
const truncated = ref(false)
const isText = computed(() => meta.value?.kind === 'text')

function revoke() {
  if (imgUrl.value) {
    URL.revokeObjectURL(imgUrl.value)
    imgUrl.value = ''
  }
}

async function loadPage(n: number) {
  const total = meta.value?.pages || 0
  if (total && (n < 1 || n > total)) return
  cur.value = n
  loading.value = true
  err.value = ''
  try {
    const url = await fetchPageBlobUrl(props.courseId, n)
    revoke()
    imgUrl.value = url
  } catch (e: any) {
    err.value = e?.response?.status === 404 ? '这一页不存在' : '页图加载失败'
  } finally {
    loading.value = false
  }
}

async function loadText() {
  loading.value = true
  err.value = ''
  try {
    const r = await getMaterialText(props.courseId)
    sections.value = r.sections || []
    truncated.value = !!r.truncated
    if (!sections.value.length) err.value = '这份教材里没抽出可读的文字'
  } catch (e: any) {
    err.value = e?.response?.data?.detail || '正文加载失败'
  } finally {
    loading.value = false
  }
}

async function init() {
  try {
    meta.value = await getMaterialMeta(props.courseId)
  } catch {
    meta.value = null
  }
  if (!meta.value?.pages) {
    err.value = '这门课还没有导入教材'
    return
  }
  // Word 教材 meta.pages 恒为 1，去请求 /page/1 只会拿到 404
  if (meta.value.kind === 'text') {
    await loadText()
    return
  }
  await loadPage(Math.min(cur.value, meta.value.pages))
}
init()

function go(delta: number) {
  loadPage(cur.value + delta)
}
function onJump(e: Event) {
  const v = Number((e.target as HTMLInputElement).value)
  if (v >= 1) loadPage(v)
}

watch(() => props.page, (v) => {
  if (v && v !== cur.value && !isText.value) loadPage(v)
})

onBeforeUnmount(revoke)
</script>

<template>
  <div class="br-mask" @click.self="emit('close')">
    <aside class="br">
      <header class="br-head">
        <div class="br-title">
          <b>{{ meta?.filename || '教材' }}</b>
          <span v-if="isText">文本教材 · {{ sections.length }} 节</span>
          <span v-else-if="meta?.pages">{{ meta.pages }} 页<template v-if="meta?.has_text === false"> · 扫描版</template></span>
        </div>
        <button class="br-x" type="button" @click="emit('close')"><X :size="16" /></button>
      </header>

      <div class="br-body" :class="{ 'is-text': isText }">
        <div v-if="err" class="br-err">{{ err }}</div>
        <div v-else-if="loading && !imgUrl && !sections.length" class="br-loading">
          <Loader2 :size="18" class="br-spin" /> {{ isText ? '正在解析正文…' : '正在渲染…' }}
        </div>

        <article v-if="isText && sections.length" class="br-text">
          <section v-for="(sec, i) in sections" :key="i" class="br-sec">
            <h3 v-if="sec.title || sec.chapter">{{ sec.title || sec.chapter }}</h3>
            <p v-for="(para, j) in (sec.content || '').split(/\n+/) " :key="j">{{ para }}</p>
          </section>
          <p v-if="truncated" class="br-more">正文较长，这里只显示前 40 万字；完整内容请下载原件。</p>
        </article>

        <img v-if="imgUrl" :src="imgUrl" class="br-img" alt="教材页" />
        <div v-if="loading && imgUrl" class="br-loading br-loading-float"><Loader2 :size="14" class="br-spin" /></div>
      </div>

      <footer v-if="!isText" class="br-foot">
        <button type="button" :disabled="cur <= 1" @click="go(-1)"><ChevronLeft :size="16" /></button>
        <input class="br-input" type="number" :value="cur" :min="1" :max="meta?.pages || 1" @change="onJump" />
        <span class="br-total">/ {{ meta?.pages || '—' }}</span>
        <button type="button" :disabled="!meta?.pages || cur >= meta.pages" @click="go(1)"><ChevronRight :size="16" /></button>
      </footer>
    </aside>
  </div>
</template>

<style scoped>
.br-mask {
  position: fixed; inset: 0; z-index: 3000;
  background: rgba(var(--ink-rgb), 0.42);
  display: flex; justify-content: flex-end;
  animation: br-in 0.2s ease;
}
@keyframes br-in { from { opacity: 0; } }
.br {
  width: min(700px, 92vw); height: 100%;
  display: flex; flex-direction: column;
  background: var(--paper-200);
  border-left: 1px solid var(--paper-400);
  box-shadow: var(--shadow-modal);
}
.br-head {
  display: flex; align-items: center; gap: 12px;
  padding: 10px 14px; background: var(--paper-50);
  border-bottom: 1px solid var(--paper-300);
}
.br-title { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.br-title b { font-size: var(--fs-sm); font-weight: 600; color: var(--ink-900); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.br-title span { font-size: var(--fs-xs); color: var(--ink-400); }
.br-x {
  margin-left: auto; width: 28px; height: 28px; display: grid; place-items: center;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-500); cursor: pointer;
}
.br-x:hover { border-color: var(--brand); color: var(--brand); }

.br-body {
  position: relative; flex: 1 1 auto; overflow: auto;
  padding: 14px; display: flex; justify-content: center;
}
.br-img {
  width: 100%; max-width: 620px; height: auto; align-self: flex-start;
  background: #fff; box-shadow: var(--shadow-2);
}
.br-loading {
  display: flex; align-items: center; gap: 8px;
  color: var(--ink-400); font-size: var(--fs-sm); padding: 40px 0;
}
.br-loading-float {
  position: absolute; top: 18px; right: 20px;
  padding: 4px 10px; border-radius: var(--r-pill);
  background: var(--paper-50); box-shadow: var(--shadow-2);
}
.br-spin { animation: br-rot 1s linear infinite; }
@keyframes br-rot { to { transform: rotate(360deg); } }
.br-err { color: var(--ink-500); font-size: var(--fs-sm); padding: 40px 0; }

/* 文字模式：按纸张阅读的排版走（行高 1.9、首行不缩进、章节之间留白） */
.br-body.is-text { justify-content: flex-start; padding: 0; background: var(--paper-200); }
.br-text {
  width: 100%; max-width: 620px; margin: 0 auto; padding: 22px 26px 48px;
  background: var(--paper-50); box-shadow: var(--shadow-2);
}
.br-sec + .br-sec { margin-top: 26px; padding-top: 20px; border-top: 1px solid var(--paper-300); }
.br-sec h3 {
  margin: 0 0 10px; font-size: var(--fs-md); font-weight: 700;
  color: var(--ink-900); line-height: 1.45;
}
.br-sec p {
  margin: 0 0 10px; font-size: var(--fs-sm); line-height: 1.9;
  color: var(--ink-800); word-break: break-word;
}
.br-sec p:last-child { margin-bottom: 0; }
.br-more { margin: 20px 0 0; font-size: var(--fs-xs); color: var(--ink-400); }

.br-foot {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  padding: 9px 14px; background: var(--paper-50);
  border-top: 1px solid var(--paper-300);
}
.br-foot button {
  width: 30px; height: 26px; display: grid; place-items: center;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700); cursor: pointer;
}
.br-foot button:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.br-foot button:disabled { opacity: 0.4; cursor: default; }
.br-input {
  width: 62px; padding: 4px 6px; text-align: right;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  font-size: var(--fs-sm); font-variant-numeric: tabular-nums;
  color: var(--ink-900); background: var(--paper-50); outline: none;
}
.br-input:focus { border-color: var(--brand); }
.br-total { font-size: var(--fs-xs); color: var(--ink-400); }
</style>
