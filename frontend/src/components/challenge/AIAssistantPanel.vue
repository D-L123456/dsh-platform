<template>
  <div class="ai-assistant-panel">
    <div class="ai-header">
      <span class="ai-bulb" :class="{ loading: isLoading }">💡</span>
      <span class="ai-title">AI 助学</span>
      <button v-if="isCached" class="cache-badge">已缓存</button>
      <button class="refresh-btn" @click="refreshHint" :disabled="isLoading">🔄</button>
    </div>

    <div class="ai-body">
      <!-- 加载中 -->
      <div v-if="isLoading && !rawHint" class="ai-loading">
        <div class="loading-dots">
          <span></span><span></span><span></span>
        </div>
        <p>AI 正在思考中...</p>
      </div>

      <!-- 提示内容 -->
      <div v-else-if="hintHtml" class="ai-hint" v-html="hintHtml" @click="handleNavClick"></div>

      <!-- 模型不可用：别把"抱歉…"当答案。明确说没答上来，教材出处照旧可点 -->
      <div v-else-if="degraded" class="ai-degraded">
        <p class="ai-degraded-title">AI 暂时没答上来</p>
        <p class="ai-degraded-msg">{{ degraded }}</p>
        <button class="ai-degraded-retry" type="button" :disabled="isLoading" @click="refreshHint">
          重试一次
        </button>
        <p v-if="hintSources.length" class="ai-degraded-tip">
          下面是这个问题在教材里的位置，可以直接翻原文：
        </p>
      </div>

      <!-- 这条回答参考了教材哪一页 / 哪个知识点：点教材角标直接翻到那一页 -->
      <div v-if="hintSources.length" class="ai-src">
        <span class="ai-src-label">{{ degraded ? '教材位置' : '参考' }}</span>
        <button
          v-for="src in shownSources(hintSources, 'h')" :key="'h' + src.no"
          type="button" class="ai-src-chip" :class="'is-' + src.kind"
          :title="src.title + (src.chapter ? ' · ' + src.chapter : '') + (src.page ? ' · 第 ' + src.page + ' 页' : '')"
          @click="openSource(src)"
        >
          {{ src.kind === 'ability' ? '🧠' : '📄' }} {{ srcLabel(src) }}
        </button>
        <button
          v-if="hintSources.length > 3"
          type="button" class="ai-src-more"
          @click="toggleSrc('h')"
        >{{ expandedSrc === 'h' ? '收起' : '+' + (hintSources.length - 3) }}</button>
      </div>

      <!-- 空状态 -->
      <div v-else class="ai-empty">
        <p>暂无提示</p>
      </div>

      <!-- 追问对话列表 -->
      <div v-if="followUps.length" class="followup-list">
        <div v-for="(fu, i) in followUps" :key="i" class="followup-item">
          <div class="followup-q">
            <span class="q-icon">🙋</span>
            <div class="q-text">{{ fu.question }}</div>
          </div>
          <div class="followup-a" v-html="fu.html" @click="handleNavClick"></div>
          <div v-if="fu.sources?.length" class="ai-src">
            <span class="ai-src-label">{{ degraded ? '教材位置' : '参考' }}</span>
            <button
              v-for="src in shownSources(fu.sources, 'f' + i)" :key="'f' + i + '-' + src.no"
              type="button" class="ai-src-chip" :class="'is-' + src.kind"
              :title="src.title + (src.chapter ? ' · ' + src.chapter : '') + (src.page ? ' · 第 ' + src.page + ' 页' : '')"
              @click="openSource(src)"
            >
              {{ src.kind === 'ability' ? '🧠' : '📄' }} {{ srcLabel(src) }}
            </button>
            <button
              v-if="(fu.sources?.length || 0) > 3"
              type="button" class="ai-src-more"
              @click="toggleSrc('f' + i)"
            >{{ expandedSrc === 'f' + i ? '收起' : '+' + ((fu.sources?.length || 0) - 3) }}</button>
          </div>
        </div>
      </div>

      <!-- 追问加载 -->
      <div v-if="isLoading && rawHint" class="ai-loading followup-loading">
        <div class="loading-dots">
          <span></span><span></span><span></span>
        </div>
        <p>AI 正在思考你的追问...</p>
      </div>

      <!-- 快捷提问：老版是 SQL 专用的「编写提示/错误诊断/优化建议」，这里改成学科无关的三问 -->
      <div v-if="rawHint && !isLoading" class="quick-row">
        <button class="quick-chip" type="button" @click="askQuick('给我这一步的关键提示，不要直接说答案')">💡 给点提示</button>
        <button class="quick-chip" type="button" @click="askQuick('帮我检查一下我的思路对不对，哪里可能出错')">🔍 检查思路</button>
        <button class="quick-chip" type="button" @click="askQuick('把这一题涉及的知识点讲一遍，配一个小例子')">📚 讲知识点</button>
      </div>

      <!-- 追问输入区 -->
      <div v-if="rawHint && !isLoading" class="followup-input-area">
        <textarea
          v-model="followupText"
          class="followup-input"
          placeholder="没看懂？输入你的追问，Enter 发送..."
          rows="2"
          @keydown.enter.exact.prevent="sendFollowup"
        ></textarea>
        <button class="followup-btn" @click="sendFollowup" :disabled="!followupText.trim()">追问</button>
      </div>
    </div>

    <!-- 点"教材 p182"直接翻到那一页（阅读器是 fixed 抽屉，挂在哪都能盖住全屏） -->
    <BookReader
      v-if="readerOpen && courseId"
      :course-id="courseId"
      :page="readerPage"
      @close="readerOpen = false"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, watch, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { streamChatMessage, type AiSource, type ChatMessage } from '@/api/ai'
import BookReader from '@/components/material/BookReader.vue'
import { renderAiResponse } from '@/utils/markdown'
import { useSubjectPack } from '@/composables/useSubjectPack'

const route = useRoute()
const router = useRouter()

/** 任务 id：由父组件（闯关页）传入 */
const props = withDefaults(
  defineProps<{ taskId?: string; courseId?: string; stage?: number }>(),
  { taskId: '', courseId: '', stage: 0 }
)
const taskId = computed(() => props.taskId)

/** 学科包（模块级单例，闯关页已经加载过，这里直接读同一份） */
const { manifest } = useSubjectPack()
const course = computed<any | null>(() => manifest.value?.course ?? null)

/** 当前任务在学科包里的定义（含所属关卡） */
const packTask = computed<any | null>(() => {
  for (const lv of manifest.value?.levels ?? []) {
    const t = (lv.tasks ?? []).find((x: any) => x.id === taskId.value)
    if (t) return { ...t, lv }
  }
  return null
})

/** 当前任务挂在图谱上的知识点（含描述）—— 这才是"这个学科的"知识 */
const packKp = computed<string[]>(() => {
  const map = manifest.value?.knowledge?.task_node_map ?? {}
  const byId: Record<string, any> = {}
  for (const n of manifest.value?.knowledge?.nodes ?? []) byId[n.id] = n
  return (map[taskId.value] ?? []).map((i: string) => {
    const n = byId[i]
    return n ? `${n.name}${n.description ? '：' + n.description : ''}` : i
  })
})

/** 题目原文：payload 字段随题型不同，挑常见的几个 */
function itemStem(it: any): string {
  const p = it?.payload ?? {}
  const cand = [p.stem, p.question, p.prompt, p.text, p.description, it?.title]
  const hit = cand.find((v: any) => typeof v === 'string' && v.trim())
  let s = hit ? String(hit) : String(it?.title || it?.id || '')
  const opts = p.options ?? p.choices
  if (Array.isArray(opts) && opts.length) {
    s += '\n选项：' + opts
      .map((o: any, i: number) => {
        const label = typeof o === 'string' ? o : (o?.text ?? o?.label ?? JSON.stringify(o))
        return `${String.fromCharCode(65 + i)}. ${label}`
      })
      .join('；')
  }
  return s
}

/** 当前阶段的题目上下文 */
const stageContext = computed<string>(() => {
  const stages: any[] = (manifest.value?.stages ?? {})[taskId.value] ?? []
  if (!stages.length) return ''
  const s = stages.find((x: any) => x.stage === props.stage) ?? stages[0]
  const items: any[] = s?.items ?? []
  const lines = [`【当前阶段】${s?.title || '阶段 ' + ((s?.stage ?? 0) + 1)}`]
  items.slice(0, 3).forEach((it, i) => lines.push(`${i + 1}. ${itemStem(it)}`))
  return lines.join('\n')
})

const rawHint = ref('')
const isLoading = ref(false)
const isCached = ref(false)
const CACHE_KEY = 'ai-hint-cache'

const followUps = ref<{ question: string; answer: string; html: string; sources?: AiSource[] }[]>([])
/** 主提示的引用 */
const hintSources = ref<AiSource[]>([])
/** 教材阅读器：点引用角标时打开 */
const readerOpen = ref(false)
const readerPage = ref(1)

const expandedSrc = ref('')
/** 面板只有 270px 宽，6 条引用会把下面全顶下去：先露 3 条，其余点 +N 展开 */
function shownSources(list: AiSource[], key: string): AiSource[] {
  return expandedSrc.value === key ? list : list.slice(0, 3)
}
function toggleSrc(key: string) {
  expandedSrc.value = expandedSrc.value === key ? '' : key
}

function srcLabel(s: AiSource): string {
  // 「教材 p39 · 第四节 寄生虫生活史」在窄栏里一行放不下两条，去掉"教材"前缀（📄 已经说明了）
  // page=0 是封面/目录这类没编页码的块，显示 "p0" 等于什么都没说；
  // 有章节名就用章节名，没有就退回标题。
  if (s.kind === 'textbook') {
    if (!s.page || s.page <= 0) return s.section || s.title || '教材'
    return `p${s.page}${s.section ? ' · ' + s.section : ''}`
  }
  if (s.kind === 'section') return `目录 · ${s.title}`
  return `知识点 · ${s.title}`
}

/**
 * 教材/目录引用 → 直接翻到那一页（学生最想做的就是"我去看看原文"）；
 * 知识点引用 → 跳能力页看这个点在整张图里的位置。
 */
function openSource(s: AiSource) {
  // page=0 的块（封面/目录）也要能点开：原来 `s.page` 为 0 时直接不响应，
  // 学生点"封面/目录"角标毫无反应，看着像坏了。退到第 1 页。
  if ((s.kind === 'textbook' || s.kind === 'section') && props.courseId) {
    readerPage.value = Math.max(1, Number(s.page) || 1)
    readerOpen.value = true
    return
  }
  if (s.kind === 'ability' && props.courseId) {
    router.push(`/capability/${props.courseId}`)
  }
}
const followupText = ref('')
const chatHistory = ref<ChatMessage[]>([])

const hintHtml = computed(() => renderAiResponse(rawHint.value || ''))

/** 模型不可用的原因；非空时渲染降级卡片，而不是把兜底文案当回答 */
const degraded = ref('')

/**
 * 缓存键必须带上学科包：只按任务号缓存的话，小学数学 1.1 会直接命中数据库 1.1 的旧提示。
 */
function cacheKeyFor(id: string) {
  return `hint-${props.courseId || 'legacy'}-${id}-${props.stage ?? 0}`
}

/** 清掉早期"只按任务号"缓存的历史脏数据（正是它让小学数学显示数据库内容） */
function purgeLegacyCache(id: string) {
  if (!props.courseId) return
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    if (!raw) return
    const cache = JSON.parse(raw)
    if (cache[`hint-${id}`]) {
      delete cache[`hint-${id}`]
      localStorage.setItem(CACHE_KEY, JSON.stringify(cache))
    }
  } catch {
    // ignore
  }
}

function getCache(id: string) {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    if (!raw) return null
    const cache = JSON.parse(raw)
    const entry = cache[cacheKeyFor(id)]
    if (!entry) return null
    // 24h 过期
    if (Date.now() - entry.ts > 24 * 60 * 60 * 1000) return null
    // 早期版本把"服务不可用"也写进了缓存，这些脏条目一律当未命中并清掉
    if (String(entry.html || '').includes('AI服务暂时不可用')) {
      delete cache[cacheKeyFor(id)]
      localStorage.setItem(CACHE_KEY, JSON.stringify(cache))
      return null
    }
    return entry.html
  } catch {
    return null
  }
}

function setCache(id: string, html: string) {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    const cache = raw ? JSON.parse(raw) : {}
    cache[cacheKeyFor(id)] = { html, ts: Date.now() }
    localStorage.setItem(CACHE_KEY, JSON.stringify(cache))
  } catch {
    // ignore
  }
}

/**
 * 结构化任务/题目上下文 —— 送给后端填进系统提示的【当前任务上下文】。
 * 学科包模式下全部来自当前学科包，一个"数据库"字样都不会有。
 */
function buildTaskContext(id: string): string {
  // 只要父组件给了 courseId 就走学科包这条路。**即使学科包还没加载完也不退回"数据库"口径** ——
  // 旧 /challenge 页面已下线，那种兜底只会让小学数学又看到 SQL。
  if (!props.courseId) return `【任务】${id}`
  const c = course.value
  const parts: string[] = []
  parts.push(`【学科】${c?.name || props.courseId}${c?.direction ? '（' + c.direction + '）' : ''}`)
  const t = packTask.value
  if (t) {
    const goal = t.lv?.goal ? '：' + t.lv.goal : ''
    parts.push(`【关卡】L${t.lv?.lv} ${t.lv?.title || ''}${goal}`)
    parts.push(`【任务】${t.id} ${t.name}`)
    if (t.description) parts.push(`任务说明：${t.description}`)
  } else {
    parts.push(`【任务】${id}`)
  }
  if (packKp.value.length) parts.push('【知识点】\n- ' + packKp.value.join('\n- '))
  if (stageContext.value) parts.push(stageContext.value)
  return parts.join('\n')
}

/** 首条用户消息：只放"我要干什么"，学科内容走 buildTaskContext */
function buildUserPrompt(id: string): string {
  const t = packTask.value
  const name = t ? `${t.id}《${t.name}》` : id
  const cname = course.value?.name || '当前学科'
  return `我正在做《${cname}》的闯关任务 ${name}。请针对当前这道题给我解题思路和关键步骤的提示，不要直接给出完整答案，引导我一步步完成。`
}

async function loadHint(id: string) {
  if (!id) return
  isLoading.value = true
  rawHint.value = ''
  degraded.value = ''
  hintSources.value = []
  isCached.value = false
  followUps.value = []
  chatHistory.value = []
  try {
    chatHistory.value.push({ role: 'user', content: buildUserPrompt(id) })
    let content = ''
    for await (const chunk of streamChatMessage(
      chatHistory.value,
      Number(localStorage.getItem('user_id') || '1'),
      {
        courseId: props.courseId,
        taskId: id,
        context: buildTaskContext(id),
        onSources: (s) => { hintSources.value = s },
        onDegraded: (reason) => { degraded.value = reason },
      }
    )) {
      content += chunk
      rawHint.value = content
    }
    chatHistory.value.push({ role: 'assistant', content })
    // 降级（模型不可用）不写缓存：否则下次进来直接命中缓存里的"抱歉…"，
    // 既不重试也不显示降级卡片，看起来像 AI 给了个答非所问的回答。
    if (!degraded.value && rawHint.value.trim()) setCache(id, rawHint.value)
  } catch {
    rawHint.value = '<span style="color:#FCA5A5">AI服务暂时不可用，请稍后重试</span>'
  } finally {
    isLoading.value = false
  }
}

async function sendFollowup() {
  const q = followupText.value.trim()
  if (!q || isLoading.value) return
  followupText.value = ''
  isLoading.value = true

  const fu: { question: string; answer: string; html: string; sources?: AiSource[] } = {
    question: q, answer: '', html: '', sources: [],
  }
  followUps.value.push(fu)

  chatHistory.value.push({ role: 'user', content: `我还不太理解，追问：${q}` })

  try {
    let content = ''
    for await (const chunk of streamChatMessage(
      chatHistory.value,
      Number(localStorage.getItem('user_id') || '1'),
      {
        courseId: props.courseId,
        taskId: taskId.value,
        context: buildTaskContext(taskId.value),
        onSources: (s) => { fu.sources = s },
        onDegraded: (reason) => { fu.html = `<span class="ai-fu-degraded">${reason}，这条追问没有答上来。</span>` },
      }
    )) {
      content += chunk
      fu.answer = content
      fu.html = renderAiResponse(content)
    }
    chatHistory.value.push({ role: 'assistant', content })
  } catch {
    fu.html = '<span style="color:#FCA5A5">追问失败，请重试</span>'
  } finally {
    isLoading.value = false
  }
}

function refreshHint() {
  if (!taskId.value) return
  loadHint(taskId.value)
}

/** 快捷提问：直接把预设问题当追问发出去 */
function askQuick(text: string) {
  if (isLoading.value) return
  followupText.value = text
  void sendFollowup()
}

function handleNavClick(event: MouseEvent) {
  const target = event.target as HTMLElement
  const btn = target.closest('.ai-nav-btn')
  if (btn) {
    event.preventDefault()
    const url = btn.getAttribute('data-url')
    if (url) {
      router.push(url)
    }
  }
}

watch([taskId, () => props.stage, () => props.courseId], ([newId]) => {
  if (!newId) return
  purgeLegacyCache(String(newId))
  const cached = getCache(String(newId))
  if (cached) {
    rawHint.value = cached
    isCached.value = true
  } else {
    loadHint(newId)
  }
})

onMounted(() => {
  if (taskId.value) {
    purgeLegacyCache(taskId.value)
    const cached = getCache(taskId.value)
    if (cached) {
      rawHint.value = cached
      isCached.value = true
    } else {
      loadHint(taskId.value)
    }
  }
})
</script>

<style scoped>
.ai-assistant-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  background: #fff;
  border: 1px solid rgba(17, 24, 39, 0.2);
  border-radius: 12px;
  overflow: hidden;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}
.ai-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-bottom: 1px solid rgba(17, 24, 39, 0.12);
  background: #f8fafc;
}
.ai-bulb {
  font-size: 18px;
  animation: bulbPulse 2s ease-in-out infinite;
}
.ai-bulb.loading {
  animation: bulbSpin 1s linear infinite;
}
@keyframes bulbPulse {
  0%, 100% { transform: scale(1); filter: drop-shadow(0 0 4px rgba(245, 166, 35, 0.6)); }
  50% { transform: scale(1.12); filter: drop-shadow(0 0 10px rgba(245, 166, 35, 0.9)); }
}
@keyframes bulbSpin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
.ai-title {
  color: #0e7490;
  font-size: 14px;
  font-weight: 600;
}
.cache-badge {
  margin-left: 6px;
  padding: 1px 6px;
  background: rgba(16, 185, 129, 0.1);
  border: 1px solid rgba(16, 185, 129, 0.3);
  border-radius: 4px;
  color: #374151;
  font-size: 11px;
}
.refresh-btn {
  margin-left: auto;
  background: transparent;
  border: 1px solid rgba(17, 24, 39, 0.2);
  border-radius: 6px;
  color: #0891b2;
  font-size: 12px;
  padding: 2px 8px;
  cursor: pointer;
}
.refresh-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
.ai-body {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
}
.ai-loading {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  padding: 40px 0;
  color: #0891b2;
  font-size: 13px;
}
.loading-dots {
  display: flex;
  gap: 6px;
}
.loading-dots span {
  width: 8px;
  height: 8px;
  background: #0891b2;
  border-radius: 50%;
  animation: dotBounce 1.4s ease-in-out infinite;
}
.loading-dots span:nth-child(2) { animation-delay: 0.2s; }
.loading-dots span:nth-child(3) { animation-delay: 0.4s; }
@keyframes dotBounce {
  0%, 80%, 100% { transform: scale(0.6); opacity: 0.4; }
  40% { transform: scale(1); opacity: 1; }
}
.ai-hint { color: #334155; font-size: 13px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.ai-hint :deep(h1), .ai-hint :deep(h2), .ai-hint :deep(h3), .ai-hint :deep(h4), .ai-hint :deep(h5), .ai-hint :deep(h6) { color: #0e7490; margin: 8px 0 4px; font-weight: 600; }
.ai-hint :deep(h1) { font-size: 16px; }
.ai-hint :deep(h2) { font-size: 15px; }
.ai-hint :deep(h3) { font-size: 14px; }
.ai-hint :deep(ul), .ai-hint :deep(ol) { padding-left: 20px; margin: 4px 0; }
.ai-hint :deep(li) { margin-bottom: 2px; color: #334155; }
.ai-hint :deep(p) { margin: 0 0 6px; }
.ai-hint :deep(pre) { background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px; overflow-x: auto; color: #334155; font-family: Consolas, monospace; font-size: 12px; line-height: 1.6; }
.ai-hint :deep(code) { background: #f1f5f9; border-radius: 4px; padding: 1px 4px; color: #0891b2; font-family: Consolas, monospace; font-size: 12px; }
.ai-empty {
  color: #94a3b8;
  font-size: 13px;
  text-align: center;
  padding: 40px 0;
}
.followup-list { margin-top: 12px; display: flex; flex-direction: column; gap: 12px; }
.followup-item { border: 1px solid #e2e8f0; border-radius: 8px; padding: 10px; background: #f8fafc; }
.followup-q { display: flex; gap: 6px; align-items: flex-start; margin-bottom: 8px; }
.q-icon { font-size: 14px; flex-shrink: 0; }
.q-text { color: #475569; font-size: 12px; line-height: 1.6; background: #e2e8f0; padding: 6px 10px; border-radius: 6px; flex: 1; }
.followup-a { color: #334155; font-size: 13px; line-height: 1.5; white-space: pre-wrap; word-break: break-word; }
.followup-a :deep(h1), .followup-a :deep(h2), .followup-a :deep(h3), .followup-a :deep(h4) { color: #0e7490; margin: 6px 0 3px; font-weight: 600; }
.followup-a :deep(ul), .followup-a :deep(ol) { padding-left: 20px; margin: 3px 0; }
.followup-a :deep(li) { margin-bottom: 2px; color: #334155; }
.followup-a :deep(p) { margin: 0 0 5px; }
.followup-a :deep(pre) { background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 6px; padding: 8px; overflow-x: auto; color: #334155; font-family: Consolas, monospace; font-size: 12px; line-height: 1.6; }
.followup-a :deep(code) { background: #f1f5f9; border-radius: 4px; padding: 1px 4px; color: #0891b2; font-family: Consolas, monospace; font-size: 12px; }
.followup-loading { padding: 20px 0; }
/* 快捷提问 */
.quick-row { margin-top: 12px; display: flex; flex-wrap: wrap; gap: 6px; }
.quick-chip {
  padding: 5px 11px; border-radius: 999px; cursor: pointer; font-size: 12px;
  border: 1px solid #cbd5e1; background: #f8fafc; color: #334155;
  transition: all 0.16s ease;
}
.quick-chip:hover { border-color: #0891b2; background: #ecfeff; color: #0e7490; }

.followup-input-area { margin-top: 12px; display: flex; gap: 8px; align-items: flex-end; }
.followup-input { flex: 1; resize: none; background: #fff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 8px 10px; color: #334155; font-size: 12px; line-height: 1.5; font-family: inherit; outline: none; transition: border-color 0.2s; }
.followup-input:focus { border-color: #0891b2; box-shadow: 0 0 8px rgba(17, 24, 39, 0.15); }
.followup-input::placeholder { color: #94a3b8; }
.followup-btn { padding: 8px 16px; background: linear-gradient(135deg, #0e7490, #0891b2); border: none; border-radius: 8px; color: #fff; font-size: 12px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: all 0.2s; box-shadow: 0 2px 8px rgba(14, 116, 144, 0.3); }
.followup-btn:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 3px 10px rgba(14, 116, 144, 0.4); }
.followup-btn:disabled { opacity: 0.4; cursor: not-allowed; }

/* ---------------- 知识库引用（教材页码 / 知识点） ---------------- */
.ai-src {
  display: flex; flex-wrap: wrap; align-items: center; gap: 5px;
  margin: 8px 0 2px;
}
/* 降级态：模型不可用时的主要提示。样式明显区别于正文回答，
   避免学生把它当成"AI 给出的答案"。 */
.ai-degraded {
  margin: 10px 0 2px; padding: 10px 12px;
  border: 1px solid rgba(180, 83, 9, 0.28); border-left: 3px solid #b45309;
  border-radius: var(--r-sm); background: rgba(255, 247, 237, 0.9);
}
.ai-degraded-title { margin: 0; font-size: 13px; font-weight: 700; color: #92400e; }
.ai-degraded-msg { margin: 4px 0 8px; font-size: 12px; line-height: 1.6; color: var(--ink-500); }
.ai-degraded-retry {
  padding: 4px 12px; font-size: 12px; font-family: inherit; cursor: pointer;
  border-radius: var(--r-pill); border: 1px solid rgba(180, 83, 9, 0.4);
  background: #fff; color: #92400e;
}
.ai-degraded-retry:disabled { opacity: .55; cursor: default; }
.ai-degraded-tip { margin: 9px 0 0; font-size: 11.5px; color: var(--ink-400); }
.ai-fu-degraded { color: #b45309; font-size: 12px; }

.ai-src-label {
  font-size: 10px; letter-spacing: 0.08em; color: var(--ink-300);
}
.ai-src-chip {
  display: inline-flex; align-items: center; gap: 3px;
  max-width: 100%; padding: 1px 6px;
  border: 1px solid var(--paper-400); border-radius: 2px;
  background: var(--paper-50); color: var(--ink-500);
  font-family: inherit; font-size: 10.5px; line-height: 17px;
  cursor: pointer; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.ai-src-chip:hover { border-color: var(--brand); color: var(--brand); }
.ai-src-chip.is-textbook {
  border-color: rgba(154, 107, 34, 0.35); color: #8a5f1d;
  background: rgba(154, 107, 34, 0.06);
}
.ai-src-chip.is-textbook:hover { border-color: #9a6b22; color: #7d561a; }
.ai-src-chip.is-ability {
  border-color: rgba(29, 53, 87, 0.28); color: #1d3557;
  background: rgba(29, 53, 87, 0.05);
}
.ai-src-chip.is-section { color: var(--ink-500); }
.ai-src-more {
  padding: 1px 5px;
  border: 1px dashed var(--paper-400); border-radius: 2px;
  background: transparent; color: var(--ink-400);
  font-family: inherit; font-size: 10px; line-height: 17px; cursor: pointer;
}
.ai-src-more:hover { border-color: var(--brand); color: var(--brand); }
</style>