<script setup lang="ts">
/**
 * 顶部下拉抽屉（像手机通知中心）。
 *
 * 关键结构：**把手和面板是两个独立层**
 *   - 把手 fixed 在 top:0，永远可见（这是唯一能点/能拖的地方）
 *   - 面板 fixed 在 top:0 但顶部留出把手高度，收起时 translateY(-100%) 完全藏到屏幕外
 * 如果把手放在面板内部，收起时会被一起推出去 —— 这是第一版的错。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = withDefaults(defineProps<{
  peekText?: string
  maxRatio?: number
  defaultOpen?: boolean
  /** 进页面自动展开一次（像手机通知弹出），默认开 */
  autoShow?: boolean
  /** 自动展示多久后收起（毫秒） */
  autoShowMs?: number
}>(), {
  peekText: '',
  maxRatio: 0.62,
  defaultOpen: false,
  autoShow: true,
  autoShowMs: 5000,
})

const HANDLE_H = 44

const open = ref(props.defaultOpen)
const dragging = ref(false)
const dragY = ref(0)
let startY = 0
let startOpen = false
let moved = false

const maxH = computed(() =>
  `${Math.round((typeof window !== 'undefined' ? window.innerHeight : 800) * props.maxRatio)}px`)

const panelStyle = computed(() => {
  if (dragging.value) {
    if (startOpen.value) {
      // 展开态往上推：负值
      return { transform: `translateY(${Math.min(0, dragY.value)}px)` }
    }
    // 收起态往下拉：从 -100% 往 0 走
    return { transform: `translateY(calc(-100% + ${Math.max(0, dragY.value)}px))` }
  }
  return { transform: open.value ? 'translateY(0)' : 'translateY(-100%)' }
})

/** 用户动过就不再自动收起，交给他自己控制 */
const interacted = ref(false)
/** 收起时把手默认完全不显示，只有鼠标靠近顶边（或下拉）才滑出 */
const barVisible = ref(false)
let barTimer: ReturnType<typeof setTimeout> | undefined

function showBar() {
  clearTimeout(barTimer)
  barVisible.value = true
}
function hideBarSoon() {
  clearTimeout(barTimer)
  barTimer = setTimeout(() => {
    if (!open.value) barVisible.value = false
  }, 900)
}
let autoTimer: ReturnType<typeof setTimeout> | undefined

onMounted(() => {
  if (!props.autoShow || props.defaultOpen) return
  // 稍等一下再展开，避免和页面首屏渲染撞在一起
  setTimeout(() => {
    if (interacted.value) return
    open.value = true
    autoTimer = setTimeout(() => {
      if (!interacted.value) open.value = false
    }, props.autoShowMs)
  }, 260)
})

function onDown(e: PointerEvent) {
  interacted.value = true
  clearTimeout(autoTimer)
  dragging.value = true
  moved = false
  startY = e.clientY
  startOpen = open.value
  dragY.value = 0
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
}

function onMove(e: PointerEvent) {
  if (!dragging.value) return
  const dy = e.clientY - startY
  if (Math.abs(dy) > 4) moved = true
  dragY.value = dy
}

function onUp() {
  if (!dragging.value) return
  dragging.value = false
  const dy = dragY.value
  if (startOpen) {
    if (dy < -70) open.value = false
  } else {
    if (dy > 45) open.value = true
  }
  dragY.value = 0
}

/** 点击（没有实际拖动）才切换，避免拖完又触发一次 */
function onClick() {
  if (moved) return
  interacted.value = true
  clearTimeout(autoTimer)
  open.value = !open.value
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && open.value) open.value = false
}
if (typeof window !== 'undefined') window.addEventListener('keydown', onKey)
onBeforeUnmount(() => {
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKey)
})
</script>

<template>
  <!-- 遮罩：展开时点空白处收起 -->
  <transition name="ts-fade">
    <div v-if="open" class="ts-mask" @click="open = false" />
  </transition>

  <!-- 把手：独立层，永远在顶部可见 -->
  <!-- 顶部隐形感应区：完全不可见，但鼠标/手指靠近时唤醒把手 -->
  <div class="ts-hot" @mouseenter="showBar" @pointerdown="showBar" />

  <div
    class="ts-bar"
    :class="{ open, 'is-hidden': !open && !barVisible }"
    @mouseenter="showBar"
    @mouseleave="hideBarSoon"
    @pointerdown="onDown"
    @pointermove="onMove"
    @pointerup="onUp"
    @pointercancel="onUp"
    @click="onClick"
  >
    <span class="ts-grip" />
    <span class="ts-peek">{{ peekText }}</span>
    <span class="ts-arrow" :class="{ up: open }">⌄</span>
  </div>

  <!-- 面板：收起时整个藏到屏幕外 -->
  <div
    class="ts-panel"
    :class="{ dragging }"
    :style="[panelStyle, { maxHeight: `calc(${maxH} + ${HANDLE_H}px)`, paddingTop: `${HANDLE_H}px` }]"
  >
    <div class="ts-body">
      <slot />
    </div>
  </div>
</template>

<style scoped>
.ts-bar {
  position: fixed;
  top: 0; left: 0; right: 0;
  height: 40px;
  z-index: 3002;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 0 16px;
  background: var(--paper-50, #fff);
  border-bottom: 1px solid var(--paper-400, #e3e8f0);
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.05);
  cursor: grab;
  touch-action: none;
  user-select: none;
}
.ts-bar:active { cursor: grabbing; }
/* 收起且用户没靠近时，把手整体滑出屏幕，页面上不留任何痕迹 */
.ts-bar.is-hidden {
  transform: translateY(-100%);
  opacity: 0;
  pointer-events: none;
}
.ts-bar { transition: transform 0.28s cubic-bezier(0.32,0.72,0,1), opacity 0.2s ease; }

/* 感应区：贴在最顶边，高 10px，透明 */
.ts-hot {
  position: fixed;
  top: 0; left: 0; right: 0;
  height: 10px;
  z-index: 3003;
}
.ts-bar.open { border-bottom-color: transparent; }

.ts-grip {
  width: 32px; height: 4px; border-radius: var(--r-pill, 999px);
  background: var(--paper-500, #c9d2e0); flex: 0 0 auto;
}
.ts-peek {
  font-size: 12px; color: var(--ink-500, #5f6b80);
  flex: 1 1 auto;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ts-arrow {
  font-size: 13px; color: var(--ink-400, #8b96a8); line-height: 1;
  transition: transform 0.28s ease;
}
.ts-arrow.up { transform: rotate(180deg); }

.ts-panel {
  position: fixed;
  top: 0; left: 0; right: 0;
  z-index: 3001;
  background: var(--paper-50, #fff);
  border-bottom: 1px solid var(--paper-400, #e3e8f0);
  border-radius: 0 0 var(--r-md, 10px) var(--r-md, 10px);
  box-shadow: 0 8px 24px rgba(16, 24, 40, 0.10);
  transition: transform 0.34s cubic-bezier(0.32, 0.72, 0, 1);
  will-change: transform;
  display: flex;
  flex-direction: column;
  box-sizing: border-box;
}
.ts-panel.dragging { transition: none; }

.ts-body {
  flex: 1 1 auto;
  min-height: 0;
  overflow: auto;
  padding: 0 16px 16px;
}

/* 不压暗页面：这是「信息抽屉」而不是模态框。
   抽屉展开时整页变灰会让人误以为页面被禁用，这里只留一个透明的
   点击热区，用来「点空白处收起」。 */
.ts-mask {
  position: fixed; inset: 0; z-index: 3000;
  background: transparent;
}
.ts-fade-enter-active, .ts-fade-leave-active { transition: opacity 0.24s ease; }
.ts-fade-enter-from, .ts-fade-leave-to { opacity: 0; }

@media (prefers-reduced-motion: reduce) {
  .ts-panel { transition: none; }
}
</style>
