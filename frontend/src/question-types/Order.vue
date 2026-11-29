<template>
  <div class="qt qt-order">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '排序题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span class="qt-badge">共 {{ items.length }} 项</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div class="qt-hint">拖拽条目，或用 ▲▼ 调整顺序。</div>

    <div class="qt-order-list">
      <div
        v-for="(text, i) in order"
        :key="text"
        class="qt-order-row"
        :class="rowClass(i)"
        :draggable="!disabled"
        @dragstart="onDragStart(i)"
        @dragover.prevent
        @drop.prevent="onDrop(i)"
        @dragend="onDragEnd"
      >
        <span class="qt-order-no">{{ i + 1 }}</span>
        <span class="qt-order-text">{{ text }}</span>
        <span class="qt-order-actions">
          <button
            type="button"
            class="qt-btn-icon"
            :disabled="disabled || i === 0"
            title="上移"
            @click="move(i, -1)"
          >
            ▲
          </button>
          <button
            type="button"
            class="qt-btn-icon"
            :disabled="disabled || i === order.length - 1"
            title="下移"
            @click="move(i, 1)"
          >
            ▼
          </button>
        </span>
      </div>
    </div>

    <div class="qt-order-foot">
      <button type="button" class="qt-btn-ghost" :disabled="disabled" @click="reshuffle">
        重新打乱
      </button>
    </div>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
      <div v-if="!verdict.correct" class="qt-verdict-lines">
        <div>正确顺序：{{ expected.join(' → ') }}</div>
      </div>
      <div v-if="lines.length" class="qt-verdict-lines">
        <div v-for="(l, i) in lines" :key="i">{{ l }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import type { RendererProps } from './types'
import { verdictHead, verdictLines, verdictState } from './shared'

const props = defineProps<RendererProps>()
const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})

/** payload.items 是正确顺序 */
const items = computed<string[]>(() =>
  Array.isArray(payload.value.items) ? payload.value.items.map((x: any) => String(x)) : []
)
const expected = computed<string[]>(() => items.value)

function norm(v: any): string {
  return String(v ?? '').trim().toLowerCase()
}

function shuffle<T>(arr: T[]): T[] {
  const out = [...arr]
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1))
    ;[out[i], out[j]] = [out[j], out[i]]
  }
  return out
}

/** 已保存的有效排序（元素与 payload.items 完全一致）才能回填 */
function restore(): string[] | null {
  const saved = props.modelValue?.order
  if (!Array.isArray(saved) || saved.length !== items.value.length) return null
  const got = saved.map((x: any) => String(x))
  const ok = items.value.every((t) => got.includes(t))
  return ok ? got : null
}

const order = ref<string[]>(restore() ?? shuffle([...items.value]))
const dragIndex = ref<number | null>(null)

const lines = computed(() => verdictLines(props.verdict))

onMounted(() => emitModel())

function emitModel() {
  emit('update:modelValue', { order: [...order.value] })
}

function move(i: number, delta: number) {
  if (props.disabled) return
  const j = i + delta
  if (j < 0 || j >= order.value.length) return
  const next = [...order.value]
  ;[next[i], next[j]] = [next[j], next[i]]
  order.value = next
  emitModel()
}

function onDragStart(i: number) {
  if (props.disabled) return
  dragIndex.value = i
}

function onDragEnd() {
  dragIndex.value = null
}

function onDrop(i: number) {
  if (props.disabled) return
  const from = dragIndex.value
  dragIndex.value = null
  if (from === null || from === i) return
  const next = [...order.value]
  const [moved] = next.splice(from, 1)
  next.splice(i, 0, moved)
  order.value = next
  emitModel()
}

function reshuffle() {
  if (props.disabled) return
  order.value = shuffle([...items.value])
  emitModel()
}

function rowClass(i: number): Record<string, boolean> {
  const cls: Record<string, boolean> = {}
  if (props.verdict) {
    cls[norm(order.value[i]) === norm(expected.value[i]) ? 'ok' : 'bad'] = true
  }
  return cls
}
</script>

<style scoped>
.qt-order-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qt-order-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid rgba(16, 185, 129, 0.22);
  border-radius: 8px;
  background: rgba(16, 185, 129, 0.04);
  cursor: grab;
  transition: all 0.15s;
}

.qt-order-row:active {
  cursor: grabbing;
}

.qt-order-row:hover {
  border-color: var(--meta-cyan, #111827);
}

.qt-order-row.ok {
  border-color: #374151;
  background: rgba(16, 185, 129, 0.1);
}

.qt-order-row.bad {
  border-color: #ef4444;
  background: rgba(239, 68, 68, 0.1);
}

.qt-order-no {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  flex-shrink: 0;
  border-radius: 50%;
  background: rgba(16, 185, 129, 0.18);
  color: var(--meta-cyan, #111827);
  font-size: 11px;
  font-weight: 700;
}

.qt-order-text {
  flex: 1;
  font-size: 13px;
  line-height: 1.6;
  word-break: break-word;
  font-family: Consolas, 'Courier New', monospace;
}

.qt-order-actions {
  display: flex;
  gap: 4px;
  flex-shrink: 0;
}

.qt-order-foot {
  display: flex;
  align-items: center;
  gap: 10px;
}
</style>
