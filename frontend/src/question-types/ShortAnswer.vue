<template>
  <div class="qt qt-short-answer">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '简答/论述题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span v-if="minWords" class="qt-badge">至少 {{ minWords }} 字</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div v-if="payload.background" class="qt-bg">{{ payload.background }}</div>

    <textarea
      class="qt-editor qt-sa-input"
      :value="text"
      :disabled="disabled"
      placeholder="请在此作答…"
      @input="onInput"
    />

    <div class="qt-sa-foot">
      <span class="qt-hint" :class="{ warn: minWords > 0 && charCount < minWords }">
        已写 {{ charCount }} 字{{ minWords ? ` / 至少 ${minWords} 字` : '' }}
      </span>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
      <div v-if="lines.length" class="qt-verdict-lines">
        <div v-for="(l, i) in lines" :key="i">{{ l }}</div>
      </div>
      <div v-if="reference" class="qt-explain">参考答案：{{ reference }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { RendererProps } from './types'
import { verdictHead, verdictLines, verdictState } from './shared'

const props = defineProps<RendererProps>()
const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const minWords = computed<number>(() => Number(payload.value.min_words) || 0)

/** 作答：{ text: string } */
const text = computed<string>(() =>
  typeof props.modelValue?.text === 'string' ? props.modelValue.text : ''
)

const charCount = computed(() => text.value.replace(/\s/g, '').length)

const reference = computed<string>(() =>
  props.verdict && payload.value.reference ? String(payload.value.reference) : ''
)

const lines = computed(() => verdictLines(props.verdict, { exclude: ['points'] }))

function onInput(e: Event) {
  if (props.disabled) return
  emit('update:modelValue', { text: (e.target as HTMLTextAreaElement).value })
}
</script>

<style scoped>
.qt-sa-input {
  min-height: 160px;
  font-family: inherit;
  font-size: 14px;
}

.qt-sa-foot {
  display: flex;
  justify-content: flex-end;
}

.qt-hint.warn {
  color: var(--meta-gold, #6B7280);
}
</style>
