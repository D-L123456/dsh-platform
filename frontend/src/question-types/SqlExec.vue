<template>
  <div class="qt qt-sql-exec">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || 'SQL 实验题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span v-if="assertLabel" class="qt-badge">{{ assertLabel }}</span>
      <span v-if="needsRuntime" class="qt-badge">需实验环境</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div v-if="payload.background" class="qt-bg">{{ payload.background }}</div>

    <textarea
      class="qt-editor"
      :value="text"
      :disabled="disabled"
      spellcheck="false"
      placeholder="在此编写 SQL…"
      @input="onInput"
      @keydown="onKeydown"
    />

    <div class="qt-se-foot">
      <button type="button" class="qt-btn-ghost" :disabled="disabled" @click="reset">重置为脚手架</button>
      <span class="qt-hint">Tab 键插入两个空格</span>
    </div>

    <div v-if="runtimeColumns.length" class="qt-se-result">
      <div class="qt-hint">执行结果</div>
      <div class="qt-se-table-wrap">
        <table class="qt-table">
          <thead>
            <tr>
              <th v-for="c in runtimeColumns" :key="c">{{ c }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(row, ri) in runtimeRows" :key="ri">
              <td v-for="(cell, ci) in row" :key="ci">{{ cell }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
      <div v-if="lines.length" class="qt-verdict-lines">
        <div v-for="(l, i) in lines" :key="i">{{ l }}</div>
      </div>
      <div v-if="runtimeError" class="qt-verdict-lines">
        <div>执行错误：{{ runtimeError }}</div>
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

const ASSERT_LABELS: Record<string, string> = {
  result_set: '结果集比对',
  sql_equivalent: 'SQL 等价判定',
  no_error: '执行成功即可',
  schema_check: '结构断言',
}

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})

const assertLabel = computed<string>(() =>
  payload.value.assert_mode ? ASSERT_LABELS[String(payload.value.assert_mode)] ?? '' : ''
)
const needsRuntime = computed<boolean>(() => Boolean(payload.value.env_id))

function scaffold(): string {
  return payload.value.scaffold ? String(payload.value.scaffold) : ''
}

function initialText(): string {
  const saved = props.modelValue?.sql
  if (typeof saved === 'string' && saved.trim()) return saved
  return scaffold()
}

const text = ref<string>(initialText())

const lines = computed(() => verdictLines(props.verdict))

const runtimeColumns = computed<string[]>(() => {
  const c = props.verdict?.detail?.runtime?.columns
  return Array.isArray(c) ? c.map((x: any) => String(x)) : []
})

const runtimeRows = computed<any[][]>(() => {
  const r = props.verdict?.detail?.runtime?.rows
  return Array.isArray(r) ? r : []
})

const runtimeError = computed<string>(() => {
  const e = props.verdict?.detail?.runtime?.error
  return e ? String(e) : ''
})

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
  text.value = scaffold()
  emitModel()
}
</script>

<style scoped>
.qt-se-foot {
  display: flex;
  align-items: center;
  gap: 10px;
}

.qt-se-result {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.qt-se-table-wrap {
  max-height: 220px;
  overflow: auto;
  border-radius: 8px;
}
</style>
