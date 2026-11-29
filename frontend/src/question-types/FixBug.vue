<template>
  <div class="qt qt-fix-bug">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '错误修复题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span class="qt-badge">共 {{ bugs.length }} 处错误</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>

    <pre v-if="codeLines.length" class="qt-code"><div
      v-for="(ln, i) in codeLines"
      :key="i"
      class="qt-code-line"
      :class="{ hit: hitLines.has(i + 1) }"
    ><span class="qt-code-no">{{ i + 1 }}</span><span class="qt-code-text">{{ ln }}</span></div></pre>

    <div class="qt-bugs">
      <div v-for="(bug, bi) in bugs" :key="bugKey(bug, bi)" class="qt-bug" :class="bugClass(bug, bi)">
        <div class="qt-bug-head">
          <span class="qt-tag">{{ letters[bi] || bi + 1 }}</span>
          <span class="qt-bug-desc">{{ bug.desc || `问题 ${bi + 1}` }}</span>
        </div>
        <div class="qt-options">
          <button
            v-for="(opt, oi) in bugOptions(bug)"
            :key="oi"
            type="button"
            class="qt-option"
            :class="optionClass(bug, bi, oi)"
            :disabled="disabled"
            @click="pick(bi, oi)"
          >
            <span class="qt-tag">{{ oi + 1 }}</span>
            <span class="qt-option-text">{{ opt }}</span>
          </button>
        </div>
      </div>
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

interface BugSpec {
  id?: string
  desc?: string
  line?: number
  options?: string[]
  answer?: number
}

const letters = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h']

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const bugs = computed<BugSpec[]>(() => (Array.isArray(payload.value.bugs) ? payload.value.bugs : []))
const explain = computed<string>(() => (payload.value.explain ? String(payload.value.explain) : ''))

const codeLines = computed<string[]>(() =>
  payload.value.code ? String(payload.value.code).replace(/\r\n/g, '\n').split('\n') : []
)

/** 作答：{ picks: number[] }，按 bugs 顺序记录每处选择的修复选项序号 */
const picks = computed<number[]>(() => {
  const p = props.modelValue?.picks
  return Array.isArray(p) ? p.map((x: any) => (typeof x === 'number' ? x : -1)) : []
})

const hitLines = computed<Set<number>>(() => {
  const s = new Set<number>()
  for (const b of bugs.value) if (typeof b.line === 'number') s.add(b.line)
  return s
})

const lines = computed(() => verdictLines(props.verdict))

function bugKey(bug: BugSpec, i: number): string {
  return bug.id ?? `bug-${i}`
}

function bugOptions(bug: BugSpec): string[] {
  return Array.isArray(bug.options) ? bug.options.map((o) => String(o)) : []
}

function pick(bi: number, oi: number) {
  if (props.disabled) return
  const next = [...picks.value]
  while (next.length < bugs.value.length) next.push(-1)
  next[bi] = oi
  emit('update:modelValue', { picks: next })
}

/** 判题后从 breakdown 取该错误点的得分（100 / 50 / 0） */
function bugScore(bug: BugSpec, i: number): number | null {
  const bd = props.verdict?.breakdown
  if (!bd) return null
  const key = bug.id ?? String(i)
  const v = bd[key]
  return typeof v === 'number' ? v : null
}

function bugClass(bug: BugSpec, i: number): Record<string, boolean> {
  const s = bugScore(bug, i)
  if (s === null) return {}
  return s >= 100 ? { ok: true } : s > 0 ? { partial: true } : { bad: true }
}

function optionClass(bug: BugSpec, bi: number, oi: number): Record<string, boolean> {
  const cls: Record<string, boolean> = { selected: picks.value[bi] === oi }
  if (props.verdict) {
    if (typeof bug.answer === 'number' && bug.answer === oi) cls.ok = true
    else if (picks.value[bi] === oi) cls.bad = true
  }
  return cls
}
</script>

<style scoped>
.qt-bugs {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.qt-bug {
  border: 1px solid rgba(239, 68, 68, 0.28);
  background: rgba(239, 68, 68, 0.05);
  border-radius: 8px;
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qt-bug.ok {
  border-color: rgba(16, 185, 129, 0.4);
  background: rgba(16, 185, 129, 0.05);
}

.qt-bug.partial {
  border-color: rgba(245, 158, 11, 0.4);
  background: rgba(245, 158, 11, 0.05);
}

.qt-bug.bad {
  border-color: rgba(239, 68, 68, 0.55);
  background: rgba(239, 68, 68, 0.09);
}

.qt-bug-head {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--meta-text);
}

.qt-bug-desc {
  line-height: 1.6;
}
</style>
