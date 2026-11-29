<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
/**
 * 学情数据看板。
 *
 * 数据全部来自 `/admin/{cid}/stats/overview` 一次聚合，前端只负责画：
 * 能力雷达 / 任务进度 / 5C 达标 / 题目质量 / 排行。
 * 布局对齐老师习惯：一眼看到"整体水平 → 卡在哪 → 谁需要帮"。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Award, BookOpen, Briefcase, Circle, FlaskConical, Trophy } from 'lucide-vue-next'
import { useRoute, useRouter } from 'vue-router'
import api from '@/api/http'
import { agentOutcomeResearch, agentOutcomeSuggest } from '@/api/admin'
import FlowSteps from '@/components/studio/FlowSteps.vue'

const route = useRoute()
const router = useRouter()
const props = defineProps<{
  /** 嵌入「班级详情」时由父组件传课程 / 班级；独立打开时从路由取 */
  courseId?: string
  classId?: number
  /** 嵌入态：隐藏自己的页头、流程条与编辑动作 */
  embedded?: boolean
}>()
const courseId = computed(() => props.courseId || String(route.params.courseId || ''))
/** 默认按班看；可切到整门课汇总 */
const scope = ref<'class' | 'course'>(props.classId ? 'class' : 'course')
const activeClassId = computed(() => scope.value === 'class' ? props.classId : undefined)
function setScope(next: 'class' | 'course') {
  if (scope.value === next) return
  scope.value = next
  load()
}

const loading = ref(true)
const error = ref('')
const data = ref<any>(null)
const activeStudent = ref<number | null>(null)
const analyzing = ref(false)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const { data: d } = await api.get(`/admin/${courseId.value}/stats/overview`, {
      params: activeClassId.value ? { class_id: activeClassId.value } : {},
    })
    data.value = d
    // 默认看第一名；全班都还没学时榜单为空，退回名单第一个人，别让选择器空白
    const first = d?.ranking?.[0]?.user_id ?? d?.students?.[0]?.user_id
    if (first) activeStudent.value = first
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

/** 生成过程中累计秒数：调用实测要 40~140s，没有计时用户会以为卡死 */
const elapsed = ref(0)

/** 切到另一个班级时重新按新班过滤 */
watch(() => props.classId, (v) => {
  scope.value = v ? 'class' : 'course'
  load()
})

/** 让 LLM 依据课程图谱与任务自动分析 5C 目标 */
async function analyzeOutcomes() {
  if (!confirm('AI 会联网探查岗位/竞赛/证书/科研目标，并覆盖现有 5C。\n\n联网探查实测要 2~4 分钟，期间请勿关闭页面。继续？')) return
  analyzing.value = true
  elapsed.value = 0
  const timer = window.setInterval(() => { elapsed.value += 1 }, 1000)
  try {
    let r: any
    let fallbackNote = ''
    try {
      // 优先联网探查：条目会带真实来源链接
      r = await agentOutcomeResearch(courseId.value, 3, true)
    } catch (e: any) {
      const st = e?.response?.status
      if (st === 503) {
        // 没配搜索 key（或模型不可用）时降级为模型知识生成
        r = await agentOutcomeSuggest(courseId.value, 3, true)
        fallbackNote = '联网不可用，已用模型知识生成。'
      } else if (st === 401 || st === 403) {
        throw new Error('没有这门课的编辑权限，或登录已过期，请重新登录')
      } else {
        throw e
      }
    }
    const n = r?.written ?? r?.found ?? 0
    await load()
    alert(fallbackNote + (n ? `已生成 ${n} 条 5C 目标` : '分析完成，但没有写入新目标（可能已有配置）'))
  } catch (e: any) {
    alert(describeAgentError(e))
  } finally {
    window.clearInterval(timer)
    analyzing.value = false
  }
}

/** 把 axios 的超时 / 断网错误翻译成人话，别再一律提示「请确认后端 LLM 可用」 */
function describeAgentError(e: any): string {
  const detail = e?.response?.data?.detail
  if (detail) return detail
  if (e?.message && !e?.response && !e?.code) return e.message
  const code = e?.code || ''
  if (code === 'ECONNABORTED' || code === 'ETIMEDOUT') {
    return '生成超时（联网分析实测要 2~4 分钟）。可以再点一次，或先确认后端 LLM 服务是否正常。'
  }
  if (code === 'ERR_NETWORK') return '连不上后端服务，请确认后端已启动（默认 8000 端口）。'
  return e?.message || '生成失败，请查看后端日志'
}

// ---------------- 雷达图（内联 SVG，五维） ----------------
const R = 60
const CX = 130
const CY = 92

/** 维度数量：一门课有几个一级节点就几边形（>=3 才有雷达的意义） */
const dimCount = computed(() => Math.max(3, (data.value?.ability || []).length))

function pointsOf(values: number[]): string {
  const n = values.length || 1
  return values
    .map((v, i) => {
      const ang = (Math.PI * 2 * i) / n - Math.PI / 2
      const r = (Math.max(0, Math.min(100, v)) / 100) * R
      return `${CX + Math.cos(ang) * r},${CY + Math.sin(ang) * r}`
    })
    .join(' ')
}

function gridRings(): string[] {
  const n = dimCount.value
  return [0.25, 0.5, 0.75, 1].map((k) =>
    Array.from({ length: n }, (_, i) => {
      const ang = (Math.PI * 2 * i) / n - Math.PI / 2
      return `${CX + Math.cos(ang) * R * k},${CY + Math.sin(ang) * R * k}`
    }).join(' ')
  )
}

function axisLines() {
  const n = dimCount.value
  return Array.from({ length: n }, (_, i) => {
    const ang = (Math.PI * 2 * i) / n - Math.PI / 2
    const a = (data.value?.ability || [])[i]
    return {
      x: CX + Math.cos(ang) * R, y: CY + Math.sin(ang) * R,
      unassessed: a ? !a.assessed : false,
    }
  })
}
/** 全班该维度是否有人测过 —— 没人测过就不画多边形，避免"空心=0分"的误读 */
const hasAnyAssessed = computed(() =>
  (data.value?.ability || []).some((a: any) => !!a.assessed)
)

function labelPos(i: number) {
  const n = dimCount.value
  const ang = (Math.PI * 2 * i) / n - Math.PI / 2
  return { x: CX + Math.cos(ang) * (R + 14), y: CY + Math.sin(ang) * (R + 14) }
}

/** 维度名太长会互相压住，截到 4 字，完整名放 title */
function shortLabel(name: string) {
  const t = String(name || '')
  return t.length > 6 ? t.slice(0, 6) + '…' : t
}

/** 按角度决定文字锚点：右边左对齐、左边右对齐、上下居中 */
function labelAnchor(i: number) {
  const n = dimCount.value
  const cos = Math.cos((Math.PI * 2 * i) / n - Math.PI / 2)
  if (cos > 0.35) return 'start'
  if (cos < -0.35) return 'end'
  return 'middle'
}

const courseRadar = computed<string[]>(() =>
  (data.value?.ability || []).map((a: any) => a.short || a.name)
)
const courseValues = computed<number[]>(() => (data.value?.ability || []).map((a: any) => a.avg || 0))
const maxVal = computed(() => Math.max(100, ...courseValues.value) || 100)

/** 全班名单（后端 students 覆盖所有人；老响应没有该字段时退回榜单前 12） */
const roster = computed<any[]>(() =>
  data.value?.students?.length ? data.value.students : (data.value?.ranking || [])
)
const studentRow = computed(() =>
  roster.value.find((r: any) => r.user_id === activeStudent.value) || null
)
/** 个人 vs 班级：逐项差值，用来判断"这个人强在哪、弱在哪" */
const studentVsClass = computed(() =>
  (data.value?.ability || []).map((a: any) => {
    const mine = studentRow.value?.ability?.[a.id] ?? 0
    const cls = typeof a.avg === 'number' ? a.avg : 0
    return {
      id: a.id,
      name: a.short || a.name,
      mine,
      cls,
      diff: mine - cls,
    }
  })
)

const studentValues = computed<number[]>(() =>
  (data.value?.ability || []).map((a: any) => studentRow.value?.ability?.[a.id] ?? 0)
)

// ---------------- 5C 分组 ----------------
const CAT_LABEL: Record<string, string> = {
  course: '课程目标', competition: '竞赛', certificate: '证书', research: '科研', position: '岗位',
}
/** 5C 分类图标：与能力页共用一套 lucide 线性图标，不再用 emoji（跨平台渲染不一致） */
const CAT_ICON: Record<string, any> = {
  course: BookOpen, competition: Trophy, certificate: Award, research: FlaskConical, position: Briefcase,
}
/** 达标率分档：高=绿 / 中=琥珀 / 低=灰蓝（低值多时不至于满屏告警色） */
function rateLevel(rate: number) {
  if (rate >= 60) return 'hi'
  if (rate >= 30) return 'mid'
  return 'low'
}
const outcomeGroups = computed(() => {
  const list = data.value?.outcomes || []
  const map: Record<string, any[]> = {}
  for (const o of list) (map[o.category || 'course'] ||= []).push(o)
  return Object.entries(map).map(([id, items]) => ({ id, label: CAT_LABEL[id] || id, items }))
})
/** 排行榜 5C 过滤器：只看赛/证/研/岗 */
const outcomeGroupsShown = computed(() => outcomeGroups.value.filter((g) => g.id !== 'course'))

/**
 * 每类默认只列 2 条，点「展开」看全部。
 * 原来 11 条竞赛一次性铺开，把整张卡拉得极高，同一行的「个人掌握」「贡献排行」
 * 跟着被撑开，下半截全是空白。
 */
const PREVIEW_N = 2
const expandedCats = ref<Record<string, boolean>>({})
function shownItems(g: { id: string; items: any[] }) {
  return expandedCats.value[g.id] ? g.items : g.items.slice(0, PREVIEW_N)
}
function toggleCatDetail(id: string) {
  expandedCats.value = { ...expandedCats.value, [id]: !expandedCats.value[id] }
}

onMounted(load)
</script>

<template>
  <div class="db-page theme-book">
    <header v-if="!embedded" class="db-head">
      <div class="db-title">
        <button class="db-back" type="button" @click="router.push(`/studio/${courseId}/levels`)">←</button>
        <div>
          <div class="db-course">{{ data?.course || '学情看板' }}</div>
          <div class="db-sub">
            共 <FxNumber :value="Number(data?.students_total ?? 0)" /> 名学生 · <FxNumber :value="Number(data?.tasks_total ?? 0)" /> 个任务
          </div>
        </div>
      </div>
      <div class="db-ops">
        <button class="db-btn" type="button" :disabled="analyzing" @click="analyzeOutcomes">
          {{ analyzing ? `AI 分析中… ${elapsed}s` : 'AI 分析 5C' }}
        </button>
        <button class="db-btn" type="button" @click="load">刷新</button>
        <router-link class="db-btn db-btn-link" :to="`/studio/${courseId}/levels`">回到编辑</router-link>
      </div>
    </header>

    <FlowSteps v-if="!embedded" current="stats" />

    <div v-if="embedded" class="db-scope">
      <span class="db-scope-label">学情范围</span>
      <button type="button" :class="{ on: scope === 'class' }" :disabled="!classId" @click="setScope('class')">本班</button>
      <button type="button" :class="{ on: scope === 'course' }" @click="setScope('course')">全课汇总</button>
      <button class="db-scope-refresh" type="button" @click="load">刷新</button>
      <span class="db-scope-hint">
        {{ scope === 'class' ? `只统计「${data?.class_name || '本班'}」成员` : '统计这门课全部学生' }}
      </span>
    </div>

    <div v-if="loading" class="db-state">正在汇总数据…</div>
    <div v-else-if="error" class="db-state db-err">{{ error }}</div>

    <main v-else class="db-grid">
      <!-- ① 课程能力 -->
      <section class="db-card">
        <h3 class="db-card-title">班级能力分析</h3>
        <div class="db-radar">
          <svg :viewBox="`0 0 ${CX * 2} ${CY * 2}`" class="db-svg">
            <polygon v-for="(p, i) in gridRings()" :key="'g' + i" :points="p" class="db-grid-line" />
            <line
              v-for="(p, i) in axisLines()" :key="'a' + i"
              :x1="CX" :y1="CY" :x2="p.x" :y2="p.y" class="db-axis"
              :class="{ unassessed: p.unassessed }"
            />
            <polygon v-if="hasAnyAssessed" :points="pointsOf(courseValues)" class="db-shape" />
            <text
              v-for="(lbl, i) in courseRadar" :key="'t' + i"
              :x="labelPos(i).x" :y="labelPos(i).y" class="db-label" :text-anchor="labelAnchor(i)"
            ><title>{{ lbl }}</title>{{ shortLabel(lbl) }}</text>
          </svg>
        </div>
        <ul class="db-legend">
          <li v-for="(a, ai) in data.ability" :key="a.id" class="fx-rise" :style="{ '--fx-i': ai }">
            <span class="db-legend-name" :title="a.name">{{ a.short || a.name }}</span>
            <span class="db-legend-bar">
              <i
                class="fx-bar" :class="{ unassessed: !a.assessed }"
                :style="{ width: (a.assessed ? a.avg : 0) + '%' }"
              ></i>
            </span>
            <b v-if="a.assessed"><FxNumber :value="Number(a.avg)" /></b>
            <b v-else class="db-unassessed">—</b>
          </li>
        </ul>
      </section>

      <!-- ② 闯关进度 -->
      <section class="db-card db-card-wide">
        <h3 class="db-card-title">
          闯关进度
          <span class="db-card-hint">完成人数 / 选课人数</span>
        </h3>
        <div class="db-progress">
          <div v-for="(t, ti) in data.tasks" :key="t.id" class="db-prog-row fx-rise" :style="{ '--fx-i': ti }">
            <span class="db-prog-id">{{ t.id }}</span>
            <span class="db-prog-name" :title="t.name">{{ t.name }}</span>
            <span class="db-prog-bar">
              <i class="fx-bar" :class="rateLevel(t.rate)" :style="{ width: (t.rate > 0 ? Math.max(2, t.rate) : 0) + '%' }"></i>
            </span>
            <span class="db-prog-val" :class="rateLevel(t.rate)">{{ t.done }}/{{ t.total }}</span>
          </div>
        </div>
      </section>

      <!-- ③ 5C 达标 -->
      <section class="db-card">
        <h3 class="db-card-title">5C 达标率</h3>
        <div v-for="(g, gi) in outcomeGroupsShown" :key="g.id" class="db-out-group fx-rise" :style="{ '--fx-i': gi }">
          <div class="db-out-cat">
            <span class="db-out-icon">
              <component :is="CAT_ICON[g.id] || Circle" :size="13" :stroke-width="2" />
            </span>
            <span>{{ g.label }}</span>
            <span class="db-out-avg"><FxNumber :value="Math.round(g.items.reduce((n, o) => n + o.rate, 0) / g.items.length)" suffix="%" /></span>
          </div>
          <div v-for="(o, oi) in shownItems(g)" :key="o.id" class="db-out-row fx-rise" :style="{ '--fx-i': oi }" :title="`${o.title} · ${o.hit}/${o.total} 人达标`">
            <span class="db-out-name">{{ o.title }}</span>
            <span class="db-out-bar">
              <i class="fx-bar" :class="rateLevel(o.rate)" :style="{ width: Math.max(2, o.rate) + '%' }"></i>
            </span>
            <span class="db-out-rate" :class="rateLevel(o.rate)"><FxNumber :value="Number(o.rate)" suffix="%" /></span>
          </div>
          <button
            v-if="g.items.length > PREVIEW_N"
            class="db-out-more"
            type="button"
            @click="toggleCatDetail(g.id)"
          >{{ expandedCats[g.id] ? '收起 ▴' : `展开全部 ${g.items.length} 项 ▾` }}</button>
        </div>
        <p v-if="!outcomeGroupsShown.length" class="db-empty">
          还没有 5C 目标 —— 点右上角「AI 分析 5C」让模型依据图谱自动生成
        </p>
      </section>

      <!-- ④ 个人掌握 -->
      <section class="db-card">
        <h3 class="db-card-title">
          个人掌握情况
          <select v-model.number="activeStudent" class="db-select">
            <option v-for="r in roster" :key="r.user_id" :value="r.user_id">{{ r.name }}</option>
          </select>
        </h3>
        <div class="db-radar">
          <svg :viewBox="`0 0 ${CX * 2} ${CY * 2}`" class="db-svg">
            <polygon v-for="(p, i) in gridRings()" :key="'sg' + i" :points="p" class="db-grid-line" />
            <line
              v-for="(p, i) in axisLines()" :key="'sa' + i"
              :x1="CX" :y1="CY" :x2="p.x" :y2="p.y" class="db-axis"
            />
            <polygon :points="pointsOf(studentValues)" class="db-shape db-shape-student" />
            <text
              v-for="(lbl, i) in courseRadar" :key="'st' + i"
              :x="labelPos(i).x" :y="labelPos(i).y" class="db-label" :text-anchor="labelAnchor(i)"
            ><title>{{ lbl }}</title>{{ shortLabel(lbl) }}</text>
          </svg>

          <!-- 逐项对比：比上面那个雷达更能说明"强在哪弱在哪" -->
          <div v-if="studentRow" class="db-vs">
            <div v-for="v in studentVsClass" :key="v.id" class="db-vs-row">
              <span class="db-vs-name">{{ v.name }}</span>
              <span class="db-vs-mine">{{ v.mine }}</span>
              <span class="db-vs-cls">班级 {{ v.cls }}</span>
              <span
                class="db-vs-diff"
                :class="v.diff >= 0 ? 'up' : 'down'"
              >{{ v.diff >= 0 ? '+' : '' }}{{ v.diff }}</span>
            </div>
          </div>
          <p class="db-empty" v-if="!studentRow">该学生暂无作答记录</p>
        </div>
        <p v-if="studentRow" class="db-student-meta">
          {{ studentRow.name }} · 完成 <FxNumber :value="Number(studentRow.done)" /> 个任务 · 总分 <FxNumber :value="Number(studentRow.score)" />
        </p>
      </section>

      <!-- ⑥ 排行 -->
      <section class="db-card">
        <h3 class="db-card-title">贡献排行</h3>
        <ol class="db-rank">
          <li v-for="(r, i) in data.ranking" :key="r.user_id" class="fx-rise" :class="{ top: Number(i) < 3 }" :style="{ '--fx-i': i }">
            <span class="db-rank-no">{{ Number(i) + 1 }}</span>
            <span class="db-rank-name">{{ r.name }}</span>
            <span class="db-rank-done">{{ r.done }} 任务</span>
            <b class="db-rank-score"><FxNumber :value="Number(r.score)" /></b>
          </li>
          <li v-if="!data.ranking.length" class="db-empty">还没有学习记录</li>
        </ol>
      </section>
      <!-- ⑤ 题目质量 -->
      <section class="db-card db-card-full">
        <h3 class="db-card-title">
          题目质量
          <span class="db-card-hint">按正确率从低到高（共 <FxNumber :value="Number(data.items_total)" /> 题有作答）</span>
        </h3>
        <div class="db-items">
          <div v-for="(it, ii) in data.items.slice(0, 12)" :key="it.id" class="db-item-row fx-rise" :style="{ '--fx-i': ii }" :title="`${it.task || ''} · ${it.id}`">
            <span class="db-item-id">{{ it.stem || it.id }}</span>
            <span class="db-item-bar">
              <i class="fx-bar" :class="rateLevel(it.correct_rate)" :style="{ width: it.correct_rate + '%' }"></i>
            </span>
            <span class="db-item-rate"><FxNumber :value="Number(it.correct_rate)" suffix="%" /></span>
            <span class="db-item-n">作答 {{ it.answered }}</span>
          </div>
          <p v-if="!data.items.length" class="db-empty">还没有作答记录</p>
        </div>
      </section>

    </main>
  </div>
</template>

<style scoped>
/* P0-7：scoped 蓝青变量 → 全局 token 别名（视觉规范 §2.9.1）
   sx 主题没有 --paper-accent，必须给兜底色；否则 var(--brand) 在渐变里
   整体失效，进度条只剩灰色轨道（数字和条同时对不上）。 */
.db-page {
  --ink: var(--ink-900); --line: var(--paper-400);
  --brand: var(--paper-accent, #0c8599);
  min-height: 100vh; display: flex; flex-direction: column;
  background: var(--paper-200); color: var(--ink); font-size: 13px;
  font-family: var(--font-sans);
}
.db-head {
  display: flex; align-items: center; justify-content: space-between;
  min-height: 56px; padding: 0 var(--sp-6);
  background: var(--paper-50); border-bottom: 1px solid var(--line);
}
.db-title { display: flex; align-items: center; gap: 10px; }
.db-back {
  border: 1px solid var(--line); background: var(--paper-50); width: 30px; height: 30px;
  border-radius: var(--r-sm); cursor: pointer; font-size: 15px; color: var(--ink-500);
}
.db-course { font-size: 17px; font-weight: 700; }
.db-sub { font-size: 12px; color: var(--ink-400); margin-top: 2px; }
.db-ops { display: flex; gap: 8px; }
.db-btn {
  border: 1px solid var(--line); background: var(--paper-100); color: var(--ink);
  padding: 7px 14px; border-radius: var(--r-sm); cursor: pointer; font-size: 13px;
  text-decoration: none;
}
/* 「AI 分析 5C」是本页唯一主行动钮（靛蓝实底），其余工具按钮保持 secondary */
.db-page .db-ops .db-btn:first-child {
  background: var(--brand) !important;
  border-color: var(--brand) !important;
  color: #fff !important;
  font-weight: 600;
}
.db-page .db-ops .db-btn:first-child:hover:not(:disabled) {
  background: var(--brand-deep) !important;
  border-color: var(--brand-deep) !important;
  transform: none;
}
.db-page .db-ops .db-btn:first-child:active:not(:disabled) {
  box-shadow: inset 0 1px 2px rgba(var(--brand-rgb), 0.35) !important;
}
.db-page .db-ops .db-btn:first-child:disabled {
  background: var(--paper-300) !important;
  border-color: var(--paper-400) !important;
  color: var(--ink-400) !important;
}

.db-state { padding: 40px; text-align: center; color: var(--ink-500); }
.db-err { color: var(--danger); }

.db-grid {
  flex: 1; overflow: auto; padding: 14px;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  align-content: start;
  /* 同一排卡片必须等高（align-items: stretch 默认值）。
     宁可让「闯关进度 / 个人掌握」把行距摊开，也不要在卡片下方留一块死白。 */
  align-items: stretch;
}
.db-card {
  background: var(--paper-50); border: 1px solid var(--line); border-radius: var(--r-md);
  padding: 12px 14px 16px; min-width: 0;
  display: flex; flex-direction: column;
}
/* 卡片内列表撑开，避免内容少时下半截空着 */
.db-card > .db-progress,
.db-card > .db-items,
.db-card > .db-rank,
.db-card > .db-out-group:last-of-type { flex: 1; }
.db-card-full { grid-column: 1 / -1; }
.db-card-wide { grid-column: span 2; }
/* 卡片标题：只靠字号和字重立层级。
   原来左侧有一道 3px 品牌色竖条，六张卡就是六道竖条，
   一屏的彩色面积全被它占掉，反而看不出哪里是重点。 */
.db-card-title {
  font-size: var(--fs-h2); font-weight: 600; margin: 0 0 12px;
  display: flex; align-items: center; gap: 8px; color: var(--ink-900);
  letter-spacing: -0.005em;
}
.db-card-hint { font-size: 11px; color: var(--ink-500); font-weight: 400; margin-left: auto; }

/* KPI 类数字统一 numeral 衬线 tabular（视觉规范 §2.9.4） */
.db-out-avg, .db-prog-val, .db-rank-score, .db-vs-mine, .db-item-rate,
.db-legend b {
  font-family: var(--font-serif);
  font-variant-numeric: tabular-nums;
}

/* 雷达 */
.db-radar { display: flex; justify-content: center; flex-direction: column; }
/* 与同排卡片等高后，多出来的高度优先喂给雷达（它是这张卡的视觉主角），
   而不是摊成行距——否则雷达和下面 5 行之间会裂开一大块死白。
   但要封顶：万一旁边 5C 展开成一千多像素高，雷达不能被拉到半空中。 */
.db-card:has(.db-vs) .db-radar { flex: 1 1 auto; max-height: 400px; display: flex; align-items: center; justify-content: center; }
.db-card:has(.db-vs) .db-svg { max-width: 320px; }
.db-svg { width: 100%; max-width: 260px; height: auto; }
/* 双色语义：班级 = brand（赭），学生 = seal（朱）；网格线压到 0.08 墨色（视觉规范 §2.9.5） */
.db-grid-line { fill: none; stroke: rgba(var(--ink-rgb), 0.08); stroke-width: 1; }
.db-axis { stroke: rgba(var(--ink-rgb), 0.08); stroke-width: 1; }
.db-axis.unassessed { stroke: var(--paper-400); stroke-dasharray: 3 4; }
.db-unassessed { color: var(--ink-400) !important; font-weight: 400 !important; }
.db-legend-bar i.unassessed { background: transparent !important; }
.db-shape { fill: rgba(var(--brand-rgb), 0.16); stroke: var(--brand); stroke-width: 1.6; }
.db-shape-student { fill: rgba(var(--seal-rgb), 0.16); stroke: var(--seal); }
.db-label { font-size: 9px; fill: var(--ink-500); }

.db-legend { list-style: none; margin: 8px 0 0; padding: 0; }
.db-legend li {
  display: flex; align-items: center; gap: 8px; font-size: 11.5px; margin-bottom: 5px;
}
.db-legend-name { width: 96px; color: var(--ink-500); flex: 0 0 96px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.db-legend-bar {
  flex: 1; height: 6px; background: var(--paper-300); border-radius: var(--r-pill); overflow: hidden;
}
.db-legend-bar i {
  display: block; height: 100%; border-radius: var(--r-pill);
  background: linear-gradient(90deg, var(--paper-500), var(--brand));
}
/* 能力雷达图例也走同一套语义阈值色：不依赖 --brand 在 scoped 层能否解析 */
.db-legend-bar i.hi { background: linear-gradient(90deg, rgba(var(--ok-rgb), 0.5), var(--ok)) !important; }
.db-legend-bar i.mid { background: linear-gradient(90deg, rgba(var(--warn-rgb), 0.5), var(--warn)) !important; }
.db-legend-bar i.low { background: linear-gradient(90deg, rgba(var(--danger-rgb), 0.5), var(--danger)) !important; }
.db-legend b { width: 34px; flex: 0 0 34px; text-align: right; color: var(--brand); font-size: 11.5px; }

/* 进度 */
.db-progress { display: flex; flex-direction: column; gap: 6px; justify-content: space-between; }
.db-prog-row { display: flex; align-items: center; gap: 8px; font-size: 11.5px; }
.db-prog-id { width: 34px; color: var(--brand); flex: 0 0 34px; }
.db-prog-name {
  width: 132px; flex: 0 0 132px; color: var(--ink-700);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.db-prog-bar { flex: 1; height: 8px; background: var(--paper-300); border-radius: var(--r-pill); overflow: hidden; }
.db-prog-bar i {
  display: block; height: 100%; border-radius: var(--r-pill);
  background: linear-gradient(90deg, var(--paper-500), var(--brand));
}
/* 阈值色即语义色：≥60 ok / 30-60 warn / <30 danger（视觉规范 §2.9.6，与 5C 达标区同一套 rateLevel） */
.db-prog-bar i.low { background: linear-gradient(90deg, rgba(var(--danger-rgb), 0.5), var(--danger)) !important; }
.db-prog-bar i.hi { background: linear-gradient(90deg, rgba(var(--ok-rgb), 0.5), var(--ok)) !important; }
.db-prog-bar i.mid { background: linear-gradient(90deg, rgba(var(--warn-rgb), 0.5), var(--warn)) !important; }
.db-prog-val { width: 62px; text-align: right; color: var(--ink-500); flex: 0 0 62px; }
/* 数值文字随档位着色：仅 hi/mid，low 保持中性（低值多时不至于满屏告警色） */
.db-page .db-prog-val.hi { color: var(--ok) !important; }
.db-page .db-prog-val.mid { color: var(--warn) !important; }

/* 5C */
.db-out-group { margin-bottom: 12px; }
.db-out-cat {
  display: flex; align-items: center; gap: 6px;
  font-size: 11.5px; font-weight: 600; color: var(--ink-700);
  padding-bottom: 5px; margin-bottom: 7px;
  border-bottom: 1px dashed var(--paper-400);
}
.db-out-icon { font-size: 12px; line-height: 1; }
.db-out-avg {
  margin-left: auto; font-weight: 600; font-size: 11px;
  color: var(--brand); background: rgba(var(--brand-rgb), 0.1);
  padding: 1px 7px; border-radius: var(--r-seal);
}
.db-out-row {
  display: grid; grid-template-columns: 116px 1fr 38px;
  align-items: center; gap: 8px;
  font-size: 11.5px; margin-bottom: 6px;
}
.db-out-name {
  color: var(--ink-700); line-height: 1.35;
  /* 单行省略：奖项名动辄 20 字，折两行会把整卡撑高一截；全名靠 title 悬停看 */
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.db-out-bar { height: 6px; background: var(--paper-300); border-radius: var(--r-pill); overflow: hidden; }
/* 展开/收起：贴着分类底部的小按钮，不抢进度条的信息量 */
.db-out-more {
  margin: 2px 0 0; padding: 2px 0;
  border: none; background: transparent;
  font-size: 11px; color: var(--brand); font-family: inherit; cursor: pointer;
}
.db-out-more:hover { color: var(--brand-deep); text-decoration: underline; }
.db-out-bar i {
  display: block; height: 100%; border-radius: var(--r-pill);
  background: linear-gradient(90deg, var(--paper-500), var(--brand));
  transition: width 0.4s ease;
}
/* 阈值色即语义色：>=60 ok、30~60 warn（视觉规范 §2.9.6） */
.db-out-bar i.hi { background: linear-gradient(90deg, rgba(var(--ok-rgb), 0.5), var(--ok)) !important; }
.db-out-bar i.mid { background: linear-gradient(90deg, rgba(var(--warn-rgb), 0.5), var(--warn)) !important; }
.db-out-bar i.low { background: linear-gradient(90deg, rgba(var(--danger-rgb), 0.5), var(--danger)) !important; }
.db-out-rate {
  text-align: right; font-weight: 600; font-variant-numeric: tabular-nums;
  color: var(--ink-500);
}
.db-page .db-out-rate.hi { color: var(--ok) !important; }
.db-page .db-out-rate.mid { color: var(--warn) !important; }

/* 题目质量 */
.db-items {
  display: grid; grid-template-columns: 1fr 1fr; gap: 5px 22px;
  align-content: space-between;
}
.db-item-row { display: flex; align-items: center; gap: 8px; font-size: 11.5px; }
/* 题干比 id 更有辨识度：给足宽度，超长省略，完整内容看 title */
.db-item-id {
  width: 210px; flex: 0 0 210px; color: var(--ink-500);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.db-item-bar { flex: 1; height: 8px; background: var(--paper-300); border-radius: var(--r-pill); overflow: hidden; }
.db-item-bar i {
  display: block; height: 100%; border-radius: var(--r-pill);
  background: linear-gradient(90deg, var(--paper-500), var(--brand));
}
/* 阈值色即语义色：低正确率走 danger（视觉规范 §2.9.6） */
.db-item-bar i.low { background: linear-gradient(90deg, rgba(var(--danger-rgb), 0.5), var(--danger)) !important; }
.db-item-bar i.mid { background: linear-gradient(90deg, rgba(var(--warn-rgb), 0.5), var(--warn)) !important; }
.db-item-bar i.hi { background: linear-gradient(90deg, rgba(var(--ok-rgb), 0.5), var(--ok)) !important; }
.db-item-rate { width: 38px; text-align: right; color: var(--brand); font-weight: 600; flex: 0 0 38px; }
.db-item-n { width: 66px; text-align: right; color: var(--ink-500); flex: 0 0 66px; font-variant-numeric: tabular-nums; }

/* 排行 */
.db-rank { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; justify-content: space-between; flex: 1; }
.db-rank li {
  display: flex; align-items: center; gap: 8px;
  font-size: 12px; padding: 5px 6px; border-radius: var(--r-sm);
  border-bottom: 1px dotted var(--paper-400);
}
.db-rank li.top { background: var(--accent-soft); }
.db-rank-no {
  width: 18px; height: 18px; border-radius: var(--r-seal); background: var(--paper-100);
  display: grid; place-items: center; font-size: 10.5px; color: var(--ink-500); flex: 0 0 18px;
  font-variant-numeric: tabular-nums;
}
/* 名次用黄铜，不用绿：绿在本系统里专指「达成」，标名次会和完成状态混淆 */
.db-rank li.top .db-rank-no { color: var(--accent); font-weight: 700; background: transparent; }
.db-rank-name { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.db-rank-done { color: var(--ink-500); font-size: 11px; font-variant-numeric: tabular-nums; }
.db-rank-score { color: var(--brand); font-weight: 600; }
/* 第一名不再单独变绿：分数是数字，靠字重和名次就已经是主角，
   再换一种颜色只会让人以为"绿色 = 及格线"之类的语义。 */

.db-vs {
  margin-top: 8px; flex: 0 0 auto;
  display: flex; flex-direction: column; justify-content: flex-start;
}
.db-vs-row {
  display: grid; grid-template-columns: 1fr 34px 62px 40px;
  align-items: center; gap: 6px;
  font-size: 11.5px; color: var(--ink-700);
  padding: 3px 0; border-bottom: 1px dotted var(--paper-300);
}
.db-vs-name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.db-vs-mine { font-weight: 700; text-align: right; font-variant-numeric: tabular-nums; }
.db-vs-cls { color: var(--ink-500); font-size: 11px; font-variant-numeric: tabular-nums; }
.db-vs-diff {
  text-align: right; font-weight: 700; font-variant-numeric: tabular-nums;
}
.db-vs-diff.up { color: var(--ok); }
.db-vs-diff.down { color: var(--danger); }

.db-select {
  margin-left: auto; border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  padding: 3px 8px; font-size: 11.5px; color: var(--ink-700); background: var(--paper-50);
}
.db-select:focus { border-color: var(--brand); box-shadow: var(--ring-focus); outline: none; }
.db-student-meta { font-size: 11.5px; color: var(--ink-500); text-align: center; margin: 6px 0 0; }
.db-empty { font-size: 12px; color: var(--ink-400); text-align: center; padding: 10px 0; }

/* 嵌入班级详情时的范围切换条 */
.db-scope {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-bottom: 12px; padding: 8px 12px;
  background: var(--paper-100); border: 1px solid var(--paper-400); border-radius: var(--r-sm);
}
.db-scope-label { font-size: 11.5px; color: var(--ink-500); margin-right: 2px; }
.db-scope button {
  padding: 5px 13px; border-radius: 999px; cursor: pointer; font: inherit; font-size: 12px;
  border: 1px solid var(--paper-400); background: var(--paper-50); color: var(--ink-500);
}
.db-scope button.on {
  background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600;
}
.db-scope button:disabled { opacity: 0.45; cursor: default; }
.db-scope .db-scope-refresh { margin-left: 6px; background: transparent; }
.db-scope-hint { margin-left: auto; font-size: 11.5px; color: var(--ink-500); }

</style>

