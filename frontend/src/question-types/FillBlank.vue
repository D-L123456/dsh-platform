<template>
  <div class="qt qt-fill-blank">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '填空题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span class="qt-badge">共 {{ blanks.length }} 空</span>
    </div>

    <!-- stem 里带 {{1}} {{2}} 占位：把输入框嵌进题干 -->
    <div v-if="hasPlaceholders" class="qt-stem qt-fill-stem">
      <template v-for="(p, i) in parts" :key="i">
        <span v-if="p.type === 'text'">{{ p.text }}</span>
        <input
          v-else
          class="qt-input blank"
          :class="blankClass(p.index)"
          :value="valueAt(p.index)"
          :disabled="disabled"
          :placeholder="`空${p.index + 1}`"
          @input="onInput(p.index, $event)"
        />
      </template>
    </div>

    <!-- stem 无占位：题干 + 依次排列的输入框 -->
    <template v-else>
      <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
      <div class="qt-blanks-row">
        <label v-for="(b, i) in blanks" :key="i" class="qt-blank-cell">
          <span class="qt-hint">空{{ i + 1 }}</span>
          <input
            class="qt-input blank"
            :class="blankClass(i)"
            :value="valueAt(i)"
            :disabled="disabled"
            :placeholder="`第 ${i + 1} 空`"
            @input="onInput(i, $event)"
          />
        </label>
      </div>
    </template>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
      <div v-if="missedHints.length" class="qt-verdict-lines">
        <div v-for="(h, i) in missedHints" :key="i">{{ h }}</div>
      </div>
      <div v-if="explain" class="qt-explain">解析：{{ explain }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { RendererProps } from './types'
import { verdictBooleanHits, verdictHead, verdictState } from './shared'

const props = defineProps<RendererProps>()
const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

interface BlankSpec {
  accept?: string[]
  regex?: string
  case_sensitive?: boolean
}
interface StemPart {
  type: 'text' | 'blank'
  text: string
  index: number
}

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const blanks = computed<BlankSpec[]>(() => (Array.isArray(payload.value.blanks) ? payload.value.blanks : []))
const explain = computed<string>(() => (payload.value.explain ? String(payload.value.explain) : ''))

/** 把 stem 按 {{n}} 切成文本 / 填空片段 */
const parts = computed<StemPart[]>(() => {
  const stem = payload.value.stem === undefined || payload.value.stem === null ? '' : String(payload.value.stem)
  const out: StemPart[] = []
  const re = /\{\{\s*(\d+)\s*\}\}/g
  let last = 0
  let auto = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(stem)) !== null) {
    if (m.index > last) out.push({ type: 'text', text: stem.slice(last, m.index), index: -1 })
    const n = Number(m[1]) - 1
    const index = Number.isInteger(n) && n >= 0 && n < blanks.value.length ? n : auto
    auto = index + 1
    out.push({ type: 'blank', text: '', index })
    last = m.index + m[0].length
  }
  if (last < stem.length) out.push({ type: 'text', text: stem.slice(last), index: -1 })
  if (!out.length && stem) out.push({ type: 'text', text: stem, index: -1 })
  return out
})

const hasPlaceholders = computed(() => parts.value.some((p) => p.type === 'blank'))

/** 作答：按空顺序的字符串数组 */
const values = computed<string[]>(() =>
  Array.isArray(props.modelValue)
    ? props.modelValue.map((v: any) => (v === null || v === undefined ? '' : String(v)))
    : []
)

const hits = computed<boolean[] | null>(() => verdictBooleanHits(props.verdict, 'hits'))

function valueAt(i: number): string {
  return values.value[i] ?? ''
}

function onInput(i: number, e: Event) {
  if (props.disabled) return
  const next = [...values.value]
  while (next.length < blanks.value.length) next.push('')
  next[i] = (e.target as HTMLInputElement).value
  emit('update:modelValue', next)
}

function blankClass(i: number): Record<string, boolean> {
  const h = hits.value
  if (!h || h[i] === undefined) return {}
  return h[i] ? { ok: true } : { bad: true }
}

/** 判题后给出正确答案提示 */
const missedHints = computed<string[]>(() => {
  const h = hits.value
  if (!h) return []
  const out: string[] = []
  h.forEach((ok, i) => {
    if (ok) return
    const accept = blanks.value[i]?.accept
    if (Array.isArray(accept) && accept.length) out.push(`空${i + 1} 可接受：${accept.join(' / ')}`)
  })
  return out
})
</script>

<style scoped>
.qt-fill-stem {
  line-height: 2.4;
}

.qt-blanks-row {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.qt-blank-cell {
  display: flex;
  align-items: center;
  gap: 6px;
}
</style>
