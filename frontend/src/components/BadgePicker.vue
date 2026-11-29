<template>
  <div class="bp">
    <button type="button" class="bp-trigger" :title="label" @click="open">
      <img v-if="preview" :src="preview" class="bp-thumb" alt="" />
      <span v-else class="bp-thumb bp-thumb-empty">＋</span>
      <span class="bp-text">{{ label }}</span>
      <span class="bp-arrow">▾</span>
    </button>

    <Teleport to="body">
      <div v-if="visible" class="bp-mask" @click.self="close">
        <div class="bp-modal">
          <div class="bp-head">
            <b>选择关卡徽章</b>
            <span class="bp-credit">图形来自 Bootstrap Icons · MIT</span>
            <button type="button" class="bp-x" @click="close">✕</button>
          </div>

          <div class="bp-bar">
            <input v-model="keyword" class="bp-search" placeholder="搜索，如「黄金」「星章」" />
            <div class="bp-tabs">
              <button type="button" :class="{ on: !palette }" @click="palette = ''">全部</button>
              <button
                v-for="p in BADGE_PALETTES"
                :key="p"
                type="button"
                :class="{ on: palette === p }"
                @click="palette = p"
              >{{ p }}</button>
            </div>
          </div>

          <div class="bp-grid">
            <button
              v-for="b in filtered"
              :key="b.id"
              type="button"
              class="bp-item"
              :class="{ on: b.id === modelValue }"
              :title="b.name"
              @click="pick(b.id)"
            >
              <img :src="b.src" :alt="b.name" />
              <span class="bp-item-name">{{ b.name }}</span>
            </button>
            <div v-if="!filtered.length" class="bp-none">没有匹配的徽章</div>
          </div>

          <div class="bp-foot">
            <input
              v-model="custom"
              class="bp-url"
              placeholder="或填自定义图片地址 https://…"
              @keydown.enter.prevent="applyCustom"
            />
            <button type="button" class="bp-btn" @click="applyCustom">使用</button>
            <button type="button" class="bp-btn ghost" @click="clear">清除</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<script setup lang="ts">
/**
 * 关卡徽章选择器。
 *
 * 原来这里只有一个裸 URL 输入框，老师基本都留空；
 * 现在从一个随应用打包的图库里点选，值存成 `builtin:gold-star` 这类稳定 id，
 * 同时也保留自定义图片地址的入口。
 */
import { computed, ref } from 'vue'
import { BADGE_LIBRARY, BADGE_PALETTES, getBadgeUrl, isLibraryBadge } from '@/data/badgeLibrary'

const props = defineProps<{ modelValue?: string | null }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

const visible = ref(false)
const keyword = ref('')
const palette = ref('')
const custom = ref('')

const preview = computed(() => getBadgeUrl(props.modelValue))
const label = computed(() => {
  const v = (props.modelValue ?? '').trim()
  if (!v) return '未选择'
  if (isLibraryBadge(v)) return BADGE_LIBRARY.find((b) => b.id === v)?.name ?? '内置徽章'
  return '自定义图片'
})

const filtered = computed(() => {
  const q = keyword.value.trim()
  return BADGE_LIBRARY.filter((b) => {
    if (palette.value && b.palette !== palette.value) return false
    if (q && !b.name.includes(q)) return false
    return true
  })
})

function open() {
  custom.value = props.modelValue && !isLibraryBadge(props.modelValue) ? props.modelValue : ''
  keyword.value = ''
  palette.value = ''
  visible.value = true
}
function close() { visible.value = false }

function pick(id: string) {
  emit('update:modelValue', id)
  close()
}
function applyCustom() {
  const v = custom.value.trim()
  if (!v) return
  emit('update:modelValue', v)
  close()
}
function clear() {
  emit('update:modelValue', '')
  close()
}
</script>

<style scoped>
.bp { display: block; }
.bp-trigger {
  display: flex; align-items: center; gap: 8px; width: 100%;
  padding: 5px 10px 5px 5px; border-radius: 10px; cursor: pointer;
  border: 1px solid var(--meta-border, rgba(14, 116, 144, 0.18));
  background: #fff; color: var(--meta-text, #0f172a); font-size: 13px;
  transition: border-color 0.16s ease, box-shadow 0.16s ease;
}
.bp-trigger:hover { border-color: var(--meta-cyan, #0e7490); box-shadow: 0 0 0 3px rgba(var(--meta-cyan-rgb, 14, 116, 144), 0.1); }
.bp-thumb { width: 30px; height: 30px; border-radius: 50%; object-fit: contain; flex: 0 0 auto; background: rgba(var(--meta-cyan-rgb, 14, 116, 144), 0.05); }
.bp-thumb-empty { display: flex; align-items: center; justify-content: center; color: var(--meta-cyan, #0e7490); font-size: 15px; border: 1px dashed rgba(var(--meta-cyan-rgb, 14, 116, 144), 0.3); }
.bp-text { flex: 1; text-align: left; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.bp-arrow { color: var(--meta-text-dim, #5b7183); font-size: 11px; }

.bp-mask { position: fixed; inset: 0; z-index: 3000; display: flex; align-items: center; justify-content: center; background: rgba(15, 23, 42, 0.35); backdrop-filter: blur(2px); }
.bp-modal {
  width: min(720px, 92vw); max-height: 84vh; display: flex; flex-direction: column;
  background: #fff; border-radius: 16px; overflow: hidden;
  box-shadow: 0 24px 60px rgba(15, 23, 42, 0.28);
  font-family: 'Inter', 'Noto Sans SC', 'PingFang SC', sans-serif;
}
.bp-head { display: flex; align-items: center; justify-content: space-between; padding: 14px 18px; border-bottom: 1px solid #eef2f6; }
.bp-head b { font-size: 14px; color: #0f172a; letter-spacing: 1px; }
.bp-credit { margin-left: auto; margin-right: 12px; font-size: 11px; color: #94a3b8; }
.bp-x { border: 0; background: transparent; cursor: pointer; font-size: 14px; color: #64748b; }
.bp-bar { display: flex; align-items: center; gap: 10px; padding: 12px 18px 8px; flex-wrap: wrap; }
.bp-search { flex: 1 1 180px; min-width: 140px; padding: 7px 11px; border-radius: 9px; border: 1px solid #dfe7ef; font-size: 13px; outline: none; }
.bp-search:focus { border-color: #0e7490; }
.bp-tabs { display: flex; gap: 6px; flex-wrap: wrap; }
.bp-tabs button {
  padding: 5px 11px; border-radius: 999px; cursor: pointer; font-size: 12px;
  border: 1px solid #e2e8f0; background: #fff; color: #475569;
}
.bp-tabs button.on { background: rgba(14, 116, 144, 0.1); border-color: #0e7490; color: #0e7490; font-weight: 600; }
.bp-grid { display: grid; grid-template-columns: repeat(6, 1fr); gap: 10px; padding: 8px 18px 14px; overflow: auto; }
.bp-item {
  display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 8px 4px;
  border-radius: 12px; border: 1px solid transparent; background: transparent; cursor: pointer;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.bp-item:hover { background: rgba(14, 116, 144, 0.06); }
.bp-item.on { border-color: #0e7490; background: rgba(14, 116, 144, 0.08); }
.bp-item img { width: 52px; height: 52px; }
.bp-item-name { font-size: 11px; color: #64748b; }
.bp-item.on .bp-item-name { color: #0e7490; font-weight: 600; }
.bp-none { grid-column: 1 / -1; text-align: center; color: #94a3b8; font-size: 13px; padding: 24px 0; }
.bp-foot { display: flex; gap: 8px; padding: 12px 18px; border-top: 1px solid #eef2f6; background: #fbfdfe; }
.bp-url { flex: 1; padding: 7px 11px; border-radius: 9px; border: 1px solid #dfe7ef; font-size: 13px; outline: none; }
.bp-url:focus { border-color: #0e7490; }
.bp-btn { padding: 7px 16px; border-radius: 9px; border: 1px solid #0e7490; background: #0e7490; color: #fff; font-size: 13px; cursor: pointer; }
.bp-btn.ghost { background: #fff; color: #475569; border-color: #dfe7ef; }
</style>
