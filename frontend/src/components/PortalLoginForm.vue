<template>
  <!-- 已登录：不要再让用户输一遍账号密码（否则会出现"右上角显示已登录、
       卡片里却在要求登录"的矛盾），这里直接给身份 + 入口 + 退出 -->
  <div v-if="loggedIn" class="login-root">
    <div class="login-title">当前已登录</div>
    <div class="login-who">
      <span class="login-avatar">{{ (currentName || '?').slice(0, 1) }}</span>
      <div class="login-who-txt">
        <b>{{ currentName || '当前账号' }}</b>
        <i>{{ sideText }}身份</i>
      </div>
    </div>
    <button class="login-btn" @click="goSide">进入{{ side === 'teacher' ? '老师后台' : '我的课程' }} →</button>
    <div class="login-switch">
      要换账号？<span @click="doLogout">退出登录</span>
    </div>
  </div>

  <div v-else class="login-root">
    <div v-if="showTitle" class="login-title">{{ mode === 'login' ? (side === 'teacher' ? '教师登录' : '学生登录') : '注册账号' }}</div>
    <p v-if="otherSideLogged && switchNote" class="login-note">
      当前已以{{ currentRole === 'teacher' ? '教师' : '学生' }}身份登录，继续{{ mode === 'login' ? '登录' : '注册' }}会替换为{{ sideText }}身份。
    </p>
    <input v-model="username" class="login-input" :placeholder="side === 'student' ? '学号 / 账号' : '用户名'" @keyup.enter="submit" />
    <input v-model="password" type="password" class="login-input" placeholder="密码" @keyup.enter="submit" />
    <input v-if="mode === 'register'" v-model="displayName" class="login-input" placeholder="显示名称" @keyup.enter="submit" />
    <div v-if="error" class="login-error">{{ error }}</div>
    <button class="login-btn" @click="submit" :disabled="loading">{{ loading ? '处理中…' : (mode === 'login' ? '登 录' : '注 册') }}</button>
    <div v-if="allowRegister" class="login-switch">
      {{ mode === 'login' ? '没有账号？' : '已有账号？' }}
      <span @click="mode = mode === 'login' ? 'register' : 'login'">{{ mode === 'login' ? '去注册' : '去登录' }}</span>
    </div>
    <p v-else class="login-hint">
      {{ side === 'student'
        ? '账号由任课教师在班级名单里统一发放（账号即学号），忘记密码请联系任课教师。'
        : '教师账号由学校统一发放，如无法登录请联系教务处。' }}
    </p>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useUserStore } from '@/stores/user'
import { listMeCourses } from '@/api/enrollments'

const props = withDefaults(defineProps<{
  side: string
  loggedIn: boolean
  /** 全局当前角色（未登录时为空），用于提示"会替换现有身份" */
  currentRole?: string
  currentName?: string
  /** 外层卡片已经写了标题时，隐藏表单自带的「学生登录 / 教师登录」标题，避免标题出现两次 */
  showTitle?: boolean
  /** 教师端关掉自助注册：服务端注册接口固定 role=student，在这里注册只会得到一个学生账号 */
  allowRegister?: boolean
  /** 外层已经用更醒目的提示说明"换个身份登录会替换当前账号"时，隐藏表单自带的提示 */
  switchNote?: boolean
}>(), {
  showTitle: true,
  // 学生账号由老师在「班级详情 → 导入名单」里统一创建（账号=学号），
  // 平台上不再提供自助注册入口；教师端本来也是关闭的。
  allowRegister: false,
  switchNote: true,
})
const emit = defineEmits<{ entered: [payload: { side: string }] }>()

const router = useRouter()
const userStore = useUserStore()
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const displayName = ref('')
const error = ref('')
const loading = ref(false)

const sideText = computed(() => (props.side === 'teacher' ? '教师' : '学生'))
/** 已经用另一侧身份登录了：提示这次操作会替换掉它 */
const otherSideLogged = computed(
  () => !!props.currentRole && props.currentRole !== props.side,
)

/**
 * 学生登录后去哪：只选了/被导入了一门课，就直接进这门课（老师建班时绑的那门）；
 * 多门课或还没选课才回课程中心自己挑。
 *
 * 为什么不做成"永远进课程中心"：名单导入后学生本来就只有这一门课，
 * 再让他多点一次"进入课程"纯属多余，而且很容易点错到别的学院公开课。
 */
async function studentHome(): Promise<string> {
  try {
    const r = await listMeCourses()
    const courses = (r?.courses || []).filter((c: any) => c && c.id && !c.missing)
    if (courses.length === 1) return '/capability/' + encodeURIComponent(String(courses[0].id))
  } catch {
    /* 接口失败就退回课程中心，不要卡在登录成功但跳不动的状态 */
  }
  return '/courses'
}

async function goSide() {
  if (props.side === 'teacher') {
    router.push('/teacher')
    return
  }
  router.push(await studentHome())
}

function doLogout() {
  userStore.logout()
  username.value = ''
  password.value = ''
  error.value = ''
}

async function submit() {
  error.value = ''
  if (!username.value || !password.value) { error.value = '请输入用户名和密码'; return }
  loading.value = true
  try {
    let role: string = ''
    if (mode.value === 'register') {
      if (!displayName.value) { error.value = '请输入显示名称'; return }
      const r = await userStore.register(username.value, password.value, displayName.value, props.side)
      if (!r.success) { error.value = r.error || '注册失败'; return }
      role = props.side
    } else {
      const r = await userStore.login(username.value, password.value)
      if (!r.success) { error.value = r.error || '登录失败'; return }
      role = r.role || userStore.role
    }
    // 端侧校验：学生端必须用学生账号，教师端必须用教师账号
    if ((props.side === 'teacher') !== (role === 'teacher')) {
      userStore.logout()
      // 提示不点名「另一端」：两端刻意隔离，学生端不该出现"请去教师端"这种指引
      error.value = props.side === 'teacher'
        ? '这是学生账号，教师端仅限教师账号登录'
        : '该账号不是学生账号，无法登录学生端'
      return
    }
    // 登录成功 → 按端进入
    emit('entered', { side: props.side })
    // 整页跳转：登录态在 localStorage，换页要重新跑一遍路由守卫与课程包加载
    window.location.href = props.side === 'teacher' ? '/teacher' : await studentHome()
  } catch (e: any) {
    error.value = e.message || '操作失败'
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
/* 登录表单跟随全站 token：靛蓝主色、8px 圆角、实底按钮（不用渐变） */
.login-root { display: flex; flex-direction: column; gap: 10px; }
.login-title {
  font-size: 14px; font-weight: 700; color: var(--ink-900); margin-bottom: 2px;
  display: flex; align-items: center; gap: 8px;
}
.login-title::before {
  content: ''; width: 3px; height: 14px; border-radius: 2px;
  background: var(--brand);
}
.login-input {
  padding: 10px 12px; border-radius: var(--r-sm); font-size: 13.5px;
  color: var(--ink-900);
  border: 1px solid var(--paper-400); background: var(--paper-50);
  font-family: inherit;
  outline: none;
  transition: border-color var(--dur-1) var(--ease-std), box-shadow var(--dur-1) var(--ease-std);
}
.login-input::placeholder { color: var(--ink-400); }
.login-input:focus {
  border-color: var(--brand);
  box-shadow: var(--ring-focus);
}
.login-error { font-size: 12px; color: var(--danger); padding-left: 2px; }
.login-note {
  margin: 0 0 2px; padding: 8px 11px; border-radius: var(--r-sm); font-size: 12px; line-height: 1.6;
  color: var(--warn); background: var(--warn-soft);
  border: 1px solid rgba(var(--warn-rgb), 0.25);
}
/* ---- 已登录态 ---- */
.login-who {
  display: flex; align-items: center; gap: 11px;
  padding: 11px 12px; border-radius: var(--r-sm);
  background: var(--brand-soft);
  border: 1px solid rgba(var(--brand-rgb), 0.16);
}
.login-avatar {
  width: 34px; height: 34px; flex-shrink: 0; border-radius: 50%;
  display: grid; place-items: center;
  font-size: 14px; font-weight: 700; color: #fff;
  background: var(--brand);
}
.login-who-txt { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.login-who-txt b { font-size: 14px; color: var(--ink-900); font-weight: 600; }
.login-who-txt i { font-size: 11.5px; font-style: normal; color: var(--ink-500); }
.login-btn {
  padding: 11px; border: 1px solid var(--brand); border-radius: var(--r-sm);
  cursor: pointer; font-size: 14px; font-weight: 600;
  color: #fff; background: var(--brand);
  font-family: inherit;
  transition: background var(--dur-1) var(--ease-std), border-color var(--dur-1) var(--ease-std);
}
.login-btn:hover:not(:disabled) { background: var(--brand-deep); border-color: var(--brand-deep); }
.login-btn:disabled { opacity: 0.55; cursor: not-allowed; }
.login-hint { margin: 2px 0 0; font-size: 11.5px; color: var(--ink-400); text-align: center; line-height: 1.6; }
.login-switch { font-size: 12px; color: var(--ink-500); text-align: center; }
.login-switch span { color: var(--brand); cursor: pointer; font-weight: 600; }
.login-switch span:hover { text-decoration: underline; }
</style>
