<template>
  <div class="qt qt-choice">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '单选题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>

    <div class="qt-options">
      <button
        v-for="(opt, i) in options"
        :key="i"
        type="button"
        class="qt-option"
        :class="optionClass(i)"
        :disabled="disabled"
        @click="pick(i)"
      >
        <span class="qt-tag">{{ letters[i] || i + 1 }}</span>
        <span class="qt-option-text">{{ opt }}</span>
      </button>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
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

/** 作答：选项下标，-1 表示未选择 */
const current = computed<number>(() =>
  typeof props.modelValue === 'number' ? props.modelValue : -1
)

/** 正确选项：只在判题后揭示 */
const expected = computed<number | null>(() => {
  const fromDetail = props.verdict?.detail?.expected
  if (typeof fromDetail === 'number') return fromDetail
  if (props.verdict && typeof payload.value.answer === 'number') return payload.value.answer
  return null
})

const lines = computed(() => verdictLines(props.verdict, { exclude: ['expected', 'expected_text'] }))

function pick(i: number) {
  if (props.disabled) return
  emit('update:modelValue', current.value === i ? -1 : i)
}

function optionClass(i: number): Record<string, boolean> {
  const cls: Record<string, boolean> = { selected: current.value === i }
  if (props.verdict) {
    if (expected.value === i) cls.ok = true
    else if (current.value === i) cls.bad = true
  }
  return cls
}
</script>
