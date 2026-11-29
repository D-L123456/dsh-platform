<template>
  <div class="cap">
    <p v-if="error" class="cap-error">
      <template v-if="forbidden">
        你还没有加入这门课程，暂时看不到能力数据。
        <button class="cap-btn" type="button" @click="router.push('/courses')">去选课中心 →</button>
      </template>
      <template v-else-if="courseMissing">
        这门课程不存在或已删除。
        <button class="cap-btn" type="button" @click="router.push('/courses')">重新选课 →</button>
      </template>
      <template v-else>
        能力图谱加载失败：{{ error }}
        <button class="cap-btn" type="button" @click="reload">重试</button>
      </template>
    </p>
    <p v-else-if="loading" class="cap-loading">正在加载能力图谱…</p>

    <!-- 参考站首页：没有课程名 / 面包屑 / KPI / 学习助手，进来就是三栏 -->
    <main v-if="!error && !loading" class="cap-body">

      <!-- 左栏：StairProgress + Leaderboard -->
      <div class="cap-col-left">
        <section class="cap-card cap-stair-card">
          <div class="p-card-head">
            <span class="p-card-title">闯关进度</span>
            <div class="p-head-acts">
              <button class="p-rogue" type="button" title="用能力值去知识小岛冒险" @click="goRogue">去冒险 ✦</button>
              <button class="p-enter" type="button" @click="goPlay">进入 ➤</button>
            </div>
          </div>
          <div class="p-card-info">
            <span>当前第 {{ currentLevelNo }} 关</span>
            <span>总分 <FxNumber :value="Number(progress?.reward_score ?? 0)" /></span>
          </div>
          <div class="p-stair-wrap">
            <div v-for="(lv, i) in levels" :key="lv.lv" class="p-stair-col">
              <span class="p-stair-realm">{{ realmOf(lv, i) }}</span>
              <span class="p-stair-badge" :class="levelState(lv, i)">
                <img v-if="badgeSrc(lv, i)" :src="badgeSrc(lv, i)" :alt="realmOf(lv, i)" />
                <template v-else>{{ i + 1 }}</template>
              </span>
              <div
                class="p-stair"
                :class="levelState(lv, i)"
                :style="{ height: (56 + Math.min(Number(i) + 1, 6) * 20) + 'px' }"
                :title="'L' + lv.lv + ' ' + lv.title"
                @click="goPlay"
              >
                <span class="p-stair-label">{{ lv.title }}</span>
              </div>
            </div>
          </div>
        </section>

        <section class="cap-card cap-rank-card">
          <div class="p-tabs">
            <button class="p-tab" type="button" :class="{ on: rankScope === 'class' }" @click="rankScope = 'class'">班级排名</button>
            <button class="p-tab" type="button" :class="{ on: rankScope === 'global' }" @click="rankScope = 'global'">全站排名</button>
          </div>
          <div v-if="rankRows.length" class="p-rank-viewport">
            <ul
              class="p-rank"
              :class="{ 'p-rank-spin': spinRank }"
              :style="spinRank ? { animationDuration: marqueeDur } : undefined"
            >
              <li v-for="(r, i) in rankRowsRender" :key="i" class="p-rank-row" :class="{ me: r.is_me }">
                <span class="p-rank-no" :class="{ top: i < 3 }">{{ r.rank }}</span>
                <span class="p-rank-av" :style="{ background: avatarColor(r.name) }">{{ firstChar(r.name) }}</span>
                <span class="p-rank-name">{{ r.name }}</span>
                <b class="p-rank-score" :title="`完成 ${r.completed}/${r.total} 个任务`">{{ r.score }}</b>
              </li>
            </ul>
          </div>
          <p v-else class="p-rank-empty">{{ rankHint }}</p>
        </section>
      </div>

      <!-- 中栏：panel-card + RadarChart（雷达 + 两列胶囊进度） -->
      <section class="cap-card cap-panel cap-col-graph">
        <div class="p-panel-head">
          <span>能力图谱</span>
          <button class="p-panel-link" type="button" @click="goFullGraph">
            <Network :size="11" :stroke-width="2" /> 完整图谱
          </button>
        </div>
        <div class="p-panel-content">
          <div ref="wrapEl" class="p-radar-wrap" @pointerleave="hoverDimId = ''">
            <svg ref="radarEl" class="p-radar" :class="{ hovering: !!hoverDimId }" :viewBox="radarView" role="img" aria-label="能力雷达图">
              <defs>
                <linearGradient id="capRadarFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stop-color="#0891b2" stop-opacity="0.22" />
                  <stop offset="100%" stop-color="#0891b2" stop-opacity="0.08" />
                </linearGradient>
              </defs>
              <polygon v-for="r in ringList" :key="'r' + r" :points="ringPoints(r)" class="p-ring-line" />
              <line
                v-for="a in axisList" :key="'a' + a.i"
                :x1="radarC.x" :y1="radarC.y" :x2="a.x" :y2="a.y"
                class="p-axis-line" :class="{ unassessed: a.unassessed }"
              />
              <polygon v-if="hasScore" :points="valuePoints" class="p-shape" />
              <circle
                v-for="p in (hasScore ? dimPoints.filter((d:any) => d.assessed) : [])"
                :key="'d' + p.id"
                :cx="p.x" :cy="p.y" r="3"
                class="p-radar-dot"
                :class="{ dim: !!hoverDimId && hoverDimId !== p.id, hot: hoverDimId === p.id }"
                @pointerenter="enterDim(p.id)"
              />
              <!-- 全 0 分时多边形会退化成圆心上的一个点，看着像图没画出来，
                   这里明确换成一句空态说明 -->
              <template v-if="!hasScore">
                <text class="p-radar-empty" x="150" y="138" text-anchor="middle">还没有作答记录</text>
                <text class="p-radar-empty-sub" x="150" y="160" text-anchor="middle">完成一次闯关后点亮能力雷达</text>
              </template>
              <text
                v-for="p in dimPoints"
                :key="'t' + p.id"
                :x="p.lx"
                :y="p.ly"
                class="p-axis-label"
                :class="{ dim: !!hoverDimId && hoverDimId !== p.id, hot: hoverDimId === p.id, unassessed: !p.assessed }"
                :text-anchor="p.anchor"
                @pointerenter="enterDim(p.id)"
              >{{ p.short }}</text>
            </svg>
            <div class="p-legend">
              <div
                v-for="(d, i) in dims"
                :key="d.id"
                class="p-legend-item fx-rise"
                :class="{ dim: !!hoverDimId && hoverDimId !== d.id }"
                :title="d.name"
                :style="{ '--fx-i': i }"
                @pointerenter="enterDim(d.id)"
              >
                <i class="p-legend-dot" :style="{ background: i === 0 ? '#0891b2' : 'rgba(8,145,178,.45)' }" />
                <span class="p-legend-name">{{ d.short || d.name }}</span>
                <div class="p-legend-bar">
                  <div
                    class="p-legend-fill fx-bar"
                    :class="{ unassessed: !d.assessed }"
                    :style="{ width: (d.assessed ? Math.max(0, d.score) : 0) + '%' }"
                  />
                  <span class="p-legend-val" :class="{ unassessed: !d.assessed }">
                    <template v-if="d.assessed"><FxNumber :value="Number(d.score)" /></template>
                    <template v-else>—</template>
                  </span>
                </div>
              </div>
            </div>
            <!-- 悬停能力 → 背景虚化，树根从该能力节点向四周蔓延生长
                 （主干→中段→梢段逐级变细 + 关节旁生小须），
                 末端挂一级知识点的「果子」，果子大小随权重变化 -->
            <template v-if="hoverDim && rootOrigin && hoverFruits.length">
              <svg
                :key="hoverDim.id"
                class="p-roots"
                :viewBox="`0 0 ${wrapSize.w.toFixed(0)} ${wrapSize.h.toFixed(0)}`"
                aria-hidden="true"
              >
                <template v-for="r in hoverRoots" :key="'rt' + r.i">
                  <path
                    v-for="(s, si) in r.segs"
                    :key="'s' + si"
                    :d="s.d"
                    pathLength="1"
                    class="p-root fx-grow"
                    :style="{ strokeWidth: s.sw + 'px', opacity: s.op, animationDelay: s.dl + 'ms' }"
                    fill="none"
                  />
                  <path
                    v-for="(t, ti) in r.twigs"
                    :key="'w' + ti"
                    :d="t.d"
                    pathLength="1"
                    class="p-root p-root-twig fx-grow"
                    :style="{ animationDelay: t.dl + 'ms' }"
                    fill="none"
                  />
                </template>
              </svg>
              <div
                v-for="f in hoverFruits"
                :key="'fr' + f.id"
                class="p-fruit"
                :style="{ left: f.x + 'px', top: f.y + 'px' }"
              >
                <!-- fx-pop 放内层：keyframes 的 transform 会整体覆盖，不能与外层 translate(-50%,-50%) 叠在同一元素 -->
                <div
                  class="p-fruit-in fx-pop"
                  :style="{
                    '--fx-i': f.i,
                    animationDelay: f.i * 90 + 430 + 'ms',
                    borderColor: 'rgba(8, 145, 178, ' + (0.3 + f.rel * 0.35).toFixed(2) + ')',
                    boxShadow: '0 ' + (3 + f.rel * 4).toFixed(1) + 'px ' + (10 + f.rel * 8).toFixed(0) + 'px rgba(15, 23, 42, ' + (0.1 + f.rel * 0.08).toFixed(2) + ')',
                  }"
                >
                  <i
                    class="p-fruit-knob"
                    :style="{ width: 8 + f.rel * 9 + 'px', height: 8 + f.rel * 9 + 'px' }"
                  />
                  <span class="p-fruit-name" :style="{ fontSize: 10.5 + f.rel * 2.5 + 'px' }">{{ f.name }}</span>
                  <span class="p-fruit-w" :style="{ fontSize: 11 + f.rel * 4 + 'px' }">{{ fmtW(f.weight) }}%</span>
                </div>
              </div>
            </template>
            <div v-else-if="hoverDim" class="p-root-empty fx-fade">
              该能力下还没有挂接知识点。去「完整图谱」把知识点连到这个能力上。
            </div>
          </div>
        </div>
      </section>

      <!-- 右栏：panel-card + Pentagram（四角彩条卡 + 中心「课」） -->
      <section class="cap-card cap-panel cap-col-5c">
        <div class="p-panel-head">
          <span>课赛证岗研（5C 育人）</span>
          <button class="p-panel-link p-swarm-link" type="button" title="进入 5C 专家团工作台" @click="goSwarm()">
            专家团详情 →
          </button>
        </div>
        <div class="p-panel-content">
          <div v-if="!openCatData" class="p-mindmap">
            <div class="p-ring" />
            <div class="p-center">
              <div class="p-center-zh">课</div>
              <div class="p-center-en"><span class="hl">C</span>lass</div>
            </div>
            <span class="p-label tl">课岗融汇</span>
            <span class="p-label tr">课证融通</span>
            <span class="p-label bl">课研融合</span>
            <span class="p-label br">课赛融促</span>
            <i class="p-line tl" />
            <i class="p-line tr" />
            <i class="p-line bl" />
            <i class="p-line br" />

            <div
              v-for="(slot, si) in cornerCats"
              :key="slot.pos"
              class="p-5c-card fx-pop"
              :class="[slot.cls, slot.pos]"
              :style="{ '--fx-i': si }"
              role="button"
              tabindex="0"
              @click="toggleCat(slot.cat?.id)"
              @keydown.enter="toggleCat(slot.cat?.id)"
            >
              <div class="p-5c-bar" />
              <div class="p-5c-head">
                <span class="p-5c-glyph">{{ slot.glyph }}</span>
                <span class="p-5c-en" v-html="slot.en" />
              </div>
              <div class="p-5c-body">
                <ul>
                  <li v-for="o in (slot.cat?.items || []).slice(0, 6)" :key="o.id">
                    <div class="p-5c-row">
                      <span class="p-5c-title">{{ o.title }}</span>
                      <span class="p-5c-score" :class="scoreClass(itemScore(o))"><FxNumber :value="itemScore(o)" suffix="%" /></span>
                    </div>
                    <div class="p-5c-line">
                      <i class="p-5c-fill fx-bar" :class="scoreClass(itemScore(o))" :style="{ width: itemScore(o) + '%' }" />
                    </div>
                  </li>
                  <li v-if="!slot.cat || !slot.cat.items.length" class="p-5c-empty">学科包未声明条目</li>
                  <li v-if="(slot.cat?.items || []).length > 6" class="p-5c-more">
                    还有 {{ (slot.cat?.items || []).length - 6 }} 项，点卡片查看全部 →
                  </li>
                </ul>
              </div>
            </div>
          </div>

          <!-- 点卡片：右栏内切到该分类详情（参考 Pentagram 的 module-detail） -->
          <div v-else class="p-detail">
            <div class="p-detail-top">
              <button class="p-back" type="button" @click="openCat = ''">← 返回</button>
              <!-- 对标参考站 5C 详情页右上角「智能推荐」：按当前分类 + 真实学情生成建议 -->
              <div class="p-detail-actions">
                <button
                  v-if="!needLogin"
                  class="p-recmd"
                  type="button"
                  title="根据本分类的 5C 目标与你的能力分生成个性化建议"
                  @click="recommendOpen = true"
                >✦ 智能推荐</button>
                <button
                  class="p-recmd p-swarm-in"
                  type="button"
                  title="进入该通道的多智能体专家团：联网探查、协作问答、评审报告"
                  @click="goSwarm(openCat)"
                >专家团 →</button>
              </div>
            </div>
            <div class="p-detail-head">
              <span class="p-detail-glyph">{{ String(openCatData.label).slice(0, 1) }}</span>
              <b>{{ openCatData.label }}</b>
              <span class="p-detail-count">{{ openCatData.items.length }} 项 · {{ openCatData.unlocked }}/{{ openCatData.total }} 已达成</span>
            </div>
            <div class="p-detail-body">
              <div v-for="(o, oi) in openCatData.items" :key="o.id" class="p-detail-item fx-rise" :class="{ done: o.unlocked }" :style="{ '--fx-i': oi }">
                <span class="p-detail-status">{{ o.unlocked ? '✓' : '○' }}</span>
                <div class="p-detail-info">
                  <div class="p-detail-row">
                    <b>{{ o.title }}</b>
                    <span class="p-detail-score" :class="scoreClass(itemScore(o))"><template v-if="o.unlocked">已达成</template><FxNumber v-else :value="itemScore(o)" suffix="%" /></span>
                  </div>
                  <p v-if="o.meta" class="p-detail-desc">{{ o.meta }}</p>
                  <div class="p-detail-bar"><i class="fx-bar" :style="{ width: itemScore(o) + '%' }" /></div>
                  <div v-if="o.matchDetail?.length" class="p-detail-reqs">
                    <span v-for="d in o.matchDetail" :key="d.dim" class="p-detail-req" :class="{ miss: d.gap > 0 }">
                      {{ dimName(d.dim) }} {{ d.actual }} / {{ d.required }}
                    </span>
                  </div>
                  <details v-if="o.plan && o.plan.steps.length" class="p-plan">
                    <summary><Target :size="11" :stroke-width="2" /> 补齐清单：再补 {{ o.plan.steps.length }} 关可达标</summary>
                    <div v-for="(s, si) in o.plan.steps" :key="s.task_id" class="p-plan-step">
                      <span class="p-plan-idx">{{ Number(si) + 1 }}</span>
                      <b>{{ s.task_id }}</b>
                      <span class="p-plan-name">{{ s.name }}</span>
                      <button class="p-plan-go" type="button" @click="goTask(s.task_id)">去做 →</button>
                    </div>
                  </details>
                </div>
              </div>
              <p v-if="!openCatData.items.length" class="p-detail-empty">学科包未声明该通道条目。</p>
            </div>
          </div>
        </div>
      </section>
    </main>
  </div>

  <SmartRecommendModal
    :open="recommendOpen"
    :course-id="courseId || String(manifest?.course?.id || '')"
    :category="openCat"
    :category-label="openCatData?.label || '5C'"
    @close="recommendOpen = false"
  />
</template>

<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getCourseLeaderboard, getOutcomes, getProgress } from '@/api/course'
import {
  Award, BookOpen, Briefcase, FlaskConical, Network, Shapes, Target, Trophy,
} from 'lucide-vue-next'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { useGraphGuidance } from '@/composables/useGraphGuidance'
import { resolveBadgeUrl } from '@/data/badgeUrl'
import SmartRecommendModal from '@/components/common/SmartRecommendModal.vue'

const route = useRoute()
const router = useRouter()
const { manifest, loading, error, load, forbidden, courseMissing } = useSubjectPack()

const progress = ref<any>(null)
const outcomeRes = ref<any>(null)
/** 没拿到个人数据（未登录 / 接口失败）时为 true */
const needLogin = ref(false)
const selected = ref<any>(null)
/** 当前点开的 5C 分类（一次只展开一个，详情区在卡片网格下方） */
const openCat = ref<string>('')
/** 5C 分类详情页的「智能推荐」弹窗；切分类时关掉，避免旧分类的建议留着 */
const recommendOpen = ref(false)
watch(() => openCat.value, () => { recommendOpen.value = false })
function toggleCat(id: string) {
  openCat.value = openCat.value === id ? '' : id
}
/** 5C 专家团工作台：卡片原有的「本模块内展开」不变，详情按钮才跳独立页。
 *  传了 cat 就直达该通道专家团，不传则进选团页。 */
function goSwarm(cat?: string) {
  const cid = courseId.value || String(manifest.value?.course?.id || '')
  if (!cid) { router.push('/courses'); return }
  router.push({
    name: 'FiveCAgent',
    params: { courseId: cid, ...(cat ? { category: cat } : {}) },
  })
}
/** 知识小岛：能力值驱动的肉鸽小游戏，能力值只读、题目纯练习不入账 */
function goRogue() {
  const cid = courseId.value || String(manifest.value?.course?.id || '')
  if (!cid) { router.push('/courses'); return }
  router.push({ name: 'Rogue', params: { courseId: cid } })
}
const filter = ref<string>('all')

const courseId = computed(() => String(route.params.courseId || '') || undefined)
const course = computed(() => manifest.value?.course ?? null)
const edges = computed<any[]>(() => manifest.value?.knowledge?.edges ?? [])
const rawNodes = computed<any[]>(() => manifest.value?.knowledge?.nodes ?? [])
const taskNodeMap = computed<Record<string, string[]>>(() => manifest.value?.knowledge?.task_node_map ?? {})
const completedTasks = computed<string[]>(() => progress.value?.completed_tasks ?? [])
const totalTasks = computed(() =>
  (manifest.value?.levels ?? []).reduce((n: number, lv: any) => n + (lv.tasks ?? []).length, 0),
)

// ---------------- 闯关进度（阶梯） ----------------
const levels = computed<any[]>(() => manifest.value?.levels ?? [])
function doneInLevel(lv: any): number {
  return (lv?.tasks ?? []).filter((t: any) => completedTasks.value.includes(t.id)).length
}
/** 当前在第几关：第一个还没做完的关；全做完就是最后一关 */
const currentLevelNo = computed(() => {
  const list = levels.value
  if (!list.length) return 1
  for (const lv of list) {
    if (doneInLevel(lv) < (lv.tasks ?? []).length) return lv.lv
  }
  return list[list.length - 1].lv
})

/** 前置关系（prerequisite 边）驱动的判定，与闯关页共用同一套规则 */
const { blockedNodeIds, blockedReasonOfNode } = useGraphGuidance(manifest, completedTasks)

/** 从图谱跳到闯关页的指定任务（去补前置） */
function goTask(taskId: string) {
  const cid = courseId.value || manifest.value?.course?.id || ''
  if (!cid || !taskId) return
  void router.push({ path: '/play/' + cid, query: { task: taskId } })
}

/** 任务 id -> 任务名（从 levels 里取） */
const taskNames = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  for (const lv of manifest.value?.levels ?? []) {
    for (const t of lv.tasks ?? []) out[t.id] = t.name || t.id
  }
  return out
})
/** dim id -> 当前分值。未测评不填 0 —— 由 assessedMap 决定显示「未测评」。 */
const abilityMap = computed<Record<string, number>>(() => {
  const out: Record<string, number> = {}
  const states = progress.value?.ability_states ?? {}
  for (const d of progress.value?.abilities ?? []) {
    const st = states[d.id]
    // 三态优先：assessed=false 时 value 为 null，存 null 让 UI 走未测评分支
    out[d.id] = st ? (st.assessed ? Number(st.value ?? 0) : null as any) : (Number(d.score) || 0)
  }
  for (const d of outcomeRes.value?.abilities ? Object.keys(outcomeRes.value.abilities) : []) {
    if (out[d] === undefined) out[d] = Number(outcomeRes.value.abilities[d]) || 0
  }
  return out
})
/** dim id -> 是否真有作答证据（用于雷达虚线轴与图例「未测评」） */
const assessedMap = computed<Record<string, boolean>>(() => {
  const out: Record<string, boolean> = {}
  const states = progress.value?.ability_states ?? {}
  for (const d of progress.value?.abilities ?? []) {
    out[d.id] = states[d.id] ? !!states[d.id].assessed : true
  }
  return out
})

/** 每个能力的支撑任务数与权重合计（来自 task_ability 权重矩阵） */
const dimSupport = computed<Record<string, { tasks: number; weight: number }>>(() => {
  const out: Record<string, { tasks: number; weight: number }> = {}
  const ta = manifest.value?.task_ability ?? {}
  for (const tid of Object.keys(ta)) {
    for (const dim of Object.keys(ta[tid] ?? {})) {
      if (!out[dim]) out[dim] = { tasks: 0, weight: 0 }
      out[dim].tasks += 1
      out[dim].weight += Number(ta[tid][dim]) || 0
    }
  }
  for (const k of Object.keys(out)) out[k].weight = Math.round(out[k].weight * 100) / 100
  return out
})

const dims = computed<any[]>(() =>
  (manifest.value?.ability_dims ?? []).map((d: any) => ({
    id: d.id,
    name: d.name,
    // 短名：雷达轴标签只有 60px 宽，长能力名会被截成"能够说清数据"这种半句
    short: d.short || '',
    desc: d.desc,
    score: abilityMap.value[d.id] ?? 0,
    assessed: assessedMap.value[d.id] !== false,
    tasks: dimSupport.value[d.id]?.tasks ?? 0,
    weight: dimSupport.value[d.id]?.weight ?? 0,
  }))
)
function dimName(id: string): string {
  return dims.value.find((d) => d.id === id)?.name ?? id
}

// ------------------------------------------------------------------ 雷达
const radarSize = 300
const radarC = { x: 150, y: 150 }
const radarR = 104
// 标签画在半径的 1.19 倍处，viewBox 不留白的话最左/最右的标签会被裁掉
// （"组合计数"曾只渲染成"合计数"）。四边各留 34 的边距，圆心仍是 (150,150)。
const radarView = '-34 -34 368 368'
const ringList = [0.25, 0.5, 0.75, 1]
function polar(i: number, n: number, k: number) {
  const ang = -Math.PI / 2 + (i * 2 * Math.PI) / Math.max(1, n)
  return { x: radarC.x + Math.cos(ang) * radarR * k, y: radarC.y + Math.sin(ang) * radarR * k }
}
function ringPoints(k: number): string {
  const n = Math.max(3, dims.value.length)
  const pts: string[] = []
  for (let i = 0; i < n; i++) {
    const p = polar(i, n, k)
    pts.push(p.x.toFixed(1) + ',' + p.y.toFixed(1))
  }
  return pts.join(' ')
}
const axisList = computed(() => {
  const n = Math.max(3, dims.value.length)
  const out: any[] = []
  for (let i = 0; i < n; i++) {
    const p = polar(i, n, 1)
    const dim = dims.value[i]
    out.push({ i, x: p.x, y: p.y, unassessed: dim ? !dim.assessed : false })
  }
  return out
})
const dimPoints = computed(() =>
  dims.value.map((d, i) => {
    const k = Math.max(0.04, Math.min(1, (d.score || 0) / 100))
    const p = polar(i, dims.value.length, k)
    const l = polar(i, dims.value.length, 1.19)
    const anchor = Math.abs(l.x - radarC.x) < 8 ? 'middle' : l.x > radarC.x ? 'start' : 'end'
    // 有短名用短名，没有才退到截前 6 字（截断会切出"能够说清数据"这种半句）
    return { id: d.id, x: p.x, y: p.y, lx: l.x, ly: l.y, anchor, short: d.short || d.name.slice(0, 6), assessed: d.assessed }
  })
)
/** 雷达多边形只连「有证据」的维度；未测评不画点，避免把"没测"读成 0 分。
 *  全未测评时 hasScore=false，走空态文案。 */
const valuePoints = computed(() =>
  dimPoints.value
    .filter((p) => p.assessed)
    .map((p) => p.x.toFixed(1) + ',' + p.y.toFixed(1))
    .join(' ')
)
/** 有没有任何一项拿过分：没有就别画那团缩在圆心的虚线多边形 */
const hasScore = computed(() => dims.value.some((d) => d.assessed))

// ------------------------------------------------- 雷达悬停：树根扩散 + 果子
/** 当前悬停的能力维度 id；空串 = 未悬停 */
const hoverDimId = ref('')
const hoverDim = computed(() => dims.value.find((d) => d.id === hoverDimId.value) || null)

const radarEl = ref<SVGSVGElement | null>(null)
const wrapEl = ref<HTMLElement | null>(null)
/** 树根起点：悬停能力在 .p-radar-wrap 内的像素坐标 */
const rootOrigin = ref<{ x: number; y: number } | null>(null)
const wrapSize = ref({ w: 0, h: 0 })

/**
 * 能力 → 一级知识点（直接子节点）权重。数据源与教师端画布同源（pack.knowledge）：
 * 权重取 node.weight，没设置过的按等分摊（与 StudioView.weightOf 同一口径），只读不改数。
 * 新工作流课程 dim.id 就是图谱根节点 id；旧课（两套 id）按名回退匹配。
 */
const dimTree = computed<Record<string, { id: string; name: string; weight: number }[]>>(() => {
  const raw = rawNodes.value
  const kidsOf = (pid: string) => raw.filter((n) => n.parent === pid)
  const share = (n: any, siblings: any[]) =>
    typeof n.weight === 'number'
      ? Math.round(n.weight * 10) / 10
      : Math.round((100 / Math.max(1, siblings.length)) * 10) / 10
  const out: Record<string, any[]> = {}
  for (const d of dims.value) {
    let root = raw.find((n) => !n.parent && n.id === d.id)
    if (!root) root = raw.find((n) => !n.parent && n.name && n.name === d.name)
    const cs = kidsOf(root ? root.id : d.id)
    out[d.id] = cs.map((c) => ({ id: c.id, name: c.name || c.id, weight: share(c, cs) }))
  }
  return out
})

/** 悬停能力：把雷达 viewBox 坐标换算成 wrap 内像素坐标，作为树根起点 */
function enterDim(id: string) {
  hoverDimId.value = id
  const svg = radarEl.value
  const wrap = wrapEl.value
  const p = dimPoints.value.find((q) => q.id === id)
  if (!svg || !wrap || !p) { rootOrigin.value = null; return }
  const sr = svg.getBoundingClientRect()
  const wr = wrap.getBoundingClientRect()
  // radarView = '-34 -34 368 368'，渲染宽度 sr.width 对应 368 个单位
  const scale = sr.width / 368
  wrapSize.value = { w: wr.width, h: wr.height }
  rootOrigin.value = {
    x: (p.lx + 34) * scale + (sr.left - wr.left),
    y: (p.ly + 34) * scale + (sr.top - wr.top),
  }
}

/**
 * 果子（一级知识点）位置：从树根起点朝面板中心方向为基准，
 * 扇形均匀展开；再做两轮相邻果子防重叠推挤（大果子需要更多空间）。
 * 每颗果子按权重归一化出 rel∈[0,1]，驱动果子大小。
 */
const hoverFruits = computed(() => {
  const o = rootOrigin.value
  const { w, h } = wrapSize.value
  const list = hoverDim.value ? (dimTree.value[hoverDim.value.id] || []) : []
  if (!o || !w || !h || !list.length) return []
  const n = list.length
  const toC = Math.atan2(h / 2 - o.y, w / 2 - o.x)
  const spread = Math.min(Math.PI * 1.5, Math.max(0.9, n * 0.6))
  const r = Math.min(w, h) * 0.34 + Math.min(50, n * 6)
  const pts = list.map((c: any, i: number) => {
    const a = toC + (n === 1 ? 0 : (i / (n - 1) - 0.5) * spread)
    return {
      id: c.id, name: c.name, weight: c.weight, i, rel: 0.5,
      x: o.x + Math.cos(a) * r,
      y: o.y + Math.sin(a) * r,
    }
  })
  // 防重叠：靠得太近的果子沿连线互相推开（大果间距要求更大）
  const weights = pts.map((p) => p.weight)
  const maxW = Math.max(...weights)
  const minW = Math.min(...weights)
  for (let it = 0; it < 3; it++) {
    for (let a = 0; a < n; a++) {
      for (let b = a + 1; b < n; b++) {
        const pa = pts[a]
        const pb = pts[b]
        const dx = pb.x - pa.x
        const dy = pb.y - pa.y
        const dist = Math.max(1, Math.hypot(dx, dy))
        const need = 92 - (weights[a] + weights[b]) * 0.12
        if (dist < need) {
          const push = (need - dist) / 2
          const ux = dx / dist
          const uy = dy / dist
          pa.x -= ux * push
          pa.y -= uy * push
          pb.x += ux * push
          pb.y += uy * push
        }
      }
    }
  }
  for (const p of pts) {
    p.x = Math.max(70, Math.min(w - 70, p.x))
    p.y = Math.max(30, Math.min(h - 30, p.y))
    // 大小随权重：以本组最大/最小为基准归一化（全相等时取中档）
    p.rel = maxW === minW ? 0.5 : (p.weight - minW) / (maxW - minW)
  }
  return pts
})

/** 确定性摆动（不用 Math.random，重渲染不抖） */
function wob(seed: number, k: number): number {
  return Math.sin(seed * 2.7 + k * 4.13)
}

/**
 * 根须结构：主干 → 中段 → 梢段，三段逐级变细、逐段错峰生长；
 * 关节点带确定性摆动，再从关节旁生 1~2 条小须——营造蔓延感。
 */
const hoverRoots = computed(() => {
  const o = rootOrigin.value
  const fruits = hoverFruits.value
  if (!o || !fruits.length) return []
  return fruits.map((f, i) => {
    const dx = f.x - o.x
    const dy = f.y - o.y
    const len = Math.max(1, Math.hypot(dx, dy))
    const ux = dx / len
    const uy = dy / len
    const px = -uy
    const py = ux
    const j1 = { x: o.x + dx * 0.36 + px * wob(i, 1) * len * 0.09, y: o.y + dy * 0.36 + py * wob(i, 1) * len * 0.09 }
    const j2 = { x: o.x + dx * 0.66 + px * wob(i, 2) * len * 0.07, y: o.y + dy * 0.66 + py * wob(i, 2) * len * 0.07 }
    const q = (a: { x: number; y: number }, b: { x: number; y: number }, k: number, amp: number) => {
      const mx = (a.x + b.x) / 2 + px * wob(i + 3, k) * amp
      const my = (a.y + b.y) / 2 + py * wob(i + 3, k) * amp
      return `M ${a.x.toFixed(1)} ${a.y.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)}, ${b.x.toFixed(1)} ${b.y.toFixed(1)}`
    }
    const base = i * 90
    const segs = [
      { d: q(o, j1, 1, 4), sw: 3.0, op: 0.95, dl: base },
      { d: q(j1, j2, 2, 4), sw: 2.1, op: 0.85, dl: base + 130 },
      { d: q(j2, f, 3, 3.5), sw: 1.3, op: 0.75, dl: base + 260 },
    ]
    // 旁生小须：从两个关节各伸一条短须，方向在主根两侧交替，像根毛
    const twig = (j: { x: number; y: number }, side: number, ratio: number, k: number) => {
      const tl = Math.max(10, Math.min(22, len * ratio))
      const ang = Math.atan2(uy, ux) + side * (0.9 + wob(i, k) * 0.3)
      const ex = j.x + Math.cos(ang) * tl
      const ey = j.y + Math.sin(ang) * tl
      const mx = j.x + Math.cos(ang) * tl * 0.5 + px * wob(i, k) * 4
      const my = j.y + Math.sin(ang) * tl * 0.5 + py * wob(i, k) * 4
      return `M ${j.x.toFixed(1)} ${j.y.toFixed(1)} Q ${mx.toFixed(1)} ${my.toFixed(1)}, ${ex.toFixed(1)} ${ey.toFixed(1)}`
    }
    const twigs = [
      { d: twig(j1, i % 2 ? 1 : -1, 0.15, 1), dl: base + 210 },
      { d: twig(j2, i % 2 ? -1 : 1, 0.12, 2), dl: base + 330 },
    ]
    return { i, segs, twigs, fruit: f }
  })
})
/** 权重显示：整数不带小数点，小数最多留 1 位 */
function fmtW(w: number): string {
  return Number.isInteger(w) ? String(w) : w.toFixed(1)
}

// ------------------------------------------------------------------ 图谱
const nodes = computed<any[]>(() =>
  rawNodes.value.map((n: any) => {
    const tasks = Object.keys(taskNodeMap.value).filter((tid) => (taskNodeMap.value[tid] ?? []).includes(n.id))
    const doneTasks = tasks.filter((tid) => completedTasks.value.includes(tid))
    const state = tasks.length && doneTasks.length === tasks.length ? 'mastered' : doneTasks.length ? 'learning' : 'todo'
    // 前置还没掌握：只在"还没掌握这个知识点"时才标 —— 已掌握就没必要提醒了
    const blocked = state !== 'mastered' && blockedNodeIds.value.has(n.id)
    return {
      id: n.id,
      name: n.name,
      short: String(n.name || n.id).slice(0, 7),
      description: n.description || '',
      goal: n.goal || '',
      parent: n.parent || null,
      chapter: n.chapter ?? null,
      resources: n.resources ?? [],
      tasks: tasks.map((tid) => ({ id: tid, name: taskNames.value[tid] ?? '', done: completedTasks.value.includes(tid) })),
      state,
      blocked,
      blockedBy: blocked ? blockedReasonOfNode(n.id) : [],
      icon: (n.resources ?? []).length ? '▣' : state === 'mastered' ? '✓' : state === 'learning' ? '◐' : '○',
    }
  })
)
const stateMap = computed<Record<string, string>>(() => {
  const out: Record<string, string> = {}
  for (const n of nodes.value) out[n.id] = n.state
  return out
})
function countOf(id: string): number {
  if (id === 'blocked') return nodes.value.filter((n) => n.blocked).length
  return nodes.value.filter((n) => n.state === id).length
}
function stateLabel(s: string): string {
  return s === 'mastered' ? '已掌握' : s === 'learning' ? '学习中' : '未开始'
}

/** 层级深度：优先 parent 链，其次 chapter，再次 0 */
function depthOf(id: string): number {
  const byId: Record<string, any> = {}
  for (const n of rawNodes.value) byId[n.id] = n
  let d = 0
  let cur = byId[id]
  const seen: Record<string, boolean> = {}
  while (cur && cur.parent && byId[cur.parent] && !seen[cur.id]) {
    seen[cur.id] = true
    d += 1
    cur = byId[cur.parent]
  }
  if (d === 0 && cur && typeof cur.chapter === 'number' && cur.chapter > 1) d = Math.min(2, cur.chapter - 1)
  return Math.min(d, 6)
}

// ---------------------------------------------------------------------------
// 图谱增强：节点搜索 / 着色模式（掌握状态·章节·能力维度）/ 导出 PNG
// ---------------------------------------------------------------------------

/** 着色模式的调色板（章节、维度共用；按出现顺序取色，保证同色=同类） */
const palette = ['#111827', '#374151', '#22D3EE', '#6B7280', '#374151', '#5EEAD4', '#84CC16', '#6B7280']

const colorMode = ref<'state' | 'chapter' | 'ability'>('state')
const colorModes = [
  { id: 'state', label: '按掌握状态' },
  { id: 'chapter', label: '按章节' },
  { id: 'ability', label: '按能力维度' },
] as const

/** 章节列表（按章节号排序，颜色按顺序分配） */
const chapterList = computed<number[]>(() =>
  [...new Set(nodes.value.map((n: any) => n.chapter).filter((c: any) => typeof c === 'number'))].sort(
    (a: number, b: number) => a - b
  )
)

/** 每个知识点的"主要能力维度"：它关联任务的 task_ability 权重合计最大的那个维度 */
const dimOfNode = computed<Record<string, string>>(() => {
  const ta = manifest.value?.task_ability ?? {}
  const out: Record<string, string> = {}
  for (const n of nodes.value) {
    const sum: Record<string, number> = {}
    for (const t of n.tasks) {
      const w = ta[t.id] ?? {}
      for (const d of Object.keys(w)) sum[d] = (sum[d] ?? 0) + Number(w[d])
    }
    const best = Object.keys(sum).sort((a, b) => sum[b] - sum[a])[0]
    if (best) out[n.id] = best
  }
  return out
})

const dimIndex = computed<Record<string, number>>(() => {
  const out: Record<string, number> = {}
  dims.value.forEach((d: any, i: number) => (out[d.id] = i))
  return out
})

/** 非"掌握状态"模式下，节点填充色由这里给；返回 undefined 表示交给 CSS 的 data-state 上色 */
function nodeFill(n: any): string | undefined {
  if (colorMode.value === 'chapter') {
    const i = chapterList.value.indexOf(n.chapter)
    return i < 0 ? '#6B8A82' : palette[i % palette.length]
  }
  if (colorMode.value === 'ability') {
    const d = dimOfNode.value[n.id]
    const i = d ? dimIndex.value[d] ?? -1 : -1
    return i < 0 ? '#6B8A82' : palette[i % palette.length]
  }
  return undefined
}

/** 图例随模式变（掌握状态仍然是那 4 条） */
const legendItems = computed<{ color?: string; label: string }[]>(() => {
  if (colorMode.value === 'chapter') {
    return chapterList.value.map((c: number, i: number) => ({
      color: palette[i % palette.length],
      label: '第 ' + c + ' 章',
    }))
  }
  if (colorMode.value === 'ability') {
    return dims.value.map((d: any, i: number) => ({ color: palette[i % palette.length], label: d.name }))
  }
  return []
})

/** 节点搜索：命中 id / 名称 / 描述 / 目标。命中的高亮，没命中的压暗（布局不动，位置才不会有"跳变"） */
const q = ref('')
const hits = computed<any[]>(() => {
  const kw = q.value.trim().toLowerCase()
  if (!kw) return []
  return nodes.value.filter((n: any) =>
    [n.id, n.name, n.description, n.goal].some((v: any) => String(v || '').toLowerCase().includes(kw))
  )
})
const hitIds = computed(() => new Set(hits.value.map((n: any) => n.id)))
function isHit(id: string): boolean {
  return !!q.value.trim() && hitIds.value.has(id)
}
function isDimmed(id: string): boolean {
  return !!q.value.trim() && !hitIds.value.has(id)
}

// ---------------------------------------------------------------------------
// 导出 PNG（教学汇报常用）：把 SVG 内联样式后画进 canvas
// ---------------------------------------------------------------------------

const exportMsg = ref('')
const exportBusy = ref(false)

/** 需要内联到序列化 SVG 上的样式（scoped CSS 不会跟着 cloneNode 走） */
const EXPORT_STYLE_PROPS = [
  'fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-dasharray', 'stroke-opacity',
  'opacity', 'font-size', 'font-family', 'font-weight', 'text-anchor', 'dominant-baseline',
]

function inlineStyles(orig: Element, clone: Element) {
  const o = [orig, ...Array.from(orig.querySelectorAll('*'))]
  const c = [clone, ...Array.from(clone.querySelectorAll('*'))]
  for (let i = 0; i < o.length && i < c.length; i++) {
    const cs = window.getComputedStyle(o[i])
    const el = c[i] as HTMLElement
    let css = ''
    for (const prop of EXPORT_STYLE_PROPS) {
      const v = cs.getPropertyValue(prop)
      if (v && v !== 'none' && v !== 'normal' && v !== 'auto') css += prop + ':' + v + ';'
    }
    if (css) el.setAttribute('style', css)
    el.removeAttribute('class')
  }
}

async function exportPng() {
  exportMsg.value = ''
  exportBusy.value = true
  try {
    const svg = document.querySelector('.cap-graph-svg') as SVGSVGElement | null
    if (!svg) throw new Error('找不到图谱 SVG')
    const w = graphW.value
    const h = graphH.value
    const clone = svg.cloneNode(true) as SVGSVGElement
    inlineStyles(svg, clone)
    clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg')
    clone.setAttribute('width', String(w))
    clone.setAttribute('height', String(h))
    clone.setAttribute('viewBox', '0 0 ' + w + ' ' + h)
    // 深色底：PNG 里透明背景在大屏投影上会变成一片白字
    const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
    bg.setAttribute('x', '0')
    bg.setAttribute('y', '0')
    bg.setAttribute('width', String(w))
    bg.setAttribute('height', String(h))
    bg.setAttribute('fill', getComputedStyle(document.body).backgroundColor || '#FFFFFF')
    clone.insertBefore(bg, clone.firstChild)
    const svgText = new XMLSerializer().serializeToString(clone)
    const url = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svgText)
    const img = new Image()
    const scale = 2 // 2 倍图，投到 1080p 也不糊
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve()
      img.onerror = () => reject(new Error('SVG 转图片失败'))
      img.src = url
    })
    const canvas = document.createElement('canvas')
    canvas.width = w * scale
    canvas.height = h * scale
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('当前环境不支持 canvas（无法导出 PNG）')
    ctx.fillStyle = getComputedStyle(document.body).backgroundColor || '#FFFFFF'
    ctx.fillRect(0, 0, canvas.width, canvas.height)
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height)
    const blob = await new Promise<Blob | null>((resolve) => {
      if (canvas.toBlob) canvas.toBlob((b) => resolve(b), 'image/png')
      else resolve(null)
    })
    if (!blob) throw new Error('当前环境不支持导出 PNG')
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = '能力图谱-' + (courseId.value || 'course') + '.png'
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(a.href), 4000)
    exportMsg.value = '已导出 ' + canvas.width + '×' + canvas.height + ' PNG（' + Math.round(blob.size / 1024) + ' KB）'
  } catch (e: any) {
    exportMsg.value = '导出失败：' + String(e?.message || e)
  } finally {
    exportBusy.value = false
  }
}

const layout = computed(() => {
  const gapX = 226
  const gapY = 76
  const padX = 64
  const padY = 44
  // 一列一章：29 个知识点摊到 5 列，而不是按 parent 深度全挤进一列
  // （旧算法里十几个节点同列，图就成了又窄又长的一坨，这也是"形式难以接受"的根因）。
  const useChapter = chapterList.value.length > 0
  const colOf = (n: any): number => {
    if (useChapter) return typeof n.chapter === 'number' ? n.chapter : 999
    return depthOf(n.id)
  }
  const byCol: Record<number, any[]> = {}
  for (const n of nodes.value) {
    const c = colOf(n)
    ;(byCol[c] = byCol[c] || []).push(n)
  }
  const cols = Object.keys(byCol).map(Number).sort((a, b) => a - b)
  // 列内让"更靠底层/先修"的先出现，读起来有方向感
  for (const c of cols) {
    byCol[c].sort(
      (a, b) =>
        depthOf(a.id) - depthOf(b.id) ||
        String(a.name).localeCompare(String(b.name), 'zh')
    )
  }
  const maxRows = Math.max(1, ...cols.map((c) => byCol[c].length))
  const w = padX * 2 + Math.max(1, cols.length - 1) * gapX + 60
  const h = padY * 2 + (maxRows - 1) * gapY + 40
  const pos: Record<string, { x: number; y: number }> = {}
  cols.forEach((c, ci) => {
    const list = byCol[c]
    const colH = (list.length - 1) * gapY
    const top = (h - colH) / 2
    list.forEach((n, i) => {
      pos[n.id] = { x: padX + ci * gapX, y: top + i * gapY }
    })
  })
  return { pos, w: Math.round(w), h: Math.round(Math.max(h, 260)) }
})
const graphW = computed(() => layout.value.w)
const graphH = computed(() => layout.value.h)
const graphView = computed(() => '0 0 ' + graphW.value + ' ' + graphH.value)

const nodesLayout = computed<any[]>(() =>
  nodes.value
    .filter((n) => layout.value.pos[n.id])
    .map((n) => ({ ...n, x: layout.value.pos[n.id].x, y: layout.value.pos[n.id].y }))
)
const visibleNodes = computed(() => {
  if (filter.value === 'all') return nodesLayout.value
  // 「前置未掌握」是叠加在状态之上的标记（未开始/学习中都可能被前置卡住）
  if (filter.value === 'blocked') return nodesLayout.value.filter((n) => n.blocked)
  return nodesLayout.value.filter((n) => n.state === filter.value)
})
/** 中栏平时按章节分组展示知识点（横排卡片，不再挤进一张纵向 SVG） */
const chipNodes = computed<any[]>(() => {
  if (filter.value === 'all') return nodes.value
  if (filter.value === 'blocked') return nodes.value.filter((n: any) => n.blocked)
  return nodes.value.filter((n: any) => n.state === filter.value)
})
const chapterGroups = computed<{ key: string; label: string; nodes: any[] }[]>(() => {
  const byCh: Record<string, any[]> = {}
  for (const n of chipNodes.value) {
    const key = typeof n.chapter === 'number' ? String(n.chapter) : 'other'
    ;(byCh[key] = byCh[key] ?? []).push(n)
  }
  return Object.keys(byCh)
    .sort((a, b) => (a === 'other' ? 1 : b === 'other' ? -1 : Number(a) - Number(b)))
    .map((k) => ({ key: k, label: k === 'other' ? '未分章' : '第 ' + k + ' 章', nodes: byCh[k] }))
})
/** 完整图谱：跳到教师端能力图谱画布的只读版（/graph/:cid）。
 *  两端复用同一个 StudioView 组件、同一份 knowledge.nodes、同一套递归布局，
 *  能力→章→知识点 三层与权重连线都一致，不再另画一张两列树。 */
function goFullGraph() {
  router.push('/graph/' + String(route.params.courseId || ''))
}

const edgePaths = computed<any[]>(() => {
  const byId: Record<string, any> = {}
  for (const n of nodesLayout.value) byId[n.id] = n
  const out: any[] = []
  const seen: Record<string, boolean> = {}
  for (const e of edges.value) {
    const a = byId[e.source]
    const b = byId[e.target]
    if (!a || !b || seen[e.source + '-' + e.target]) continue
    seen[e.source + '-' + e.target] = true
    out.push({ k: e.source + '-' + e.target, rel: e.rel || 'related', d: linkPath(a, b) })
  }
  for (const n of nodesLayout.value) {
    const p = n.parent ? byId[n.parent] : null
    if (!p || seen[p.id + '-' + n.id]) continue
    seen[p.id + '-' + n.id] = true
    out.push({ k: p.id + '-' + n.id, rel: 'part_of', d: linkPath(p, n) })
  }
  return out
})
function linkPath(a: { x: number; y: number }, b: { x: number; y: number }): string {
  const dx = Math.max(28, (b.x - a.x) / 2)
  return 'M' + a.x + ' ' + a.y + ' C' + (a.x + dx) + ' ' + a.y + ' ' + (b.x - dx) + ' ' + b.y + ' ' + b.x + ' ' + b.y
}
function selectNode(n: any) {
  selected.value = selected.value && selected.value.id === n.id ? null : n
}
watch(nodes, () => {
  if (selected.value) selected.value = nodes.value.find((n) => n.id === selected.value.id) ?? null
})

// ------------------------------------------------------------------ 5C
/** 未登录 / 拉取失败时的兜底：5C 定义仍来自学科包，实际能力分按 0 计 */
const manifestOutcomeItems = computed<any[]>(() => {
  const ab = abilityMap.value
  return (manifest.value?.outcomes ?? []).map((o: any) => {
    const detail = Object.keys(o.requirements ?? {}).map((dim: string) => {
      const required = Number(o.requirements[dim]) || 0
      const actual = Number(ab[dim] ?? 0)
      return { dim, actual, required, gap: Math.max(0, required - actual) }
    })
    return {
      id: o.id, category: o.category, title: o.title, desc: o.desc || '', meta: o.meta || '',
      matchScore: 0, matchDetail: detail, unlocked: false,
      missing: detail.filter((x: any) => x.gap > 0), provenance: o.provenance ?? null,
    }
  })
})
const outcomeItems = computed<any[]>(() =>
  outcomeRes.value?.items?.length ? outcomeRes.value.items : manifestOutcomeItems.value
)
/**
 * 5C 分类的形制由前端统一：学科包里只保留 label/desc（教学内容），
 * 图标与颜色在这里按 id 固定，避免每门课各自 emoji + 高饱和撞色。
 */
const C5_STYLE: Record<string, { icon: any; color: string }> = {
  course: { icon: BookOpen, color: '#2a4ecc' },        // 课程：靛蓝
  competition: { icon: Trophy, color: '#b45309' },     // 竞赛：赭
  certificate: { icon: Award, color: '#15803d' },      // 证书：墨绿
  research: { icon: FlaskConical, color: '#0e7490' },  // 科研：深青
  position: { icon: Briefcase, color: '#475569' },     // 岗位：石板
}

const cats = computed<any[]>(() => {
  const meta = outcomeRes.value?.categories ?? manifest.value?.categories ?? {}
  const items = outcomeItems.value
  return Object.keys(meta).map((id) => {
    const list = items
      .filter((o: any) => o.category === id)
      .sort((a: any, b: any) => Number(b.unlocked) - Number(a.unlocked) || b.matchScore - a.matchScore)
    const style = C5_STYLE[id] ?? { icon: Shapes, color: '#5f6b80' }
    return {
      id,
      label: meta[id].label || id,
      icon: style.icon,
      color: style.color,
      desc: meta[id].desc || '',
      total: meta[id].progress?.total ?? (manifest.value?.outcomes ?? []).filter((o: any) => o.category === id).length,
      unlocked: meta[id].progress?.unlocked ?? list.filter((o: any) => o.unlocked).length,
      percent: meta[id].progress?.percent ?? 0,
      items: list,
    }
  })
})
const outcomeTotal = computed(() => cats.value.reduce((a, c) => a + c.total, 0))
const unlockedTotal = computed(() => cats.value.reduce((a, c) => a + c.unlocked, 0))

/** 「课」是 5C 的中心，其余 4 个 C 围成 2×2；哪个是课程由学科包（id / label）说了算 */
function isCoreCat(c: any): boolean {
  return /course|class/i.test(String(c?.id ?? '')) || /课程/.test(String(c?.label ?? ''))
}
const coreCat = computed<any | null>(() => {
  const hit = cats.value.find(isCoreCat)
  if (hit) return hit
  if (!cats.value.length) return null
  // 5C = 课/赛/证/研/岗：课程包没声明「课程」类时，用全部 5C 的合计当枢纽，
  // 否则中间那个「课」会直接消失，五栏变四栏 + 两个孤零零的"融通"标签。
  return {
    id: '__core__',
    label: '课',
    icon: BookOpen,
    color: '#0891b2',
    total: outcomeTotal.value,
    unlocked: unlockedTotal.value,
    percent: outcomeTotal.value ? Math.round((unlockedTotal.value / outcomeTotal.value) * 100) : 0,
    items: [],
    desc: '5C 合计',
  }
})
const outerCats = computed<any[]>(() => {
  const rest = cats.value.filter((c: any) => c !== coreCat.value)
  // 学科包没声明中心项时就把全部塞进网格，别把某一类弄丢
  return (rest.length ? rest : cats.value).slice(0, 4)
})
const openCatData = computed<any | null>(() => cats.value.find((c: any) => c.id === openCat.value) ?? null)


// ------------------------------------------------------------------ 参考站首页组件形制
/** 关卡境界名只作装饰：课程包可用 lv.realm 覆盖，没写就退到通用序列。
 *  lv.badge 是图片地址（老包里形如 /assets/badges/badge3.jpg），
 *  绝不能当文字渲染 —— 曾经把整串路径印在闯关柱形上方。 */
const REALMS = ['筑基', '结丹', '元婴', '化神', '问鼎']
function realmOf(lv: any, i: number): string {
  return String(lv?.realm || REALMS[i] || 'L' + Number(i + 1))
}
/** 学科包配了徽章就用配的，没配按序号轮用内置图。
 *  兜底也走 getBadgeUrl 的旧路径映射，避免把 5 张 jpg 再内联进本页 bundle。 */
function badgeSrc(lv: any, i: number): string {
  return resolveBadgeUrl(lv?.badge) || resolveBadgeUrl(`/assets/badges/badge${(i % 5) + 1}.jpg`)
}
function levelState(lv: any, i: number): string {
  const total = (lv?.tasks ?? []).length
  if (total > 0 && doneInLevel(lv) === total) return 'done'
  if (Number(lv?.lv) === Number(currentLevelNo.value)) return 'current'
  return 'locked'
}
/** 排行榜头像：参考 Leaderboard.vue 的 hash 取色（不是统一一个蓝底） */
const AVATAR_COLORS = [
  '#00b8d4', '#F59E0B', '#A78BFA', '#34D399', '#F87171',
  '#22D3EE', '#FBBF24', '#60A5FA', '#C084FC', '#4ADE80',
]
function avatarColor(name: any): string {
  const s = String(name ?? '')
  let h = 0
  for (let i = 0; i < s.length; i++) h = s.charCodeAt(i) + ((h << 5) - h)
  return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length]
}
function firstChar(name: any): string {
  return String(name ?? '?').slice(0, 1)
}
/** 5C 四角位置固定（参考 Pentagram.vue 的 pos-tl/tr/bl/br），
 *  标题、条目、百分比仍全部来自课程包的 categories / outcomes，不写死任何一门课。 */
const C5_SLOTS = [
  { pos: 'pos-tl', key: 'position',     glyph: '岗', en: '<span class="hl">C</span>AREER',        cls: 'c5-career' },
  { pos: 'pos-tr', key: 'certificate',  glyph: '证', en: '<span class="hl">C</span>ERTIFICATION', cls: 'c5-cert' },
  { pos: 'pos-bl', key: 'research',     glyph: '研', en: 'RESEAR<span class="hl">C</span>H',      cls: 'c5-research' },
  { pos: 'pos-br', key: 'competition',  glyph: '赛', en: '<span class="hl">C</span>ONTEST',       cls: 'c5-contest' },
]
const cornerCats = computed<any[]>(() => {
  const rest = cats.value.filter((c: any) => !isCoreCat(c))
  return C5_SLOTS.map((s, i) => ({
    ...s,
    cat: cats.value.find((c: any) => c.id === s.key) ?? rest[i] ?? cats.value[i] ?? null,
  }))
})
function itemScore(o: any): number {
  return o?.unlocked ? 100 : Math.max(0, Math.min(100, Number(o?.matchScore) || 0))
}
function scoreClass(p: number): string {
  return p >= 80 ? 'sc-high' : p >= 60 ? 'sc-mid' : 'sc-low'
}

// ------------------------------------------------------------------ 排行榜
// 参考站首页左栏下半部分是排名；这里按学科包算（旧的 /leaderboard 把 15 个数据库任务
// 写死在代码里，换学科包就不成立了，所以后端新增了 /submit/{course}/leaderboard）。
const rankScope = ref<'class' | 'global'>('class')
const rankRows = ref<any[]>([])
const rankMe = ref<any>(null)
const rankHint = ref('正在加载排行榜…')
/** 行数够多才滚动（少于一屏时静止展示）；列表复制一份实现无缝循环 */
const spinRank = computed(() => rankRows.value.length >= 6)
const rankRowsRender = computed(() =>
  spinRank.value ? [...rankRows.value, ...rankRows.value] : rankRows.value
)
/** 滚一轮的时长随行数走：每行约 2.4s，最快 15s */
const marqueeDur = computed(() => Math.max(15, rankRows.value.length * 2.4) + 's')
/** 雷达点 / 维度条的取色盘：统一靛蓝，只靠深浅区分层次，不用彩虹色 */
const dimPalette = ['#2a4ecc', '#1e3ba8', '#3f63d8', '#5b7ce4', '#2a4ecc', '#1e3ba8', '#3f63d8', '#5b7ce4']

async function loadRank(id?: string) {
  const cid = String(id || courseId.value || manifest.value?.course?.id || '')
  if (!cid) return
  rankHint.value = '正在加载排行榜…'
  try {
    const res = await getCourseLeaderboard(cid, { scope: rankScope.value, limit: 12 })
    if (cid !== String(courseId.value || manifest.value?.course?.id || '')) return
    rankRows.value = res?.leaderboard ?? []
    rankMe.value = res?.me ?? null
    rankHint.value = '本课程还没有人留下成绩'
  } catch {
    if (cid !== String(courseId.value || manifest.value?.course?.id || '')) return
    rankRows.value = []
    rankHint.value = '排行榜暂时不可用'
  }
}
watch(rankScope, () => void loadRank())

// ------------------------------------------------------------------ 装载
async function reload() {
  const cid = courseId.value
  const m = await load(cid)
  if (cid !== courseId.value) return
  const id = m?.course?.id ?? cid
  if (!id) return
  try {
    const [p, o] = await Promise.all([getProgress(id), getOutcomes(id)])
    if (cid !== courseId.value) return
    progress.value = p
    outcomeRes.value = o
    needLogin.value = false
  } catch {
    if (cid !== courseId.value) return
    progress.value = null
    outcomeRes.value = null
    needLogin.value = true
  }
  await loadRank(id)
}
onMounted(() => {
  void reload()
})
watch(courseId, reload)
function goPlay() {
  router.push('/play/' + (course.value?.id ?? ''))
}
</script>

<style scoped>
/* ==========================================================================
   形制来自 open2_3d 的四个组件：
     StairProgress.vue  / Leaderboard.vue / RadarChart.vue / Pentagram.vue
     MetaverseView.vue 的 .holo-body / .panel-card / .panel-header
   卡片一律 12px 圆角、白玻璃 + 青细边；彩条在 overflow:hidden 的卡里被圆角裁切，
   不是贴上去的方头；进度条 / 徽章 / 按钮全部圆角或圆形。
   ========================================================================== */
.cap {
  --cap-cyan: var(--brand);
  --cap-text: var(--ink-900);
  --cap-dim: var(--ink-400);
  --cap-line: var(--paper-400);
  --cap-panel: var(--paper-50);
  --p-cyan: #0891b2;
  --p-cyan-deep: #0e7490;
  --p-line: rgba(8, 145, 178, 0.15);
  height: 100vh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--cap-text);
  padding: 16px;
  font-family: var(--font-sans);
}
.cap-error, .cap-loading {
  margin: 18px 0; padding: 14px 16px; border-radius: 12px; font-size: 13px;
  border: 1px solid var(--danger); background: var(--danger-soft); color: var(--danger);
}
.cap-loading { border-color: var(--paper-400); background: var(--paper-100); color: var(--ink-500); }
.cap-btn {
  margin-left: 10px; border: 1px solid var(--paper-400); background: var(--paper-100);
  color: var(--ink-700); border-radius: 999px; padding: 5px 12px; font-size: 12px; cursor: pointer;
}

/* .holo-body：280px / 1fr / 1fr，16px 间隙 */
.cap-body {
  display: grid; gap: 16px; flex: 1; min-height: 0;
  grid-template-columns: 280px minmax(0, 1fr) minmax(0, 1fr);
}
.cap-col-left { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.cap-col-left .cap-card { flex: 0 0 auto; }
.cap-col-left .cap-rank-card { flex: 1 1 auto; min-height: 0; display: flex; flex-direction: column; }

/* .panel-card / .stair-card / .lb-card：同一张白玻璃卡 */
.cap-card {
  min-width: 0; min-height: 0;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid var(--p-line);
  border-radius: 12px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
  padding: 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  overflow: hidden;
}
.cap-panel { padding: 0; gap: 0; }
.p-panel-head {
  flex: 0 0 auto;
  padding: 10px 16px;
  font-size: 14px; color: var(--p-cyan-deep); letter-spacing: 2px; font-weight: 700;
  border-bottom: 1px solid rgba(8, 145, 178, 0.12);
  background: linear-gradient(90deg, rgba(8, 145, 178, 0.06), transparent);
  display: flex; align-items: center; justify-content: space-between;
}
.p-panel-link {
  display: inline-flex; align-items: center; gap: 4px;
  border: 0; background: transparent; color: var(--p-cyan-deep);
  font-size: 11px; letter-spacing: 0; font-weight: 500; opacity: 0.62; cursor: pointer;
  padding: 3px 8px; border-radius: 999px;
}
.p-panel-link:hover { opacity: 1; background: rgba(8, 145, 178, 0.1); }
.p-panel-content { flex: 1; min-height: 0; overflow: auto; padding: 12px; }

/* ---------------- 左栏 · 闯关进度（StairProgress.vue） ---------------- */
.p-card-head {
  display: flex; align-items: center; gap: 10px;
  padding-bottom: 8px; border-bottom: 1px solid rgba(8, 145, 178, 0.12);
}
.p-card-title { font-size: 13px; color: var(--p-cyan-deep); letter-spacing: 2px; font-weight: 700; }
.p-enter {
  margin-left: auto; padding: 4px 14px;
  background: linear-gradient(135deg, #0891b2, #06b6d4);
  border: 0; border-radius: 8px; color: #fff;
  font-size: 11px; font-weight: 600; letter-spacing: 1px; cursor: pointer;
  box-shadow: 0 2px 8px rgba(8, 145, 178, 0.2); transition: transform 0.2s, box-shadow 0.2s;
}
.p-enter:hover { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(8, 145, 178, 0.35); }
.p-card-info { display: flex; align-items: center; gap: 12px; }
.p-card-info span { font-size: 10px; color: #64748b; line-height: 1.3; }

.p-stair-wrap {
  display: flex; align-items: flex-end; gap: 6px;
  height: 214px; padding-top: 4px; margin-top: 2px;
  overflow-x: auto; overflow-y: hidden;
}
.p-stair-col { flex: 1 0 0; min-width: 30px; display: flex; flex-direction: column; align-items: center; gap: 4px; }
.p-stair-realm { font-size: 12px; font-weight: 600; color: #64748b; line-height: 1; margin-bottom: 6px; white-space: nowrap; }
.p-stair-col:has(.p-stair.done) .p-stair-realm { color: #059669; }
.p-stair-col:has(.p-stair.current) .p-stair-realm { color: var(--p-cyan-deep); }
.p-stair-badge {
  width: 24px; height: 24px; border-radius: 50%; flex: 0 0 auto;
  display: grid; place-items: center; font-size: 10px; font-weight: 700; color: #fff;
  background: radial-gradient(circle at 32% 28%, #dbe6f0, #9fb3c8);
  filter: grayscale(1) opacity(0.45); transition: filter 0.3s;
}
.p-stair-badge img { width: 100%; height: 100%; object-fit: cover; border-radius: 50%; display: block; }
.p-stair-badge.done { filter: none; background: linear-gradient(135deg, #10b981, #34d399); box-shadow: 0 0 8px rgba(16, 185, 129, 0.45); }
.p-stair-badge.current { filter: none; background: linear-gradient(135deg, #f59e0b, #fbbf24); box-shadow: 0 0 8px rgba(245, 158, 11, 0.4); }
/* 柱头柱尾都给圆角，彩条不再切出直角 */
.p-stair {
  width: 100%; border-radius: 8px 8px 5px 5px;
  display: flex; justify-content: center; align-items: flex-start;
  padding-top: 6px; cursor: pointer; transition: filter 0.2s;
}
.p-stair:hover { filter: brightness(1.08); }
.p-stair.done { background: linear-gradient(180deg, #10b981, #34d399); border: 1px solid #059669; }
.p-stair.current {
  background: linear-gradient(180deg, rgba(245, 158, 11, 0.35), rgba(245, 158, 11, 0.08));
  border: 1px solid #f59e0b; box-shadow: 0 0 14px rgba(245, 158, 11, 0.25);
  animation: pPulse 3.5s ease-in-out infinite;
}
.p-stair.locked { background: rgba(148, 163, 184, 0.15); border: 1px solid rgba(148, 163, 184, 0.3); }
.p-stair-label { font-size: 9px; color: #475569; writing-mode: vertical-rl; white-space: nowrap; }
.p-stair.done .p-stair-label { color: #fff; font-weight: 600; }
.p-stair.locked .p-stair-label { color: #94a3b8; }
@keyframes pPulse {
  0%, 100% { box-shadow: 0 0 14px rgba(245, 158, 11, 0.25); }
  50% { box-shadow: 0 0 24px rgba(245, 158, 11, 0.45); }
}

/* ---------------- 左栏 · 排名（Leaderboard.vue） ---------------- */
.p-tabs { display: flex; gap: 6px; flex: 0 0 auto; }
.p-tab {
  flex: 1; padding: 6px 0;
  background: rgba(8, 145, 178, 0.05); border: 1px solid rgba(8, 145, 178, 0.2);
  border-radius: 8px; color: #475569; font-size: 12px; cursor: pointer;
  letter-spacing: 1px; font-weight: 500; transition: all 0.2s;
}
.p-tab.on { background: rgba(8, 145, 178, 0.15); border-color: rgba(8, 145, 178, 0.5); color: var(--p-cyan-deep); }
.p-rank-viewport {
  flex: 1 1 auto; min-height: 0; overflow: hidden; position: relative;
  -webkit-mask-image: linear-gradient(180deg, #000 0, #000 88%, transparent 100%);
  mask-image: linear-gradient(180deg, #000 0, #000 88%, transparent 100%);
}
.p-rank { list-style: none; margin: 0; padding: 0; }
.p-rank-spin { animation: pRankMarquee linear infinite; }
.p-rank-viewport:hover .p-rank-spin { animation-play-state: paused; }
@keyframes pRankMarquee { from { transform: translateY(0); } to { transform: translateY(-50%); } }
.p-rank-row {
  display: flex; align-items: center; gap: 8px; height: 34px; padding: 0 8px; margin-bottom: 4px;
  border-radius: 8px; background: rgba(8, 145, 178, 0.03); border: 1px solid transparent;
}
.p-rank-row.me { background: rgba(8, 145, 178, 0.1); border-color: rgba(8, 145, 178, 0.4); }
.p-rank-no { width: 22px; text-align: center; font-size: 13px; font-weight: 700; color: #475569; flex: 0 0 auto; }
.p-rank-no.top { color: #d97706; }
.p-rank-av {
  width: 22px; height: 22px; border-radius: 50%; flex: 0 0 auto;
  display: grid; place-items: center; font-size: 11px; color: #fff; font-weight: 700;
}
.p-rank-name { flex: 1; min-width: 0; font-size: 12px; color: #1e293b; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.p-rank-score { font-size: 12px; color: var(--p-cyan-deep); font-weight: 600; min-width: 36px; text-align: right; font-variant-numeric: tabular-nums; }
.p-rank-empty { margin: 6px 0 0; font-size: 11.5px; color: var(--cap-dim); }

/* ---------------- 中栏 · 雷达（RadarChart.vue） ---------------- */
.p-radar-wrap { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 26px; min-height: 100%; padding: 4px 0 10px; }
.p-radar { width: 100%; max-width: 360px; height: auto; aspect-ratio: 1; display: block; flex: 0 0 auto; }
.p-ring-line { fill: none; stroke: rgba(8, 145, 178, 0.2); stroke-width: 1; }
.p-axis-line { stroke: rgba(8, 145, 178, 0.25); stroke-width: 1; }
/* 未测评：虚线轴 + 灰字，明确区别于"实测 0 分" */
.p-axis-line.unassessed { stroke: var(--paper-400); stroke-dasharray: 3 4; }
.p-axis-label.unassessed { fill: var(--ink-400); }
.p-legend-val.unassessed { color: var(--ink-400); font-weight: 400; }
.p-shape { fill: url(#capRadarFill); stroke: #0891b2; stroke-width: 2; stroke-linejoin: round; }
/* 白描边压在雷达轴线上，不然文字和网格线糊在一起（paint-order 让描边垫在字下面） */
.p-radar-empty {
  font-size: 13px; font-weight: 600; fill: #64748b; font-family: var(--font-sans);
  paint-order: stroke; stroke: #fff; stroke-width: 4px; stroke-linejoin: round;
}
.p-radar-empty-sub {
  font-size: 10.5px; fill: #94a3b8; font-family: var(--font-sans);
  paint-order: stroke; stroke: #fff; stroke-width: 3.5px; stroke-linejoin: round;
}
.p-radar-dot { fill: #0891b2; }
.p-axis-label { fill: #475569; font-size: 10px; }
.p-legend { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 22px 32px; width: 100%; max-width: 420px; }
.p-legend-item { display: flex; align-items: center; gap: 6px; font-size: 11px; min-width: 0; height: 24px; }

/* ---- 雷达悬停聚焦：非悬停能力的元素虚化，悬停项点亮 ---- */
.p-radar-wrap { position: relative; }
.p-axis-label, .p-legend-item, .p-radar-dot { transition: opacity 0.25s var(--ease-std, ease), filter 0.25s var(--ease-std, ease); cursor: default; }
.p-axis-label { cursor: pointer; }
.p-legend-item { cursor: pointer; border-radius: 6px; }
.p-radar.hovering .p-ring-line,
.p-radar.hovering .p-axis-line { opacity: 0.3; transition: opacity 0.25s ease; }
.p-radar.hovering .p-shape { opacity: 0.22; filter: blur(0.6px); transition: opacity 0.25s ease, filter 0.25s ease; }
.p-axis-label.dim, .p-radar-dot.dim { opacity: 0.16; filter: blur(1.2px) grayscale(0.6); }
.p-axis-label.hot { fill: #0c8599; font-weight: 700; }
.p-radar-dot.hot { fill: #0c8599; r: 4.5; }
.p-legend-item.dim { opacity: 0.28; filter: blur(0.8px); }
.p-legend-item:hover { background: rgba(8, 145, 178, 0.07); }

/* ---- 树根扩散：根须 SVG 覆盖层 + 挂在末端的果子 ---- */
.p-roots {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  z-index: 5;
  overflow: visible;
}
.p-root {
  stroke: #0c8599;
  stroke-linecap: round;
  opacity: 0.85;
  filter: drop-shadow(0 0 3px rgba(8, 145, 178, 0.3));
}
.p-root-twig {
  stroke-width: 1;
  opacity: 0.5;
  filter: none;
}
.p-fruit {
  position: absolute;
  transform: translate(-50%, -50%);
  pointer-events: none;
  z-index: 6;
}
.p-fruit-in {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 4px 9px 4px 5px;
  background: var(--paper-50, #fff);
  border: 1px solid rgba(8, 145, 178, 0.4);
  border-radius: 999px;
  box-shadow: 0 3px 10px rgba(15, 23, 42, 0.12), 0 0 0 2px rgba(8, 145, 178, 0.08);
  white-space: nowrap;
}
.p-fruit-knob {
  flex: 0 0 auto;
  border-radius: 50%;
  background: radial-gradient(circle at 32% 30%, #22b8cf, #0c8599 68%);
  box-shadow: 0 0 0 2.5px rgba(8, 145, 178, 0.18);
}
.p-fruit-name {
  max-width: 136px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 11px;
  font-weight: 600;
  color: #334155;
}
.p-fruit-w {
  font-size: 11.5px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  color: #0c8599;
}
.p-root-empty {
  position: absolute;
  top: 42%;
  left: 50%;
  transform: translate(-50%, -50%);
  width: 78%;
  text-align: center;
  font-size: 11px;
  line-height: 1.6;
  color: #94a3b8;
  pointer-events: none;
  z-index: 6;
}
.p-legend-dot { width: 6px; height: 6px; border-radius: 50%; flex: 0 0 auto; }
.p-legend-name { color: var(--ink-900); width: 56px; flex: 0 0 auto; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.p-legend-bar { flex: 1; height: 16px; min-width: 0; background: rgba(148, 163, 184, 0.15); border-radius: 8px; position: relative; overflow: hidden; }
.p-legend-fill { height: 100%; background: linear-gradient(90deg, #10b981, #34d399); border-radius: 8px; transition: width 0.5s ease; }
.p-legend-val {
  position: absolute; left: 6px; top: 50%; transform: translateY(-50%);
  font-size: 10px; font-weight: 700; color: #fff; z-index: 1;
  text-shadow: 0 1px 2px rgba(15, 23, 42, 0.55); font-variant-numeric: tabular-nums;
}

/* ---------------- 右栏 · 5C（Pentagram.vue） ---------------- */
.p-mindmap {
  height: 100%; min-height: 0; position: relative;
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  grid-template-rows: 1fr auto 1fr;
  gap: 4px; padding: 4px;
}
.p-ring {
  position: absolute; left: 50%; top: 50%; transform: translate(-50%, -50%);
  width: 176px; height: 176px; border-radius: 50%;
  /* 参考站的大浅蓝圆环：粗环 + 淡光晕，内圈再套一条细虚线 */
  border: 8px solid rgba(110, 168, 254, 0.5);
  box-shadow: 0 0 0 7px rgba(110, 168, 254, 0.1), 0 8px 26px rgba(110, 168, 254, 0.16);
  pointer-events: none; z-index: 1;
}
.p-ring::before {
  content: ''; position: absolute; inset: 11px; border-radius: 50%;
  border: 1px dashed rgba(110, 168, 254, 0.35);
}
.p-center {
  grid-column: 2; grid-row: 2; align-self: center; justify-self: center;
  width: 72px; height: 72px; border-radius: 50%;
  background: radial-gradient(circle at 32% 28%, #5FA0F5 0%, #2F6FE0 68%, #2456B8 100%);
  color: #fff; display: flex; flex-direction: column; align-items: center; justify-content: center;
  box-shadow: 0 8px 22px rgba(47, 111, 224, 0.42), 0 0 0 6px rgba(110, 168, 254, 0.12), inset 0 0 0 1px rgba(255, 255, 255, 0.18);
  z-index: 6; position: relative;
}
.p-center::before { content: ''; position: absolute; inset: 6px; border-radius: 50%; border: 1px solid rgba(255, 255, 255, 0.2); }
.p-center-zh { font-size: 15px; font-weight: 800; letter-spacing: 0; }
/* letter-spacing 的尾部空隙会让整行视觉偏左 1px，padding-left 补偿使两行在圆内同心 */
.p-center-en { font-size: 9px; letter-spacing: 2px; opacity: 0.8; margin-top: 3px; text-transform: uppercase; padding-left: 2px; }
.p-center-en .hl { color: #FF7A7A; font-weight: 800; font-size: 11px; }
.p-label {
  grid-column: 2; grid-row: 2;
  padding: 3px 10px; border-radius: 999px; background: #fff;
  font-size: 10px; font-weight: 700; letter-spacing: 1px;
  box-shadow: 0 2px 8px rgba(13, 43, 92, 0.14);
  z-index: 10; white-space: nowrap; position: relative; align-self: center; justify-self: center;
}
.p-label.tl { color: #3B8FE0; border: 1px solid rgba(59, 143, 224, 0.45); transform: translate(-56px, -56px); }
.p-label.tr { color: #21B58C; border: 1px solid rgba(33, 181, 140, 0.45); transform: translate(56px, -56px); }
.p-label.bl { color: #7C5CE6; border: 1px solid rgba(124, 92, 230, 0.45); transform: translate(-56px, 56px); }
.p-label.br { color: #F0892E; border: 1px solid rgba(240, 137, 46, 0.45); transform: translate(56px, 56px); }
.p-line {
  position: absolute; left: 50%; top: 50%; width: 34px; height: 2px;
  background: rgba(110, 168, 254, 0.4); z-index: 2; border-radius: 2px; transform-origin: 0 50%;
}
.p-line.tl { transform: rotate(225deg) translateX(44px); }
.p-line.tr { transform: rotate(-45deg) translateX(44px); }
.p-line.bl { transform: rotate(135deg) translateX(44px); }
.p-line.br { transform: rotate(45deg) translateX(44px); }

/* 四角卡片：白卡 + 4px 彩色顶条，overflow:hidden 把顶条两端也裁成圆角。
   密度对齐参考站：8 条全部展示、行距舒展、粗进度条、大号彩色百分比。 */
.p-5c-card {
  background: #fff; border: 1px solid #E4ECF7; border-radius: 12px;
  box-shadow: 0 4px 14px rgba(13, 43, 92, 0.07);
  cursor: pointer; overflow: hidden; min-height: 0;
  display: flex; flex-direction: column;
  /* 参考 .card 在 1fr 行里按内容高度居中，不是被拉成一整块空白板 */
  align-self: center; height: auto; max-height: 232px; min-height: 132px;
  transition: box-shadow 0.25s ease, border-color 0.25s ease;
}
.p-5c-card:hover { box-shadow: 0 8px 20px rgba(13, 43, 92, 0.12); border-color: var(--c); }
.p-5c-card:focus-visible { outline: 2px solid var(--c); outline-offset: 1px; }
.p-5c-bar { height: 4px; width: 100%; background: linear-gradient(90deg, var(--c), var(--c-lt)); flex: 0 0 auto; }
.p-5c-head { display: flex; align-items: center; gap: 7px; padding: 8px 10px; flex: 0 0 auto; }
.p-5c-glyph {
  width: 28px; height: 28px; border-radius: 8px; flex: 0 0 auto;
  display: grid; place-items: center; font-size: 15px; font-weight: 800; color: #fff;
  background: linear-gradient(135deg, var(--c), var(--c-lt));
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.12);
}
.p-5c-en {
  /* 10px + 0.5px 字距下最长的 CERTIFICATION 约 82px，窄视口（1280）94px 可用宽度内能完整显示；
     ellipsis 兜底更窄视口，截断时至少有省略号而不是硬切 */
  font-size: 10px; color: #667A99; letter-spacing: 0.5px; text-transform: uppercase;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0;
}
.p-5c-en :deep(.hl) { color: #E53E3E; font-weight: 700; font-size: 11px; }
.p-5c-body { flex: 1; overflow: hidden; padding: 0 10px 8px; min-height: 0; }
.p-5c-body ul {
  list-style: none; margin: 2px 0 0; padding: 0;
  height: 100%; display: flex; flex-direction: column; justify-content: space-evenly;
}
.p-5c-body li {
  font-size: 10.5px; color: #3A4A6B; line-height: 1.45;
  padding: 3px 0 3px 9px; position: relative;
  display: flex; flex-direction: column; gap: 3px;
}
.p-5c-body li::before {
  content: ''; position: absolute; left: 0; top: 8px;
  width: 3.5px; height: 3.5px; border-radius: 50%; background: var(--c);
}
.p-5c-row { display: flex; align-items: center; justify-content: space-between; gap: 6px; min-width: 0; }
.p-5c-title { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; min-width: 0; font-size: 10.5px; }
.p-5c-score { font-size: 10.5px; font-weight: 800; flex: 0 0 auto; font-variant-numeric: tabular-nums; }
.p-5c-line { height: 5px; background: rgba(13, 43, 92, 0.08); border-radius: 999px; overflow: hidden; }
.p-5c-fill { display: block; height: 100%; border-radius: 999px; transition: width 0.3s; }
.p-5c-empty { color: #94a3b8; font-size: 10.5px; }
.p-5c-more {
  color: var(--c); font-size: 10px; font-weight: 600; opacity: 0.85;
  padding-left: 9px !important;
}
.p-5c-more::before { display: none; }
.sc-high { color: #10b981; }
.sc-mid { color: #f59e0b; }
.sc-low { color: #94a3b8; }
.p-5c-fill.sc-high { background: #10b981; color: #10b981; }
.p-5c-fill.sc-mid { background: #f59e0b; color: #f59e0b; }
.p-5c-fill.sc-low { background: #94a3b8; color: #94a3b8; }
.c5-career  { --c: #3B8FE0; --c-lt: #6FB4F0; }
.c5-cert    { --c: #21B58C; --c-lt: #4FD6B0; }
.c5-research{ --c: #7C5CE6; --c-lt: #A18BF0; }
.c5-contest { --c: #F0892E; --c-lt: #F7B36B; }
/* 上排贴着中心行、下排从中心行往下长：四张卡围着「课」聚拢，
   而不是各自撑满 1fr 在卡内留一大片空白 */
.pos-tl { grid-column: 1; grid-row: 1; align-self: end; }
.pos-tr { grid-column: 3; grid-row: 1; align-self: end; }
.pos-bl { grid-column: 1; grid-row: 3; align-self: start; }
.pos-br { grid-column: 3; grid-row: 3; align-self: start; }

/* 分类详情：module-detail 形制 */
.p-detail { display: flex; flex-direction: column; gap: 8px; min-height: 100%; }
.p-detail-top {
  display: flex; align-items: center; justify-content: space-between; gap: 8px;
}
.p-recmd {
  flex: none; padding: 4px 12px; white-space: nowrap;
  border: 1px solid #0891b2; border-radius: 8px;
  background: #fff; color: #0e7490; font-size: 11px; font-weight: 600; cursor: pointer;
}
.p-recmd:hover { background: rgba(8, 145, 178, 0.1); }
/* 5C 专家团入口：只在「详情」按钮上，不改动卡片本身的展开交互 */
.p-head-acts { display: flex; align-items: center; gap: 6px; }
.p-rogue {
  border: 1px solid var(--brand); border-radius: var(--r-pill, 999px);
  background: var(--brand-soft, #e9f4f6); color: var(--brand, #0c8599);
  font-size: 11px; font-weight: 600; padding: 3px 9px; white-space: nowrap;
}
.p-rogue:hover { background: var(--brand, #0c8599); color: #fff; }
.p-swarm-link { opacity: 0.9; font-weight: 600; letter-spacing: 0; }
.p-swarm-link:hover { opacity: 1; background: rgba(8, 145, 178, 0.12); }
.p-detail-actions { display: flex; align-items: center; gap: 6px; flex: none; }
.p-swarm-in { background: #0891b2; color: #fff; border-color: #0891b2; }
.p-swarm-in:hover { background: #0e7490; }
.p-back {
  align-self: flex-start; padding: 4px 12px;
  background: rgba(13, 43, 92, 0.06); border: 1px solid rgba(13, 43, 92, 0.2);
  border-radius: 8px; color: #162B4C; font-size: 11px; cursor: pointer;
}
.p-back:hover { background: rgba(13, 43, 92, 0.12); }
.p-detail-head {
  display: flex; align-items: center; gap: 10px; padding: 8px 12px;
  border-radius: 10px; border: 1px solid #E4ECF7; background: rgba(13, 43, 92, 0.04);
}
.p-detail-glyph {
  width: 32px; height: 32px; border-radius: 9px; display: grid; place-items: center;
  color: #fff; font-weight: 800; background: linear-gradient(135deg, #0891b2, #06b6d4);
}
.p-detail-head b { font-size: 14px; color: #162B4C; }
.p-detail-count { margin-left: auto; font-size: 11px; color: #7A8AA8; }
.p-detail-body { display: flex; flex-direction: column; gap: 6px; overflow: auto; min-height: 0; }
.p-detail-item {
  display: flex; align-items: flex-start; gap: 8px; padding: 8px 10px;
  background: #fff; border: 1px solid #E4ECF7; border-radius: 8px;
}
.p-detail-item.done { border-color: rgba(16, 185, 129, 0.3); background: rgba(16, 185, 129, 0.03); }
.p-detail-status { font-size: 13px; font-weight: 700; color: #94a3b8; flex: 0 0 auto; }
.p-detail-item.done .p-detail-status { color: #10b981; }
.p-detail-info { flex: 1; min-width: 0; }
.p-detail-row { display: flex; align-items: baseline; gap: 8px; }
.p-detail-row b { font-size: 12px; color: #162B4C; }
.p-detail-score { margin-left: auto; font-size: 11px; font-weight: 700; }
.p-detail-desc { margin: 3px 0 0; font-size: 10px; color: #64748b; }
.p-detail-bar { height: 6px; border-radius: 999px; background: rgba(13, 43, 92, 0.08); overflow: hidden; margin-top: 5px; }
.p-detail-bar i { display: block; height: 100%; border-radius: 999px; background: linear-gradient(90deg, #10b981, #34d399); }
.p-detail-reqs { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 6px; }
.p-detail-req {
  font-size: 10px; padding: 2px 7px; border-radius: 8px;
  border: 1px solid rgba(16, 185, 129, 0.35); color: #059669;
}
.p-detail-req.miss { border-color: rgba(220, 38, 38, 0.35); color: #dc2626; }
.p-detail-empty { font-size: 11.5px; color: #94a3b8; }
.p-plan { margin-top: 6px; padding: 6px 8px; border: 1px dashed #cfe3ee; border-radius: 8px; background: #f8fbfd; }
.p-plan summary { font-size: 10.5px; color: var(--p-cyan-deep); cursor: pointer; display: flex; align-items: center; gap: 4px; list-style: none; }
.p-plan summary::-webkit-details-marker { display: none; }
.p-plan-step { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; font-size: 10.5px; padding: 4px 0; }
.p-plan-idx { width: 16px; height: 16px; border-radius: 6px; display: grid; place-items: center; background: rgba(8,145,178,.12); color: var(--p-cyan-deep); font-weight: 700; }
.p-plan-name { color: #64748b; }
.p-plan-go { margin-left: auto; font-size: 10px; padding: 2px 8px; border-radius: 999px; border: 1px solid rgba(8,145,178,.3); background: #fff; color: var(--p-cyan-deep); cursor: pointer; }
.p-plan-go:hover { background: rgba(8,145,178,.1); }

/* ---------------- 窄屏 ---------------- */
@media (max-width: 1320px) { .cap-body { grid-template-columns: 240px minmax(0, 1fr) minmax(0, 1fr); } }
@media (max-width: 1080px) {
  .cap { height: auto; min-height: 100vh; overflow: visible; }
  .cap-body { grid-template-columns: 260px minmax(0, 1fr); grid-template-rows: minmax(520px, auto) auto; }
  .cap-col-5c { grid-column: 1 / -1; min-height: 520px; }
}
@media (max-width: 760px) {
  .cap-body { grid-template-columns: minmax(0, 1fr); }
  .cap-col-left, .cap-col-graph { grid-column: 1 / -1; }
  .cap-rank-card { min-height: 240px; }
}
@media (prefers-reduced-motion: reduce) {
  .p-stair.current, .p-rank-spin { animation: none; }
}
</style>
