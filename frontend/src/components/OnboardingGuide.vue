<script setup lang="ts">
/**
 * 首次使用向导 · 聚光灯式逐块导览
 * --------------------------------------------------------------------------
 * 不是固定说明卡，而是把**当前页面上真实的那一块**圈亮、旁边配一句说明，
 * 一步一块：闯关进度 → 排名 → 能力雷达 → 5C，老师端则是顶栏 → 课程列表 → 建课流程。
 *
 * 设计取舍：
 * - 高亮框用 box-shadow 的"挖洞"实现，不改动页面 DOM，也不给页面加 class。
 * - 点击暗处 = 跳过；跳过 / 走完写 localStorage，只自动出现一次，按角色各一份。
 * - 右下留一个低调的「?」可重新打开；答题页 /play 不自动弹，避免打断做题。
 * - 步骤按路由分组，每步给多个候选选择器，页面结构变了就自动跳过找不到的块，
 *   全部找不到时降级为居中概览气泡，不会对着空气圈一个框。
 * - 文案讲通用流程，不写死任何一门课。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ArrowLeft, ArrowRight, HelpCircle, X } from 'lucide-vue-next'
import { useUserStore } from '@/stores/user'

type Step = {
  /** 候选锚点：取第一个真实存在的元素 */
  selectors: string[]
  /** 量测用的标记，也便于探针核对每步圈的是哪块 */
  key: string
  title: string
  desc: string
}

type Hole = { left: number; top: number; width: number; height: number }

const route = useRoute()
const userStore = useUserStore()
const role = computed<'teacher' | 'student'>(() =>
  userStore.role === 'teacher' ? 'teacher' : 'student'
)
/** 当前所在区块：同一角色在不同区域看到的内容完全不同，引导也分开记 */
const section = computed(() => {
  const p = route.path
  if (role.value === 'teacher') {
    if (/^\/classes\/\d+/.test(p)) return 'class-detail'
    if (/^\/classes(\/|$)/.test(p)) return 'classes'
    if (/^\/studio\//.test(p)) return 'studio'
    if (/^\/teacher(\/|$)/.test(p)) return 'teacher'
    return 'other'
  }
  if (/^\/capability(\/|$)/.test(p)) return 'capability'
  if (/^\/courses(\/|$)/.test(p)) return 'courses'
  return 'other'
})
const storageKey = computed(() => `dsh_guide_v2_${role.value}_${section.value}`)

const TEACHER_HOME: Step[] = [
  {
    key: 'th-brand', selectors: ['.th-brand'],
    title: '这里是建课工作台',
    desc: '这一块显示你名下有几门课。所有课程都走同一套四步流程，内容全由课程包决定。',
  },
  {
    key: 'th-ops', selectors: ['.th-ops'],
    title: '搜索与新建课程',
    desc: '这里可以按名称找课，或新建一门课。新课程用空白模板：五个 5C 分类 + 三个通用能力维度，其余由你按流程填。',
  },
  {
    key: 'th-nav', selectors: ['.th-nav'],
    title: '我的班级',
    desc: '教学运营从这里进：按课程建班、管成员、按班调整内容。学情看板也在班级里按班查看 —— 建课流程只负责编辑课程包。',
  },
  {
    key: 'th-rows', selectors: ['.rows-head', '.rows'],
    title: '每门课的概览',
    desc: '关卡数、任务数、学生数一眼可见，用来判断哪门课还缺内容、哪门课可以先放一放。',
  },
  {
    key: 'th-row', selectors: ['.rows .row'],
    title: '点进一门课',
    desc: '点这一行或右侧「进入工作台」，就进入这门课的建课流程；顶部流程条随时能带你去其它步骤。',
  },
]

const TEACHER_STUDIO: Step[] = [
  {
    key: 'fs-current', selectors: ['.fs-item.on .fs-link', '.fs-bar'],
    title: '你现在在这一步',
    desc: '整条是四步建课流程：知识图谱 → 能力图谱 → 关卡任务 → 5C 专区，任意一步都能点回去改。学情看板不在这里，去「我的班级」按班查看。',
  },
  {
    key: 'studio-side', selectors: ['.lv-side', '.st-side', '.fc-side', '.db-side', 'aside'],
    title: '左边：这一页要配什么',
    desc: '关卡介绍、任务清单、目标与匹配度都放在左栏，改完记得保存。',
  },
  {
    key: 'studio-main', selectors: ['.lv-main', '.st-body', '.fc-body', '.db-body', 'main'],
    title: '右边：学生真正会看到什么',
    desc: '这里编辑的题目预览与学生端答题区是同一套渲染，所见即所得。',
  },
]

const TEACHER_CLASSES: Step[] = [
  {
    key: 'cl-brand', selectors: ['.cl-brand'],
    title: '我的班级',
    desc: '教学运营都在这一块：按课程建班、管成员、按班调整内容。学情看板跟着班级走，不再塞进建课流程。',
  },
  {
    key: 'cl-ops', selectors: ['.cl-ops'],
    title: '新建班级',
    desc: '选一门课 + 起个班名，系统生成 6 位班级码；一个班上一门课，学生凭码加入会自动选上这门课。',
  },
  {
    key: 'cl-grid', selectors: ['.cl-grid', '.cl-empty'],
    title: '一个班一张卡',
    desc: '卡上是所属课程、人数和班级码。点进去就是这个班的学情、内容投放和成员管理。',
  },
]

const TEACHER_CLASS_DETAIL: Step[] = [
  {
    key: 'cd-head', selectors: ['.cd-brand', '.cd-head'],
    title: '班级头',
    desc: '课程、人数、班级码都在这一行；点班级码可以直接复制发给学生。',
  },
  {
    key: 'cd-tabs', selectors: ['.cd-tabs'],
    title: '三块：学情 / 内容 / 成员',
    desc: '学情默认只看本班、可切整门课；「动态调整内容」决定这个班上哪些、什么时候上、上到什么难度。',
  },
  {
    key: 'cd-body',
    // 只圈当前页签里的第一块内容，别圈整整一片 —— 圈满屏等于没圈
    selectors: ['.cd-stats .db-card', '.cd-content .cd-card', '.cd-members .cd-table', '.cd-empty', '.cd-bind'],
    title: '当前页签的主体',
    desc: '学情按班聚合；内容投放只保存本班的差异，题目本身仍在「建课工作台 → 关卡任务」里改。',
  },
]

const STUDENT_CAPABILITY: Step[] = [
  {
    key: 'cap-stair', selectors: ['.cap-stair-card'],
    title: '闯关进度',
    desc: '每根柱子是一关，当前关高亮、通关的显示徽章。点任意柱子可以直接进闯关。',
  },
  {
    key: 'cap-rank', selectors: ['.cap-rank-card'],
    title: '班级 / 全站排名',
    desc: '两个页签切换，名次按总分排，用来看看自己离前面还有多远。',
  },
  {
    key: 'cap-graph', selectors: ['.cap-col-graph'],
    title: '能力雷达与维度达成',
    desc: '雷达看整体形状，下面每一行是单个能力维度的得分；分数来自你在各关的作答。',
  },
  {
    key: 'cap-5c', selectors: ['.cap-col-5c'],
    title: '5C 育人',
    desc: '课程、竞赛、证书、科研、岗位五类目标的达成度。点卡片能看门槛和还差哪些条件。',
  },
]

const STUDENT_COURSES: Step[] = [
  {
    key: 'cp-brand', selectors: ['.cp-brand', '.cp-head'],
    title: '课程中心',
    desc: '第一次来先在这里选一门课，选了之后学习进度才会被记录。',
  },
  {
    key: 'cp-rows', selectors: ['.rows-mine', '.rows-pick', '.cp-block'],
    title: '挑一门课',
    desc: '每行列出关卡 / 任务 / 题目数量，点「继续学习」或课程名就进入这门课。',
  },
  {
    key: 'cp-prog', selectors: ['.row-prog', '.row-act'],
    title: '进度与入口',
    desc: '进度条按已完成任务计算；右侧按钮可以继续学习或退课。',
  },
]

const FALLBACK: Step[] = [
  {
    key: 'overview-main', selectors: ['main', '.cap-body', '.pack-play'],
    title: '这是当前页面的主体区',
    desc: '这一页只做流程里的一步：按顶部流程条切换，随时可以回到其它步骤。',
  },
  {
    key: 'overview-head', selectors: ['header', '.holo-bar', '.fs-bar'],
    title: '页头是导航',
    desc: '返回、阶段切换和本页操作都在这一带；右下角的「?」可以随时重新打开这份引导。',
  },
]

const steps = computed<Step[]>(() => {
  const path = route.path
  if (role.value === 'teacher') {
    if (/^\/classes\/\d+/.test(path)) return TEACHER_CLASS_DETAIL
    if (/^\/classes(\/|$)/.test(path)) return TEACHER_CLASSES
    if (/^\/teacher(\/|$)/.test(path)) return TEACHER_HOME
    if (/^\/studio\//.test(path)) return TEACHER_STUDIO
    return FALLBACK
  }
  if (/^\/capability(\/|$)/.test(path)) return STUDENT_CAPABILITY
  if (/^\/courses(\/|$)/.test(path)) return STUDENT_COURSES
  return FALLBACK
})

/** 自动弹出只在落地页；答题页不打扰 */
const isEntryRoute = computed(() =>
  /^\/(teacher|studio|capability|courses|classes)(\/|$)/.test(route.path)
)
const isLoginRoute = computed(() => route.path === '/' || route.path === '/teacher/login')
const canAutoShow = computed(() => userStore.isLoggedIn && isEntryRoute.value)
const canHelp = computed(() => userStore.isLoggedIn && !isLoginRoute.value)

const open = ref(false)
const step = ref(0)
const seen = ref(false)
const autoShownKey = ref('')
const hole = ref<Hole | null>(null)
const viewport = ref({ w: 1440, h: 900 })
/** 全息屏四周的深空边框：高亮框和气泡都不能画到它上面 */
const inset = ref({ l: 0, t: 0, r: 0, b: 0 })
function readInset() {
  if (document.body.dataset.theme !== 'cosmos') {
    inset.value = { l: 0, t: 0, r: 0, b: 0 }
    return
  }
  const c = getComputedStyle(document.body, '::after')
  const n = (v: string) => parseFloat(v) || 0
  inset.value = {
    l: n(c.borderLeftWidth), t: n(c.borderTopWidth),
    r: n(c.borderRightWidth), b: n(c.borderBottomWidth),
  }
}

const currentStep = computed<Step | null>(() => steps.value[step.value] || null)
/** 实际命中的选择器：供量测/排错，确认圈的不是相邻元素 */
const activeSelector = ref('')

/**
 * 页面主体常是异步渲染（能力页要等 progress / outcomes 回来才有 .cap-body）。
 * 向导挂载时锚点可能还不存在，只量一次就会退化成"对着空气"的居中气泡。
 * 用 MutationObserver 在 DOM 长出来后重算，rAF 节流避免高频触发。
 */
let mo: MutationObserver | null = null
let raf = 0
function scheduleMeasure() {
  if (!open.value || raf) return
  raf = requestAnimationFrame(() => {
    raf = 0
    measure()
  })
}
function watchDom(on: boolean) {
  if (on && !mo) {
    mo = new MutationObserver(() => scheduleMeasure())
    mo.observe(document.body, { childList: true, subtree: true })
  } else if (!on && mo) {
    mo.disconnect()
    mo = null
  }
}

/**
 * 开机动画 `#app { animation: holoIn .9s ... }` 带 transform，
 * 动画期间 getBoundingClientRect() 是缩放后的中间值；动画结束 DOM 不变，
 * MutationObserver 不会补量，圈框就会永久偏在旧位置（教师首页最明显）。
 * 开窗/切步后短时间每帧重算，等布局稳定再停下。
 */
let settleRaf = 0
let settleUntil = 0
function settleLoop() {
  settleRaf = 0
  if (!open.value) return
  measure()
  if (performance.now() < settleUntil) settleRaf = requestAnimationFrame(settleLoop)
}
function startSettle(ms = 1400) {
  if (settleRaf) cancelAnimationFrame(settleRaf)
  settleUntil = performance.now() + ms
  settleRaf = requestAnimationFrame(settleLoop)
}

function findTarget(): HTMLElement | null {
  const s = currentStep.value
  if (!s) return null
  for (const sel of s.selectors) {
    const el = document.querySelector(sel) as HTMLElement | null
    if (!el) continue
    const r = el.getBoundingClientRect()
    if (r.width > 8 && r.height > 8) {
      activeSelector.value = sel
      return el
    }
  }
  activeSelector.value = ''
  return null
}

/** 高亮框：目标 rect 外扩 6px，并限制在视口内 */
function measure() {
  viewport.value = { w: innerWidth, h: innerHeight }
  readInset()
  if (!open.value) return
  const el = findTarget()
  if (!el) {
    hole.value = null
    return
  }
  const r = el.getBoundingClientRect()
  const pad = 6
  const ins = inset.value
  // 夹进全息屏可见区：目标本身是 100vw 的顶栏时，圈框不能压到深空边框上
  // 只夹到屏边本身（不多留 6px），否则贴顶的标题会被框切掉上沿
  const minL = ins.l, minT = ins.t
  const maxR = innerWidth - ins.r, maxB = innerHeight - ins.b
  const left = Math.max(minL, Math.min(maxR - 24, r.left - pad))
  const top = Math.max(minT, Math.min(maxB - 24, r.top - pad))
  const right = Math.min(maxR, Math.max(left + 24, r.right + pad))
  const bottom = Math.min(maxB, Math.max(top + 24, r.bottom + pad))
  hole.value = {
    left: Math.round(left), top: Math.round(top),
    width: Math.max(24, Math.round(right - left)),
    height: Math.max(24, Math.round(bottom - top)),
  }
}

/** 气泡：优先放高亮块下方，放不下就上方；找不到锚点时居中 */
const tipStyle = computed(() => {
  if (!hole.value) {
    return { left: '50%', top: '50%', transform: 'translate(-50%, -50%)' }
  }
  const W = 336, H = 208, GAP = 16
  const h = hole.value
  const vw = viewport.value.w, vh = viewport.value.h
  const ins = inset.value
  const clampTop = (t: number) => Math.max(ins.t + 12, Math.min(vh - ins.b - H - 12, t))
  const clampLeft = (l: number) => Math.max(ins.l + 12, Math.min(vw - ins.r - W - 12, l))
  // 高亮块几乎占满屏高（如右栏 5C 整栏）时，气泡塞进圈内会压住卡头文字：
  // 优先挪到左右相邻列的暗区，左右都放不下才退回圈内底部。
  if (h.height > vh * 0.62) {
    const spaceLeft = h.left
    const spaceRight = vw - (h.left + h.width)
    if (spaceLeft >= W + GAP * 2) {
      return { left: `${Math.round(clampLeft(h.left - W - GAP))}px`, top: `${Math.round(clampTop(h.top + 20))}px` }
    }
    if (spaceRight >= W + GAP * 2) {
      return { left: `${Math.round(clampLeft(h.left + h.width + GAP))}px`, top: `${Math.round(clampTop(h.top + 20))}px` }
    }
    return {
      left: `${Math.round(clampLeft(h.left + (h.width - W) / 2))}px`,
      top: `${Math.round(clampTop(h.top + h.height - H - 20))}px`,
    }
  }
  let top = h.top + h.height + GAP
  if (top + H > vh - 12) top = h.top - H - GAP
  if (top < 12) top = clampTop(h.top + 20)
  return {
    left: `${Math.round(clampLeft(h.left + h.width / 2 - W / 2))}px`,
    top: `${Math.round(clampTop(top))}px`,
  }
})

function readSeen() {
  try {
    seen.value = localStorage.getItem(storageKey.value) === 'done'
  } catch {
    seen.value = false
  }
}
function maybeAutoShow() {
  if (section.value === 'other') return
  if (autoShownKey.value === storageKey.value || seen.value || !canAutoShow.value) return
  autoShownKey.value = storageKey.value
  step.value = 0
  open.value = true
  sync()
}
function reopen() {
  step.value = 0
  open.value = true
  sync()
}
function finish() {
  try {
    localStorage.setItem(storageKey.value, 'done')
  } catch {
    /* 隐私模式：本次会话不再弹即可 */
  }
  seen.value = true
  open.value = false
  hole.value = null
}
function next() {
  if (step.value < steps.value.length - 1) {
    step.value += 1
    sync()
    return
  }
  finish()
}
function prev() {
  if (step.value > 0) {
    step.value -= 1
    sync()
  }
}
/** 切步 / 开窗时：先把目标滚进视口，再量一次 */
function sync() {
  nextTick(() => {
    const el = findTarget()
    if (el) {
      const r = el.getBoundingClientRect()
      if (r.top < 0 || r.bottom > innerHeight) {
        el.scrollIntoView({ block: 'center', inline: 'nearest' })
      }
    }
    measure()
    startSettle()
  })
}

function onViewportChange() {
  if (open.value) measure()
}
onMounted(() => {
  readSeen()
  maybeAutoShow()
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)
  window.addEventListener('dsh:show-guide', reopen)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
  window.removeEventListener('dsh:show-guide', reopen)
  watchDom(false)
  if (raf) cancelAnimationFrame(raf)
  if (settleRaf) cancelAnimationFrame(settleRaf)
})
watch(open, (v) => {
  watchDom(v)
  if (v) startSettle()
})
watch([role, canAutoShow, seen], () => {
  if (role.value) readSeen()
  maybeAutoShow()
})
const lastSection = ref(section.value)
watch(() => route.path, () => {
  // 只有跨区块才需要收起重判；同一区块内换班（/classes/27 → /classes/28）不要打断导览
  if (section.value === lastSection.value) return
  lastSection.value = section.value
  if (open.value) {
    open.value = false
    hole.value = null
  }
  // 首个路由落定也会触发一次：这里必须清掉"已尝试过"的标记，否则刚弹就被自己关掉
  autoShownKey.value = ''
  readSeen()
  maybeAutoShow()
})
</script>

<template>
  <button
    v-if="canHelp && !open"
    class="og-help"
    type="button"
    title="重新查看使用引导"
    aria-label="重新查看使用引导"
    :data-section="section"
    @click="reopen"
  >
    <HelpCircle :size="16" :stroke-width="2" />
  </button>

  <transition name="og-fade">
    <div v-if="open" class="og" role="region" aria-label="首次使用引导">
      <!-- 点暗处即跳过，不会把人困在导览里 -->
      <div class="og-scrim" @click="finish()" />

      <!-- 挖洞：box-shadow 把四周压暗，只有这一块留亮 -->
      <div
        v-if="hole"
        class="og-hole"
        :data-target="currentStep?.key || 'overview'"
        :data-selector="activeSelector"
        :style="{
          left: hole.left + 'px', top: hole.top + 'px',
          width: hole.width + 'px', height: hole.height + 'px',
        }"
      />

      <section class="og-tip" :style="tipStyle">
        <header class="og-head">
          <span class="og-badge">{{ role === 'teacher' ? '教师端' : '学生端' }} · 页面导览</span>
          <button class="og-x" type="button" title="关闭引导" aria-label="关闭引导" @click="finish()">
            <X :size="15" />
          </button>
        </header>
        <div class="og-body">
          <div class="og-dots" :aria-label="`第 ${step + 1} / ${steps.length} 步`">
            <i v-for="i in steps.length" :key="i" :class="{ on: i - 1 === step }" />
          </div>
          <h2 class="og-title">{{ currentStep?.title || '欢迎使用' }}</h2>
          <p class="og-desc">{{ currentStep?.desc || '点「下一步」逐块认识这个页面。' }}</p>
        </div>
        <footer class="og-foot">
          <button class="og-skip" type="button" @click="finish()">跳过引导</button>
          <div class="og-nav">
            <button v-if="step > 0" class="og-back" type="button" @click="prev">
              <ArrowLeft :size="14" /> 上一步
            </button>
            <button class="og-next" type="button" @click="next">
              {{ step === steps.length - 1 ? '开始使用' : '下一步' }}
              <ArrowRight :size="14" />
            </button>
          </div>
        </footer>
      </section>
    </div>
  </transition>
</template>

<style scoped>
.og { position: fixed; inset: 0; z-index: 9994; pointer-events: none; }
.og-scrim {
  position: absolute; inset: 0; pointer-events: auto; cursor: pointer;
  /* 没找到锚点时，整屏压暗做居中概览 */
  background: transparent;
}
.og:not(:has(.og-hole)) .og-scrim { background: rgba(5, 9, 18, 0.58); }

.og-hole {
  position: absolute; z-index: 1; pointer-events: none;
  border: 2px solid var(--brand, #0891b2);
  border-radius: 12px;
  box-shadow:
    0 0 0 5px rgba(8, 145, 178, 0.22),
    0 0 0 9999px rgba(5, 9, 18, 0.58);
  animation: ogPulse 2.2s ease-in-out infinite;
  /* 不做位置过渡：开窗第一帧会从 (0,0) 飞过去，反而看不出在圈哪一块 */
}
@keyframes ogPulse {
  0%, 100% { box-shadow: 0 0 0 5px rgba(8, 145, 178, 0.22), 0 0 0 9999px rgba(5, 9, 18, 0.58); }
  50% { box-shadow: 0 0 0 9px rgba(8, 145, 178, 0.32), 0 0 0 9999px rgba(5, 9, 18, 0.58); }
}

.og-tip {
  position: absolute; z-index: 2; pointer-events: auto;
  width: 336px; max-width: calc(100vw - 24px);
  background: var(--paper-50, #fff);
  border: 1px solid var(--paper-400, #cfe3ee);
  border-radius: var(--r-md, 14px);
  box-shadow: 0 18px 48px rgba(5, 9, 18, 0.28), 0 0 32px rgba(8, 145, 178, 0.16);
  overflow: hidden;
  font-family: var(--font-sans, inherit);
}
.og-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 14px;
  background: linear-gradient(90deg, rgba(8, 145, 178, 0.14), rgba(8, 145, 178, 0.03));
  border-bottom: 1px solid var(--paper-400, #cfe3ee);
}
.og-badge { font-size: 11px; font-weight: 700; letter-spacing: 0.5px; color: var(--brand-deep, #0e7490); }
.og-x {
  display: grid; place-items: center; width: 24px; height: 24px;
  border: 0; background: transparent; border-radius: 6px; cursor: pointer;
  color: var(--ink-500, #47607a);
}
.og-x:hover { background: var(--brand-soft, rgba(8, 145, 178, 0.08)); }
.og-body { padding: 14px 16px 6px; }
.og-dots { display: flex; gap: 5px; margin-bottom: 11px; }
.og-dots i { width: 16px; height: 3px; border-radius: 3px; background: var(--paper-400, #cfe3ee); }
.og-dots i.on { background: var(--brand, #0891b2); }
.og-title { margin: 0 0 7px; font-size: 17px; font-weight: 700; line-height: 1.35; color: var(--ink-900, #0f172a); }
.og-desc { margin: 0 0 10px; font-size: 12.5px; line-height: 1.7; color: var(--ink-500, #47607a); }
.og-foot {
  display: flex; align-items: center; justify-content: space-between;
  gap: 8px; padding: 11px 16px 14px;
}
.og-skip {
  border: 0; background: transparent; cursor: pointer; font: inherit;
  font-size: 11.5px; color: var(--ink-400, #6b879c);
  text-decoration: underline; text-underline-offset: 3px;
}
.og-nav { display: flex; gap: 7px; }
.og-back, .og-next {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 7px 13px; border-radius: 8px; cursor: pointer;
  font: inherit; font-size: 12px; font-weight: 600;
}
.og-back { border: 1px solid var(--paper-400, #cfe3ee); background: var(--paper-50, #fff); color: var(--ink-500, #47607a); }
.og-next {
  border: 1px solid var(--brand, #0891b2); background: var(--brand, #0891b2); color: #fff;
  box-shadow: 0 3px 10px rgba(8, 145, 178, 0.24);
}
.og-next:hover { background: var(--brand-deep, #0e7490); }

.og-help {
  position: fixed; right: 20px; bottom: 72px; z-index: 9996;
  width: 30px; height: 30px; display: grid; place-items: center;
  border-radius: 50%; cursor: pointer;
  border: 1px solid var(--paper-400, #cfe3ee);
  background: var(--paper-50, #fff);
  color: var(--brand-deep, #0e7490);
  box-shadow: 0 2px 10px rgba(15, 23, 42, 0.12);
  opacity: 0.62; transition: opacity 0.2s, transform 0.2s;
}
.og-help:hover, .og-help:focus-visible { opacity: 1; transform: scale(1.08); }

.og-fade-enter-active, .og-fade-leave-active { transition: opacity 0.2s ease; }
.og-fade-enter-from, .og-fade-leave-to { opacity: 0; }
@media (prefers-reduced-motion: reduce) {
  .og-hole { animation: none; transition: none; }
  .og-tip { transition: none; }
  .og-fade-enter-active, .og-fade-leave-active { transition: none; }
}
</style>
