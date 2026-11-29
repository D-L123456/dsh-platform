<template>
  <div class="schema-form">
    <!-- 对象：渲染成字段组 -->
    <template v-if="effectiveType === 'object'">
      <fieldset v-if="schema.title && depth > 0" class="sf-fieldset">
        <legend>{{ schema.title }}</legend>
        <div class="sf-fields">
          <SchemaForm
            v-for="(sub, key) in properties"
            :key="key"
            :schema="sub"
            :field-key="String(key)"
            :required="isRequired(String(key))"
            :depth="depth + 1"
            :model-value="objectValue[String(key)]"
            :disabled="disabled"
            @update:model-value="(v: any) => setKey(String(key), v)"
          />
        </div>
      </fieldset>
      <div v-else class="sf-fields">
        <SchemaForm
          v-for="(sub, key) in properties"
          :key="key"
          :schema="sub"
          :field-key="String(key)"
          :required="isRequired(String(key))"
          :depth="depth + 1"
          :model-value="objectValue[String(key)]"
          :disabled="disabled"
          @update:model-value="(v: any) => setKey(String(key), v)"
        />
      </div>
    </template>

    <!-- 数组：可增删列表 -->
    <template v-else-if="effectiveType === 'array'">
      <div class="sf-field">
        <label class="sf-label">
          {{ label }}
          <span v-if="required" class="sf-req">*</span>
          <span class="sf-count">{{ arrayValue.length }} 项</span>
        </label>
        <div class="sf-array">
          <div v-for="(row, i) in arrayValue" :key="i" class="sf-array-row">
            <div class="sf-array-body">
              <!-- 基本类型：单行输入 -->
              <input
                v-if="isScalarItem"
                class="sf-input"
                :value="row"
                :disabled="disabled"
                :placeholder="itemPlaceholder"
                @input="setIndex(i, ($event.target as HTMLInputElement).value)"
              />
              <!-- 对象/数组：递归渲染 -->
              <SchemaForm
                v-else
                :schema="itemSchema"
                :depth="depth + 1"
                :model-value="row"
                :disabled="disabled"
                @update:model-value="(v: any) => setIndex(i, v)"
              />
            </div>
            <div class="sf-array-tools">
              <button type="button" class="sf-mini" :disabled="disabled || i === 0" title="上移" @click="move(i, -1)">↑</button>
              <button type="button" class="sf-mini" :disabled="disabled || i === arrayValue.length - 1" title="下移" @click="move(i, 1)">↓</button>
              <button type="button" class="sf-mini sf-danger" :disabled="disabled" title="删除" @click="removeAt(i)">✕</button>
            </div>
          </div>
          <button type="button" class="sf-add" :disabled="disabled" @click="addRow">
            + 添加{{ itemLabel }}
          </button>
        </div>
      </div>
    </template>

    <!-- 布尔 -->
    <div v-else-if="effectiveType === 'boolean'" class="sf-field sf-inline">
      <label class="sf-check">
        <input
          type="checkbox"
          :checked="Boolean(modelValue)"
          :disabled="disabled"
          @change="emitValue(($event.target as HTMLInputElement).checked)"
        />
        <span>{{ label }}</span>
      </label>
      <p v-if="schema.description" class="sf-desc">{{ schema.description }}</p>
    </div>

    <!-- 枚举 -->
    <div v-else-if="enumValues.length" class="sf-field">
      <label class="sf-label">{{ label }}<span v-if="required" class="sf-req">*</span></label>
      <select
        class="sf-input"
        :value="modelValue ?? ''"
        :disabled="disabled"
        @change="emitValue(coerce(($event.target as HTMLSelectElement).value))"
      >
        <option value="" disabled>请选择…</option>
        <option v-for="opt in enumValues" :key="String(opt)" :value="opt">{{ optLabel(opt) }}</option>
      </select>
      <p v-if="schema.description" class="sf-desc">{{ schema.description }}</p>
    </div>

    <!-- 数字 / 滑块 -->
    <div v-else-if="effectiveType === 'integer' || effectiveType === 'number'" class="sf-field">
      <label class="sf-label">
        {{ label }}<span v-if="required" class="sf-req">*</span>
        <span class="sf-range">{{ effectiveType === 'integer' ? '整数' : '数字' }}</span>
      </label>
      <div class="sf-numrow">
        <input
          type="range"
          v-if="hasRange"
          class="sf-range-input"
          :min="schema.minimum ?? 0"
          :max="schema.maximum ?? 100"
          :step="effectiveType === 'integer' ? 1 : 0.1"
          :value="Number(modelValue ?? schema.minimum ?? 0)"
          :disabled="disabled"
          @input="emitValue(Number(($event.target as HTMLInputElement).value))"
        />
        <input
          type="number"
          class="sf-input sf-num"
          :min="schema.minimum"
          :max="schema.maximum"
          :step="effectiveType === 'integer' ? 1 : 0.1"
          :value="modelValue ?? ''"
          :disabled="disabled"
          @input="emitValue(parseNum(($event.target as HTMLInputElement).value))"
        />
        <span v-if="hasRange" class="sf-hint">{{ schema.minimum ?? 0 }} – {{ schema.maximum ?? 100 }}</span>
      </div>
      <p v-if="schema.description" class="sf-desc">{{ schema.description }}</p>
    </div>

    <!-- 字符串 / 文本 / 代码 -->
    <div v-else class="sf-field">
      <label class="sf-label">
        {{ label }}<span v-if="required" class="sf-req">*</span>
        <span v-if="schema.format === 'code'" class="sf-range">{{ schema.language || 'code' }}</span>
      </label>
      <textarea
        v-if="schema.format === 'textarea' || schema.format === 'code'"
        class="sf-input sf-textarea"
        :class="{ 'sf-code': schema.format === 'code' }"
        :rows="schema.format === 'code' ? 8 : 3"
        :value="modelValue ?? ''"
        :disabled="disabled"
        :placeholder="schema.examples?.[0] ?? ''"
        @keydown.tab.prevent="insertTab"
        @input="emitValue(($event.target as HTMLTextAreaElement).value)"
      />
      <input
        v-else
        class="sf-input"
        :value="modelValue ?? ''"
        :disabled="disabled"
        :placeholder="schema.examples?.[0] ?? ''"
        @input="emitValue(($event.target as HTMLInputElement).value)"
      />
      <p v-if="schema.description" class="sf-desc">{{ schema.description }}</p>
    </div>
  </div>
</template>

<script setup lang="ts">
/**
 * JSON Schema 驱动的表单渲染器。
 *
 * 老师后台的「选题型 → 填内容」全靠它：题型插件在后端声明 `editor_schema`，
 * 本组件按 schema 自动生成表单。**新增题型无需改前端表单代码。**
 *
 * 支持：object / array / string / textarea / code / integer / number / boolean / enum
 */
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    schema: Record<string, any>
    modelValue?: any
    /** 由父级递归时传入的字段名（用于取 label） */
    fieldKey?: string
    required?: boolean
    disabled?: boolean
    depth?: number
  }>(),
  { depth: 0 }
)

const emit = defineEmits<{ (e: 'update:modelValue', v: any): void }>()

const schema = computed<Record<string, any>>(() => props.schema ?? {})
const depth = computed(() => props.depth ?? 0)

/** 无 type 但有 properties 时按 object 处理 */
const effectiveType = computed(() => {
  const t = schema.value.type
  if (!t) return schema.value.properties ? 'object' : 'string'
  return Array.isArray(t) ? t.find((x: string) => x !== 'null') ?? 'string' : t
})

const label = computed(() => schema.value.title || props.fieldKey || '')
const properties = computed<Record<string, any>>(() => schema.value.properties ?? {})
const enumValues = computed<any[]>(() => schema.value.enum ?? [])
const hasRange = computed(
  () => typeof schema.value.minimum === 'number' && typeof schema.value.maximum === 'number'
)

const objectValue = computed<Record<string, any>>(() => props.modelValue ?? {})
const arrayValue = computed<any[]>(() => (Array.isArray(props.modelValue) ? props.modelValue : []))

const itemSchema = computed<Record<string, any>>(() => schema.value.items ?? { type: 'string' })
const isScalarItem = computed(() => {
  const t = itemSchema.value.type
  return !t || t === 'string' || t === 'number' || t === 'integer' || t === 'boolean'
})
const itemLabel = computed(() => itemSchema.value.title || label.value || '一项')
const itemPlaceholder = computed(() => itemSchema.value.description || '')

function isRequired(key: string): boolean {
  return Array.isArray(schema.value.required) && schema.value.required.includes(key)
}

function optLabel(opt: any): string {
  const names = schema.value['x-enumLabels'] || schema.value.enumNames
  if (Array.isArray(names)) {
    const i = enumValues.value.indexOf(opt)
    if (i >= 0 && names[i]) return String(names[i])
  }
  return String(opt)
}

function emitValue(v: any) {
  emit('update:modelValue', v)
}

/** 字符串枚举回写成数字（例如 answer 下标），数字枚举保持数字 */
function coerce(raw: string): any {
  const hit = enumValues.value.find((o) => String(o) === raw)
  if (hit !== undefined) return hit
  if (raw !== '' && !Number.isNaN(Number(raw))) return Number(raw)
  return raw
}

function parseNum(raw: string): number | string {
  if (raw === '') return ''
  const n = Number(raw)
  return Number.isNaN(n) ? raw : n
}

function setKey(key: string, v: any) {
  emitValue({ ...objectValue.value, [key]: v })
}

function setIndex(i: number, v: any) {
  const next = [...arrayValue.value]
  next[i] = v
  emitValue(next)
}

function addRow() {
  const it = itemSchema.value
  let blank: any = ''
  if (it.type === 'object') {
    blank = {}
    for (const [k, sub] of Object.entries<Record<string, any>>(it.properties ?? {})) {
      blank[k] = defaultFor(sub)
    }
  } else if (it.type === 'array') {
    blank = []
  } else if (it.type === 'integer' || it.type === 'number') {
    blank = sub0(it)
  } else if (it.type === 'boolean') {
    blank = false
  } else if (Array.isArray(it.enum) && it.enum.length) {
    blank = it.enum[0]
  }
  emitValue([...arrayValue.value, blank])
}

function sub0(it: Record<string, any>): number {
  return typeof it.minimum === 'number' ? it.minimum : 0
}

function defaultFor(sub: Record<string, any>): any {
  if (sub.default !== undefined) return sub.default
  const t = sub.type
  if (t === 'object') {
    const o: Record<string, any> = {}
    for (const [k, s] of Object.entries<Record<string, any>>(sub.properties ?? {})) o[k] = defaultFor(s)
    return o
  }
  if (t === 'array') return []
  if (t === 'integer' || t === 'number') return sub0(sub)
  if (t === 'boolean') return false
  if (Array.isArray(sub.enum) && sub.enum.length) return sub.enum[0]
  return ''
}

function removeAt(i: number) {
  const next = [...arrayValue.value]
  next.splice(i, 1)
  emitValue(next)
}

function move(i: number, delta: number) {
  const j = i + delta
  const next = [...arrayValue.value]
  if (j < 0 || j >= next.length) return
  ;[next[i], next[j]] = [next[j], next[i]]
  emitValue(next)
}

/** 代码/文本域里 Tab 插入两个空格（不改变外部行为） */
function insertTab(e: KeyboardEvent) {
  const el = e.target as HTMLTextAreaElement
  const s = el.selectionStart ?? 0
  const en = el.selectionEnd ?? 0
  const v = el.value
  const next = v.slice(0, s) + '  ' + v.slice(en)
  emitValue(next)
  requestAnimationFrame(() => {
    el.selectionStart = el.selectionEnd = s + 2
  })
}

defineExpose({ addRow })
</script>

<style scoped>
.schema-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.sf-fields {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.sf-fieldset {
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.25));
  border-radius: 8px;
  padding: 10px 12px;
}
.sf-fieldset > legend {
  font-size: 12px;
  color: var(--meta-cyan, #111827);
  padding: 0 6px;
}
.sf-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}
.sf-field.sf-inline {
  gap: 2px;
}
.sf-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--meta-text-dim, #6B7280);
  display: flex;
  align-items: center;
  gap: 6px;
}
.sf-req {
  color: #B91C1C;
}
.sf-count,
.sf-range {
  font-size: 11px;
  opacity: 0.65;
  font-weight: 400;
}
.sf-desc {
  margin: 0;
  font-size: 11px;
  color: var(--meta-text-dim, #6B7280);
  opacity: 0.7;
}
.sf-input {
  width: 100%;
  box-sizing: border-box;
  padding: 7px 10px;
  border-radius: 6px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3));
  background: rgba(255, 255, 255, 0.9);
  color: var(--meta-text, #111827);
  font-size: 13px;
  font-family: inherit;
  outline: none;
}
.sf-input:focus {
  border-color: var(--meta-cyan, #111827);
  box-shadow: 0 0 0 2px rgba(16, 185, 129, 0.12);
}
.sf-input:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.sf-textarea {
  resize: vertical;
  line-height: 1.6;
}
.sf-code {
  font-family: 'Cascadia Code', 'Fira Code', Consolas, monospace;
  font-size: 12px;
  tab-size: 2;
}
.sf-numrow {
  display: flex;
  align-items: center;
  gap: 8px;
}
.sf-range-input {
  flex: 1;
  accent-color: var(--meta-cyan, #111827);
}
.sf-num {
  width: 88px;
  flex: none;
}
.sf-hint {
  font-size: 11px;
  color: var(--meta-text-dim, #6B7280);
  opacity: 0.6;
  white-space: nowrap;
}
.sf-check {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 13px;
  color: var(--meta-text, #111827);
  cursor: pointer;
}
.sf-check input {
  accent-color: var(--meta-cyan, #111827);
}
.sf-array {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sf-array-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  border: 1px dashed var(--meta-border, rgba(16, 185, 129, 0.25));
  border-radius: 6px;
  padding: 8px;
}
.sf-array-body {
  flex: 1;
  min-width: 0;
}
.sf-array-tools {
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.sf-mini {
  width: 22px;
  height: 20px;
  border-radius: 4px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.3));
  background: rgba(255, 255, 255, 0.9);
  color: var(--meta-text-dim, #6B7280);
  font-size: 11px;
  cursor: pointer;
  line-height: 1;
}
.sf-mini:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.sf-mini.sf-danger:hover:not(:disabled) {
  border-color: #B91C1C;
  color: #B91C1C;
}
.sf-add {
  align-self: flex-start;
  padding: 5px 12px;
  border-radius: 6px;
  border: 1px dashed var(--meta-border, rgba(16, 185, 129, 0.4));
  background: transparent;
  color: var(--meta-cyan, #111827);
  font-size: 12px;
  cursor: pointer;
}
.sf-add:hover:not(:disabled) {
  background: rgba(16, 185, 129, 0.08);
}
.sf-add:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
