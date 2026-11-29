<script setup lang="ts">
/**
 * 学生账号浮标（右下角小胶囊）。
 *
 * 为什么要有这个：学生名单由老师导入（账号=学号、密码随机），平台上原本
 * **没有任何学生可自助处理账号的地方** —— 既不能改密码，也没有退出登录的入口
 * （退出按钮只存在于门户首页）。密码丢了只能回去找老师，等于把最基础的
 * 账号事务全压给任课教师。
 *
 * 形态选右下角浮标而不是塞进某个页面顶栏：学生实际在 /capability、/play、/5c
 * 之间跳，这三个页面各自是独立版式、没有公共头部，加在任何一页都只能覆盖一部分
 * 场景；浮标是唯一"走到哪都在"的位置。位置避开 OnboardingGuide（right/bottom 72px
 * 那一颗）与 5C 底部胶囊，落在右下角最外层。
 *
 * 只对学生显示：教师端有自己的导航与账号体系（账号由管理员发放），
 * 不需要在学生页面上再叠一颗浮标。
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { hasValidSession, getSessionRole } from '@/utils/auth'
import { changePassword } from '@/api/user'

const route = useRoute()
const router = useRouter()
const store = useUserStore()

const open = ref(false)
const busy = ref(false)
const msg = ref('')
const bad = ref(false)
const form = ref({ old: '', next: '', again: '' })
const done = ref(false)

const logged = ref(hasValidSession())
const role = ref(getSessionRole())
const name = computed(() => store.name || store.username || '我')
const initial = computed(() => (name.value || '我').slice(0, 1))

/** 门户 / 教师登录页自己就有账号区与退出按钮，浮标在那会重复。
 *  双角色都显示：老师原来完全没有退出入口（退出按钮只在门户首页右上角），
 *  在工作台里想退出只能手敲 URL —— 这是路由审计里最痛的一条。 */
const hiddenPath = computed(() => {
  const p = route.path || '/'
  return p === '/' || p.startsWith('/teacher/login')
})

const isTeacher = computed(() => role.value === 'teacher')

const show = computed(() => logged.value && !hiddenPath.value)

function sync() {
  logged.value = hasValidSession()
  role.value = getSessionRole()
}
onMounted(() => {
  sync()
  window.addEventListener('storage', sync)
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  window.removeEventListener('storage', sync)
  window.removeEventListener('keydown', onKey)
})
// 登录/登出后同一页面内不会触发 storage 事件，路由切换时再兜一次
watch(() => route.fullPath, sync)

function onKey(e: KeyboardEvent) {
  if (e.key === 'Escape' && open.value) open.value = false
}

function openPanel() {
  msg.value = ''
  bad.value = false
  done.value = false
  form.value = { old: '', next: '', again: '' }
  open.value = true
}

async function submit() {
  if (busy.value) return
  const { old, next, again } = form.value
  if (!old.trim()) { bad.value = true; msg.value = '请输入当前密码'; return }
  if (next.trim().length < 6) { bad.value = true; msg.value = '新密码至少 6 位'; return }
  if (next !== again) { bad.value = true; msg.value = '两次输入的新密码不一致'; return }
  busy.value = true
  bad.value = false
  msg.value = ''
  try {
    const r = await changePassword(old.trim(), next.trim())
    // 后端 token_version +1，旧 token 已失效；不换新 token 的话刷新就掉线
    store.applyToken(r.token)
    done.value = true
    form.value = { old: '', next: '', again: '' }
    msg.value = '密码已更新。其他设备上的登录已失效，需要重新登录。'
  } catch (e: any) {
    bad.value = true
    msg.value = e?.response?.data?.detail || e?.message || '修改失败，请稍后再试'
  } finally {
    busy.value = false
  }
}

/** 登出后按角色回各自的登录页：老师原来被固定丢到学生门户 /，
 *  得再找一次教师登录入口。 */
function logout() {
  const wasTeacher = role.value === 'teacher'
  store.logout()
  open.value = false
  router.push(wasTeacher ? '/teacher/login' : '/')
}

/** 老师面板的快捷入口：工作台/班级两个域来回切是高频动作 */
function go(path: string) {
  open.value = false
  router.push(path)
}
</script>

<template>
  <div v-if="show" class="ac-dock">
    <button class="ac-fab" type="button" :title="`账号 · ${name}`" aria-label="账号设置" @click="openPanel">
      <span class="ac-av">{{ initial }}</span>
      <span class="ac-name">{{ name }}</span>
    </button>
  </div>

  <Teleport to="body">
    <div v-if="open" class="ac-mask" @click.self="open = false">
      <section class="ac-card" role="dialog" aria-modal="true" aria-label="账号设置">
        <header class="ac-head">
          <div>
            <h2>我的账号</h2>
            <p>{{ store.username || '—' }}<span v-if="store.className"> · {{ store.className }}</span></p>
          </div>
          <button class="ac-x" type="button" aria-label="关闭" @click="open = false">×</button>
        </header>

        <div class="ac-body">
          <div class="ac-field">
            <span class="ac-label">{{ isTeacher ? '账号' : '账号（学号）' }}</span>
            <b class="ac-value">{{ store.username || '—' }}</b>
          </div>
          <div class="ac-field">
            <span class="ac-label">姓名</span>
            <b class="ac-value">{{ store.name || '—' }}</b>
          </div>

          <!-- 老师的高频去向：课程工作台与班级两个域来回切，没有入口就得手敲 URL -->
          <div v-if="isTeacher" class="ac-links">
            <button class="ac-go" type="button" @click="go('/teacher')">
              <span class="ac-go-ic">📘</span>我的课程（工作台）
            </button>
            <button class="ac-go" type="button" @click="go('/classes')">
              <span class="ac-go-ic">🏫</span>我的班级
            </button>
          </div>

          <template v-if="!isTeacher">
          <div class="ac-sep" />

          <h3 class="ac-sub">修改密码</h3>
          <p class="ac-tip">密码由任课教师随名单发放。改完只有当前设备保持登录，其他设备需要重新登录。</p>
          <label class="ac-line">
            <span>当前密码</span>
            <input v-model="form.old" type="password" autocomplete="current-password" placeholder="老师发给你的密码" />
          </label>
          <label class="ac-line">
            <span>新密码</span>
            <input v-model="form.next" type="password" autocomplete="new-password" placeholder="至少 6 位" />
          </label>
          <label class="ac-line">
            <span>确认新密码</span>
            <input v-model="form.again" type="password" autocomplete="new-password" placeholder="再输一次" @keyup.enter="submit" />
          </label>

          <p v-if="msg" class="ac-msg" :class="{ bad, ok: done }">{{ msg }}</p>

          <div class="ac-acts">
            <button class="ac-btn ac-primary" type="button" :disabled="busy" @click="submit">
              {{ busy ? '提交中…' : '保存新密码' }}
            </button>
            <button class="ac-btn" type="button" @click="open = false">关闭</button>
          </div>
          </template>
        </div>

        <footer class="ac-foot">
          <span>忘记密码又进不来？请联系任课教师重置。</span>
          <button class="ac-link" type="button" @click="logout">退出登录</button>
        </footer>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
/* 右下角浮标：小、半透明，鼠标移上去才显示姓名，不抢课程页的视觉重心 */
.ac-dock { position: fixed; right: 18px; bottom: 18px; z-index: 9000; }
.ac-fab {
  display: inline-flex; align-items: center; gap: 8px;
  padding: 5px 12px 5px 5px; cursor: pointer;
  border: 1px solid var(--paper-400); border-radius: var(--r-pill);
  background: var(--paper-50);
  background: var(--paper-50);
  background: color-mix(in srgb, var(--paper-50) 92%, transparent);
  color: var(--ink-700); font: inherit; font-size: 12.5px;
  box-shadow: var(--shadow-2); backdrop-filter: blur(6px);
  transition: border-color 160ms, box-shadow 160ms, transform 160ms;
}
.ac-fab:hover { border-color: var(--brand); box-shadow: var(--shadow-3); transform: translateY(-1px); }
.ac-fab:active { transform: translateY(0); }
.ac-av {
  width: 24px; height: 24px; flex: none; border-radius: 50%;
  display: grid; place-items: center;
  background: var(--brand-soft); color: var(--brand-deep);
  font-size: 12px; font-weight: 600;
}
.ac-name { max-width: 72px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.ac-mask {
  position: fixed; inset: 0; z-index: 9001;
  display: grid; place-items: center; padding: 24px;
  background: rgba(22, 23, 26, 0.28);
  animation: acIn 160ms ease-out;
}
.ac-card {
  width: min(420px, 94vw); max-height: 88vh; overflow: auto;
  background: var(--paper-50); color: var(--ink-900);
  border: 1px solid var(--paper-300); border-radius: var(--r-lg);
  box-shadow: var(--shadow-3); animation: acPop 180ms cubic-bezier(0.22, 1, 0.36, 1);
}
.ac-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 12px;
  padding: 18px 20px 14px; border-bottom: 1px solid var(--paper-300);
}
.ac-head h2 { margin: 0; font-size: 16px; font-weight: 650; letter-spacing: 0.01em; }
.ac-head p { margin: 4px 0 0; font-size: 12px; color: var(--ink-500); }
.ac-x {
  border: 0; background: none; cursor: pointer; line-height: 1;
  font-size: 20px; color: var(--ink-400); padding: 0 2px;
}
.ac-x:hover { color: var(--ink-900); }

.ac-body { padding: 16px 20px 6px; }
.ac-field { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; padding: 3px 0; }
.ac-label { font-size: 12px; color: var(--ink-500); }
.ac-value { font-size: 13px; font-weight: 600; letter-spacing: 0.02em; }
.ac-links { display: flex; flex-direction: column; gap: 6px; margin: 10px 0 2px; }
.ac-go {
  display: flex; align-items: center; gap: 8px; padding: 8px 12px; cursor: pointer;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700); font: inherit; font-size: 13px;
  text-align: left; transition: border-color 140ms, background 140ms;
}
.ac-go:hover { border-color: var(--brand); background: var(--brand-soft); }
.ac-go-ic { font-size: 14px; }

.ac-links { display: flex; flex-direction: column; gap: 6px; margin: 10px 0 2px; }
.ac-go {
  display: flex; align-items: center; gap: 8px; padding: 8px 12px; cursor: pointer;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700); font: inherit; font-size: 13px;
  text-align: left; transition: border-color 140ms, background 140ms;
}
.ac-go:hover { border-color: var(--brand); background: var(--brand-soft); }
.ac-go-ic { font-size: 14px; }

.ac-sep { height: 1px; background: var(--paper-300); margin: 14px 0 12px; }
.ac-sub { margin: 0 0 4px; font-size: 13.5px; font-weight: 650; }
.ac-tip { margin: 0 0 12px; font-size: 12px; color: var(--ink-500); line-height: 1.6; }

.ac-line { display: block; margin-bottom: 10px; }
.ac-line span { display: block; font-size: 12px; color: var(--ink-500); margin-bottom: 4px; }
.ac-line input {
  width: 100%; height: 34px; padding: 0 10px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-900); font: inherit; font-size: 13px;
}
.ac-line input:focus { outline: none; border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-soft); }

.ac-msg { margin: 6px 0 0; font-size: 12.5px; line-height: 1.6; color: var(--ink-700); }
.ac-msg.bad { color: var(--danger); }
.ac-msg.ok { color: var(--ok); }

.ac-acts { display: flex; gap: 8px; margin: 14px 0 4px; }
.ac-btn {
  height: 32px; padding: 0 14px; cursor: pointer;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-700); font: inherit; font-size: 13px;
}
.ac-btn:hover { border-color: var(--paper-500); }
/* 主按钮沿用全站"3px 底边按压"的手感 */
.ac-primary {
  border-color: var(--brand-deep); background: var(--brand); color: #fff;
  box-shadow: 0 3px 0 var(--brand-deep);
}
.ac-primary:hover { background: var(--brand-hover); }
.ac-primary:active { transform: translateY(2px); box-shadow: 0 1px 0 var(--brand-deep); }
.ac-primary:disabled { opacity: 0.6; cursor: default; transform: none; box-shadow: 0 3px 0 var(--brand-deep); }

.ac-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 12px;
  padding: 12px 20px 16px; margin-top: 8px;
  border-top: 1px solid var(--paper-300);
  font-size: 12px; color: var(--ink-500);
}
.ac-link { border: 0; background: none; cursor: pointer; color: var(--brand-deep); font: inherit; font-size: 12px; }
.ac-link:hover { text-decoration: underline; }

@keyframes acIn { from { opacity: 0; } to { opacity: 1; } }
@keyframes acPop { from { opacity: 0; transform: translateY(6px) scale(0.985); } to { opacity: 1; transform: none; } }
@media (prefers-reduced-motion: reduce) {
  .ac-mask, .ac-card { animation: none; }
}
</style>
