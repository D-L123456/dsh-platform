<script setup lang="ts">
/**
 * 建课流程向导条。
 *
 * 只串「老师编辑的内容」四步：知识图谱 → 能力图谱 → 关卡任务 → 5C 专区。
 * 老师任何时候都知道自己在第几步、下一步该干什么。
 *
 * 第 4 步原来是「审核放行」：AI 出的题在关卡任务里已经是草稿、当场就能改，
 * 单独占一步等于让人为了放行再走一遍，已挪进关卡任务的题目列表（「待审 N 道」按钮）。
 * 第 5 步「学情看板」不是编辑内容，而是跟班级绑定的运营数据，
 * 已移到「我的班级 → 班级详情」按班查看，不再占建课流程的一步。
 */
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useSubjectPack } from '@/composables/useSubjectPack'

const props = defineProps<{
  /** 当前所在步骤 */
  current: 'graph' | 'book' | 'levels' | 'fivec' | 'stats' | 'review'
}>()

const route = useRoute()
const courseId = computed(() => String(route.params.courseId || ''))

// 完成态必须来自内容本身，不能只看"在第几步"：
// 旧实现按位置打勾，空课程走到第 4 步时前三步全显示 ✓，
// 老师会以为自己已经导完教材、配完能力、出完题。
const { manifest, load } = useSubjectPack()
onMounted(() => {
  if (!manifest.value) void load(courseId.value)
})

const doneMap = computed<Record<string, boolean>>(() => {
  const m: any = manifest.value
  const nodes: any[] = m?.knowledge?.nodes ?? []
  return {
    // 教材导入会生成带 chapter 的知识点；纯手编的能力节点没有 chapter
    book: nodes.some((n) => n.chapter !== null && n.chapter !== undefined),
    // 至少有一个一级能力（导入后自动挂接的能力也算）
    graph: nodes.some((n) => !n.parent),
    // 有关卡且至少一个任务
    levels: (m?.levels ?? []).some((lv: any) => (lv?.tasks ?? []).length > 0),
    fivec: (m?.outcomes ?? []).length > 0,
  }
})
function isDone(key: string): boolean {
  return !!doneMap.value[key]
}

const steps = computed(() => [
  // 2026-11-06 换序：知识图谱提前到第一步——先导入教材抽出知识点，
  // 能力图谱才有东西可连（能力 → 知识点的权重连线依赖已有知识点）。
  { key: 'book', label: '知识图谱', hint: '导入教材 · 抽知识点', to: `/graph/${courseId.value}/book` },
  { key: 'graph', label: '能力图谱', hint: '写能力 · 连知识点 · 配权重', to: `/studio/${courseId.value}` },
  { key: 'levels', label: '关卡任务', hint: '配目标、出题', to: `/studio/${courseId.value}/levels` },
  { key: 'fivec', label: '5C 专区', hint: '课/赛/证/研/岗', to: `/studio/${courseId.value}/5c` },
])

const currentIndex = computed(() => steps.value.findIndex((s) => s.key === props.current))
/** 只有"排在当前步骤之前 + 确实有内容"才算完成：否则空课程走到底会一路假勾 */
function stepDone(i: number): boolean {
  return i < currentIndex.value && isDone(steps.value[i]?.key)
}
</script>

<template>
  <nav class="fs-bar">
    <ol class="fs-list">
      <li
        v-for="(s, i) in steps"
        :key="s.key"
        class="fs-item"
        :class="{ on: s.key === current, done: stepDone(i), todo: !stepDone(i) && s.key !== current }"
      >
        <router-link class="fs-link" :to="s.to" :title="stepDone(i) ? s.hint + '（已完成）' : s.hint">
          <span class="fs-dot">
            <span v-if="stepDone(i)" class="fs-check">✓</span>
            <span v-else>{{ i + 1 }}</span>
          </span>
          <span class="fs-text">
            <span class="fs-label">{{ s.label }}</span>
            <span class="fs-hint">{{ s.hint }}</span>
          </span>
        </router-link>
        <span
          class="fs-line"
          :class="{ lit: stepDone(i), ghost: i === steps.length - 1 }"
        ></span>
      </li>
    </ol>

    <!-- 老师在两个域之间来回切是高频动作：建课流程条上常驻「我的班级 / 课程列表」。
         退出登录走右下角账号浮标（双角色通用），这里不重复。 -->
    <div class="fs-extra">
      <router-link class="fs-extra-link" to="/classes">我的班级</router-link>
      <span class="fs-extra-sep" />
      <router-link class="fs-extra-link" to="/teacher">课程列表</router-link>
    </div>
  </nav>
</template>

<style scoped>
/* 建课流程向导条：一条 1px 的路径 + 四个节点。
   状态只用三种视觉：已完成（实心墨绿勾）/ 当前（靛蓝实心）/ 未开始（灰描边）。 */
.fs-bar {
  background: var(--paper-50);
  border-bottom: 1px solid var(--paper-400);
  padding: 9px 20px;
  display: flex; align-items: center; gap: 14px;
}
.fs-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  align-items: center;
  flex: 1 1 auto;
  min-width: 0;
}
/* 右侧常驻入口：小、灰、不抢四步流程条的视觉重心 */
.fs-extra { display: flex; align-items: center; gap: 8px; flex: 0 0 auto; margin-left: auto; }
.fs-extra-link {
  font-size: 12.5px; color: var(--ink-500); text-decoration: none;
  padding: 4px 10px; border-radius: var(--r-sm);
  transition: background var(--dur-1) var(--ease-std), color var(--dur-1) var(--ease-std);
}
.fs-extra-link:hover { background: var(--paper-100); color: var(--ink-900); }
.fs-extra-sep { width: 1px; height: 14px; background: var(--paper-400); }
.fs-item {
  display: flex;
  align-items: center;
  min-width: 0;
  flex: 1 1 0;
}
.fs-item:last-child { flex: 0 0 auto; }
.fs-link {
  display: flex;
  align-items: center;
  justify-content: flex-start;
  gap: 9px;
  padding: 5px 10px;
  border-radius: var(--r-sm);
  text-decoration: none;
  color: var(--ink-500);
  flex: 0 0 auto;
  min-width: 0;
  transition: background var(--dur-1) var(--ease-std), color var(--dur-1) var(--ease-std);
}
.fs-link:hover { background: var(--paper-100); color: var(--ink-900); }
.fs-dot {
  width: 22px;
  height: 22px;
  flex: 0 0 22px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 11.5px;
  font-weight: 600;
  background: var(--paper-50);
  color: var(--ink-400);
  border: 1px solid var(--paper-400);
  transition: background var(--dur-1) var(--ease-std), border-color var(--dur-1) var(--ease-std);
}
.fs-text {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
  min-width: 0;
  overflow: hidden;
}
.fs-label {
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
}
.fs-hint {
  font-size: 10.5px;
  color: var(--ink-400);
  white-space: nowrap;
}

/* 当前步：靛蓝实心节点 + 淡靛蓝底 */
.fs-item.on .fs-link { background: var(--brand-soft); color: var(--ink-900); }
.fs-item.on .fs-dot {
  background: var(--brand);
  border-color: var(--brand);
  color: #fff;
}
.fs-item.on .fs-hint { color: var(--brand-deep); }

/* 已完成：墨绿勾，文字回到正文墨色 */
.fs-item.done .fs-dot {
  background: var(--seal);
  border-color: var(--seal);
  color: #fff;
}
.fs-item.done .fs-label { color: var(--ink-700); }

.fs-check { font-size: 12px; line-height: 1; }
.fs-line {
  height: 1px;
  background: var(--paper-400);
  flex: 1 1 auto;
  margin: 0 6px;
}
.fs-line.ghost { display: none; }
.fs-line.lit { background: var(--paper-500); }
</style>
