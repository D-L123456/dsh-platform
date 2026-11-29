<template>
  <main class="rs">
    <!-- 左栏：结论 + 视图 + KPI + 能力段筛选 -->
    <section class="rail">
      <p class="eyebrow">
        <b>{{ members.length }}</b> 名学生 <i /> {{ courseName || '班级' }}
        <span class="sx-tag">{{ hasStats ? '数据来自平台学情' : '学情接口不可用' }}</span>
      </p>
      <h1>{{ headMain }}<template v-if="headEm !== ''">&nbsp;<em>{{ headEm }}</em> {{ headTail }}</template></h1>
      <p class="sub">{{ viewSub }}</p>

      <div class="modes" role="group" aria-label="视图">
        <button type="button" :aria-pressed="view === 'wall'" @click="setView('wall')">
          <i aria-hidden="true" />
          <svg viewBox="0 0 22 22" aria-hidden="true">
            <path d="M2 3.5h18" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            <path d="M6.5 3.5l-.6 3.6M6.5 3.5l.6 3.6M15.5 3.5l-.6 3.6M15.5 3.5l.6 3.6" stroke="currentColor" stroke-width="1" />
            <rect x="3.6" y="7.2" width="5.8" height="9" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.4" />
            <rect x="12.6" y="7.2" width="5.8" height="9" rx="1.2" fill="none" stroke="currentColor" stroke-width="1.4" />
          </svg>
          <span>工牌墙</span>
        </button>
        <button type="button" :aria-pressed="view === 'rank'" @click="setView('rank')">
          <i aria-hidden="true" />
          <svg viewBox="0 0 22 22" aria-hidden="true">
            <path d="M3 18.5V10M8.5 18.5V5.5M14 18.5v-6M19.5 18.5V8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
          <span>名次榜</span>
        </button>
        <button type="button" :aria-pressed="view === 'flow'" @click="setView('flow')">
          <i aria-hidden="true" />
          <svg viewBox="0 0 22 22" aria-hidden="true">
            <path d="M3 6h16M3 11h11M3 16h6" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
          <span>进度分布</span>
        </button>
      </div>

      <!-- 工牌墙视图：KPI + 分数对照 -->
      <div v-if="view === 'wall'" class="panel">
        <dl class="kpis">
          <div><dt>班级人数</dt><dd><b>{{ members.length }}</b><small>人</small></dd></div>
          <div><dt>平均进度</dt><dd><b class="ai">{{ avgProgress }}</b><small>%</small></dd></div>
          <div><dt>已开卷</dt><dd><b>{{ startedCount }}</b><small>人</small></dd></div>
        </dl>
        <div class="cmp">
          <p>分数对照 <span>任务分比能力分<b>{{ scoreGap >= 0 ? '高' : '低' }} {{ Math.abs(scoreGap) }}</b></span></p>
          <div class="cb ai"><span>任务均分</span><i :style="{ width: avgScore + '%' }" /></div>
          <div class="cb"><span>能力均分</span><i :style="{ width: avgAbility + '%' }" /></div>
        </div>
      </div>

      <!-- 名次榜视图：大数 + 前三 -->
      <div v-else-if="view === 'rank'" class="panel">
        <div class="big">
          <b>{{ avgScore }}</b>
          <span>班级任务均分<br><b>{{ startedCount }} 人有成绩 · 满分 100</b></span>
        </div>
        <ol class="top3">
          <li v-for="(s, i) in rankTop3" :key="s.user_id">
            <i>{{ i + 1 }}</i><b>{{ s.name }}</b><small>{{ s.score }}</small>
          </li>
        </ol>
      </div>

      <!-- 进度分布视图：本关完成率 -->
      <div v-else class="panel">
        <div class="big">
          <b>{{ avgProgress }}<small style="font-size: 0.4em">%</small></b>
          <span>全班平均走完<br><b>{{ doneTasksAll }} / {{ totalTasks }} 个任务 · {{ startedCount }} 人开卷</b></span>
        </div>
      </div>

      <div class="depts">
        <p class="ph">按能力段看 <small>颜色跟能力段走</small></p>
        <div class="chips" role="group" aria-label="按能力段筛选">
          <button
            v-for="g in chips"
            :key="g.key"
            type="button"
            :aria-pressed="activeSeg === g.key"
            :style="{ '--c': g.color }"
            @click="setSeg(g.key)"
          >
            <i aria-hidden="true" />{{ g.label }}<small>{{ g.count }}</small>
          </button>
        </div>
      </div>
    </section>

    <!-- 舞台 -->
    <section ref="stageEl" class="stage" :aria-label="stageAria">
      <div class="scroll">
      <!-- 工牌墙：洞洞板上挂着工牌 -->
      <div v-show="view === 'wall'" ref="wallEl" class="wall" :style="{ fontSize: layout.fontSize + 'px', height: layout.wallH + 'px' }">
        <i
          v-for="(r, i) in layout.rods"
          :key="'rod' + i"
          class="rod"
          :style="{ left: r.x + 'px', top: r.y + 'px', width: r.w + 'px' }"
        />
        <i
          v-for="(h, i) in layout.hooks"
          :key="'hook' + i"
          class="hook"
          :style="{ left: h.x + 'px', top: h.y + 'px' }"
        />
        <span
          v-for="(p, i) in layout.plates"
          :key="'plate' + i"
          class="plate"
          :class="{ dim: activeSeg !== 'all' && activeSeg !== p.key }"
          :style="{ '--c': p.color, left: p.x + 'px', top: p.y + 'px' }"
        ><i aria-hidden="true" />{{ p.label }}<small>{{ p.n }}</small></span>

        <button
          v-for="(b, i) in layout.badges"
          :key="b.id"
          type="button"
          class="bd"
          :data-i="i"
          :style="{ transform: `translate3d(${b.x}px, ${b.hookY}px, 0)`, '--c': b.color }"
          :aria-label="`${b.name}，${b.segLabel}，闯关 ${b.done}/${b.total}。回车翻到背面`"
          @pointerenter="onEnter(i, $event)"
          @pointermove="onMove(i, $event)"
          @pointerleave="onLeave(i)"
          @click="openFocus(i)"
          @keydown.enter.prevent="openFocus(i)"
        >
          <span class="sw">
            <svg class="lan" viewBox="0 0 104 54" aria-hidden="true">
              <path class="st" d="M52 1C45 12 45.5 24 50.2 33.5" />
              <path class="st" d="M52 1C59 12 58.5 24 53.8 33.5" />
              <path class="sx" d="M52 1C45 12 45.5 24 50.2 33.5" />
              <path class="sx" d="M52 1C59 12 58.5 24 53.8 33.5" />
              <rect class="sv" x="48.2" y="32" width="7.6" height="6.4" rx="2" />
              <circle class="ring" cx="52" cy="40.6" r="2.6" />
              <rect class="tab" x="49.6" y="42.4" width="4.8" height="9.6" rx="1.2" />
            </svg>
            <span class="tl">
              <i class="glow" aria-hidden="true" />
              <span class="cd">
                <span class="band"><i class="slot" /><span class="logo" v-html="LOGO" /></span>
                <span class="photo" v-html="avatarSvg(i, b.color)" />
                <i class="holo"><b>学</b></i>
                <b class="nm">{{ b.name }}</b>
                <span class="rl">{{ b.done }}/{{ b.total }} 关 · {{ b.s.progress }}%</span>
                <span class="bc" v-html="barcodeSvg(i)" />
                <i class="sheen" aria-hidden="true" />
              </span>
            </span>
          </span>
        </button>
      </div>

      <!-- 名次榜：按任务均分排序 -->
      <div v-show="view === 'rank'" class="board">
        <div v-for="(s, i) in rankList" :key="s.user_id" class="brd">
          <i class="brd-no">{{ i + 1 }}</i>
          <span class="brd-av" :style="{ background: s.color }">{{ s.name.slice(0, 1) }}</span>
          <b class="brd-name">{{ s.name }}</b>
          <span class="brd-bar"><i :style="{ width: scoreBar(s.avgScore) + '%', background: s.color }" /></span>
          <small class="brd-sc">{{ s.avgScore }}</small>
        </div>
        <p v-if="!rankList.length" class="empty">还没有学生有成绩</p>
      </div>

      <!-- 进度分布：每个任务的完成人数 -->
      <div v-show="view === 'flow'" class="board flow">
        <div v-for="t in taskRows" :key="t.id" class="flw">
          <b class="flw-name">{{ t.name }}</b>
          <span class="brd-bar"><i :style="{ width: t.rate + '%', background: t.rate >= 70 ? '#0f766e' : t.rate >= 40 ? '#b45309' : '#b91c1c' }" /></span>
          <small class="brd-sc">{{ t.done }}/{{ t.total }}</small>
        </div>
        <p v-if="!taskRows.length" class="empty">学情接口不可用时看不到进度分布</p>
      </div>

      </div>

      <p class="hint" :class="{ off: hintOff }"><i aria-hidden="true" /><span>悬停工牌会晃 · 点一下翻到背面</span></p>

      <!-- 翻面大卡 -->
      <div v-if="focus" class="fx">
        <div ref="fxBgEl" class="fx-bg" @click="closeFocus()" />
        <div ref="fxCardEl" class="fx-card" :style="fxStyle" @click="toggleFlip()">
          <div ref="fxFlipEl" class="fx-flip" :class="{ front: !focusBack }">
            <div class="face cd">
              <span class="band"><i class="slot" /><span class="logo" v-html="LOGO" /></span>
              <span class="photo" v-html="avatarSvg(focusIdx, focus.color)" />
              <i class="holo"><b>学</b></i>
              <b class="nm">{{ focus.name }}</b>
              <span class="rl">{{ focus.done }}/{{ focus.total }} 关 · {{ focus.progress }}%</span>
              <span class="bc" v-html="barcodeSvg(focusIdx)" />
              <i class="sheen" aria-hidden="true" />
            </div>
            <div class="face back">
              <div class="bk-band"><i class="slot" /><span>{{ focus.username }}</span><em>{{ focus.segLabel }}</em></div>
              <div class="bk-body">
                <div class="bk-who">
                  <span class="av" v-html="avatarSvg(focusIdx, focus.color)" />
                  <span><b>{{ focus.name }}</b><small>{{ focus.segLabel }} · {{ joinedText(focus) }} 入班</small></span>
                </div>
                <dl class="bk-grid">
                  <div><dt>闯关进度</dt><dd>{{ focus.progress }}<small>%</small></dd></div>
                  <div><dt>完成关卡</dt><dd>{{ focus.done }}<small>/{{ focus.total }}</small></dd></div>
                  <div><dt>任务均分</dt><dd>{{ focus.avgScore }}<small>分</small></dd></div>
                  <div><dt>班级名次</dt><dd>{{ focus.rank }}<small>/{{ startedCount }}</small></dd></div>
                </dl>
                <div class="bk-cost">
                  <p><span>进度对照</span><b>班级平均 {{ avgProgress }}%</b></p>
                  <div class="bar ai"><span>本人</span><i :style="{ '--w': focus.progress + '%' }"><b>{{ focus.progress }}%</b></i></div>
                  <div class="bar"><span>班级</span><i :style="{ '--w': avgProgress + '%' }"><b>{{ avgProgress }}%</b></i></div>
                </div>
                <p class="bk-foot"><b>{{ focus.username }}</b> · 最强 <b>{{ focus.topDim.name }}</b> {{ focus.topDim.score }} 分</p>
              </div>
              <div class="bk-mag" />
              <span class="bk-tag">平台真实学情</span><span class="bk-no">{{ courseName || '班级学情' }}</span>
            </div>
          </div>
        </div>
        <button type="button" class="fx-x" @click="closeFocus()">挂回去 <kbd>Esc</kbd></button>
      </div>
    </section>
  </main>
</template>

<script setup lang="ts">
/**
 * 班级花名册 · 工牌墙
 *
 * 设计照着演示库 claude-standards/roster 的实物语言复刻：
 * 洞洞板 + 金属横杆 + 挂钩 + 挂绳工牌；开场从上方掉落挂上、绳子一弹、牌子一晃，
 * 3.4 秒内静止；悬停绕挂钩摆、牌子跟鼠标倾斜（弹簧阻尼）；点一下飞到面前翻面，
 * 背面是学情账本（进度 / 完成关卡 / 任务分 / 名次 / 与班级平均对照）。
 *
 * 数据全部来自平台：成员表（进度、入班时间）+ 学情接口（逐生能力分、任务均分、排行）。
 * 组件只读不算分——分档按「进度 0 且能力仍停在先验 10」判未开卷，别把先验当成绩。
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import api from '@/api/http'
import type { ClassMemberInfo } from '@/api/classes'

const props = defineProps<{
  members: ClassMemberInfo[]
  courseId?: string
  classId?: string
  courseName?: string
}>()

// ---------------------------------------------------------------- 数据
const stats = ref<any>(null)
const hasStats = ref(false)
const view = ref<'wall' | 'rank' | 'flow'>('wall')
const activeSeg = ref('all')
const hintOff = ref(false)
const hasOpened = ref(false)

const SEGS = [
  { key: 'good', label: '学有所成', color: '#0f766e', min: 75 },
  { key: 'steady', label: '稳步推进', color: '#1f4e9c', min: 50 },
  { key: 'start', label: '刚刚起步', color: '#b45309', min: 1 },
  { key: 'blank', label: '未开卷', color: '#9aa0a6', min: 0 },
]

const statMap = computed<Record<number, any>>(() => {
  const out: Record<number, any> = {}
  for (const s of stats.value?.students || []) out[s.user_id] = s
  return out
})

const students = computed(() => {
  const list = props.members.map((m) => {
    const st = statMap.value[m.user_id] || {}
    const ab: Record<string, number> = st.ability || {}
    const vals = Object.values(ab).filter((v) => Number.isFinite(v)) as number[]
    const abAvg = vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : 0
    const dims = Object.entries(ab)
      .map(([id, v]) => ({ id, name: dimName(id), score: Number(v) || 0 }))
      .sort((a, b) => b.score - a.score)
    const progress = Number(m.progress) || 0
    const done = Number((m as any).done ?? st.tasks_done) || 0
    const total = Number((m as any).total ?? st.total_tasks) || 10
    const avgScore = Number(st.avg_score) || 0
    return {
      user_id: m.user_id,
      name: m.name || '学生',
      username: m.username || String(m.user_id),
      joined_at: m.joined_at || '',
      progress,
      done,
      total,
      avgScore,
      abAvg,
      topDim: dims[0] || { name: '暂无', score: 0 },
      // 未开卷：进度 0 且能力仍停在先验 10（引擎对没作答的人也返回先验）
      seg: progress === 0 && abAvg <= 10.4 ? SEGS[3] : SEGS.find((x) => abAvg >= x.min) || SEGS[3],
    }
  })
  // 名次：先按任务均分、再按进度（仅已开卷的学生参与排名）
  const ranked = list.filter((s) => s.seg.key !== 'blank').slice().sort((a, b) => b.avgScore - a.avgScore || b.progress - a.progress)
  const rank = new Map<number, number>()
  ranked.forEach((s, i) => rank.set(s.user_id, i + 1))
  return list.map((s) => ({
    ...s,
    color: s.seg.color,
    segLabel: s.seg.label,
    rank: rank.get(s.user_id) || 0,
  }))
})

function dimName(id: string): string {
  const d = (stats.value?.ability || []).find((x: any) => x.id === id)
  return d?.name || id
}

const chips = computed(() => [
  { key: 'all', label: '全部', color: 'var(--ink-3)', count: props.members.length },
  ...SEGS.map((g) => ({ ...g, count: students.value.filter((s) => s.seg.key === g.key).length })),
])

const filtered = computed(() =>
  activeSeg.value === 'all' ? students.value : students.value.filter((s) => s.seg.key === activeSeg.value),
)

const avgProgress = computed(() => {
  const n = props.members.length
  return n ? Math.round(props.members.reduce((a, s) => a + (Number(s.progress) || 0), 0) / n) : 0
})
const avgAbility = computed(() => {
  const vals = students.value.flatMap((s) => Object.values((statMap.value[s.user_id]?.ability || {}) as Record<string, number>))
    .filter((v) => Number.isFinite(v))
  return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : 0
})
const avgScore = computed(() => {
  const rows = students.value.filter((s) => s.seg.key !== 'blank')
  return rows.length ? Math.round(rows.reduce((a, s) => a + s.avgScore, 0) / rows.length) : 0
})
const startedCount = computed(() => students.value.filter((s) => s.seg.key !== 'blank').length)
const scoreGap = computed(() => avgScore.value - avgAbility.value)
const doneTasksAll = computed(() => students.value.reduce((a, s) => a + s.done, 0))
const totalTasks = computed(() => students.value[0]?.total || 10)

const headMain = computed(() => (view.value === 'wall' ? `${students.value.length} 名学生已入班` : view.value === 'rank' ? '名次榜' : '进度分布'))
const headEm = computed(() => (view.value === 'wall' ? '' : view.value === 'rank' ? String(startedCount.value) : String(avgProgress.value)))
const headTail = computed(() => (view.value === 'wall' ? '' : view.value === 'rank' ? '人有成绩' : '% 平均进度'))
const viewSub = computed(() => ({
  wall: '挂绳颜色跟能力段走 · 悬停工牌会晃 · 点一下翻面看学情账本',
  rank: '按任务均分排序 · 只统计已开卷的学生',
  flow: '每个任务的完成人数 · 从第一关到最后一关自然递减',
} as Record<string, string>)[view.value])

const stageAria = computed(() =>
  view.value === 'wall'
    ? `${students.value.length} 名学生的工牌按能力段挂在洞洞板上；悬停会晃，点一下翻到背面看学情账本`
    : view.value === 'rank'
      ? '按任务均分排序的名次榜'
      : '按任务统计的完成人数分布',
)


const rankList = computed(() =>
  students.value
    .filter((s) => s.seg.key !== 'blank')
    .slice()
    .sort((a, b) => b.avgScore - a.avgScore || b.progress - a.progress),
)
/** 前三名与右侧名次榜同一口径（任务均分），不要一边奖励分一边均分 */
const rankTop3 = computed(() => rankList.value.slice(0, 3).map((s) => ({ user_id: s.user_id, name: s.name, score: s.avgScore })))
const rankMax = computed(() => Math.max(1, ...rankList.value.map((s) => s.avgScore)))
const rankMin = computed(() => Math.min(rankMax.value, ...rankList.value.map((s) => s.avgScore)))
/** 名次榜的条按班级内相对差距铺开：任务分普遍 85-95，按 0-100 画会全部顶格看不出差距 */
function scoreBar(v: number) {
  const span = Math.max(1, rankMax.value - rankMin.value)
  return Math.round(10 + ((v - rankMin.value) / span) * 90)
}
const taskRows = computed(() =>
  (stats.value?.tasks || []).map((t: any) => ({ ...t, rate: Number(t.rate) || 0 })),
)
const joinedText = (s: any) => {
  const t = s.joined_at ? new Date(s.joined_at) : null
  return t && !Number.isNaN(t.getTime()) ? `${String(t.getMonth() + 1).padStart(2, '0')}.${String(t.getDate()).padStart(2, '0')}` : '—'
}

// ---------------------------------------------------------------- 画：头像 / 条码 / 厂徽
function rng(seed: number) {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}
/** 几何头像：四个外形 × 四种内部图案，不画人脸 */
function avatarSvg(i: number, color: string) {
  const r = rng(i * 97 + 13)
  const shape = [
    '<circle cx="20" cy="21" r="11.5"/>',
    '<path d="M20 8.5l10.8 6.25v12.5L20 33.5 9.2 27.25v-12.5z"/>',
    '<rect x="9.5" y="10.5" width="21" height="21" rx="6"/>',
    '<path d="M20 8.2L32.8 21 20 33.8 7.2 21z"/>',
  ][i % 4]
  const pat = Math.floor(r() * 4)
  const inner = [
    '<circle cx="20" cy="21" r="6.4" fill="none" stroke-width="2"/><circle cx="20" cy="21" r="2.3" stroke="none"/>',
    '<path d="M13.5 17h13M12.5 21h15M13.5 25h13" fill="none" stroke-width="1.9" stroke-linecap="round"/>',
    [0, 1, 2].map((y) => [0, 1, 2].map((x) => `<circle cx="${15.5 + x * 4.5}" cy="${16.5 + y * 4.5}" r="1.25" stroke="none"/>`).join('')).join(''),
    '<path d="M14 26a6.5 6.5 0 0 1 12 0" fill="none" stroke-width="2" stroke-linecap="round"/><circle cx="20" cy="17" r="2.6" stroke="none"/>',
  ][pat]
  const rot = Math.round(r() * 4) * 15
  return `<svg viewBox="0 0 40 40" aria-hidden="true"><path d="M0 34h40" stroke="var(--ai-mark)" stroke-opacity=".14" stroke-width="12"/><g fill="var(--ai-mark)">${shape}</g><g transform="rotate(${rot} 20 21)" fill="var(--av-in)" stroke="var(--av-in)">${inner}</g><circle cx="31.5" cy="9.5" r="2.8" fill="${color}"/></svg>`
}
function barcodeSvg(i: number) {
  const r = rng(i * 31 + 7)
  let x = 0
  let s = ''
  while (x < 94) {
    const w = 0.6 + r() * 2.2
    if (r() > 0.3) s += `<rect x="${x.toFixed(1)}" width="${w.toFixed(1)}" height="14"/>`
    x += w + 0.7 + r() * 1.3
  }
  return `<svg viewBox="0 0 96 14" preserveAspectRatio="none" aria-hidden="true"><g fill="currentColor">${s}</g></svg>`
}
const LOGO = '<svg viewBox="0 0 22 8" aria-hidden="true"><path d="M1 5.5c2.2-3 4.4-3 6.6 0s4.4 3 6.6 0 4.4-3 6.6 0" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>'

// ---------------------------------------------------------------- 布局：洞洞板排布
const stageEl = ref<HTMLElement | null>(null)
const wallEl = ref<HTMLElement | null>(null)
const stageSize = ref({ w: 0, h: 0 })
const GAP_B = 0.13 // 同段工牌间距（以牌宽为单位）
const GAP_D = 0.42 // 段与段间距
const PAD_X = 22
const TOP = 18
const BOTTOM = 26

interface BadgePos { id: number; x: number; hookY: number; row: number; col: number; name: string; segLabel: string; done: number; total: number; color: string; s: any }

const layout = computed(() => {
  const W = stageSize.value.w
  const H = stageSize.value.h
  const empty = { w: 96, fontSize: 9.2, wallH: 0, badges: [] as BadgePos[], rods: [] as any[], hooks: [] as any[], plates: [] as any[], contentH: 0 }
  if (!W || !H || view.value !== 'wall') return empty
  const list = filtered.value
  if (!list.length) return empty

  const groups = SEGS.map((g) => ({ ...g, agents: list.filter((s) => s.seg.key === g.key) })).filter((g) => g.agents.length)
  const rowStep = (w: number) => 26 + w * 2.1
  const spanOf = (n: number) => n + (n - 1) * GAP_B
  const mob = W < 700
  // 每行只放一个能力段（段可跨行），牌宽取「最接近可读宽度」的每行张数。
  // 50 张牌硬塞一屏只会小到读不清，所以墙按内容撑高、舞台纵向滚动。
  const caps = mob ? [3, 4, 5] : [6, 7, 8, 9]
  const TARGET = mob ? 64 : 84
  let best: { rows: { g: any; agents: any[] }[]; w: number } | null = null
  for (const cap of caps) {
    const rows: { g: any; agents: any[] }[] = []
    for (const g of groups) {
      for (let i = 0; i < g.agents.length; i += cap) rows.push({ g, agents: g.agents.slice(i, i + cap) })
    }
    const maxN = Math.max(...rows.map((r) => r.agents.length))
    const w = Math.min((W - PAD_X * 2 - 24) / spanOf(maxN), 118)
    if (!best || Math.abs(w - TARGET) < Math.abs(best.w - TARGET)) best = { rows, w }
  }
  const rows = best!.rows
  const w = Math.max(56, Math.min(118, best!.w))
  const bodyH = rows.length * rowStep(w) - w * 0.18
  const y0 = TOP + Math.max(0, (H - BOTTOM - TOP - bodyH) * 0.45)
  const wallH = Math.max(H, y0 + bodyH + BOTTOM)

  const badges: BadgePos[] = []
  const rods: any[] = []
  const hooks: any[] = []
  const plates: any[] = []
  rows.forEach((row, ri) => {
    const hookY = y0 + ri * rowStep(w) + 26
    const span = spanOf(row.agents.length)
    let cx = (W - span * w) / 2
    const x0 = cx
    let col = 0
    for (const s of row.agents) {
      badges.push({ id: s.user_id, x: cx, hookY, row: ri, col: col++, name: s.name, segLabel: s.segLabel, done: s.done, total: s.total, color: s.color, s })
      hooks.push({ x: cx + w / 2, y: hookY - 4 })
      cx += w * (1 + GAP_B)
    }
    const x1 = cx - w * GAP_B
    plates.push({ key: row.g.key, label: row.g.label, color: row.g.color, x: (x0 + x1) / 2, y: hookY - 9, n: row.agents.length })
    rods.push({ x: x0 - w * 0.22, y: hookY - 6.5, w: x1 - x0 + w * 0.44 })
  })
  return { w, fontSize: w / 10.4, wallH, badges, rods, hooks, plates, contentH: bodyH }
})

// ---------------------------------------------------------------- 弹簧：掉落 / 摆动 / 倾斜
interface Body {
  i: number; el: HTMLElement; sw: HTMLElement; cd: HTMLElement; sheen: HTMLElement
  x: number; hookY: number; cardTop: number; row: number; col: number; D: number
  y: number; vy: number; th: number; om: number
  rx: number; ry: number; vrx: number; vry: number; tRx: number; tRy: number
  phase: 'rest' | 'wait' | 'fall' | 'live'; t: number; delay: number; th0: number
  act: boolean; hov: boolean; lastX: number | null
}
let bodies: Body[] = []
let raf = 0
let lastT = 0
let opening = false
let openTimer = 0
let hovBody: Body | null = null

const reduceMotion = () =>
  window.matchMedia?.('(prefers-reduced-motion: reduce)').matches === true
  || document.documentElement.dataset.fx === 'off'

const KY = 190, CY = 8.8, KT = 39.5, CT = 4.6, KR = 150, CR = 14.5, FALL = 0.42
const clamp = (v: number, a: number, b: number) => Math.max(a, Math.min(b, v))

function syncBodies() {
  const wall = wallEl.value
  if (!wall) { bodies = []; return }
  const els = Array.from(wall.querySelectorAll<HTMLElement>('.bd'))
  const w = layout.value.w
  bodies = els.map((el, i) => {
    const b = layout.value.badges[i]
    return {
      i, el,
      sw: el.querySelector('.sw') as HTMLElement,
      cd: el.querySelector('.cd') as HTMLElement,
      sheen: el.querySelector('.sheen') as HTMLElement,
      x: b?.x || 0, hookY: b?.hookY || 0, cardTop: (b?.hookY || 0) + w * 0.4231,
      row: b?.row || 0, col: b?.col || 0, D: (b?.hookY || 0) + w * 2 + 40,
      y: 0, vy: 0, th: 0, om: 0, rx: 0, ry: 0, vrx: 0, vry: 0, tRx: 0, tRy: 0,
      phase: 'rest', t: 0, delay: 0, th0: 0, act: false, hov: false, lastX: null,
    }
  })
}

function stepBadge(b: Body, dt: number) {
  const n = Math.max(1, Math.ceil(dt * 120))
  const h = dt / n
  for (let k = 0; k < n; k++) {
    b.t += h
    if (b.phase === 'wait') { if (b.t < b.delay) continue; b.phase = 'fall' }
    if (b.phase === 'fall') {
      const s = (b.t - b.delay) / FALL
      if (s < 1) { b.y = -b.D * (1 - s) * (1 - s); continue }
      b.phase = 'live'; b.y = 0; b.vy = 200 * (layout.value.w / 100); b.th = b.th0; b.om = 0
    }
    b.vy += (-KY * b.y - CY * b.vy) * h; b.y += b.vy * h
    b.om += (-KT * b.th - CT * b.om) * h; b.th += b.om * h
    b.vrx += (-KR * (b.rx - b.tRx) - CR * b.vrx) * h; b.rx += b.vrx * h
    b.vry += (-KR * (b.ry - b.tRy) - CR * b.vry) * h; b.ry += b.vry * h
  }
  b.th = clamp(b.th, -18, 18)
  if (
    b.phase === 'live' && !b.hov && Math.abs(b.y) < 0.2 && Math.abs(b.vy) < 4 && Math.abs(b.th) < 0.1 && Math.abs(b.om) < 1
    && Math.abs(b.rx) < 0.05 && Math.abs(b.ry) < 0.05 && Math.abs(b.vrx) < 0.6 && Math.abs(b.vry) < 0.6
  ) {
    b.y = b.vy = b.th = b.om = b.rx = b.ry = b.vrx = b.vry = 0
    b.phase = 'rest'; b.act = false
  }
  drawBadge(b)
}
function drawBadge(b: Body) {
  if (b.phase === 'rest') {
    b.sw.style.transform = ''
    b.cd.style.transform = ''
    b.sheen.style.transform = ''
    return
  }
  b.sw.style.transform = `translate3d(0,${b.y.toFixed(2)}px,0) rotate(${b.th.toFixed(3)}deg)`
  b.cd.style.transform = `rotateX(${b.rx.toFixed(2)}deg) rotateY(${b.ry.toFixed(2)}deg)`
  b.sheen.style.transform = `translateX(${(b.ry * 2.4 + b.th * 1.5).toFixed(1)}%)`
}
function kick() {
  if (!raf) { lastT = performance.now(); raf = requestAnimationFrame(frame) }
}
function frame(now: number) {
  raf = 0
  const dt = Math.min(0.25, Math.max(0, (now - lastT) / 1000))
  lastT = now
  let busy = false
  for (const b of bodies) if (b.act) { stepBadge(b, dt); if (b.act) busy = true }
  if (opening && !bodies.some((b) => b.act)) endOpening()
  if (busy) raf = requestAnimationFrame(frame)
}

function planOpening() {
  const rows = Math.max(1, layout.value.badges.reduce((m, b) => Math.max(m, b.row + 1), 1))
  const step = rows > 1 ? Math.min(0.3, 0.72 / (rows - 1)) : 0
  for (const b of bodies) {
    const r = rng(b.i * 7 + 3)
    b.delay = (rows - 1 - b.row) * step + b.col * 0.045 + r() * 0.05
    b.th0 = (r() < 0.5 ? -1 : 1) * (2.5 + r() * 3)
    b.phase = 'wait'; b.t = 0; b.act = true
    b.y = -b.D; b.vy = 0; b.th = 0; b.om = 0
    drawBadge(b)
  }
}
function startOpening() {
  if (reduceMotion()) { settleAll(); return }
  planOpening()
  opening = true
  clearTimeout(openTimer)
  openTimer = window.setTimeout(() => { if (opening) settleAll() }, 3400)
  kick()
}
function settleAll() {
  opening = false
  clearTimeout(openTimer)
  for (const b of bodies) {
    b.phase = 'rest'; b.act = false
    b.y = b.vy = b.th = b.om = b.rx = b.ry = b.vrx = b.vry = 0
    drawBadge(b)
  }
}

// 悬停：绕挂钩摆 + 跟鼠标倾斜
function onEnter(i: number, e: PointerEvent) {
  const b = bodies[i]
  if (!b || reduceMotion()) return
  b.hov = true
  b.el.classList.add('hov')
  b.lastX = e.clientX
  const sr = stageEl.value?.getBoundingClientRect()
  if (sr) {
    const side = e.clientX - sr.left < b.x + layout.value.w / 2 ? 1 : -1
    b.om += side * 34
  }
  if (b.phase === 'rest') b.phase = 'live'
  b.act = true
  kick()
  hintOff.value = true
}
function onMove(i: number, e: PointerEvent) {
  const b = bodies[i]
  if (!b || reduceMotion() || b.phase === 'wait' || b.phase === 'fall') return
  const wall = wallEl.value?.getBoundingClientRect()
  if (!wall) return
  const w = layout.value.w
  const px = clamp((e.clientX - wall.left - b.x) / w - 0.5, -0.5, 0.5)
  const py = clamp((e.clientY - wall.top - b.cardTop) / (1.5 * w) - 0.5, -0.5, 0.5)
  b.tRy = px * 34
  b.tRx = -py * 20
  if (b.lastX != null) b.om = clamp(b.om + clamp((e.clientX - b.lastX) * 2.6, -36, 36), -90, 90)
  b.lastX = e.clientX
  if (b.phase === 'rest') b.phase = 'live'
  b.act = true
  kick()
}
function onLeave(i: number) {
  const b = bodies[i]
  if (!b) return
  hovBody = null
  b.hov = false
  b.el.classList.remove('hov')
  b.tRx = b.tRy = 0
  b.lastX = null
  if (b.phase === 'rest') b.phase = 'live'
  b.act = true
  kick()
}
function onStageLeave() {
  if (hovBody) onLeave(hovBody.i)
}

// ---------------------------------------------------------------- 翻面大卡
const focus = ref<any | null>(null)
const focusIdx = ref(0)
const focusBack = ref(true)
const fxBgEl = ref<HTMLElement | null>(null)
const fxCardEl = ref<HTMLElement | null>(null)
const fxFlipEl = ref<HTMLElement | null>(null)
const fxBox = ref({ bw: 300, bh: 450, left: 0, top: 0 })
const fxStyle = computed(() => ({
  width: `${fxBox.value.bw}px`,
  height: `${fxBox.value.bh}px`,
  left: `${fxBox.value.left}px`,
  top: `${fxBox.value.top}px`,
  fontSize: `${(fxBox.value.bw / 10.4).toFixed(3)}px`,
}))
const EASE_OUT = 'cubic-bezier(.2,.7,.1,1)'
const EASE_IO = 'cubic-bezier(.5,0,.2,1)'

async function openFocus(i: number) {
  if (focus.value) return
  const s = layout.value.badges[i]?.s
  const body = bodies[i]
  if (!s || !body) return
  const sr = stageEl.value?.getBoundingClientRect()
  const srcRect = body.cd.getBoundingClientRect()
  focus.value = s
  focusIdx.value = i
  focusBack.value = true
  hintOff.value = true
  if (hovBody) onLeave(hovBody.i)
  if (sr) {
    const bw = Math.min(300, (sr.height - 96) / 1.56, sr.width - 40)
    const bh = bw * 1.56
    fxBox.value = { bw, bh, left: (sr.width - bw) / 2, top: Math.max(14, (sr.height - bh) / 2 - 6) }
  }
  body.el.classList.add('away')
  await nextTick()
  const card = fxCardEl.value
  const flip = fxFlipEl.value
  const bg = fxBgEl.value
  if (!card || reduceMotion()) return
  const cr = card.getBoundingClientRect()
  const scale = srcRect.width / Math.max(1, cr.width)
  const dx = srcRect.left + srcRect.width / 2 - (cr.left + cr.width / 2)
  const dy = srcRect.top + srcRect.height / 2 - (cr.top + cr.height / 2)
  card.animate(
    [{ transform: `translate(${dx.toFixed(1)}px,${dy.toFixed(1)}px) scale(${scale.toFixed(4)})` }, { transform: 'none' }],
    { duration: 620, easing: EASE_OUT },
  )
  flip?.animate([{ transform: 'rotateY(0deg)' }, { transform: 'rotateY(180deg)' }], { duration: 620, easing: EASE_IO })
  bg?.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 300 })
}
async function closeFocus() {
  if (!focus.value) return
  const body = bodies[focusIdx.value]
  const card = fxCardEl.value
  const flip = fxFlipEl.value
  const bg = fxBgEl.value
  const done = () => {
    focus.value = null
    body?.el.classList.remove('away')
    if (body) {
      body.om += body.th0 > 0 ? 20 : -20
      if (body.phase === 'rest') body.phase = 'live'
      body.act = true
      kick()
    }
  }
  if (!card || !body || reduceMotion()) { done(); return }
  const srcRect = body.cd.getBoundingClientRect()
  const cr = card.getBoundingClientRect()
  const scale = srcRect.width / Math.max(1, cr.width)
  const dx = srcRect.left + srcRect.width / 2 - (cr.left + cr.width / 2)
  const dy = srcRect.top + srcRect.height / 2 - (cr.top + cr.height / 2)
  const a = card.animate(
    [{ transform: 'none' }, { transform: `translate(${dx.toFixed(1)}px,${dy.toFixed(1)}px) scale(${scale.toFixed(4)})` }],
    { duration: 480, easing: EASE_IO, fill: 'forwards' },
  )
  if (!focusBack.value) flip?.animate([{ transform: 'rotateY(180deg)' }, { transform: 'rotateY(360deg)' }], { duration: 480, easing: EASE_IO, fill: 'forwards' })
  bg?.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 320, fill: 'forwards' })
  a.onfinish = () => { a.cancel(); done() }
}
function toggleFlip() {
  if (!focus.value || reduceMotion()) return
  const toFront = !focusBack.value
  focusBack.value = toFront
  nextTick(() => {
    fxFlipEl.value?.animate(
      [{ transform: toFront ? 'rotateY(180deg)' : 'rotateY(0deg)' }, { transform: toFront ? 'rotateY(360deg)' : 'rotateY(180deg)' }],
      { duration: 520, easing: EASE_IO },
    )
  })
}
function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && focus.value) { e.preventDefault(); closeFocus() }
}

// ---------------------------------------------------------------- 视图 / 筛选 / 尺寸
function setView(v: 'wall' | 'rank' | 'flow') {
  if (view.value === v) return
  view.value = v
  if (v !== 'wall') settleAll()
}
function setSeg(k: string) {
  if (activeSeg.value === k) return
  activeSeg.value = k
  hasOpened.value = false // 换筛选重播一次开场掉落
}

let ro: ResizeObserver | null = null
onMounted(async () => {
  window.addEventListener('keydown', onKey)
  if (stageEl.value) {
    ro = new ResizeObserver(() => {
      const r = stageEl.value!.getBoundingClientRect()
      stageSize.value = { w: Math.round(r.width), h: Math.round(r.height) }
    })
    ro.observe(stageEl.value)
    const r = stageEl.value.getBoundingClientRect()
    stageSize.value = { w: Math.round(r.width), h: Math.round(r.height) }
  }
  if (!props.courseId) return
  try {
    const { data: d } = await api.get(`/admin/${props.courseId}/stats/overview`, {
      params: props.classId ? { class_id: props.classId } : {},
    })
    stats.value = d
    hasStats.value = !!d && d.available !== false && !d.reason
  } catch (e: any) {
    hasStats.value = false
    console.error('[roster] 学情接口不可用', props.courseId, e?.response?.status || e?.message || e)
  }
})

watch(layout, async () => {
  if (view.value !== 'wall') { bodies = []; return }
  await nextTick()
  syncBodies()
  if (!bodies.length) return
  // 只在首次进入 / 换筛选时播开场；窗口缩放只重新排版，不重播掉落
  if (reduceMotion()) settleAll()
  else if (!hasOpened.value) { hasOpened.value = true; startOpening() }
  else settleAll()
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  ro?.disconnect()
  clearTimeout(openTimer)
  if (raf) cancelAnimationFrame(raf)
})
</script>

<style scoped>
/* 颜色：能力段 4 色只出现在工牌色条 / 段标签 / 头像角标；青只给「平台/AI 侧」的强调 */
.rs {
  --paper: #f3f2ed;
  --paper-2: #eeede7;
  --card: #fdfdfb;
  --card-2: #f7f6f2;
  --rule: rgba(22, 23, 26, 0.12);
  --rule-2: rgba(22, 23, 26, 0.08);
  --ink: #16171a;
  --ink-2: #4a4d52;
  --ink-3: #6f7277;
  --ink-4: #9a9da2;
  --ai: #0c8599;
  --ai-ink: #0a6d7d;
  --ai-mark: #00899e;
  --ai-soft: #e9f4f6;
  --human: #a3a4a6;
  --human-2: #c9cac9;
  --metal-1: #eceef1;
  --metal-2: #b7bac1;
  --metal-3: #7d8189;
  --bd-card: #fdfdfb;
  --bd-card-2: #eff0ea;
  --bd-edge: rgba(22, 23, 26, 0.12);
  --bd-photo: #e9f3f4;
  --bd-slot: #dcdbd4;
  --av-in: #fdfdfb;
  --lan: #0b7c8f;
  --lan-2: #7fd3df;
  --glow: rgba(0, 137, 158, 0.55);
  --sh1: 0 1px 2px rgba(22, 23, 26, 0.06), 0 2px 8px -4px rgba(22, 23, 26, 0.12);
  --sh2: 0 2px 6px rgba(22, 23, 26, 0.08), 0 10px 24px -10px rgba(22, 23, 26, 0.18);
  --r2: 8px;
  --r3: 12px;
  --ease: cubic-bezier(0.2, 0.7, 0.1, 1);

  display: grid;
  grid-template-columns: minmax(280px, 320px) minmax(0, 1fr);
  gap: 0 clamp(16px, 2.2vw, 34px);
  height: clamp(600px, calc(100vh - 300px), 940px);
  padding: 6px 2px 4px;
  overflow: hidden;
}

/* —— 左栏 —— */
.rail { min-width: 0; display: flex; flex-direction: column; padding-top: 2px; }
.eyebrow { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin: 0 0 16px; font-size: 12px; color: var(--ink-3); letter-spacing: 0.04em; }
.eyebrow b { font-family: var(--font-mono, ui-monospace, monospace); font-size: 11px; color: var(--ai-ink); letter-spacing: 0.08em; }
.eyebrow i { width: 14px; height: 1px; background: var(--rule); }
.sx-tag { padding: 2px 6px; border-radius: 4px; background: var(--ai-soft); color: var(--ai-ink); font-size: 10px; letter-spacing: 0.02em; }
.rail h1 { margin: 0; font-size: clamp(25px, 2.2vw, 32px); line-height: 1.2; font-weight: 700; letter-spacing: -0.01em; white-space: nowrap; }
.rail h1 em { font-style: normal; color: var(--ai-ink); font-variant-numeric: tabular-nums; }
.sub { margin: 8px 0 0; font-size: 12.5px; line-height: 1.55; color: var(--ink-3); }

.modes { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px; margin-top: 18px; }
.modes button {
  position: relative; display: grid; justify-items: center; gap: 5px; padding: 10px 4px 9px;
  border: 1px solid var(--rule); border-radius: var(--r3); background: var(--paper-2); cursor: pointer;
  font: 500 12px var(--font-sans, inherit); color: var(--ink-2); letter-spacing: 0.02em;
  transition: background 0.2s var(--ease), color 0.2s var(--ease), box-shadow 0.2s var(--ease), transform 0.12s var(--ease), border-color 0.2s;
}
.modes button svg { width: 21px; height: 21px; }
.modes button i { position: absolute; top: 6px; right: 7px; width: 6px; height: 6px; border-radius: 50%; background: var(--ink-4); opacity: 0.5; transition: background 0.2s, opacity 0.2s; }
.modes button:hover { color: var(--ink); background: var(--card-2); }
.modes button:active { transform: translateY(1px); }
.modes button[aria-pressed='true'] { background: var(--card); color: var(--ink); border-color: var(--ink-4); box-shadow: var(--sh2); font-weight: 600; }
.modes button[aria-pressed='true'] i { opacity: 1; background: var(--ai); }
.modes button[aria-pressed='true'] svg { color: var(--ai-ink); }

.panel { margin-top: 16px; animation: p-in 0.32s var(--ease) both; }
@keyframes p-in { from { opacity: 0; transform: translateY(4px); } }

.kpis { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 0; border: 1px solid var(--rule); border-radius: var(--r3); background: var(--card); overflow: hidden; }
.kpis div { padding: 11px 12px 10px; min-width: 0; }
.kpis div + div { border-left: 1px solid var(--rule-2); }
.kpis dt { font-size: 11px; color: var(--ink-3); letter-spacing: 0.04em; }
.kpis dd { margin: 4px 0 0; display: flex; align-items: baseline; gap: 3px; white-space: nowrap; }
.kpis b { font: 500 23px/1 var(--font-mono, ui-monospace, monospace); letter-spacing: -0.02em; color: var(--ink); font-variant-numeric: tabular-nums; }
.kpis b.ai { color: var(--ai-ink); }
.kpis small { font-size: 11px; color: var(--ink-3); }

.cmp { margin-top: 10px; padding: 11px 14px 12px; border: 1px solid var(--rule); border-radius: var(--r3); background: var(--card); }
.cmp p { display: flex; justify-content: space-between; align-items: baseline; margin: 0 0 8px; font-size: 11px; color: var(--ink-3); letter-spacing: 0.04em; }
.cmp p b { margin-left: 4px; font-family: var(--font-mono, ui-monospace, monospace); font-size: 12px; color: var(--ink); }
.cb { display: grid; grid-template-columns: 56px minmax(0, 1fr); align-items: center; gap: 8px; margin-top: 6px; font-size: 11.5px; color: var(--ink-2); }
.cb i { display: block; height: 10px; border-radius: 2px; background: var(--human); transform-origin: 0 50%; transition: width 0.55s var(--ease); }
.cb.ai i { background: var(--ai-mark); }

.big { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border: 1px solid var(--rule); border-radius: var(--r3); background: var(--card); }
.big b { font: 500 44px/0.95 var(--font-mono, ui-monospace, monospace); letter-spacing: -0.04em; color: var(--ink); font-variant-numeric: tabular-nums; }
.big span { font-size: 12px; line-height: 1.45; color: var(--ink-3); }
.big span b { font: 600 12px var(--font-sans, inherit); letter-spacing: 0; color: var(--ink-2); }
.top3 { list-style: none; margin: 8px 0 0; padding: 8px 12px; border: 1px solid var(--rule); border-radius: var(--r3); background: var(--card); }
.top3 li { display: flex; align-items: center; gap: 8px; padding: 5px 0; font-size: 12.5px; }
.top3 li + li { border-top: 1px dashed var(--rule-2); }
.top3 i { width: 18px; height: 18px; display: grid; place-items: center; border-radius: 4px; background: var(--ai-soft); color: var(--ai-ink); font: 600 11px var(--font-mono, ui-monospace, monospace); }
.top3 b { flex: 1; font-weight: 600; color: var(--ink); }
.top3 small { font-family: var(--font-mono, ui-monospace, monospace); color: var(--ink-2); }

.depts { margin-top: auto; padding-top: 16px; }
.ph { display: flex; align-items: baseline; justify-content: space-between; margin: 0 0 8px; font-size: 12px; font-weight: 600; color: var(--ink-2); letter-spacing: 0.04em; }
.ph small { font-weight: 400; font-size: 11px; color: var(--ink-4); letter-spacing: 0; }
.chips { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 4px; }
.chips button {
  display: flex; align-items: center; gap: 6px; min-height: 32px; padding: 0 8px;
  border: 1px solid transparent; border-radius: var(--r2); background: var(--paper-2); cursor: pointer;
  font: 500 12px var(--font-sans, inherit); color: var(--ink-2); text-align: left;
  transition: background 0.18s var(--ease), border-color 0.18s var(--ease), color 0.18s var(--ease), opacity 0.18s var(--ease);
}
.chips button i { flex: none; width: 8px; height: 8px; border-radius: 2px; background: var(--c, var(--ink-3)); }
.chips button small { margin-left: auto; font-family: var(--font-mono, ui-monospace, monospace); font-size: 10.5px; color: var(--ink-4); }
.chips button:hover { color: var(--ink); background: var(--card-2); }
.chips button[aria-pressed='true'] { background: var(--card); border-color: var(--ink-4); color: var(--ink); box-shadow: var(--sh1); font-weight: 600; }

/* —— 舞台：洞洞板 —— */
.stage {
  position: relative; min-width: 0; min-height: 0; overflow: hidden;
  border-radius: var(--r3);
  background-color: var(--paper-2);
  background-image: radial-gradient(circle at 50% 50%, rgba(22, 23, 26, 0.075) 0 1.6px, transparent 2.2px);
  background-size: 22px 22px;
  background-position: 11px 11px;
  box-shadow: inset 0 0 0 1px var(--rule-2);
}
.scroll { position: absolute; inset: 0; overflow-y: auto; overflow-x: hidden; }
.wall { position: relative; width: 100%; }
.rod {
  position: absolute; height: 9px; border-radius: 5px;
  background: linear-gradient(180deg, var(--metal-1), var(--metal-2) 58%, var(--metal-3));
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.35), 0 3px 6px -2px rgba(0, 0, 0, 0.28);
}
.rod::before, .rod::after {
  content: ''; position: absolute; top: -9px; width: 14px; height: 26px; border-radius: 4px;
  background: linear-gradient(90deg, var(--metal-2), var(--metal-1) 45%, var(--metal-2));
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.18), inset 0 0 0 1px rgba(0, 0, 0, 0.08);
}
.rod::before { left: -10px; }
.rod::after { right: -10px; }
.hook { position: absolute; width: 10px; height: 11px; margin-left: -5px; border: 2px solid var(--metal-3); border-top: 0; border-radius: 0 0 6px 6px; opacity: 0.9; }
.plate {
  position: absolute; transform: translate(-50%, -100%); display: flex; align-items: center; gap: 6px; height: 18px; padding: 0 7px;
  border-radius: 3px; background: var(--card); border: 1px solid var(--rule); box-shadow: var(--sh1);
  font: 600 10.5px var(--font-sans, inherit); letter-spacing: 0.06em; color: var(--ink-2); white-space: nowrap;
  transition: opacity 0.2s var(--ease);
}
.plate i { width: 6px; height: 6px; border-radius: 1.5px; background: var(--c); }
.plate small { font-family: var(--font-mono, ui-monospace, monospace); font-size: 10px; color: var(--ink-4); }
.plate.dim { opacity: 0.35; }

/* 工牌：宽 10.4em、牌面 15.6em，em 由墙上的 font-size 决定（= 牌宽 / 10.4） */
.bd {
  position: absolute; left: 0; top: 0; width: 10.4em; height: 20em; padding: 0; margin: 0;
  border: 0; background: none; color: var(--ink); cursor: pointer; font-family: var(--font-sans, inherit);
  -webkit-tap-highlight-color: transparent; transition: opacity 0.25s var(--ease);
}
.bd:focus-visible .cd { box-shadow: 0 0 0 2px var(--paper-2), 0 0 0 4px var(--ai), var(--sh2); }
.bd.away { visibility: hidden; }
.sw { position: absolute; inset: 0; transform-origin: 50% 0; will-change: transform; }
.lan { position: absolute; left: 0; top: 0; width: 10.4em; height: 5.4em; overflow: visible; z-index: 2; pointer-events: none; }
.lan .st { fill: none; stroke: var(--lan); stroke-width: 4.4; stroke-linecap: round; }
.lan .sx { fill: none; stroke: var(--lan-2); stroke-width: 0.7; stroke-dasharray: 1.4 2.4; opacity: 0.75; }
.lan .ring { fill: none; stroke: var(--metal-3); stroke-width: 1.5; }
.lan .sv { fill: var(--metal-2); stroke: var(--metal-3); stroke-width: 0.8; }
.lan .tab { fill: rgba(255, 255, 255, 0.55); stroke: rgba(22, 23, 26, 0.25); stroke-width: 0.7; }
.tl { position: absolute; left: 0; top: 4.4em; width: 10.4em; height: 15.6em; perspective: 70em; }
.cd {
  position: absolute; inset: 0; border-radius: 0.85em; overflow: hidden; transform-origin: 50% 0;
  background: linear-gradient(162deg, var(--bd-card) 0%, var(--bd-card) 48%, var(--bd-card-2) 100%);
  box-shadow: inset 0 0 0 1px var(--bd-edge), 0 0.15em 0.25em rgba(22, 23, 26, 0.1), 0 1.2em 1.6em -0.7em rgba(22, 23, 26, 0.32);
  transition: box-shadow 0.25s var(--ease);
}
.bd.hov .cd { box-shadow: inset 0 0 0 1px var(--bd-edge), 0 0.3em 0.5em rgba(22, 23, 26, 0.12), 0 2.2em 2.6em -0.9em rgba(22, 23, 26, 0.38); }
.band { position: absolute; left: 0; right: 0; top: 0; height: 2.5em; background: var(--c); }
.band::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(255, 255, 255, 0.18), rgba(0, 0, 0, 0.06)); }
.band .slot { position: absolute; left: 50%; top: 0.6em; width: 2.6em; height: 0.55em; margin-left: -1.3em; border-radius: 0.3em; background: var(--bd-slot); box-shadow: inset 0 0.08em 0.15em rgba(0, 0, 0, 0.35); z-index: 1; }
.logo { position: absolute; left: 0.7em; top: 1.35em; width: 2.2em; height: 0.8em; color: rgba(255, 255, 255, 0.85); }
.logo :deep(svg) { width: 100%; height: 100%; display: block; }
.photo {
  position: absolute; left: 50%; top: 3.3em; width: 5.2em; height: 5.2em; margin-left: -2.6em;
  border-radius: 0.6em; background: var(--bd-photo); box-shadow: inset 0 0 0 1px var(--bd-edge);
}
.photo :deep(svg) { width: 100%; height: 100%; display: block; }
.holo {
  position: absolute; right: -0.75em; bottom: -0.65em; width: 2.3em; height: 2.3em; border-radius: 50%;
  display: grid; place-items: center; font: 700 0.78em/1 var(--font-mono, ui-monospace, monospace); font-style: normal; color: #fff;
  background: conic-gradient(from 210deg, #0b7c8f, #3bc9db, #b6f1f7, #3bc9db, #0b7c8f, #2aa5b8, #0b7c8f);
  box-shadow: 0 0 0 0.12em var(--bd-card), 0 0.1em 0.2em rgba(0, 0, 0, 0.25);
}
.nm { position: absolute; left: 0; right: 0; top: 5.75em; text-align: center; font-size: 1.62em; line-height: 1.2; font-weight: 650; letter-spacing: 0.04em; }
/* 注意：em 在 top 里按元素自身 font-size 折算。姓名 .nm 是 1.62em 字号，
   它的 top:5.75em 实际落在卡片 9.3em 处；副行字号 1em，所以这里要写 12em 才对齐到姓名下方 */
.rl { position: absolute; left: 0.5em; right: 0.5em; top: 12em; text-align: center; font-size: 1em; line-height: 1.3; color: var(--ink-3); letter-spacing: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bc { position: absolute; left: 1.4em; right: 1.4em; bottom: 0.95em; height: 1.35em; color: var(--ink); opacity: 0.55; }
.bc :deep(svg) { width: 100%; height: 100%; display: block; }
.sheen {
  position: absolute; inset: -10% -60%; pointer-events: none; opacity: 0.55;
  background: linear-gradient(112deg, transparent 38%, rgba(255, 255, 255, 0.55) 47%, rgba(255, 255, 255, 0.12) 52%, transparent 60%);
  mix-blend-mode: soft-light;
}

/* 名次榜 / 进度分布 */
.board { position: relative; min-height: 100%; padding: 18px 20px 22px; }
.brd, .flw { display: flex; align-items: center; gap: 10px; padding: 7px 10px; border-radius: 8px; }
.brd:nth-child(odd), .flw:nth-child(odd) { background: rgba(255, 255, 255, 0.55); }
.brd-no { width: 22px; text-align: center; font: 600 12px var(--font-mono, ui-monospace, monospace); color: var(--ink-3); }
.brd-av { width: 24px; height: 24px; flex: none; border-radius: 6px; display: grid; place-items: center; color: #fff; font-size: 12px; font-weight: 600; }
.brd-name { width: 76px; flex: 0 0 76px; font-size: 12.5px; font-weight: 600; color: var(--ink); }
.flw-name { width: 210px; flex: none; font-size: 12.5px; font-weight: 500; color: var(--ink); }
.brd-bar { flex: 1; height: 9px; border-radius: 5px; background: var(--paper-2); box-shadow: inset 0 0 0 1px var(--rule-2); overflow: hidden; }
.brd-bar i { display: block; height: 100%; border-radius: 5px; transition: width 0.6s var(--ease); }
.brd-sc { flex: 0 0 54px; text-align: right; font: 600 12px var(--font-mono, ui-monospace, monospace); color: var(--ink-2); font-variant-numeric: tabular-nums; }
.empty { margin: 40px auto; text-align: center; color: var(--ink-4); font-size: 12.5px; }

/* 提示条 */
.hint {
  position: absolute; left: 50%; bottom: 14px; z-index: 5; transform: translateX(-50%);
  display: inline-flex; align-items: center; gap: 8px; height: 30px; padding: 0 13px;
  border-radius: 15px; background: var(--ink); color: var(--paper); font-size: 12px; white-space: nowrap; pointer-events: none;
  transition: opacity 0.4s var(--ease), transform 0.4s var(--ease);
}
.hint i { width: 6px; height: 6px; border-radius: 50%; background: var(--ai); box-shadow: 0 0 0 3px rgba(59, 201, 219, 0.25); }
.hint.off { opacity: 0; transform: translate(-50%, 6px); }

/* 翻面大卡 */
.fx { position: absolute; inset: 0; z-index: 20; }
.fx-bg { position: absolute; inset: 0; background: rgba(238, 237, 231, 0.88); cursor: zoom-out; }
.fx-card { position: absolute; perspective: 120em; transform-origin: 50% 50%; cursor: pointer; }
.fx-flip { position: absolute; inset: 0; transform-style: preserve-3d; transform: rotateY(180deg); }
.fx-flip.front { transform: none; }
.face { position: absolute; inset: 0; backface-visibility: hidden; -webkit-backface-visibility: hidden; border-radius: 0.85em; overflow: hidden; color: var(--ink); }
.face.back { transform: rotateY(180deg); background: linear-gradient(162deg, var(--bd-card) 0%, var(--bd-card) 52%, var(--bd-card-2) 100%); box-shadow: inset 0 0 0 1px var(--bd-edge), 0 1.4em 2.4em -1em rgba(0, 0, 0, 0.35); }
.fx-x {
  position: absolute; top: 12px; right: 12px; z-index: 2; display: inline-flex; align-items: center; gap: 8px; height: 32px; padding: 0 12px;
  border: 1px solid var(--rule); border-radius: var(--r2); background: var(--card); color: var(--ink-2); cursor: pointer; font-size: 12.5px;
}
.fx-x kbd { font: 500 10px/1 var(--font-mono, ui-monospace, monospace); color: var(--ink-3); padding: 3px 5px; border: 1px solid var(--rule); border-radius: 3px; background: var(--paper); }
.fx-x:hover { color: var(--ink); border-color: var(--ink-4); }

/* 背面账本 */
.bk-band { position: absolute; left: 0; right: 0; top: 0; height: 2.3em; background: var(--c); color: #fff; }
.bk-band::after { content: ''; position: absolute; inset: 0; background: linear-gradient(180deg, rgba(255, 255, 255, 0.16), rgba(0, 0, 0, 0.06)); }
.bk-band .slot { top: 0.55em; }
.bk-band span { position: absolute; left: 0.62em; bottom: 0.4em; font: 600 0.46em/1 var(--font-mono, ui-monospace, monospace); letter-spacing: 0.08em; z-index: 1; }
.bk-band em { position: absolute; right: 0.62em; bottom: 0.4em; font: 600 0.46em/1 var(--font-sans, inherit); font-style: normal; letter-spacing: 0.06em; z-index: 1; }
.bk-body { position: absolute; left: 0.62em; right: 0.62em; top: 2.62em; bottom: 2.1em; display: flex; flex-direction: column; gap: 0.26em; }
.bk-who { display: flex; align-items: center; gap: 0.4em; }
.bk-who .av { width: 1.75em; height: 1.75em; border-radius: 0.3em; overflow: hidden; flex: none; background: var(--bd-photo); box-shadow: inset 0 0 0 1px var(--bd-edge); }
.bk-who .av :deep(svg) { width: 100%; height: 100%; display: block; }
.bk-who b { display: block; font-size: 0.7em; line-height: 1.2; font-weight: 650; letter-spacing: 0.04em; }
.bk-who small { display: block; margin-top: 0.1em; font-size: 0.41em; line-height: 1.3; color: var(--ink-2); letter-spacing: 0.02em; }
.bk-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 0.2em; margin: 0; }
.bk-grid div { padding: 0.22em 0.34em 0.24em; border-radius: 0.26em; background: var(--paper-2); box-shadow: inset 0 0 0 1px var(--rule-2); min-width: 0; }
.bk-grid dt { font-size: 0.37em; line-height: 1.3; color: var(--ink-2); letter-spacing: 0.04em; white-space: nowrap; }
.bk-grid dd { margin: 0.1em 0 0; font: 500 0.56em/1.05 var(--font-mono, ui-monospace, monospace); letter-spacing: -0.02em; color: var(--ink); white-space: nowrap; }
.bk-grid dd small { font: 400 0.62em var(--font-sans, inherit); color: var(--ink-2); letter-spacing: 0; margin-left: 0.18em; }
.bk-cost { padding: 0.24em 0.34em 0.26em; border-radius: 0.26em; box-shadow: inset 0 0 0 1px var(--rule-2); }
.bk-cost p { margin: 0 0 0.3em; display: flex; justify-content: space-between; font-size: 0.38em; line-height: 1.3; color: var(--ink-2); letter-spacing: 0.04em; }
.bk-cost p b { color: var(--ai-ink); font-weight: 600; }
.bar { display: grid; grid-template-columns: 2.2em minmax(0, 1fr); align-items: center; gap: 0.2em; margin-top: 0.12em; }
.bar span { font-size: 0.38em; color: var(--ink-2); letter-spacing: 0.02em; white-space: nowrap; }
.bar i { display: flex; align-items: center; height: 0.5em; }
.bar i::before { content: ''; height: 100%; width: var(--w); border-radius: 0.1em; background: var(--human); }
.bar.ai i::before { background: var(--ai-mark); }
.bar i b { margin-left: 0.4em; font: 500 0.4em var(--font-mono, ui-monospace, monospace); color: var(--ink); white-space: nowrap; }
.bk-foot { margin: auto 0 0; font-size: 0.36em; line-height: 1.5; color: var(--ink-2); letter-spacing: 0.02em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.bk-foot b { color: var(--ink); font-weight: 600; }
.bk-mag { position: absolute; left: 0; right: 0; bottom: 0.82em; height: 0.56em; background: linear-gradient(180deg, #34353b, #1b1c20); }
.bk-tag { position: absolute; right: 1.88em; bottom: 0.6em; font-size: 0.33em; line-height: 1.4; color: var(--ink-2); letter-spacing: 0.04em; }
.bk-no { position: absolute; left: 1.88em; bottom: 0.6em; font-size: 0.33em; line-height: 1.4; color: var(--ink-2); letter-spacing: 0.06em; }

/* 窄屏：左栏内容改为纵向堆叠，舞台固定高度 */
@media (max-width: 860px) {
  .rs { display: flex; flex-direction: column; height: auto; padding: 10px 14px 20px; overflow: visible; }
  .rail { display: contents; }
  .eyebrow { order: 0; }
  .rail h1 { order: 1; font-size: 24px; white-space: normal; }
  .sub { order: 2; }
  .modes { order: 3; margin-top: 12px; }
  .panel { order: 4; margin-top: 12px; }
  .stage { order: 5; margin-top: 14px; height: 620px; flex: none; }
  .depts { order: 6; margin-top: 14px; padding-top: 0; }
  .chips button { min-height: 38px; }
}
@media (prefers-reduced-motion: reduce) {
  .hint, .cb i, .brd-bar i, .cd, .panel { transition: none !important; animation: none; }
}
</style>
