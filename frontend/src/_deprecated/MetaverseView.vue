<template>
  <div class="meta-root">
    <TresCanvas clear-color="#FFFFFF">
      <TresPerspectiveCamera :position="[0, 3.8, 8.5]" :fov="50" :near="0.1" :far="400" />

      <TresFogExp2 :args="['#FFFFFF', 0.03]" />

      <TresAmbientLight :intensity="0.4" color="#1a3a5a" />
      <TresDirectionalLight :position="[6, 9, 4]" :intensity="0.7" color="#111827" />
      <TresPointLight :position="[0, 3.6, -1]" :intensity="3" color="#111827" :distance="26" />
      <TresPointLight :position="[-5, 2.5, 3]" :intensity="1.4" color="#374151" :distance="22" />
      <TresPointLight :position="[5, 2.5, 3]" :intensity="1.4" color="#374151" :distance="22" />

      <TresMesh :position="[0, -0.02, 0]" :rotation="[-1.5707963, 0, 0]">
        <TresPlaneGeometry :args="[160, 160]" />
        <TresMeshStandardMaterial color="#02060f" :metalness="0.85" :roughness="0.35" />
      </TresMesh>
      <TresGridHelper :args="[100, 100, '#111827', '#E5E7EB']" :position="[0, 0, 0]" />

      <TresGroup :position="[0, 0, 5]" :rotation="[0, 3.14159265, 0]">
        <TresMesh :position="[-0.22, 0.55, 0]">
          <TresCapsuleGeometry :args="[0.18, 0.8, 8, 16]" />
          <TresMeshStandardMaterial color="#F3F4F6" emissive="#00b8d4" :emissive-intensity="0.2" :metalness="0.7" :roughness="0.35" />
        </TresMesh>
        <TresMesh :position="[0.22, 0.55, 0]">
          <TresCapsuleGeometry :args="[0.18, 0.8, 8, 16]" />
          <TresMeshStandardMaterial color="#F3F4F6" emissive="#00b8d4" :emissive-intensity="0.2" :metalness="0.7" :roughness="0.35" />
        </TresMesh>
        <TresMesh :position="[0, 1.5, 0]">
          <TresCapsuleGeometry :args="[0.36, 0.9, 8, 16]" />
          <TresMeshStandardMaterial color="#F3F4F6" emissive="#00b8d4" :emissive-intensity="0.25" :metalness="0.7" :roughness="0.35" />
        </TresMesh>
        <TresMesh :position="[0, 2.35, 0]">
          <TresSphereGeometry :args="[0.27, 24, 24]" />
          <TresMeshStandardMaterial color="#F3F4F6" emissive="#111827" :emissive-intensity="0.4" :metalness="0.6" :roughness="0.3" />
        </TresMesh>
        <TresMesh :position="[0, 2.75, 0]" :rotation="[1.5707963, 0, 0]">
          <TresTorusGeometry :args="[0.32, 0.02, 8, 40]" />
          <TresMeshBasicMaterial color="#111827" />
        </TresMesh>
      </TresGroup>


      <primitive :object="stars" />
      <primitive :object="flowGroup" />

      <OrbitControls
        :target="[0, 2.6, -3.5]"
        :enable-pan="false"
        :enable-zoom="false"
        :enable-rotate="false"
      />
    </TresCanvas>

    <div class="holo-overlay">
      <div class="holo-screen">
        <div class="holo-topbar">
          <span class="title">{{ manifest?.course?.name || '能力闯关智能体' }}</span>

          <button class="nav-btn" @click="router.push('/')">返回门户</button>
<button v-if="!userStore.isLoggedIn" class="nav-btn" @click="showLoginModal = true">登录</button>
          <button v-else class="nav-btn logged-in" @click="showLogoutConfirm = true">你好，{{ userStore.name }}</button>
        </div>
        <div class="holo-body">
          <div class="col-left">
            <div class="stair-clickable" @click.self="onEnterChallenge">
              <StairProgress :current-level="currentLevel" :completed-levels="completedLevels" :completed-tasks="completedTasks" :task-scores="taskScores" @jump="onJumpLevel" @enter="onEnterChallenge" />
            </div>
            <Leaderboard />
          </div>
          <div class="col-mid">
            <div class="panel-card">
              <div class="panel-header">能力图谱</div>
              <div class="panel-content"><RadarChart /></div>
            </div>
          </div>
          <div class="col-right">
            <div class="panel-card">
              <div class="panel-header">课赛证研岗（5C育人）</div>
              <div class="panel-content"><Pentagram /></div>
            </div>
          </div>
        </div>
        <div class="holo-scanline" />
      </div>
    </div>

    <transition name="fade">
      <div v-if="showChallengeConfirm" class="confirm-mask" @click.self="showChallengeConfirm = false">
        <div class="confirm-box">
          <div class="confirm-icon">
            <svg width="40" height="40" viewBox="0 0 40 40">
              <circle cx="20" cy="20" r="18" fill="none" stroke="#0891b2" stroke-width="2" />
              <path d="M20 8 L20 22 M20 28 L20 30" stroke="#0891b2" stroke-width="3" stroke-linecap="round" />
            </svg>
          </div>
          <div class="confirm-title">进入闯关</div>
          <div class="confirm-desc">
            当前进度 · {{ levelNames[currentLevel - 1] }}（第 {{ currentLevel }}/{{ levelCount }} 关）<br />
            即将跳转到「{{ currentExpTitle }}」第{{ cnLevelNums[currentLevel - 1] }}关
          </div>
          <div class="confirm-actions">
            <button class="confirm-btn cancel" @click="showChallengeConfirm = false">取消</button>
            <button class="confirm-btn ok" @click="goChallenge">进入闯关</button>
          </div>
        </div>
      </div>
    </transition>

    <transition name="fade">
      <div v-if="showLoginModal" class="confirm-mask" @click.self="showLoginModal = false">
        <div class="auth-box">
          <div class="auth-title">{{ authMode === 'login' ? '登录' : '注册' }}</div>
          <input v-model="authUsername" class="auth-input" placeholder="用户名" @keyup.enter="onAuth" />
          <input v-model="authPassword" type="password" class="auth-input" placeholder="密码" @keyup.enter="onAuth" />
          <input v-if="authMode === 'register'" v-model="authDisplayName" class="auth-input" placeholder="显示名称" @keyup.enter="onAuth" />
          <div v-if="authError" class="auth-error">{{ authError }}</div>
          <button class="confirm-btn ok auth-submit" @click="onAuth" :disabled="authLoading">
            {{ authLoading ? '处理中...' : (authMode === 'login' ? '登录' : '注册') }}
          </button>
          <div class="auth-switch">
            {{ authMode === 'login' ? '没有账号？' : '已有账号？' }}
            <span @click="toggleAuthMode">{{ authMode === 'login' ? '去注册' : '去登录' }}</span>
          </div>
        </div>
      </div>
    </transition>

    <transition name="fade">
      <div v-if="showLogoutConfirm" class="confirm-mask" @click.self="showLogoutConfirm = false">
        <div class="confirm-box">
          <div class="confirm-title">确认登出</div>
          <div class="confirm-desc">登出后进度将不会保留，确定要登出吗？</div>
          <div class="confirm-actions">
            <button class="confirm-btn cancel" @click="showLogoutConfirm = false">取消</button>
            <button class="confirm-btn ok" @click="doLogout">确认登出</button>
          </div>
        </div>
      </div>
    </transition>

    <transition name="fade">
      <div v-if="showLoginHint" class="confirm-mask" @click.self="showLoginHint = false">
        <div class="confirm-box">
          <div class="confirm-title">请先登录</div>
          <div class="confirm-desc">登录后才能开始闯关并记录进度</div>
          <div class="confirm-actions">
            <button class="confirm-btn cancel" @click="showLoginHint = false">取消</button>
            <button class="confirm-btn ok" @click="showLoginHint = false; showLoginModal = true">去登录</button>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { TresCanvas } from '@tresjs/core'
import { OrbitControls } from '@tresjs/cientos'
import { onMounted, onBeforeUnmount, ref, computed, watch } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import * as THREE from 'three'
import StairProgress from '@/components/StairProgress.vue'
import Leaderboard from '@/components/Leaderboard.vue'
import RadarChart from '@/components/RadarChart.vue'
import Pentagram from '@/components/Pentagram.vue'

import { useUserStore } from '@/stores/user'
import { getProgress } from '@/api/course'
import { useSubjectPack } from '@/composables/useSubjectPack'

const router = useRouter()
const route = useRoute()
const userStore = useUserStore()
const { manifest, load, currentCourseId } = useSubjectPack()

const completedTasks = ref<Set<string>>(new Set())
const taskScores = ref<Record<string, number>>({})

async function loadUserData() {
  if (!userStore.isLoggedIn) {
    completedTasks.value = new Set()
    taskScores.value = {}
    return
  }
  // 按当前学科包取（老的 /tasks/user/{id}/completed 读的是废弃的 user_tasks 表）
  try {
    const p = await getProgress(currentCourseId.value)
    completedTasks.value = new Set(p?.completed_tasks ?? [])
    taskScores.value = p?.task_scores ?? {}
  } catch {
    completedTasks.value = new Set()
    taskScores.value = {}
  }
}

watch(() => route.path, (p) => {
  if (p === '/metaverse') { load(); loadUserData() }
}, { immediate: true })
watch(() => userStore.isLoggedIn, () => loadUserData(), { immediate: true })

const levelsData = computed(() => manifest.value?.levels || [])
const levelCount = computed(() => levelsData.value.length || 5)
const completedLevels = computed(() => {
  const set: number[] = []
  for (const e of levelsData.value) { if ((e.tasks || []).every((t: any) => completedTasks.value.has(t.id))) set.push(e.lv) }
  return set
})
const currentLevel = computed(() => {
  for (const e of levelsData.value) { if (!(e.tasks || []).every((t: any) => completedTasks.value.has(t.id))) return e.lv }
  return levelsData.value.length || 5
})
const DEFAULT_LEVEL_NAMES = ['初窥门径', '登堂入室', '融会贯通', '固若金汤', '登峰造极']
const levelNames = computed(() => {
  const lvs = levelsData.value
  if (!lvs.length) return DEFAULT_LEVEL_NAMES
  return lvs.map((lv: any) => lv.title || `第${lv.lv}关`)
})
const showChallengeConfirm = ref(false)
const currentExpTitle = computed(() => levelsData.value.find((e: any) => e.lv === currentLevel.value)?.title || '')
const CN_NUMS = ['一', '二', '三', '四', '五', '六', '七', '八', '九', '十']
const cnLevelNums = computed(() => {
  const n = levelCount.value
  return Array.from({ length: n }, (_, i) => CN_NUMS[i] || String(i + 1))
})

const showLoginModal = ref(false)
const showLogoutConfirm = ref(false)
const showLoginHint = ref(false)
const authMode = ref<'login' | 'register'>('login')
const authUsername = ref('')
const authPassword = ref('')
const authDisplayName = ref('')
const authError = ref('')
const authLoading = ref(false)

function toggleAuthMode() {
  authMode.value = authMode.value === 'login' ? 'register' : 'login'
  authError.value = ''
}

async function onAuth() {
  authError.value = ''
  if (!authUsername.value || !authPassword.value) {
    authError.value = '请输入用户名和密码'
    return
  }
  authLoading.value = true
  try {
    if (authMode.value === 'login') {
      const res = await userStore.login(authUsername.value, authPassword.value)
      if (!res.success) { authError.value = res.error || '登录失败'; return }
    } else {
      if (!authDisplayName.value) { authError.value = '请输入显示名称'; return }
      const res = await userStore.register(authUsername.value, authPassword.value, authDisplayName.value)
      if (!res.success) { authError.value = res.error || '注册失败'; return }
    }
    showLoginModal.value = false
    authUsername.value = ''
    authPassword.value = ''
    authDisplayName.value = ''
    await loadUserData()
  } catch (e: any) {
    authError.value = e.message || '操作失败'
  } finally {
    authLoading.value = false
  }
}

function doLogout() {
  userStore.logout()
  showLogoutConfirm.value = false
  completedTasks.value = new Set()
  taskScores.value = {}
}

function onEnterChallenge() {
  if (!userStore.isLoggedIn) { showLoginHint.value = true; return }
  showChallengeConfirm.value = true
}

function goChallenge() {
  showChallengeConfirm.value = false
  window.location.href = '/gx/avatar_demo.html?vueOrigin=' + encodeURIComponent(window.location.origin) + '&uid=' + (userStore.id || '')
}

function onJumpLevel(targetLv: number) {
  if (!userStore.isLoggedIn) { showLoginHint.value = true; return }
  window.location.href = '/gx/avatar_demo.html?vueOrigin=' + encodeURIComponent(window.location.origin) + '&uid=' + (userStore.id || '')
}

const starCount = 600
const starPos = new Float32Array(starCount * 3)
for (let i = 0; i < starCount; i++) {
  const r = 55 + Math.random() * 85
  const theta = Math.random() * Math.PI * 2
  const phi = Math.random() * Math.PI * 0.48
  starPos[i * 3] = r * Math.sin(phi) * Math.cos(theta)
  starPos[i * 3 + 1] = 10 + r * Math.cos(phi) * 0.55
  starPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta)
}
const starGeo = new THREE.BufferGeometry()
starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3))
const stars = new THREE.Points(
  starGeo,
  new THREE.PointsMaterial({ size: 0.4, color: 0x88ddff, transparent: true, opacity: 0.7, sizeAttenuation: true, depthWrite: false })
)

const pillars = [
  { x: -20, z: -6, h: 9 }, { x: -24, z: 4, h: 11 }, { x: -28, z: -12, h: 13 },
  { x: 20, z: 4, h: 10 }, { x: 24, z: -6, h: 12 }, { x: 28, z: 12, h: 14 },
  { x: -12, z: -26, h: 13 }, { x: 12, z: -26, h: 12 },
  { x: -6, z: -30, h: 11 }, { x: 6, z: -30, h: 10 },
]
const flowGroup = new THREE.Group()
const flowDots: { mesh: THREE.Mesh; h: number; speed: number }[] = []
pillars.forEach(p => {
  const cyl = new THREE.Mesh(
    new THREE.CylinderGeometry(0.05, 0.05, p.h, 8),
    new THREE.MeshBasicMaterial({ color: 0x00e5ff, transparent: true, opacity: 0.16, depthWrite: false })
  )
  cyl.position.set(p.x, p.h / 2, p.z)
  flowGroup.add(cyl)
  const dot = new THREE.Mesh(
    new THREE.SphereGeometry(0.12, 8, 8),
    new THREE.MeshBasicMaterial({ color: 0x00e5ff, transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending })
  )
  dot.position.set(p.x, 0, p.z)
  flowGroup.add(dot)
  flowDots.push({ mesh: dot, h: p.h, speed: 0.004 + Math.random() * 0.003 })
})

let rafId = 0
onMounted(() => {
  const tick = () => {
    flowDots.forEach(d => {
      const t = (performance.now() * d.speed) % 1
      d.mesh.position.y = t * d.h
    })
    rafId = requestAnimationFrame(tick)
  }
  rafId = requestAnimationFrame(tick)
})
onBeforeUnmount(() => cancelAnimationFrame(rafId))
</script>

<style scoped>
.meta-root { width: 100vw; height: 100vh; overflow: hidden; background: #FFFFFF; position: relative; }
.meta-root :deep(canvas) { position: absolute; inset: 0; z-index: 1; }

.holo-overlay {
  position: absolute; inset: 0; z-index: 2; display: flex; align-items: center;
  justify-content: center; pointer-events: none;
}
.holo-screen {
  width: 96vw; height: 96vh; max-width: none;
  background: linear-gradient(135deg, rgba(255, 255, 255, 0.95) 0%, rgba(241, 248, 251, 0.93) 50%, rgba(235, 244, 248, 0.95) 100%);
  border: 1px solid rgba(17, 24, 39, 0.3); border-radius: 14px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.4), 0 0 80px rgba(17, 24, 39, 0.15), inset 0 1px 0 rgba(255, 255, 255, 0.8);
  display: flex; flex-direction: column; position: relative; overflow: hidden;
  font-family: 'Inter', 'Noto Sans SC', 'PingFang SC', sans-serif; color: #0f172a;
  pointer-events: auto; animation: holoIn 1.1s cubic-bezier(0.16, 1, 0.3, 1) both;
}
.holo-topbar {
  height: 44px; flex-shrink: 0; display: flex; align-items: center; justify-content: center; gap: 12px; padding: 0 20px;
  background: linear-gradient(90deg, rgba(17, 24, 39, 0.08), rgba(17, 24, 39, 0.02));
  border-bottom: 1px solid rgba(17, 24, 39, 0.15); font-size: 16px; letter-spacing: 1px;
  color: #0e7490; position: relative;
}
.holo-topbar .title { font-weight: 700; letter-spacing: 2px; font-size: 18px; }
.holo-topbar .link-btn { position: absolute; right: 120px; }
.holo-topbar .nav-btn { position: absolute; right: 20px; }
.link-btn { margin-left: 4px; padding: 4px 10px; background: transparent; border: none; color: #0e7490; font-size: 12px; cursor: pointer; letter-spacing: 1px; opacity: 0.7; transition: opacity 0.2s; }
.link-btn:hover { opacity: 1; text-decoration: underline; }
.nav-btn { margin-left: 8px; padding: 6px 16px; background: rgba(17, 24, 39, 0.08); border: 1px solid rgba(17, 24, 39, 0.3); border-radius: 8px; color: #0e7490; font-size: 12px; cursor: pointer; letter-spacing: 1px; transition: all 0.2s; font-weight: 500; }
.nav-btn:hover { background: rgba(17, 24, 39, 0.15); border-color: rgba(17, 24, 39, 0.5); transform: translateY(-1px); }
.nav-btn.logged-in { background: rgba(16, 185, 129, 0.1); border-color: rgba(16, 185, 129, 0.4); color: #374151; font-weight: 600; }

.holo-body { flex: 1; display: grid; grid-template-columns: 280px minmax(0, 1fr) minmax(0, 1fr); gap: 16px; padding: 16px; overflow: hidden; }
.col-left { display: flex; flex-direction: column; gap: 14px; min-height: 0; }
.col-mid, .col-right { min-height: 0; display: flex; }


.panel-card {
  flex: 1; background: rgba(255, 255, 255, 0.7); border: 1px solid rgba(17, 24, 39, 0.15);
  border-radius: 12px; display: flex; flex-direction: column; overflow: hidden;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.06);
}
.panel-header {
  padding: 10px 16px; font-size: 14px; color: #0e7490; letter-spacing: 2px; font-weight: 700;
  border-bottom: 1px solid rgba(17, 24, 39, 0.12); background: linear-gradient(90deg, rgba(17, 24, 39, 0.06), transparent);
}
.panel-content { flex: 1; overflow: auto; padding: 12px; }

.holo-scanline {
  position: absolute; left: 0; right: 0; height: 2px; top: 44px;
  background: linear-gradient(90deg, transparent, rgba(17, 24, 39, 0.4), transparent);
  pointer-events: none; animation: scan 5s linear infinite; opacity: 0.3;
}

@keyframes holoIn { 0% { opacity: 0; transform: scaleY(0.02) scaleX(0.6); filter: blur(6px); } 60% { opacity: 1; transform: scaleY(1) scaleX(1); filter: blur(0); } 100% { opacity: 1; transform: scaleY(1) scaleX(1); filter: blur(0); } }
@keyframes blink { 0%, 100% { opacity: 1; } 50% { opacity: 0.3; } }
@keyframes scan { 0% { top: 30px; } 100% { top: 100%; } }

.stair-clickable { cursor: pointer; border-radius: 12px; transition: transform 0.2s, box-shadow 0.2s; }
.stair-clickable:hover { transform: translateY(-2px); box-shadow: 0 6px 20px rgba(17, 24, 39, 0.2); }

.confirm-mask {
  position: fixed; inset: 0; z-index: 100; background: rgba(5, 9, 18, 0.6); backdrop-filter: blur(4px);
  display: flex; align-items: center; justify-content: center;
}
.confirm-box {
  width: 380px; background: linear-gradient(135deg, rgba(255, 255, 255, 0.98), rgba(241, 248, 251, 0.98));
  border: 1px solid rgba(17, 24, 39, 0.3); border-radius: 16px; padding: 28px 24px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3), 0 0 40px rgba(17, 24, 39, 0.15);
  display: flex; flex-direction: column; align-items: center; gap: 14px; text-align: center;
}
.confirm-icon { margin-bottom: 4px; }
.confirm-title { font-size: 18px; font-weight: 700; color: #0f172a; letter-spacing: 2px; }
.confirm-desc { font-size: 13px; color: #475569; line-height: 1.7; }
.confirm-actions { display: flex; gap: 12px; margin-top: 8px; }
.confirm-btn { padding: 8px 24px; border-radius: 8px; font-size: 13px; cursor: pointer; letter-spacing: 1px; transition: all 0.2s; border: 1px solid; font-weight: 500; }
.confirm-btn.cancel { background: transparent; border-color: rgba(148, 163, 184, 0.4); color: #64748b; }
.confirm-btn.cancel:hover { background: rgba(148, 163, 184, 0.1); }
.confirm-btn.ok { background: linear-gradient(135deg, #0891b2, #06b6d4); border-color: #0891b2; color: #fff; }
.confirm-btn.ok:hover { transform: translateY(-1px); box-shadow: 0 4px 12px rgba(17, 24, 39, 0.4); }
.confirm-btn.ok:disabled { opacity: 0.6; cursor: not-allowed; }

.auth-box {
  width: 340px; background: linear-gradient(135deg, rgba(255, 255, 255, 0.98), rgba(241, 248, 251, 0.98));
  border: 1px solid rgba(17, 24, 39, 0.3); border-radius: 16px; padding: 28px 24px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3), 0 0 40px rgba(17, 24, 39, 0.15);
  display: flex; flex-direction: column; gap: 12px;
}
.auth-title { font-size: 18px; font-weight: 700; color: #0f172a; letter-spacing: 2px; text-align: center; margin-bottom: 4px; }
.auth-input { padding: 10px 14px; border: 1px solid rgba(17, 24, 39, 0.25); border-radius: 8px; font-size: 13px; color: #0f172a; background: rgba(255, 255, 255, 0.8); transition: border-color 0.2s; }
.auth-input:focus { outline: none; border-color: #0891b2; box-shadow: 0 0 0 3px rgba(17, 24, 39, 0.1); }
.auth-error { font-size: 12px; color: #ef4444; text-align: center; }
.auth-submit { margin-top: 4px; }
.auth-switch { font-size: 12px; color: #64748b; text-align: center; }
.auth-switch span { color: #0891b2; cursor: pointer; font-weight: 600; }
.auth-switch span:hover { text-decoration: underline; }

.fade-enter-active, .fade-leave-active { transition: opacity 0.25s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
