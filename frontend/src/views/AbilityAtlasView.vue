<template>
  <div class="dice-page">
    <header class="dc-head">
      <button class="dc-back" type="button" @click="router.back()">←</button>
      <div class="dc-title">
        <h1>跨课程能力骰</h1>
        <p>{{ summaryText }}</p>
      </div>
    </header>

    <p v-if="error" class="dc-error">{{ error }}</p>
    <p v-else-if="loading" class="dc-loading">正在汇聚各课程能力数据…</p>

    <main v-else class="dc-main">
      <!-- 3D 骰子：每个侧面 = 一门课能力雷达的拓印 -->
      <div
        class="dc-scene"
        @pointerdown="onDown"
        @pointermove="onMove"
        @pointerup="onUp"
        @pointerleave="onUp"
      >
        <div class="dc-die" :style="dieStyle">
          <div
            v-for="(f, i) in faces"
            :key="'f' + i"
            class="dc-face"
            :class="{ locked: f.locked }"
            :style="faceStyle(i, f)"
            @click="onFaceClick(f)"
          >
            <template v-if="!f.locked">
              <span class="dc-face-name" :style="{ color: f.color }">{{ f.course.name }}</span>
              <svg class="dc-radar" viewBox="0 0 100 100" aria-hidden="true">
                <polygon :points="ringPts(f.axes, 100)" class="dc-ring" />
                <polygon :points="ringPts(f.axes, 58)" class="dc-ring dc-ring-inner" />
                <line
                  v-for="(pt, ai) in axisPts(f.axes, 100)"
                  :key="'a' + ai"
                  :x1="50" :y1="50" :x2="pt.x" :y2="pt.y" class="dc-axis"
                />
                <polygon :points="shapePts(f)" class="dc-shape" :style="{ fill: f.color }" />
              </svg>
              <span class="dc-face-avg"><FxNumber :value="Number(f.avg)" /><i>%</i></span>
              <span class="dc-face-dims">{{ f.dims.length }} 项训练能力</span>
            </template>
            <template v-else>
              <span class="dc-lock-icon">🔒</span>
              <span class="dc-lock-text">等待您的解锁</span>
              <span class="dc-lock-sub">在选课中心开启新课程，这里会拓印它的能力图谱</span>
              <button v-if="i === faces.findIndex(x => x.locked)" class="dc-lock-btn" type="button" @click.stop="router.push('/courses')">去选课 →</button>
            </template>
          </div>
          <!-- 顶/底盖：与 N 棱柱同形的多边形，位置贴着面的内沿 -->
          <div class="dc-cap dc-cap-top" :style="capStyle(1)" />
          <div class="dc-cap dc-cap-bot" :style="capStyle(-1)" />
        </div>
      </div>

      <p v-if="faces.some(f => !f.locked)" class="dc-hint">拖动旋转骰子 · 轻点面进入对应课程能力页</p>

      <!-- 课程索引：直接跳转 -->
      <nav class="dc-index">
        <button
          v-for="(f, fi) in faces.filter((x) => !x.locked)"
          :key="'i' + f.course.id"
          type="button"
          class="dc-chip fx-fade"
          :style="{ '--fx-i': fi }"
          @click="router.push('/capability/' + f.course.id)"
        >
          <i :style="{ background: f.color }" />{{ f.course.name }}<b><FxNumber :value="Number(f.avg)" suffix="%" /></b>
        </button>
      </nav>
    </main>
  </div>
</template>

<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
/**
 * 跨课程能力骰（3D）。
 *
 * 构筑方式：
 *   - 学生所有"已选"课程拼成一个 N 棱骰子（CSS 3D preserve-3d）：
 *     每个侧面是这门课能力雷达的「拓印」（等分轴 = 该课 ability_dims，
 *     多边形面积 = 真实维度得分）。不足 5 门课时，剩余面铸成锁面
 *     「等待您的解锁」，轻点去选课中心；多于 5 门则自动增面。
 *   - 拖动旋转、松手自转；轻点（位移 < 6px）面即跳 /capability/:id。
 *   - 全部走主题 token，工业/闯关/西游三套皮肤自动适配。
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getCourses, getManifest, getProgress } from '@/api/course'

const router = useRouter()
const loading = ref(true)
const error = ref('')

interface Dim { id: string; name: string; short: string; score: number }
interface Face {
  course: { id: string; name: string }
  color: string
  dims: Dim[]
  avg: number
  locked: boolean
  axes: number
}

const faces = ref<Face[]>([])
const COURSE_COLORS = ['#4d7cff', '#00e5ff', '#ffb020', '#2bd576', '#b678ff', '#ff5252', '#f59e0b', '#38bdf8']
const MIN_FACES = 5

// ---------------- 3D 姿态 ----------------
const rotY = ref(-24)
const rotX = ref(-14)
const dragging = ref(false)
let startX = 0, startY = 0, startRotY = 0, startRotX = 0, moved = 0
let raf = 0

const FACE_W = 208
const FACE_H = 226
/** N 棱柱外接半径：面宽 / (2·tan(π/N)) */
const faceCount = computed(() => Math.max(MIN_FACES, faces.value.length))
const radius = computed(() => Math.round(FACE_W / 2 / Math.tan(Math.PI / faceCount.value)) + 14)

const dieStyle = computed(() => ({
  width: FACE_W + 'px',
  height: FACE_H + 'px',
  transform: `translateZ(${radius.value}px) rotateX(${rotX.value}deg) rotateY(${rotY.value}deg)`,
}))

/** 面心到轴心的距离（面本身的 translateZ 值） */
const capApothem = computed(() => radius.value - 14)

/**
 * 顶/底盖的几何。
 *
 * 原来写死 224px 的圆盖：5 棱柱的顶面外接圆直径其实是 354px，圆盖只有 224，
 * 四角遮不住，背面的文字从缝里露出来，看起来就像骰子被一块白板劈开了。
 * 这里按 faceCount 现算正 N 边形（边心距 = 面心距，顶点落在两个面之间），
 * 高度放在 ±FACE_H/2，与面片的上下边正好齐平。
 */
function capStyle(dir: 1 | -1) {
  const n = faceCount.value
  const apothem = capApothem.value
  const R = apothem / Math.cos(Math.PI / n)
  const pts: string[] = []
  for (let i = 0; i < n; i++) {
    // 面 i 的中心朝 i·(360/n)；多边形顶点取两面之间，故 +0.5
    const ang = (90 - ((i + 0.5) * 360) / n) * (Math.PI / 180)
    pts.push(`${(50 + 50 * Math.cos(ang)).toFixed(2)}% ${(50 + 50 * Math.sin(ang)).toFixed(2)}%`)
  }
  return {
    width: `${(R * 2).toFixed(1)}px`,
    height: `${(R * 2).toFixed(1)}px`,
    marginLeft: `${(-R).toFixed(1)}px`,
    marginTop: `${(-R).toFixed(1)}px`,
    clipPath: `polygon(${pts.join(', ')})`,
    transform: `rotateX(90deg) translateZ(${(dir * (FACE_H / 2)).toFixed(1)}px)`,
  }
}

function faceStyle(i: number, f: Face) {
  const angle = 360 / faceCount.value
  return {
    width: FACE_W + 'px',
    height: FACE_H + 'px',
    transform: `rotateY(${i * angle}deg) translateZ(${radius.value - 14}px)`,
    borderColor: f.locked ? 'var(--paper-400)' : f.color,
  }
}

function onDown(e: PointerEvent) {
  dragging.value = true
  moved = 0
  startX = e.clientX
  startY = e.clientY
  startRotY = rotY.value
  startRotX = rotX.value
}
function onMove(e: PointerEvent) {
  if (!dragging.value) return
  const dx = e.clientX - startX
  const dy = e.clientY - startY
  moved = Math.max(moved, Math.abs(dx) + Math.abs(dy))
  rotY.value = startRotY + dx * 0.4
  rotX.value = Math.max(-58, Math.min(18, startRotX - dy * 0.25))
}
function onUp() {
  dragging.value = false
}
function onFaceClick(f: Face) {
  if (moved > 6) return // 拖动结束不触发跳转
  if (f.locked) {
    router.push('/courses')
    return
  }
  router.push('/capability/' + f.course.id)
}

// 自转：无交互时缓慢匀速
let last = 0
function tick(t: number) {
  if (!dragging.value && !document.hidden) {
    const dt = last ? Math.min(64, t - last) : 16
    rotY.value += dt * 0.012
  }
  last = t
  raf = requestAnimationFrame(tick)
}
onMounted(() => { raf = requestAnimationFrame(tick) })
onBeforeUnmount(() => cancelAnimationFrame(raf))

// ---------------- 数据 ----------------

const summaryText = computed(() => {
  const real = faces.value.filter((f) => !f.locked).length
  if (!real) return '还没有正在学习的课程'
  const locked = faces.value.length - real
  return `${real} 门课程已铸面 · ${locked ? locked + ' 面等待您的解锁 · ' : ''}拖动查看`
})

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    const { courses } = await getCourses()
    const mine = (courses ?? []).filter((c: any) => c.enrolled)
    const got = await Promise.all(
      mine.map(async (c: any) => {
        try {
          const [manifest, progress] = await Promise.all([getManifest(c.id), getProgress(c.id)])
          const dims: Dim[] = (manifest?.ability_dims ?? []).map((d: any) => ({
            id: d.id,
            name: d.name || d.short || d.id,
            short: d.short || '',
            score: Number(progress?.abilities?.find((a: any) => a.id === d.id)?.score ?? 0) || 0,
          }))
          if (!dims.length) return null
          const scores = dims.map((d) => d.score)
          return {
            course: { id: c.id, name: c.name || c.id },
            color: '',
            dims,
            avg: Math.round(scores.reduce((a, b) => a + b, 0) / scores.length),
            locked: false,
            axes: dims.length,
          } as Face
        } catch {
          return null
        }
      })
    )
    const real = got.filter((x): x is Face => !!x)
    real.forEach((f, i) => { f.color = COURSE_COLORS[i % COURSE_COLORS.length] })
    const locked: Face[] = []
    for (let i = real.length; i < MIN_FACES; i++) {
      locked.push({ course: { id: '', name: '未解锁' }, color: '#4d5b78', dims: [], avg: 0, locked: true, axes: 5 })
    }
    faces.value = [...real, ...locked]
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

// ---------------- 雷达几何 ----------------

/** 正 N 边环顶点（半径 r，向上取正方向） */
function ringPts(axes: number, r: number): string {
  return axisPts(axes, r).map((p) => p.join(',')).join(' ')
}
function axisPts(axes: number, r: number): [number, number][] {
  const out: [number, number][] = []
  for (let i = 0; i < axes; i++) {
    const ang = (-90 + (360 / axes) * i) * (Math.PI / 180)
    out.push([50 + (r / 2) * Math.cos(ang) * 0.92, 50 + (r / 2) * Math.sin(ang) * 0.92])
  }
  return out
}
function shapePt(f: Face, i: number): [number, number] {
  const axes = f.dims.length
  const ang = (-90 + (360 / axes) * i) * (Math.PI / 180)
  const r = (Math.max(4, Math.min(100, f.dims[i].score)) / 100) * 29 * 0.92
  return [50 + r * Math.cos(ang), 50 + r * Math.sin(ang)]
}
function shapePts(f: Face): string {
  return f.dims.map((_, i) => shapePt(f, i).join(',')).join(' ')
}

onMounted(loadAll)
</script>

<style scoped>
.dice-page {
  min-height: 100vh; background: var(--paper-200); color: var(--ink-900);
  font-family: var(--font-sans); display: flex; flex-direction: column;
  padding: 14px 22px 18px; overflow: hidden;
}
.dc-head {
  display: flex; align-items: center; gap: 14px;
  padding: 10px 14px; border-radius: var(--r-md);
  background: var(--paper-50); border: 1px solid var(--paper-400); box-shadow: var(--shadow-1);
}
.dc-back {
  border: 1px solid var(--paper-400); background: transparent; color: var(--ink-500);
  border-radius: var(--r-sm); padding: 6px 12px; font-size: 12.5px; cursor: pointer; font-family: inherit;
}
.dc-back:hover { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); }
.dc-title h1 { margin: 0; font-size: 17px; font-weight: 700; }
.dc-title p { margin: 2px 0 0; font-size: 12px; color: var(--ink-400); }

.dc-error, .dc-loading {
  margin: 18px 0; padding: 14px 16px; border-radius: var(--r-md); font-size: 13px;
  background: var(--paper-100); color: var(--ink-500); border: 1px solid var(--paper-400);
}
.dc-error { border-color: var(--danger); background: var(--danger-soft); color: var(--danger); }

.dc-main {
  flex: 1; min-height: 0; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: 10px;
}

/* ---- 3D 舞台 ---- */
.dc-scene {
  flex: 1 1 auto; width: 100%; min-height: 0;
  display: grid; place-items: center;
  perspective: 1150px; perspective-origin: 50% 46%;
  cursor: grab; touch-action: none;
  background-image: radial-gradient(circle at 1px 1px, var(--paper-400) 1px, transparent 0);
  background-size: 30px 30px;
  border-radius: var(--r-md);
}
.dc-scene:active { cursor: grabbing; }
.dc-die {
  position: relative; transform-style: preserve-3d;
}
.dc-face {
  position: absolute; top: 0; left: 0;
  display: flex; flex-direction: column; align-items: center; gap: 5px;
  padding: 14px 10px 12px; box-sizing: border-box;
  background: var(--paper-50);
  border: 2px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-2), inset 0 0 24px rgba(var(--brand-rgb), 0.06);
}
/* 拓印质感：细密斜纹 */
.dc-face::before {
  content: ''; position: absolute; inset: 0; border-radius: var(--r-md);
  background: repeating-linear-gradient(45deg, rgba(var(--ink-rgb), 0.03) 0 2px, transparent 2px 6px);
  pointer-events: none;
}
.dc-face.locked {
  background: var(--paper-100);
  border-style: dashed;
  color: var(--ink-400);
  box-shadow: none;
}
.dc-face.locked::before { background: repeating-linear-gradient(45deg, rgba(var(--ink-rgb), 0.05) 0 3px, transparent 3px 9px); }

.dc-face-name { font-size: 13px; font-weight: 700; letter-spacing: 1px; }
.dc-radar { width: 128px; height: 128px; }
.dc-ring { fill: none; stroke: var(--paper-500); stroke-width: 1; }
.dc-ring-inner { stroke-dasharray: 3 3; }
.dc-axis { stroke: var(--paper-400); stroke-width: 0.8; }
.dc-shape { opacity: 0.3; stroke-width: 2; }

.dc-face-avg {
  font-size: 20px; font-weight: 700; font-family: var(--font-serif);
  font-variant-numeric: tabular-nums; color: var(--ink-900);
}
.dc-face-avg i { font-style: normal; font-size: 11px; color: var(--ink-500); }
.dc-face-dims { font-size: 10.5px; color: var(--ink-500); }

.dc-lock-icon { font-size: 30px; }
.dc-lock-text { font-size: 14px; font-weight: 700; letter-spacing: 2px; color: var(--ink-700); }
.dc-lock-sub {
  font-size: 10.5px; color: var(--ink-400); text-align: center; line-height: 1.6;
  max-width: 150px; margin: 0;
}
.dc-lock-btn {
  margin-top: 2px; padding: 6px 16px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-100); color: var(--ink-700);
  font-size: 12px; font-family: inherit; font-weight: 600;
}
.dc-lock-btn:hover { border-color: var(--brand); color: var(--brand-deep); background: var(--brand-soft); }

/* 顶/底盖：尺寸、位移、多边形裁切都由 capStyle() 按棱数现算 */
.dc-cap {
  position: absolute; left: 50%; top: 50%;
  background: var(--paper-100);
  border: 0;
  pointer-events: none;
}
.dc-cap-bot { background: var(--paper-200); }

.dc-hint { font-size: 11.5px; color: var(--ink-400); letter-spacing: 1px; }

.dc-index { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; max-width: 860px; }
.dc-chip {
  display: inline-flex; align-items: center; gap: 7px;
  padding: 6px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-50); color: var(--ink-900);
  font-size: 12px; font-family: inherit;
  transition: border-color var(--dur-2) var(--ease-out), background var(--dur-2) var(--ease-out);
}
.dc-chip:hover { border-color: var(--brand); background: var(--brand-soft); }
.dc-chip i { width: 8px; height: 8px; border-radius: 2px; }
.dc-chip b { font-family: var(--font-serif); color: var(--brand); font-variant-numeric: tabular-nums; }

@media (prefers-reduced-motion: reduce) {
  .dc-chip, .dc-back, .dc-lock-btn { transition: none; }
}
</style>
