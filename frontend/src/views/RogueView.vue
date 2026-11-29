<script setup lang="ts">
/**
 * 知识小岛 · 俯视角动作肉鸽（移动 + 自动射击 + 走位躲弹幕）
 *
 * 学习只做调味：一局只在每层结束的「知识之门」出现一道题，答对给攻击加成，
 * 判分走 practice/eval（只判分不入账）；能力值只从能力图谱读取。
 * 游戏状态是普通对象（不走 Vue 响应式），rAF 直接跑帧，HUD 每 100ms 同步一次。
 */
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getManifest } from '@/api/course'
import {
  buildQuestionPool, getAbilities, judgeAnswer,
  type RogueAbility, type RogueItem,
} from '@/api/rogue'
import RogueQuestion from '@/components/rogue/RogueQuestion.vue'
import {
  ARENA_H, ARENA_W, UPGRADES, applyQuiz, applyUpgrade, createState, hpPercent, layerSeconds,
  render, step, xpPercent, type ActionState, type Input,
} from '@/components/rogue/action'
import keyVisual from '@/assets/rogue/key-visual.png'
import hero from '@/assets/rogue/hero.png'
import mobSlime from '@/assets/rogue/mob-slime.png'
import mobBat from '@/assets/rogue/mob-bat.png'
import mobPaper from '@/assets/rogue/mob-paper.png'
import bossBook from '@/assets/rogue/boss-book.png'
import '@/styles/rogue.css'

const route = useRoute()
const router = useRouter()
const courseId = computed(() =>
  String(route.params.courseId || localStorage.getItem('dsh_course_id') || '')
)

const canvasEl = ref<HTMLCanvasElement | null>(null)
const loading = ref(true)
const error = ref('')
const courseName = ref('')
const pool = ref<RogueItem[]>([])
const dims = ref<RogueAbility[]>([])
const question = ref<RogueItem | null>(null)
const judging = ref(false)
const quizFeedback = ref('')
const showCodex = ref(false)
const isFull = ref(false)
const portraitTip = ref(false)

/* 全屏只做「显示缩放」：世界仍是 900×560，按视口等比铺满、居中留边，
   位移与判定仍用世界坐标，所以数值曲线和窗口大小无关。 */
const view = { w: 0, h: 0, dpr: 1, k: 1, ox: 0, oy: 0 }
/* 静态背景（桌面渐变 + 场地投影）整体烘焙成一张离屏图：
   每帧重算 shadowBlur / 径向渐变很贵，烘焙后只做一次 drawImage。 */
let bgCache: HTMLCanvasElement | null = null
let bgKey = ''

const META_KEY = 'dsh_rogue_meta_v2'
interface Meta { runs: number; wins: number; bestLayer: number; bestKills: number }
const meta = ref<Meta>(loadMeta())

const ui = ref({
  phase: 'title' as string,
  hp: 0, maxHp: 0, hpPct: 100, xpPct: 0, level: 1,
  layer: 1, t: 0, kills: 0, quizzes: 0, quizCorrect: 0, quizTotal: 0,
  dashCd: 0, layerLeft: layerSeconds(),
  result: null as string | null,
  weakest: null as { name: string; score: number } | null,
  upgrades: [] as string[],
  choices: [] as string[],
  pendingUpgrade: false as boolean,
})

let game: ActionState | null = null
let ctx: CanvasRenderingContext2D | null = null
let raf = 0
let lastT = 0
let lastHud = 0
let lastPhase = 'title'
let recorded = false
const sprites: Record<string, HTMLImageElement> = {}
const keys = new Set<string>()
const joy = { x: 0, y: 0, active: false, sx: 0, sy: 0, cx: 0, cy: 0 }
const joyUi = ref({ show: false, x: 0, y: 0, dx: 0, dy: 0 })
let dashQueued = false

function loadMeta(): Meta {
  try {
    const raw = localStorage.getItem(META_KEY)
    if (raw) return { runs: 0, wins: 0, bestLayer: 0, bestKills: 0, ...JSON.parse(raw) }
  } catch { /* noop */ }
  return { runs: 0, wins: 0, bestLayer: 0, bestKills: 0 }
}
function saveMeta(m: Meta) {
  try { localStorage.setItem(META_KEY, JSON.stringify(m)) } catch { /* noop */ }
}

function preload() {
  const map: Record<string, string> = {
    'hero.png': hero, 'mob-slime.png': mobSlime, 'mob-bat.png': mobBat,
    'mob-paper.png': mobPaper, 'boss-book.png': bossBook,
  }
  for (const [k, url] of Object.entries(map)) {
    const im = new Image()
    im.src = url
    sprites[k] = im
  }
}

function syncUi() {
  if (!game) return
  const g = game
  const u = ui.value
  u.phase = g.phase
  u.hp = g.player.hp
  u.maxHp = g.player.maxHp
  u.hpPct = hpPercent(g)
  u.xpPct = xpPercent(g)
  u.level = g.player.level
  u.layer = g.layer
  u.t = g.t
  u.kills = g.kills
  u.quizzes = g.quizzes
  u.quizCorrect = g.quizCorrect
  u.quizTotal = g.quizTotal
  u.dashCd = g.player.dashCd
  u.layerLeft = Math.max(0, layerSeconds() - g.layerT)
  u.result = g.result
  u.weakest = g.weakest
  u.upgrades = g.upgrades.slice()
  u.choices = g.levelChoices.slice()
  u.pendingUpgrade = g.pendingUpgrade
  if (g.phase === 'quiz' && !question.value && pool.value.length) {
    quizFeedback.value = ''
    question.value = pool.value[Math.floor(Math.random() * pool.value.length)]
  }
  if (g.phase === 'result' && !recorded) {
    recorded = true
    const m = loadMeta()
    m.runs += 1
    if (g.result === 'win') m.wins += 1
    m.bestLayer = Math.max(m.bestLayer, g.result === 'win' ? 5 : g.layer)
    m.bestKills = Math.max(m.bestKills, g.kills)
    saveMeta(m)
    meta.value = m
  }
}

function readInput(): Input {
  let dx = 0, dy = 0
  if (keys.has('a') || keys.has('arrowleft')) dx -= 1
  if (keys.has('d') || keys.has('arrowright')) dx += 1
  if (keys.has('w') || keys.has('arrowup')) dy -= 1
  if (keys.has('s') || keys.has('arrowdown')) dy += 1
  if (joy.active) { dx = joy.x; dy = joy.y }
  const dash = keys.has(' ') || dashQueued
  dashQueued = false
  return { dx, dy, dash }
}

function resizeCanvas() {
  const el = canvasEl.value
  if (!el) return
  const dpr = Math.min(2, window.devicePixelRatio || 1)
  const w = el.clientWidth || window.innerWidth
  const h = el.clientHeight || window.innerHeight
  view.w = w; view.h = h; view.dpr = dpr
  el.width = Math.max(1, Math.round(w * dpr))
  el.height = Math.max(1, Math.round(h * dpr))
  // 顶部留给标题栏 + HUD，底部留给操作提示；场地在这块区域里等比放到最大，
  // 这样小怪不会从 HUD 底下冒出来，也避免角色被顶栏遮住。
  const bandTop = w < 720 ? 104 : 82
  const bandBottom = 26
  const availH = Math.max(180, h - bandTop - bandBottom)
  view.k = Math.min(w / ARENA_W, availH / ARENA_H)
  view.ox = (w - ARENA_W * view.k) / 2
  view.oy = bandTop + (availH - ARENA_H * view.k) / 2
  portraitTip.value = w < 760 && h > w * 1.15
  buildBackground()
}

function buildBackground() {
  const { w, h, dpr, k, ox, oy } = view
  const bw = ARENA_W * k
  const bh = ARENA_H * k
  const c = document.createElement('canvas')
  c.width = Math.max(1, Math.round(w * dpr))
  c.height = Math.max(1, Math.round(h * dpr))
  const g = c.getContext('2d')
  if (!g) return
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  // 桌面
  g.fillStyle = '#e7e2d6'
  g.fillRect(0, 0, w, h)
  const grad = g.createRadialGradient(
    w / 2, h / 2, Math.min(w, h) * 0.18,
    w / 2, h / 2, Math.max(w, h) * 0.78,
  )
  grad.addColorStop(0, '#f4f1e9')
  grad.addColorStop(1, '#e2dcd0')
  g.fillStyle = grad
  g.fillRect(0, 0, w, h)
  // 场地板 + 投影
  g.save()
  g.shadowColor = 'rgba(22, 23, 26, .22)'
  g.shadowBlur = 26
  g.shadowOffsetY = 9
  g.fillStyle = '#faf7f0'
  g.beginPath()
  if (typeof (g as any).roundRect === 'function') (g as any).roundRect(ox, oy, bw, bh, 12)
  else g.rect(ox, oy, bw, bh)
  g.fill()
  g.restore()
  bgCache = c
  bgKey = `${w}x${h}x${dpr}`
}

function draw() {
  if (!ctx || !game) return
  const { w, h, dpr, k, ox, oy } = view
  if (!bgCache || bgKey !== `${w}x${h}x${dpr}`) buildBackground()
  // 静态背景一次贴图（含桌面与场地投影）
  ctx.setTransform(1, 0, 0, 1, 0, 0)
  if (bgCache) ctx.drawImage(bgCache, 0, 0)
  // 世界坐标整体缩放绘制
  ctx.setTransform(dpr * k, 0, 0, dpr * k, dpr * ox, dpr * oy)
  render(ctx, game, sprites)
}

async function toggleFullscreen() {
  try {
    if (document.fullscreenElement) await document.exitFullscreen()
    else await document.documentElement.requestFullscreen()
  } catch { /* 用户拒绝或浏览器不支持时静默 */ }
}

function onFullChange() {
  isFull.value = !!document.fullscreenElement
  resizeCanvas()
}

function loop(ts: number) {
  raf = requestAnimationFrame(loop)
  if (!game || !ctx) return
  const dt = Math.min(0.05, (ts - lastT) / 1000 || 0.016)
  lastT = ts
  if (game.phase === 'playing') step(game, dt, readInput())
  draw()
  if (game.phase !== lastPhase) {
    lastPhase = game.phase
    syncUi()
  } else if (ts - lastHud > 100) {
    lastHud = ts
    syncUi()
  }
}

function newGame() {
  game = createState(dims.value)
  recorded = false
  question.value = null
  quizFeedback.value = ''
  joy.active = false
  joyUi.value.show = false
  lastPhase = 'title'
  syncUi()
}

function startRun() {
  if (!game) newGame()
  game!.phase = 'playing'
  lastPhase = 'playing'
  syncUi()
}

function restart() {
  newGame()
  game!.phase = 'playing'
  lastPhase = 'playing'
  syncUi()
}

function chooseUpgrade(key: string) {
  if (!game) return
  applyUpgrade(game, key)
  syncUi()
}

async function onQuizSubmit(answer: any) {
  const q = question.value
  if (!q || !game || judging.value) return
  judging.value = true
  // applyQuiz 会翻转 pendingUpgrade，先记下本次答题类型再区分反馈文案
  const upgradeQuiz = game.pendingUpgrade
  try {
    const v = await judgeAnswer(courseId.value, q, answer)
    quizFeedback.value = upgradeQuiz
      ? (v.correct ? '答对了！选择一项能力提升' : '答错了，本次升级没有获得提升')
      : (v.correct ? '答对了！获得知识加成' : '答错了也没关系，喝口茶继续冒险')
    applyQuiz(game, v.correct)
    question.value = null
  } catch (e: any) {
    quizFeedback.value = '判分失败：' + String(e?.message || '请重试')
  } finally {
    judging.value = false
    syncUi()
  }
}

function onKeyDown(e: KeyboardEvent) {
  const k = e.key.toLowerCase()
  if ([' ', 'arrowup', 'arrowdown', 'arrowleft', 'arrowright'].includes(k)) e.preventDefault()
  keys.add(k)
}
function onKeyUp(e: KeyboardEvent) { keys.delete(e.key.toLowerCase()) }

function pointerDown(e: PointerEvent) {
  const el = canvasEl.value
  if (!el) return
  el.setPointerCapture(e.pointerId)
  const r = el.getBoundingClientRect()
  joy.active = true
  joy.sx = joy.cx = e.clientX - r.left
  joy.sy = joy.cy = e.clientY - r.top
  joy.x = joy.y = 0
  joyUi.value = { show: true, x: joy.sx, y: joy.sy, dx: 0, dy: 0 }
}
function pointerMove(e: PointerEvent) {
  if (!joy.active || !canvasEl.value) return
  const r = canvasEl.value.getBoundingClientRect()
  joy.cx = e.clientX - r.left
  joy.cy = e.clientY - r.top
  const dx = joy.cx - joy.sx, dy = joy.cy - joy.sy
  const len = Math.hypot(dx, dy) || 1
  const cap = Math.min(1, len / 55)
  joy.x = dx / len * cap
  joy.y = dy / len * cap
  joyUi.value = { show: true, x: joy.sx, y: joy.sy, dx: joy.x * 42, dy: joy.y * 42 }
}
function pointerUp() {
  joy.active = false
  joy.x = joy.y = 0
  joyUi.value.show = false
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    if (!courseId.value) { router.push('/courses'); return }
    const [abilities, manifest] = await Promise.all([
      getAbilities(courseId.value), getManifest(courseId.value),
    ])
    dims.value = abilities
    pool.value = buildQuestionPool(manifest)
    courseName.value = String(manifest?.course?.name || courseId.value)
    if (!pool.value.length) {
      error.value = '这门课暂时没有可练习的题目，先去闯关积累吧。'
      return
    }
    preload()
    newGame()
    const el = canvasEl.value
    if (el) ctx = el.getContext('2d')
    meta.value = loadMeta()
    lastT = performance.now()
    raf = requestAnimationFrame(loop)
  } catch (e: any) {
    error.value = String(e?.response?.data?.detail || e?.message || '加载失败')
  } finally {
    loading.value = false
    // canvas 在 v-else 分支里，必须等它挂载后才能取 2D 上下文
    await nextTick()
    if (!ctx && canvasEl.value) {
      ctx = canvasEl.value.getContext('2d')
      lastT = performance.now()
    }
    resizeCanvas()
  }
}

onMounted(() => {
  window.addEventListener('keydown', onKeyDown)
  window.addEventListener('keyup', onKeyUp)
  window.addEventListener('resize', resizeCanvas)
  document.addEventListener('fullscreenchange', onFullChange)
  load()
})
onUnmounted(() => {
  cancelAnimationFrame(raf)
  window.removeEventListener('keydown', onKeyDown)
  window.removeEventListener('keyup', onKeyUp)
  window.removeEventListener('resize', resizeCanvas)
  document.removeEventListener('fullscreenchange', onFullChange)
})

function go(path: string) { router.push(path) }
const accuracy = computed(() => ui.value.quizTotal
  ? Math.round((ui.value.quizCorrect / ui.value.quizTotal) * 100) : 0)
const timeText = computed(() => {
  const s = Math.floor(ui.value.t)
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
})
</script>

<template>
  <div class="rogue-app">
    <header class="rg-head">
      <div class="rg-head-left">
        <button class="rg-back" type="button" @click="go('/capability/' + courseId)">← 我的能力</button>
        <div class="rg-head-title">
          <h1>知识小岛</h1>
          <p class="rg-sub">{{ courseName }} · 走位、清怪、躲弹幕</p>
        </div>
      </div>
      <div class="rg-head-right">
        <button class="rg-ghost" type="button" @click="toggleFullscreen">{{ isFull ? '退出全屏' : '全屏' }}</button>
        <button class="rg-ghost" type="button" @click="showCodex = !showCodex">战绩</button>
        <button class="rg-ghost" type="button" @click="restart">重开一局</button>
      </div>
    </header>

    <div v-if="loading" class="rg-loading">正在准备冒险…</div>
    <div v-else-if="error" class="rg-error">
      <p>{{ error }}</p>
      <button class="rg-primary" type="button" @click="go('/courses')">去选课中心</button>
    </div>

    <template v-else>
      <section v-if="showCodex" class="rg-codex fx-fade">
        <h2>冒险战绩</h2>
        <p>共 {{ meta.runs }} 局 · 通关 {{ meta.wins }} 次 · 最远第 {{ meta.bestLayer }} 层 · 单局最多击退 {{ meta.bestKills }} 只小怪</p>
        <p class="rg-codex-note">一局约 3 分钟，刷新页面会重新开局；战绩只存本地，不写入学习进度。</p>
      </section>

      <div class="rg-stage">
        <canvas
          ref="canvasEl"
          @pointerdown="pointerDown"
          @pointermove="pointerMove"
          @pointerup="pointerUp"
          @pointercancel="pointerUp"
        />

        <!-- HUD -->
        <div class="rg-hud">
          <div class="rg-hud-bar">
            <span class="rg-hud-label">生命</span>
            <div class="rg-bar"><i :style="{ width: ui.hpPct + '%' }" /></div>
            <b>{{ Math.round(ui.hp) }} / {{ Math.round(ui.maxHp) }}</b>
          </div>
          <div class="rg-hud-bar rg-hud-xp">
            <span class="rg-hud-label">Lv.{{ ui.level }}</span>
            <div class="rg-bar"><i :style="{ width: ui.xpPct + '%' }" /></div>
          </div>
          <div class="rg-hud-chips">
            <span class="rg-chip">第 {{ ui.layer }}/5 层</span>
            <span class="rg-chip">{{ timeText }}</span>
            <span class="rg-chip">击退 {{ ui.kills }}</span>
            <span class="rg-chip">{{ ui.layer < 5 ? '知识之门 ' + Math.ceil(ui.layerLeft) + 's' : 'Boss 战' }}</span>
            <span class="rg-chip" :class="{ off: ui.dashCd > 0 }">冲刺 {{ ui.dashCd > 0 ? ui.dashCd.toFixed(1) + 's' : '就绪' }}</span>
          </div>
        </div>

        <!-- 虚拟摇杆 -->
        <div v-if="joyUi.show" class="rg-joy" :style="{ left: joyUi.x + 'px', top: joyUi.y + 'px' }">
          <i :style="{ transform: `translate(${joyUi.dx}px, ${joyUi.dy}px)` }" />
        </div>

        <!-- 触屏冲刺 -->
        <button class="rg-dash" type="button" @pointerdown.stop="dashQueued = true">冲刺</button>

        <!-- 开始 -->
        <div v-if="ui.phase === 'title'" class="rg-overlay">
          <div class="rg-modal rg-title">
            <img :src="keyVisual" alt="知识小岛" />
            <h2>知识小岛 · 出发！</h2>
            <p>WASD / 方向键 / 按住画面拖动 移动，角色自动攻击最近的小怪；空格或右下角按钮冲刺。</p>
            <p class="rg-title-hint">站着不动会被围住，边走边打、躲开橙色弹幕才能活到 Boss。</p>
            <p class="rg-title-hint">每层结束会遇到一道「知识之门」，答对给攻击加成——一局只有 4 道题。</p>
            <button class="rg-primary rg-big" type="button" @click="startRun">开始冒险 →</button>
          </div>
        </div>

        <!-- 升级三选一 -->
        <div v-else-if="ui.phase === 'levelup'" class="rg-overlay">
          <div class="rg-modal">
            <h2>升级！挑一个强化</h2>
            <div class="rg-upgrade-grid">
              <button v-for="k in ui.choices" :key="k" type="button" class="rg-upgrade" @click="chooseUpgrade(k)">
                <span class="rg-upgrade-icon">{{ UPGRADES[k].icon }}</span>
                <b>{{ UPGRADES[k].name }}</b>
                <small>{{ UPGRADES[k].desc }}</small>
              </button>
            </div>
          </div>
        </div>

        <!-- 升级答题（答对才给三选一）与知识之门 -->
        <div v-else-if="ui.phase === 'quiz'" class="rg-overlay">
          <div class="rg-modal rg-quiz">
            <h2 v-if="ui.pendingUpgrade">升级试炼 · Lv.{{ ui.level }}</h2>
            <h2 v-else>知识之门 · 第 {{ ui.layer }} 层</h2>
            <p v-if="ui.pendingUpgrade" class="rg-map-hint">答对才能挑选能力提升；答错本次升级没有加成。判分不计入学习进度。</p>
            <p v-else class="rg-map-hint">答对获得攻击加成与回血；答错不惩罚，继续冒险。判分不计入学习进度。</p>
            <RogueQuestion v-if="question" :question="question" :judging="judging" @submit="onQuizSubmit" />
            <p v-if="quizFeedback" class="rg-flash">{{ quizFeedback }}</p>
          </div>
        </div>

        <!-- 结算 -->
        <div v-else-if="ui.phase === 'result'" class="rg-overlay">
          <div class="rg-modal rg-result">
            <h2>{{ ui.result === 'win' ? '通关啦！混沌书灵合上了书页' : '这次被小怪围住了，再来一局？' }}</h2>
            <p class="rg-result-sub">
              {{ timeText }} · 击退 {{ ui.kills }} 只 · 到第 {{ ui.layer }} 层 ·
              知识之门 {{ ui.quizCorrect }}/{{ ui.quizTotal }}（{{ accuracy }}%）
            </p>
            <div v-if="ui.weakest" class="rg-weak">
              最薄弱的能力：<b>{{ ui.weakest.name }}</b>（{{ Math.round(ui.weakest.score) }} 分）
              —— 去闯关练上去，下一局血更厚、打得更疼。
            </div>
            <p class="rg-result-note">本局为纯练习：题目判分不写入学习进度，能力值只从能力图谱读取。</p>
            <div class="rg-result-acts">
              <button class="rg-primary" type="button" @click="go('/play/' + courseId)">回闯关提升能力 →</button>
              <button class="rg-ghost" type="button" @click="restart">再来一局</button>
              <button class="rg-ghost" type="button" @click="go('/capability/' + courseId)">看能力图谱</button>
            </div>
          </div>
        </div>

        <p class="rg-hint">
          WASD / 方向键 移动 · 自动攻击 · 空格冲刺 · 触屏拖动摇杆
        </p>
        <p v-if="portraitTip" class="rg-rotate">横屏玩会更舒服 ↔</p>
      </div>
    </template>
  </div>
</template>
