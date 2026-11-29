<template>
  <div class="qt qt-sql-guide">
    <div class="qt-head">
      <span class="qt-title">{{ title }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span class="qt-badge">补全 SQL</span>
      <span v-if="matchModeLabel" class="qt-badge">{{ matchModeLabel }}</span>
    </div>

    <div v-if="forbidden.length" class="qt-hint">禁止使用：{{ forbidden.join('、') }}</div>

    <textarea
      class="qt-editor"
      :style="editorStyle"
      :value="text"
      :disabled="disabled"
      spellcheck="false"
      placeholder="在脚手架基础上补全 SQL…"
      @input="onInput"
      @keydown="onKeydown"
    />

    <div class="qt-sg-foot">
      <button type="button" class="qt-btn-ghost" :disabled="disabled" @click="reset">重置为脚手架</button>
      <span class="qt-hint">Tab 键插入两个空格</span>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>

      <div v-if="missing.length" class="qt-chips">
        <span v-for="k in missing" :key="`m${k}`" class="qt-chip bad">缺少 {{ k }}</span>
      </div>
      <div v-if="extra.length" class="qt-chips">
        <span v-for="k in extra" :key="`e${k}`" class="qt-chip warn">多余 {{ k }}</span>
      </div>

      <div v-if="lines.length" class="qt-verdict-lines">
        <div v-for="(l, i) in lines" :key="i">{{ l }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import type { RendererProps } from './types'
import { applyIndent, verdictHead, verdictLines, verdictState } from './shared'

const props = defineProps<RendererProps>()
const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

const MATCH_MODE_LABELS: Record<string, string> = {
  normalized: '规范化比对',
  exact: '精确比对',
  keywords: '关键字比对',
  contains: '包含比对',
}

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})

/** 脚手架：编辑器初始内容 */
const guide = computed<string[]>(() =>
  Array.isArray(payload.value.guide) ? payload.value.guide.map((x: any) => String(x)) : []
)
const title = computed<string>(() =>
  String(payload.value.task_title || props.item?.title || '引导式 SQL 补全')
)

const forbidden = computed<string[]>(() =>
  Array.isArray(payload.value.forbidden_keywords)
    ? payload.value.forbidden_keywords.map((x: any) => String(x))
    : []
)
const matchModeLabel = computed<string>(() =>
  payload.value.match_mode ? MATCH_MODE_LABELS[String(payload.value.match_mode)] ?? '' : ''
)

function initialText(): string {
  const saved = props.modelValue?.sql
  if (typeof saved === 'string' && saved.trim()) return saved
  return guide.value.join('\n')
}

const text = ref<string>(initialText())

const editorStyle = computed(() => ({
  minHeight: `${Math.max(180, guide.value.length * 24 + 60)}px`,
}))

const lines = computed(() =>
  verdictLines(props.verdict, { exclude: ['missing_keywords', 'extra_keywords'] })
)

function asArray(v: any): string[] {
  return Array.isArray(v) ? v.map((x: any) => String(x)) : []
}

const missing = computed<string[]>(() => asArray(props.verdict?.detail?.missing_keywords))
const extra = computed<string[]>(() => asArray(props.verdict?.detail?.extra_keywords))

onMounted(() => emitModel())

function emitModel() {
  emit('update:modelValue', { sql: text.value })
}

function onInput(e: Event) {
  text.value = (e.target as HTMLTextAreaElement).value
  emitModel()
}

function onKeydown(e: KeyboardEvent) {
  if (props.disabled || e.key !== 'Tab') return
  const el = e.target as HTMLTextAreaElement
  const res = applyIndent(el)
  if (!res) return
  e.preventDefault()
  text.value = res.value
  emitModel()
  nextTick(() => {
    el.selectionStart = el.selectionEnd = res.caret
  })
}

function reset() {
  if (props.disabled) return
  text.value = guide.value.join('\n')
  emitModel()
}
</script>

<style scoped>
.qt-sg-foot {
  display: flex;
  align-items: center;
  gap: 10px;
}
</style>
