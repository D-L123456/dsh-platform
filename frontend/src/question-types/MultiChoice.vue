<template>
  <div class="qt qt-multi-choice">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '多选题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span class="qt-badge">可多选</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div class="qt-hint">点击选项进行多选，再次点击取消。</div>

    <div class="qt-options">
      <button
        v-for="(opt, i) in options"
        :key="i"
        type="button"
        class="qt-option"
        :class="optionClass(i)"
        :disabled="disabled"
        @click="toggle(i)"
      >
        <span class="qt-tag">{{ current.includes(i) ? '✓' : letters[i] || i + 1 }}</span>
        <span class="qt-option-text">{{ opt }}</span>
      </button>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
      <div v-if="expected.size" class="qt-verdict-lines">
        <div>正确选项：{{ expectedLabel }}</div>
      </div>
      <div v-if="lines.length" class="qt-verdict-lines">
        <div v-for="(l, i) in lines" :key="i">{{ l }}</div>
      </div>
      <div v-if="explain" class="qt-explain">解析：{{ explain }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { RendererProps } from './types'
import { verdictHead, verdictLines, verdictState } from './shared'

const props = defineProps<RendererProps>()
const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

const letters = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H']

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const options = computed<string[]>(() =>
  Array.isArray(payload.value.options) ? payload.value.options.map((o: any) => String(o)) : []
)
const explain = computed<string>(() => (payload.value.explain ? String(payload.value.explain) : ''))

/** 作答：选项下标数组 */
const current = computed<number[]>(() =>
  Array.isArray(props.modelValue)
    ? props.modelValue.filter((x: any) => typeof x === 'number').slice().sort((a: number, b: number) => a - b)
    : []
)

/** 正确选项集合：只在判题后揭示 */
const expected = computed<Set<number>>(() => {
  const fromDetail = props.verdict?.detail?.expected
  const src = Array.isArray(fromDetail)
    ? fromDetail
    : props.verdict && Array.isArray(payload.value.answers)
      ? payload.value.answers
      : []
  return new Set(src.map((x: any) => Number(x)))
})

const expectedLabel = computed(() =>
  Array.from(expected.value)
    .sort((a, b) => a - b)
    .map((i) => letters[i] || String(i + 1))
    .join('、')
)

const lines = computed(() =>
  verdictLines(props.verdict, { exclude: ['expected', 'got'] })
)

function toggle(i: number) {
  if (props.disabled) return
  const next = current.value.includes(i)
    ? current.value.filter((x) => x !== i)
    : [...current.value, i].sort((a, b) => a - b)
  emit('update:modelValue', next)
}

function optionClass(i: number): Record<string, boolean> {
  const cls: Record<string, boolean> = { selected: current.value.includes(i) }
  if (props.verdict) {
    if (expected.value.has(i)) cls.ok = true
    else if (current.value.includes(i)) cls.bad = true
  }
  return cls
}
</script>
