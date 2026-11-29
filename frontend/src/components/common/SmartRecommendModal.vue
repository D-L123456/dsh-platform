<template>
  <Teleport to="body">
    <div v-if="open" class="srm-overlay" @click.self="close">
      <div class="srm-modal" role="dialog" aria-modal="true" :aria-label="`${categoryLabel} · 智能推荐`">
        <header class="srm-head">
          <div class="srm-title"><span class="srm-spark">✦</span> {{ categoryLabel }} · 智能推荐</div>
          <button class="srm-close" type="button" :disabled="loading && !raw" aria-label="关闭" @click="close">✕</button>
        </header>

        <div class="srm-body">
          <div v-if="loading && !raw" class="srm-loading">
            <span class="srm-spinner" />
            <p>AI 正在结合你的闯关进度与能力分生成个性化建议…</p>
            <p class="srm-sub">只使用本课程已配置的 {{ categoryLabel }} 类目标，不会编造课程外的信息</p>
          </div>
          <p v-else-if="error" class="srm-error">{{ error }}</p>
          <!-- 内容来自后端 SSE；后端已把 `<` 转义，Markdown 渲染这里用 v-html -->
          <div v-else class="srm-content" v-html="html" />
        </div>

        <footer class="srm-foot">
          <span class="srm-hint">💡 基于你的真实学情与本课程 5C 目标</span>
          <button class="srm-refresh" type="button" :disabled="loading" @click="reload(true)">
            {{ loading ? '生成中…' : raw ? '换一批推荐' : '重新生成' }}
          </button>
        </footer>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
/**
 * 5C 智能推荐弹窗（对标参考项目 open2_3d/Pentagram.vue 的交互）：
 * 流式 SSE → 逐字渲染 Markdown → 「换一批推荐」。
 *
 * 与参考站的差别：后端只推课程包里真实存在的 5C 目标，不联网、不虚构；
 * 模型不可用时后端会降级成本地规则文案，所以这里永远不会白屏。
 */
import { computed, ref, watch } from 'vue'
import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{
  open: boolean
  courseId: string
  category: string
  categoryLabel: string
}>()
const emit = defineEmits<{ (e: 'close'): void }>()

const raw = ref('')
/** 模型偶尔不按模板输出（纯文本 + 竖线），这里兜出层级，避免弹窗里挤成一坨。 */
function normalize(md: string): string {
  if (!md || /^#{2,3}\s/m.test(md) || /^\s*[-*]\s/m.test(md)) return md
  const out: string[] = []
  let first = true
  for (const line of md.split('\n')) {
    const t = line.trim()
    if (!t) { out.push(''); continue }
    if (first) { out.push('## ' + t.replace(/^#+\s*/, '')); first = false; continue }
    if (/^总路线/.test(t)) {
      out.push('', '---', '', '**总路线**：' + t.replace(/^[^：:]*[：:]/, ''))
      continue
    }
    if (t.includes('|') && /匹配度/.test(t)) {
      const [name, ...rest] = t.split('|').map((x) => x.trim())
      out.push('', '### ' + name, '', '- ' + rest.filter(Boolean).map((x) => `**${x}**`).join(' · '))
      continue
    }
    const m = t.match(/^(推荐理由|推荐原因|能力缺口|下一步任务|优先任务)[：:](.*)$/)
    if (m) { out.push('- **' + m[1] + '**：' + m[2].trim()); continue }
    out.push(t)
  }
  return out.join('\n')
}
const html = computed(() => renderMarkdown(normalize(raw.value)))
const loading = ref(false)
const error = ref('')
let controller: AbortController | null = null

async function reload(refresh = false) {
  controller?.abort()
  controller = new AbortController()
  raw.value = ''
  error.value = ''
  loading.value = true
  try {
    const token = localStorage.getItem('token')
    const res = await fetch(`/api/v1/recommend/${encodeURIComponent(props.courseId)}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ category: props.category, refresh }),
      signal: controller.signal,
    })
    if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`)

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const lines = buf.split('\n')
      buf = lines.pop() || ''
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const payload = line.slice(5).trim()
        if (payload === '[DONE]') {
          loading.value = false
          return
        }
        try {
          const data = JSON.parse(payload)
          if (data.content) raw.value += data.content
        } catch { /* 忽略半帧 / 心跳 */ }
      }
    }
  } catch (e: any) {
    if (e?.name === 'AbortError') return
    error.value = '推荐生成失败，请稍后再试'
  } finally {
    loading.value = false
  }
}

watch(
  () => [props.open, props.courseId, props.category],
  () => {
    if (props.open && props.courseId && props.category) void reload(false)
    else controller?.abort()
  },
  { immediate: true },
)

function close() {
  // 首字还没到之前不允许误关（与参考站一致的锁），之后随时可关
  if (loading.value && !raw.value) return
  controller?.abort()
  loading.value = false
  emit('close')
}
</script>

<style scoped>
.srm-overlay {
  position: fixed; inset: 0; z-index: 3000;
  display: grid; place-items: center; padding: 24px;
  background: rgba(9, 20, 38, 0.46);
  backdrop-filter: blur(2px);
}
.srm-modal {
  width: min(620px, 94vw); max-height: min(78vh, 760px);
  display: flex; flex-direction: column; overflow: hidden;
  background: var(--paper-100, #fff);
  color: var(--ink-700, #243247);
  border: 1px solid var(--paper-300, #dde3ea);
  border-radius: 14px;
  box-shadow: 0 24px 70px rgba(9, 20, 38, 0.28);
}
.srm-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 13px 18px; border-bottom: 1px solid var(--paper-300, #dde3ea);
  background: var(--brand-soft, #eef0f3);
}
.srm-title { font-size: 14px; font-weight: 700; letter-spacing: 0.2px; }
.srm-spark { color: #0e7490; margin-right: 4px; }
.srm-close {
  width: 26px; height: 26px; border: 0; border-radius: 6px; cursor: pointer;
  background: transparent; color: var(--ink-500, #6b7280); font-size: 14px;
}
.srm-close:hover:not(:disabled) { background: rgba(13, 43, 92, 0.08); }
.srm-close:disabled { opacity: 0.4; cursor: not-allowed; }
.srm-body { flex: 1; min-height: 180px; overflow: auto; padding: 16px 22px; }
.srm-loading { display: flex; flex-direction: column; align-items: center; gap: 8px; padding: 34px 12px; text-align: center; }
.srm-loading p { margin: 0; font-size: 13px; }
.srm-sub { color: var(--ink-500, #6b7280); font-size: 11.5px !important; }
.srm-spinner {
  width: 26px; height: 26px; border-radius: 50%;
  border: 3px solid var(--brand-soft, #eef0f3);
  border-top-color: #0891b2;
  animation: srm-spin 0.9s linear infinite;
}
@keyframes srm-spin { to { transform: rotate(360deg); } }
.srm-error { color: #b91c1c; font-size: 13px; }
.srm-content { font-size: 13px; line-height: 1.75; }
.srm-content :deep(h2) { margin: 0 0 12px; font-size: 16px; }
.srm-content :deep(h3) { margin: 16px 0 6px; font-size: 14px; }
.srm-content :deep(h4) { margin: 14px 0 4px; font-size: 13px; }
.srm-content :deep(p) { margin: 6px 0; }
.srm-content :deep(ul), .srm-content :deep(ol) { margin: 6px 0; padding-left: 20px; }
.srm-content :deep(li) { margin: 3px 0; }
.srm-content :deep(blockquote) {
  margin: 8px 0; padding: 6px 12px; border-left: 3px solid #0891b2;
  background: var(--brand-soft, #eef0f3); color: var(--ink-500, #6b7280);
}
.srm-content :deep(strong) { color: var(--ink-700, #243247); }
.srm-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 11px 18px; border-top: 1px solid var(--paper-300, #dde3ea);
}
.srm-hint { font-size: 11.5px; color: var(--ink-500, #6b7280); }
.srm-refresh {
  flex: none; padding: 6px 14px; border: 1px solid #0891b2;
  border-radius: 7px; background: linear-gradient(135deg, #0891b2, #06b6d4); color: #fff;
  font-size: 12px; cursor: pointer;
}
.srm-refresh:hover:not(:disabled) { filter: brightness(1.08); }
.srm-refresh:disabled { opacity: 0.55; cursor: not-allowed; }
@media (prefers-reduced-motion: reduce) { .srm-spinner { animation: none; } }
</style>
