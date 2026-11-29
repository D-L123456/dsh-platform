/**
 * 俯视角动作肉鸽引擎（纯逻辑 + Canvas 绘制，不含 Vue / 网络）。
 *
 * 与 tools/rogue_action_balance.py 的时间步进模型同构，参数全部来自
 * `@/data/rogue-action-balance.json`（1500 局蒙特卡洛验证后导出）。
 * 核心命题：站着不动会被围死，走位风筝才能活；知识只在每层「知识之门」出现一次。
 */
import P0 from '@/data/rogue-action-balance.json'
import type { RogueAbility } from '@/api/rogue'

const P = P0 as Record<string, any>

/** 世界坐标尺寸：所有数值（刷怪半径、移速、场地）都按这套坐标调平过。
 *  全屏只改变「显示缩放」，不改世界尺寸，否则走位空间变大、已验证的曲线会失真。 */
export const ARENA_W: number = P.arena_w
export const ARENA_H: number = P.arena_h

export type Phase = 'title' | 'playing' | 'levelup' | 'quiz' | 'result'

export interface Bullet { x: number; y: number; vx: number; vy: number; dmg: number; pierce: number; life: number }
export interface EnemyBullet { x: number; y: number; vx: number; vy: number; life: number }
export interface Enemy {
  id: number
  x: number; y: number; hp: number; maxHp: number
  speed: number; dmg: number; elite: boolean; boss: boolean; art: string
  hitFlash: number
}
export interface Orb { x: number; y: number; xp: number; heal?: boolean }
export interface Floater { x: number; y: number; text: string; life: number; color: string }

export interface Player {
  x: number; y: number; hp: number; maxHp: number
  atk: number; atkSpeed: number; move: number; range: number
  crit: number; pierce: number; pickup: number
  level: number; xp: number; xpNeed: number
  invuln: number; shootCd: number; dashCd: number; dashT: number
  facing: number
}

export interface ActionState {
  t: number
  layer: number
  layerT: number
  phase: Phase
  result: 'win' | 'lose' | null
  player: Player
  enemies: Enemy[]
  bullets: Bullet[]
  enemyBullets: EnemyBullet[]
  orbs: Orb[]
  floaters: Floater[]
  kills: number
  quizzes: number
  quizCorrect: number
  quizTotal: number
  upgrades: string[]
  spawnAcc: number
  volleyT: number
  bossSpawned: boolean
  seq: number
  avgScore: number
  dims: { id: string; name: string; score: number }[]
  weakest: { name: string; score: number } | null
  levelChoices: string[]
  /** 升级答题挂起标记：答对才进入三选一，答错本次升级无加成 */
  pendingUpgrade: boolean
}

export const UPGRADES: Record<string, { name: string; desc: string; icon: string }> = {
  atk: { name: '尖尖铅笔', desc: '攻击 +16%', icon: '✎' },
  speed: { name: '轻快步伐', desc: '攻速 +12%', icon: '»' },
  move: { name: '风之靴', desc: '移速 +10%', icon: '➤' },
  hp: { name: '厚厚书页', desc: '生命上限 +14 并回血', icon: '♥' },
  range: { name: '望远镜', desc: '射程 +30', icon: '◎' },
  crit: { name: '灵感火花', desc: '暴击率 +6%', icon: '✧' },
  pierce: { name: '长矛笔', desc: '子弹穿透 +1', icon: '↠' },
  pickup: { name: '吸铁书签', desc: '拾取范围 +26', icon: '◈' },
}

const UP_KEYS = Object.keys(UPGRADES)
const ART_BY_KIND = ['mob-slime.png', 'mob-bat.png', 'mob-paper.png']

export function createState(dims: RogueAbility[], seed = Date.now()): ActionState {
  const avg = dims.length ? dims.reduce((a, d) => a + d.score, 0) / dims.length : 0
  const maxHp = P.hp_base + P.hp_per_score * avg
  const weakest = dims.length
    ? dims.reduce((a, b) => (a.score <= b.score ? a : b))
    : null
  const s: ActionState = {
    t: 0, layer: 1, layerT: 0, phase: 'title', result: null,
    player: {
      x: P.arena_w / 2, y: P.arena_h / 2,
      hp: maxHp, maxHp,
      atk: P.atk_base + P.atk_per_score * avg,
      atkSpeed: P.atk_speed_base + P.atk_speed_per_score * avg,
      move: P.move_base + P.move_per_score * avg,
      range: P.range, crit: P.crit_chance, pierce: P.pierce, pickup: 62,
      level: 1, xp: 0, xpNeed: P.xp_per_level,
      invuln: 0, shootCd: 0, dashCd: 0, dashT: 0, facing: 0,
    },
    enemies: [], bullets: [], enemyBullets: [], orbs: [], floaters: [],
    kills: 0, quizzes: 0, quizCorrect: 0, quizTotal: 0, upgrades: [],
    spawnAcc: 0, volleyT: 0, bossSpawned: false, seq: 1,
    avgScore: avg,
    dims: dims.map((d) => ({ id: d.id, name: d.name, score: d.score })),
    weakest: weakest ? { name: weakest.name, score: weakest.score } : null,
    levelChoices: [],
    pendingUpgrade: false,
  }
  s.seq = seed % 100000
  return s
}

export function rand(s: ActionState): number {
  s.seq = (s.seq * 1664525 + 1013904223) >>> 0
  return s.seq / 4294967296
}

function clamp(v: number, lo: number, hi: number) { return Math.max(lo, Math.min(hi, v)) }

function hpScale(s: ActionState) {
  return P.enemy_hp_low + (P.enemy_hp_high - P.enemy_hp_low) * s.avgScore / 100
}
function dmgScale(s: ActionState) {
  return P.enemy_dmg_low + (P.enemy_dmg_high - P.enemy_dmg_low) * s.avgScore / 100
}

export interface Input { dx: number; dy: number; dash: boolean }

export function spawnEnemy(s: ActionState): void {
  if (s.enemies.length >= P.spawn_cap) return
  const p = s.player
  let ex: number, ey: number
  if (rand(s) < 0.6) {
    const ang = rand(s) * Math.PI * 2
    const r = 230 + rand(s) * 100
    ex = clamp(p.x + Math.cos(ang) * r, 8, P.arena_w - 8)
    ey = clamp(p.y + Math.sin(ang) * r, 8, P.arena_h - 8)
  } else {
    const side = Math.floor(rand(s) * 4)
    ex = side < 2 ? rand(s) * P.arena_w : (side === 2 ? 0 : P.arena_w)
    ey = side < 2 ? (side === 0 ? 0 : P.arena_h) : rand(s) * P.arena_h
  }
  const elite = s.kills > 0 && s.kills % P.elite_every === 0
  const hp = ((P.enemy_hp_base + P.enemy_hp_per_layer * (s.layer - 1)) * hpScale(s))
    * (elite ? P.elite_hp_mult : 1)
  s.enemies.push({
    id: s.seq++, x: ex, y: ey, hp, maxHp: hp,
    speed: P.enemy_speed_base + P.enemy_speed_per_layer * (s.layer - 1),
    dmg: ((P.enemy_dmg_base + P.enemy_dmg_per_layer * (s.layer - 1)) * dmgScale(s))
      * (elite ? P.elite_dmg_mult : 1),
    elite, boss: false,
    art: ART_BY_KIND[Math.floor(rand(s) * ART_BY_KIND.length)],
    hitFlash: 0,
  })
}

function spawnBoss(s: ActionState): void {
  const hp = P.boss_hp * hpScale(s)
  s.enemies.push({
    id: s.seq++, x: P.arena_w - 70, y: 70, hp, maxHp: hp,
    speed: P.boss_speed, dmg: P.boss_dmg * dmgScale(s),
    elite: false, boss: true, art: 'boss-book.png', hitFlash: 0,
  })
  s.bossSpawned = true
  s.floaters.push({ x: P.arena_w / 2, y: P.arena_h / 2, text: '混沌书灵出现了！', life: 2.2, color: '#a32d2d' })
}

function fire(s: ActionState): void {
  const p = s.player
  let target: Enemy | null = null
  let td = 1e9
  for (const e of s.enemies) {
    const d = Math.hypot(e.x - p.x, e.y - p.y)
    if (d < p.range && d < td) { target = e; td = d }
  }
  if (!target) return
  const ang = Math.atan2(target.y - p.y, target.x - p.x)
  p.facing = ang
  const crit = rand(s) < p.crit
  const bullet: Bullet = {
    x: p.x + Math.cos(ang) * 16, y: p.y + Math.sin(ang) * 16,
    vx: Math.cos(ang) * P.bullet_speed, vy: Math.sin(ang) * P.bullet_speed,
    dmg: p.atk * (crit ? P.crit_mult : 1),
    pierce: p.pierce, life: 1.2,
  }
  s.bullets.push(bullet)
  if (crit) s.floaters.push({ x: target.x, y: target.y - 18, text: '暴击!', life: 0.6, color: '#c9862b' })
}

function volley(s: ActionState): void {
  // 齐射：从随机方向来一排弹幕，只能靠走位躲
  const p = s.player
  const base = rand(s) * Math.PI * 2
  const n = 7
  for (let i = 0; i < n; i++) {
    const ang = base + (i - (n - 1) / 2) * 0.16
    const d = 330
    const x = p.x + Math.cos(ang) * d
    const y = p.y + Math.sin(ang) * d
    const speed = 210
    s.enemyBullets.push({
      x, y, vx: -Math.cos(ang) * speed, vy: -Math.sin(ang) * speed, life: 2.6,
    })
  }
  const vscale = P.volley_low + (P.volley_high - P.volley_low) * s.avgScore / 100
  ;(s as any).__volleyDmg = P.volley_dmg * vscale
}

function hurt(s: ActionState, dmg: number, label = ''): void {
  const p = s.player
  if (p.invuln > 0) return
  p.hp = Math.max(0, p.hp - dmg)
  p.invuln = P.invuln
  s.floaters.push({ x: p.x, y: p.y - 24, text: `-${Math.round(dmg)} ${label}`, life: 0.8, color: '#e24b4a' })
  if (p.hp <= 0) {
    s.result = 'lose'
    s.phase = 'result'
  }
}

function gainXp(s: ActionState, n: number): void {
  const p = s.player
  p.xp += n
  while (p.xp >= p.xpNeed) {
    p.xp -= p.xpNeed
    p.level += 1
    p.xpNeed = P.xp_per_level * p.level
    // 升级改为先答题：答对才给三选一，不在此时生成 levelChoices
    s.pendingUpgrade = true
    s.phase = 'quiz'
  }
}

function pickChoices(s: ActionState): string[] {
  const pool = UP_KEYS.slice()
  const out: string[] = []
  while (pool.length && out.length < 3) {
    out.push(pool.splice(Math.floor(rand(s) * pool.length), 1)[0])
  }
  return out
}

export function applyUpgrade(s: ActionState, key: string): void {
  const p = s.player
  switch (key) {
    case 'atk': p.atk *= 1 + P.levelup_atk; break
    case 'speed': p.atkSpeed *= 1.12; break
    case 'move': p.move *= 1.10; break
    case 'hp': p.maxHp += 14; p.hp = Math.min(p.maxHp, p.hp + 18); break
    case 'range': p.range += 30; break
    case 'crit': p.crit = Math.min(0.6, p.crit + 0.06); break
    case 'pierce': p.pierce += 1; break
    case 'pickup': p.pickup += 26; break
  }
  s.upgrades.push(key)
  s.levelChoices = []
  s.pendingUpgrade = false
  s.phase = 'playing'
}

/**
 * 答题结算入口，两种答题共用判分链路：
 * - pendingUpgrade（升级答题）：答对弹三选一；答错本次升级无加成，直接恢复战斗。
 * - 否则为知识之门：答对给攻击加成与回血，答错只给少量回血（不惩罚），层级推进。
 */
export function applyQuiz(s: ActionState, correct: boolean): void {
  const p = s.player
  if (s.pendingUpgrade) {
    if (correct) {
      s.levelChoices = pickChoices(s)
      s.phase = 'levelup'
    } else {
      s.pendingUpgrade = false
      s.phase = 'playing'
      s.floaters.push({ x: p.x, y: p.y - 30, text: '答错，本次升级无加成', life: 1.6, color: '#854f0b' })
    }
    return
  }
  s.quizzes += 1
  s.quizTotal += 1
  if (correct) {
    s.quizCorrect += 1
    p.atk *= 1 + P.quiz_bonus_atk
    p.hp = Math.min(p.maxHp, p.hp + p.maxHp * P.quiz_heal_correct)
    s.floaters.push({ x: p.x, y: p.y - 30, text: '知识加成！攻击↑', life: 1.6, color: '#0c8599' })
  } else {
    p.hp = Math.min(p.maxHp, p.hp + p.maxHp * P.quiz_heal_wrong)
    s.floaters.push({ x: p.x, y: p.y - 30, text: '喝口茶，继续冒险', life: 1.6, color: '#854f0b' })
  }
  s.layer += 1
  s.layerT = 0
  s.phase = 'playing'
}

/** 一帧推进。返回是否需要暂停（进入升级 / 知识之门 / 结算） */
export function step(s: ActionState, dtRaw: number, input: Input): void {
  if (s.phase !== 'playing') return
  const dt = Math.min(0.033, dtRaw)
  const p = s.player
  s.t += dt
  s.layerT += dt
  p.invuln = Math.max(0, p.invuln - dt)
  p.shootCd -= dt
  p.dashCd = Math.max(0, p.dashCd - dt)
  p.dashT = Math.max(0, p.dashT - dt)

  // 冲刺
  if (input.dash && p.dashCd <= 0) {
    p.dashT = P.dash_seconds
    p.dashCd = P.dash_cd
    s.floaters.push({ x: p.x, y: p.y + 20, text: '冲刺!', life: 0.5, color: '#0c8599' })
  }
  const speed = p.move * (p.dashT > 0 ? P.dash_mult : 1)
  let dx = input.dx, dy = input.dy
  const il = Math.hypot(dx, dy)
  if (il > 1) { dx /= il; dy /= il }
  p.x = clamp(p.x + dx * speed * dt, P.player_radius, P.arena_w - P.player_radius)
  p.y = clamp(p.y + dy * speed * dt, P.player_radius, P.arena_h - P.player_radius)
  if (il > 0.01) p.facing = Math.atan2(dy, dx)

  // 刷怪
  const rate = P.spawn_base + P.spawn_per_layer * (s.layer - 1)
  if (!(s.layer === P.layers && s.bossSpawned)) {
    s.spawnAcc += rate * dt
    while (s.spawnAcc >= 1) { s.spawnAcc -= 1; spawnEnemy(s) }
  }
  if (s.layer === P.layers && !s.bossSpawned && s.layerT > 4) spawnBoss(s)

  // 自动射击
  if (p.shootCd <= 0) {
    const before = s.bullets.length
    fire(s)
    if (s.bullets.length > before) p.shootCd = 1 / p.atkSpeed
  }

  // 子弹
  for (let i = s.bullets.length - 1; i >= 0; i--) {
    const b = s.bullets[i]
    b.x += b.vx * dt; b.y += b.vy * dt; b.life -= dt
    let remove = b.life <= 0 || b.x < -20 || b.x > P.arena_w + 20 || b.y < -20 || b.y > P.arena_h + 20
    if (!remove) {
      for (const e of s.enemies) {
        if (e.hp <= 0) continue
        if (Math.hypot(e.x - b.x, e.y - b.y) < P.enemy_radius + 6) {
          e.hp -= b.dmg
          e.hitFlash = 0.12
          s.floaters.push({ x: e.x, y: e.y - 14, text: String(Math.round(b.dmg)), life: 0.5, color: '#0a6d7d' })
          b.pierce -= 1
          if (b.pierce < 0) remove = true
          break
        }
      }
    }
    if (remove) s.bullets.splice(i, 1)
  }

  // 敌人追击 / 死亡 / 接触
  for (let i = s.enemies.length - 1; i >= 0; i--) {
    const e = s.enemies[i]
    e.hitFlash = Math.max(0, e.hitFlash - dt)
    if (e.hp <= 0) {
      s.enemies.splice(i, 1)
      s.kills += 1
      if (!e.boss) {
        s.orbs.push({ x: e.x, y: e.y, xp: P.xp_per_kill, heal: rand(s) < 0.06 })
        if (e.elite) s.orbs.push({ x: e.x + 12, y: e.y, xp: 2 })
      } else {
        s.result = 'win'
        s.phase = 'result'
        return
      }
      continue
    }
    const ex = p.x - e.x, ey = p.y - e.y
    const d = Math.hypot(ex, ey) || 1
    const es = e.boss ? P.boss_speed : e.speed
    e.x += ex / d * es * dt
    e.y += ey / d * es * dt
    if (d < P.player_radius + P.enemy_radius) hurt(s, e.dmg)
  }
  if (s.phase !== 'playing') return

  // 经验球吸取
  for (let i = s.orbs.length - 1; i >= 0; i--) {
    const o = s.orbs[i]
    const d = Math.hypot(p.x - o.x, p.y - o.y)
    if (d < p.pickup) {
      const pull = 260 * dt
      o.x += (p.x - o.x) / (d || 1) * pull
      o.y += (p.y - o.y) / (d || 1) * pull
    }
    if (d < 18) {
      s.orbs.splice(i, 1)
      if (o.heal) p.hp = Math.min(p.maxHp, p.hp + 8)
      gainXp(s, o.xp)
      if (s.phase !== 'playing') return
    }
  }

  // 齐射弹幕
  s.volleyT += dt
  if (s.volleyT >= P.volley_every) { s.volleyT = 0; volley(s) }
  for (let i = s.enemyBullets.length - 1; i >= 0; i--) {
    const b = s.enemyBullets[i]
    b.x += b.vx * dt; b.y += b.vy * dt; b.life -= dt
    if (Math.hypot(p.x - b.x, p.y - b.y) < P.player_radius + 5) {
      hurt(s, (s as any).__volleyDmg ?? P.volley_dmg, '弹幕')
      s.enemyBullets.splice(i, 1)
    } else if (b.life <= 0) {
      s.enemyBullets.splice(i, 1)
    }
  }

  // 飘字
  for (let i = s.floaters.length - 1; i >= 0; i--) {
    const f = s.floaters[i]
    f.life -= dt; f.y -= 22 * dt
    if (f.life <= 0) s.floaters.splice(i, 1)
  }

  // 层推进：前 4 层进知识之门；第 5 层打 Boss
  if (s.layerT >= P.layer_seconds && s.layer < P.layers) {
    s.phase = 'quiz'
    return
  }
  if (s.t >= P.max_seconds && s.phase === 'playing') {
    s.result = 'lose'
    s.phase = 'result'
  }
}

/** 按图片原始宽高比绘制立绘，并把“脚底”钉在地面点上。
 *  原来用 drawImage(img, x, y, size, size) 把竖版立绘（如 hero 400×600）
 *  硬塞进正方形，人物被横向拉宽、纵向压扁；这里固定高度、宽度按比例算，
 *  既保住原画比例，又维持和原来一致的视觉高度。 */
function drawSpriteFit(
  ctx: CanvasRenderingContext2D,
  img: HTMLImageElement,
  cx: number,
  groundY: number,
  height: number,
): void {
  const nw = img.naturalWidth || img.width || 1
  const nh = img.naturalHeight || img.height || 1
  const w = height * (nw / nh)
  ctx.drawImage(img, cx - w / 2, groundY - height, w, height)
}

/** 抠图后的角色没了那块米白底，看着像浮在纸面上；脚底加一枚淡椭圆投影，
 *  让它“站在地上”。投影画在立绘之前，不叠在角色身上。 */
function drawGroundShadow(
  ctx: CanvasRenderingContext2D,
  cx: number,
  groundY: number,
  rx: number,
): void {
  ctx.save()
  ctx.fillStyle = 'rgba(22, 23, 26, 0.10)'
  ctx.beginPath()
  ctx.ellipse(cx, groundY, rx, Math.max(2, rx * 0.26), 0, 0, Math.PI * 2)
  ctx.fill()
  ctx.restore()
}

/** Canvas 绘制 */
export function render(
  ctx: CanvasRenderingContext2D,
  s: ActionState,
  sprites: Record<string, HTMLImageElement>,
): void {
  const W = P.arena_w, H = P.arena_h
  ctx.clearRect(0, 0, W, H)
  // 场地：暖纸白 + 柔和格子 + 圆角边框
  ctx.fillStyle = '#faf7f0'
  ctx.fillRect(0, 0, W, H)
  ctx.strokeStyle = 'rgba(12,133,153,.07)'
  ctx.lineWidth = 1
  for (let x = 0; x < W; x += 40) { ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke() }
  for (let y = 0; y < H; y += 40) { ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke() }
  ctx.strokeStyle = '#dad8d0'
  ctx.lineWidth = 3
  ctx.strokeRect(3, 3, W - 6, H - 6)

  // 经验球
  for (const o of s.orbs) {
    ctx.beginPath()
    ctx.arc(o.x, o.y, o.heal ? 7 : 5, 0, Math.PI * 2)
    ctx.fillStyle = o.heal ? '#e24b4a' : '#fac775'
    ctx.fill()
    ctx.strokeStyle = '#854f0b'
    ctx.lineWidth = 1
    ctx.stroke()
  }

  // 敌人：高度沿用原来的 size（判定与视觉大小不变），宽度按立绘比例算；
  // 脚底对齐到 e.y + size/2，和原来的中心贴图画法落点一致。
  for (const e of s.enemies) {
    const size = e.boss ? 92 : e.elite ? 58 : 44
    const img = sprites[e.art]
    const groundY = e.y + size / 2
    if (img && img.complete) {
      drawGroundShadow(ctx, e.x, groundY, size * 0.34)
      ctx.save()
      if (e.hitFlash > 0) { ctx.globalAlpha = 0.6 }
      drawSpriteFit(ctx, img, e.x, groundY, size)
      ctx.restore()
    } else {
      ctx.beginPath(); ctx.arc(e.x, e.y, size / 2, 0, Math.PI * 2)
      ctx.fillStyle = e.boss ? '#0c8599' : '#9fe1cb'; ctx.fill()
    }
    if (e.boss || e.elite) {
      const w = e.boss ? 120 : 50
      ctx.fillStyle = 'rgba(22,23,26,.18)'
      ctx.fillRect(e.x - w / 2, e.y - size / 2 - 9, w, 5)
      ctx.fillStyle = e.boss ? '#e24b4a' : '#c9862b'
      ctx.fillRect(e.x - w / 2, e.y - size / 2 - 9, w * Math.max(0, e.hp / e.maxHp), 5)
    }
  }

  // 玩家子弹（小铅笔/星星）
  for (const b of s.bullets) {
    ctx.save()
    ctx.translate(b.x, b.y)
    ctx.rotate(Math.atan2(b.vy, b.vx))
    ctx.fillStyle = '#0c8599'
    ctx.beginPath()
    ctx.moveTo(9, 0); ctx.lineTo(-5, 4); ctx.lineTo(-2, 0); ctx.lineTo(-5, -4)
    ctx.closePath(); ctx.fill()
    ctx.restore()
  }
  // 敌方弹幕
  for (const b of s.enemyBullets) {
    ctx.beginPath(); ctx.arc(b.x, b.y, 6, 0, Math.PI * 2)
    ctx.fillStyle = '#f0997b'; ctx.fill()
    ctx.strokeStyle = '#993c1d'; ctx.lineWidth = 1.5; ctx.stroke()
  }

  // 玩家
  const p = s.player
  const hero = sprites['hero.png']
  const hs = 54
  const heroGroundY = p.y + hs / 2
  if (hero && hero.complete) drawGroundShadow(ctx, p.x, heroGroundY, hs * 0.34)
  ctx.save()
  if (p.invuln > 0 && Math.floor(s.t * 12) % 2 === 0) ctx.globalAlpha = 0.45
  if (p.dashT > 0) {
    ctx.shadowColor = 'rgba(12,133,153,.5)'; ctx.shadowBlur = 14
  }
  if (hero && hero.complete) {
    drawSpriteFit(ctx, hero, p.x, heroGroundY, hs)
  } else {
    ctx.beginPath(); ctx.arc(p.x, p.y, hs / 2, 0, Math.PI * 2)
    ctx.fillStyle = '#0c8599'; ctx.fill()
  }
  ctx.restore()

  // 飘字
  ctx.font = '600 13px sans-serif'
  ctx.textAlign = 'center'
  for (const f of s.floaters) {
    ctx.globalAlpha = Math.min(1, f.life * 2)
    ctx.fillStyle = f.color
    ctx.fillText(f.text, f.x, f.y)
  }
  ctx.globalAlpha = 1
}

export function hpPercent(s: ActionState): number {
  return Math.max(0, (s.player.hp / s.player.maxHp) * 100)
}
export function xpPercent(s: ActionState): number {
  return Math.min(100, (s.player.xp / s.player.xpNeed) * 100)
}
export function layerSeconds(): number { return P.layer_seconds }
