<template>
  <div class="qt qt-code-run">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '编程题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span v-if="language" class="qt-badge">{{ language }}</span>
      <span v-if="visibleCases.length" class="qt-badge">{{ visibleCases.length }} 个测试用例</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div v-if="payload.background" class="qt-bg">{{ payload.background }}</div>

    <div v-if="visibleCases.length" class="qt-cr-cases">
      <div v-for="(c, i) in visibleCases" :key="i" class="qt-cr-case">
        <span class="qt-tag">样例 {{ i + 1 }}</span>
        <span class="qt-cr-case-body">
          <span class="qt-cr-case-label">输入</span>
          <code>{{ c.stdin || '(无)' }}</code>
          <span class="qt-cr-case-label">输出</span>
          <code>{{ c.expected_stdout || '(无)' }}</code>
        </span>
      </div>
    </div>

    <textarea
      class="qt-editor"
      :value="code"
      :disabled="disabled"
      spellcheck="false"
      placeholder="在此编写代码…"
      @input="onInput"
      @keydown="onKeydown"
    />

    <div class="qt-cr-foot">
      <button type="button" class="qt-btn-ghost" :disabled="disabled" @click="reset">重置为脚手架</button>
      <span class="qt-hint">Tab 键插入两个空格</span>
    </div>

    <div v-if="caseResults.length" class="qt-cr-results">
      <div v-for="(c, i) in caseResults" :key="i" class="qt-cr-case-result" :class="{ ok: c.passed, bad: !c.passed }">
        <span class="qt-cr-case-icon">{{ c.passed ? '✓' : '✗' }}</span>
        <span class="qt-cr-case-title">
          用例 {{ c.case ?? i + 1 }}
          <span v-if="c.hidden" class="qt-hint">（隐藏）</span>
        </span>
        <span v-if="!c.hidden && !c.passed" class="qt-cr-case-diff">
          期望 <code>{{ c.expected || '(空)' }}</code>，实际 <code>{{ c.got || '(空)' }}</code>
        </span>
        <span v-if="c.error" class="qt-cr-case-diff">{{ c.error }}</span>
      </div>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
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

interface TestCase {
  stdin?: string
  expected_stdout?: string
  hidden?: boolean
  weight?: number
}

interface CaseResult {
  case?: number
  passed?: boolean
  hidden?: boolean
  got?: string | null
  expected?: string | null
  error?: string | null
}

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const language = computed<string>(() => (payload.value.language ? String(payload.value.language) : ''))

const testcases = computed<TestCase[]>(() =>
  Array.isArray(payload.value.testcases) ? payload.value.testcases : []
)
const visibleCases = computed<TestCase[]>(() => testcases.value.filter((c) => !c.hidden))

const caseResults = computed<CaseResult[]>(() => {
  const c = props.verdict?.detail?.cases
  return Array.isArray(c) ? c : []
})

const lines = computed(() => verdictLines(props.verdict, { exclude: ['cases'] }))

function scaffold(): string {
  return payload.value.scaffold ? String(payload.value.scaffold) : ''
}

function initialCode(): string {
  const saved = props.modelValue?.code
  if (typeof saved === 'string' && saved.trim()) return saved
  return scaffold()
}

const code = ref<string>(initialCode())

onMounted(() => emitModel())

function emitModel() {
  emit('update:modelValue', { code: code.value })
}

function onInput(e: Event) {
  code.value = (e.target as HTMLTextAreaElement).value
  emitModel()
}

function onKeydown(e: KeyboardEvent) {
  if (props.disabled || e.key !== 'Tab') return
  const el = e.target as HTMLTextAreaElement
  const res = applyIndent(el)
  if (!res) return
  e.preventDefault()
  code.value = res.value
  emitModel()
  nextTick(() => {
    el.selectionStart = el.selectionEnd = res.caret
  })
}

function reset() {
  if (props.disabled) return
  code.value = scaffold()
  emitModel()
}
</script>

<style scoped>
.qt-cr-cases,
.qt-cr-results {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.qt-cr-case {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 12px;
  color: var(--meta-text-dim, #6B7280);
}

.qt-cr-case-body {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.qt-cr-case-label {
  color: var(--meta-cyan-soft, #6B7280);
}

.qt-cr-case code,
.qt-cr-case-diff code {
  background: rgba(255, 255, 255, 0.9);
  border: 1px solid rgba(16, 185, 129, 0.2);
  border-radius: 4px;
  padding: 0 5px;
  font-family: Consolas, 'Courier New', monospace;
  white-space: pre-wrap;
  word-break: break-all;
}

.qt-cr-foot {
  display: flex;
  align-items: center;
  gap: 10px;
}

.qt-cr-case-result {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 12px;
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid rgba(16, 185, 129, 0.2);
}

.qt-cr-case-result.ok {
  border-color: rgba(16, 185, 129, 0.45);
  background: rgba(16, 185, 129, 0.08);
  color: #6ee7b7;
}

.qt-cr-case-result.bad {
  border-color: rgba(239, 68, 68, 0.45);
  background: rgba(239, 68, 68, 0.08);
  color: #B91C1C;
}

.qt-cr-case-icon {
  font-weight: 700;
}

.qt-cr-case-diff {
  color: inherit;
  opacity: 0.92;
}
</style>
