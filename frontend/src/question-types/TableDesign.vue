<template>
  <div class="qt qt-table-design">
    <div class="qt-head">
      <span class="qt-title">{{ item.title || '表结构设计题' }}</span>
      <span v-if="item.points" class="qt-points">{{ item.points }} 分</span>
      <span v-if="tableName" class="qt-badge">表名 {{ tableName }}</span>
    </div>

    <div v-if="payload.stem" class="qt-stem">{{ payload.stem }}</div>
    <div v-if="payload.background" class="qt-bg">{{ payload.background }}</div>

    <div class="qt-td-head">
      <span class="qt-hint">字段名 / 类型 / 主键 / 非空</span>
      <span v-if="targetCount" class="qt-hint">目标字段数：{{ targetCount }}</span>
    </div>

    <div class="qt-td-rows">
      <div v-for="(col, i) in columns" :key="i" class="qt-td-row" :class="rowClass(col)">
        <input
          class="qt-input qt-td-name"
          :value="col.name"
          :disabled="disabled"
          placeholder="字段名"
          @input="update(i, 'name', $event)"
        />
        <input
          class="qt-input qt-td-type"
          :list="typeListId"
          :value="col.type"
          :disabled="disabled"
          placeholder="类型，如 VARCHAR(50)"
          @input="update(i, 'type', $event)"
        />
        <label class="qt-td-flag">
          <input
            type="checkbox"
            :checked="Boolean(col.pk)"
            :disabled="disabled"
            @change="toggle(i, 'pk', $event)"
          />
          <span>主键</span>
        </label>
        <label class="qt-td-flag">
          <input
            type="checkbox"
            :checked="col.nullable !== false"
            :disabled="disabled"
            @change="toggle(i, 'nullable', $event)"
          />
          <span>可空</span>
        </label>
        <button
          type="button"
          class="qt-btn-icon"
          :disabled="disabled || columns.length <= 1"
          title="删除该字段"
          @click="removeRow(i)"
        >
          ✕
        </button>
      </div>
    </div>

    <datalist :id="typeListId">
      <option v-for="t in commonTypes" :key="t" :value="t" />
    </datalist>

    <button type="button" class="qt-btn-ghost" :disabled="disabled" @click="addRow">+ 添加字段</button>

    <div v-if="verdict" class="qt-verdict" :class="verdictState(verdict)">
      <div class="qt-verdict-head">{{ verdictHead(verdict) }}</div>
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

interface ColumnDef {
  name: string
  type: string
  pk?: boolean
  nullable?: boolean
}

const commonTypes = [
  'INTEGER',
  'BIGINT',
  'SERIAL',
  'VARCHAR(50)',
  'VARCHAR(100)',
  'TEXT',
  'DECIMAL(12,2)',
  'BOOLEAN',
  'DATE',
  'TIMESTAMP',
]

/** datalist 需要页面内唯一 id */
const typeListId = `qt-col-types-${Math.random().toString(36).slice(2, 8)}`

const payload = computed<Record<string, any>>(() => props.item?.payload ?? {})
const tableName = computed<string>(() => (payload.value.table_name ? String(payload.value.table_name) : ''))
const targetCount = computed<number>(() =>
  Array.isArray(payload.value.expected_columns) ? payload.value.expected_columns.length : 0
)

function emptyRow(): ColumnDef {
  return { name: '', type: '', pk: false, nullable: true }
}

function restore(): ColumnDef[] | null {
  const saved = props.modelValue?.columns
  if (!Array.isArray(saved) || !saved.length) return null
  return saved.map((c: any) => ({
    name: String(c?.name ?? ''),
    type: String(c?.type ?? ''),
    pk: Boolean(c?.pk),
    nullable: c?.nullable !== false,
  }))
}

const columns = ref<ColumnDef[]>(restore() ?? [emptyRow(), emptyRow(), emptyRow()])

const lines = computed(() => verdictLines(props.verdict))

onMounted(() => emitModel())

function emitModel() {
  emit('update:modelValue', {
    columns: columns.value.map((c) => ({
      name: c.name,
      type: c.type,
      pk: Boolean(c.pk),
      nullable: c.nullable !== false,
    })),
  })
}

function update(i: number, key: 'name' | 'type', e: Event) {
  if (props.disabled) return
  const next = columns.value.map((c) => ({ ...c }))
  next[i][key] = (e.target as HTMLInputElement).value
  columns.value = next
  emitModel()
}

function toggle(i: number, key: 'pk' | 'nullable', e: Event) {
  if (props.disabled) return
  const checked = (e.target as HTMLInputElement).checked
  const next = columns.value.map((c) => ({ ...c }))
  next[i][key] = checked
  columns.value = next
  emitModel()
}

function addRow() {
  if (props.disabled) return
  columns.value = [...columns.value, emptyRow()]
  emitModel()
}

function removeRow(i: number) {
  if (props.disabled || columns.value.length <= 1) return
  columns.value = columns.value.filter((_, idx) => idx !== i)
  emitModel()
}

/** 判题后按列名从 breakdown 取分（100 / 50 / 0） */
function rowClass(col: ColumnDef): Record<string, boolean> {
  const bd = props.verdict?.breakdown
  if (!bd || !col.name) return {}
  const v = bd[col.name.trim().toLowerCase()] ?? bd[col.name.trim()] ?? bd[col.name]
  if (typeof v !== 'number') return {}
  return v >= 100 ? { ok: true } : v > 0 ? { partial: true } : { bad: true }
}
</script>

<style scoped>
.qt-td-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.qt-td-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.qt-td-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 10px;
  border: 1px solid rgba(16, 185, 129, 0.2);
  border-radius: 8px;
  background: rgba(16, 185, 129, 0.03);
}

.qt-td-row.ok {
  border-color: #374151;
  background: rgba(16, 185, 129, 0.08);
}

.qt-td-row.partial {
  border-color: var(--meta-gold, #6B7280);
  background: rgba(245, 158, 11, 0.08);
}

.qt-td-row.bad {
  border-color: #ef4444;
  background: rgba(239, 68, 68, 0.08);
}

.qt-td-name {
  flex: 1 1 30%;
  min-width: 0;
}

.qt-td-type {
  flex: 1 1 34%;
  min-width: 0;
  font-family: Consolas, 'Courier New', monospace;
}

.qt-td-flag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--meta-text-dim, #6B7280);
  white-space: nowrap;
  cursor: pointer;
}

.qt-td-flag input {
  accent-color: var(--meta-cyan, #111827);
  cursor: pointer;
}

.qt-td-flag input:disabled {
  cursor: not-allowed;
}
</style>
