<template>
  <div class="qt qt-judge">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '判断题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>

    <div class="qt-options qt-options-row">
      <button
        v-for="opt in judgeOptions"
        :key="String(opt.value)"
        type="button"
        class="qt-option qt-option-half"
        :class="optionClass(opt.value)"
        :disabled="disabled"
        @click="pick(opt.value)"
      >
        <span class="qt-tag">{{ opt.icon }}</span>
        <span class="qt-option-text">{{ opt.label }}</span>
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

const judgeOptions = [
  { value: true, label: '正确', icon: '√' },
  { value: false, label: '错误', icon: '×' },
]

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const explain = computed<string>(() => (payload.value.explain ? String(payload.value.explain) : ''))

/** 作答：boolean，null 表示未作答（false 是合法作答） */
const current = computed<boolean | null>(() =>
  typeof props.modelValue === 'boolean' ? props.modelValue : null
)

const expected = computed<boolean | null>(() => {
  const fromDetail = props.verdict?.detail?.expected
  if (typeof fromDetail === 'boolean') return fromDetail
  if (props.verdict && typeof payload.value.answer === 'boolean') return payload.value.answer
  return null
})

const lines = computed(() => verdictLines(props.verdict, { exclude: ['expected'] }))

function pick(v: boolean) {
  if (props.disabled) return
  emit('update:modelValue', v)
}

function optionClass(v: boolean): Record<string, boolean> {
  const cls: Record<string, boolean> = { selected: current.value === v }
  if (props.verdict) {
    if (expected.value === v) cls.ok = true
    else if (current.value === v) cls.bad = true
  }
  return cls
}
</script>

<style scoped>
.qt-option-half {
  width: auto;
  min-width: 132px;
  flex: 1;
  align-items: center;
}
</style>
