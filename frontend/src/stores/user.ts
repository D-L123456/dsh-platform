import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { getUser, updateUser, resetProgress, getUserStats, login as apiLogin, register as apiRegister, getUserPrefs, updateUserPrefs } from '@/api/user'
import type { UserPrefs } from '@/api/user'
import { clearAuth, getToken, hasValidSession } from '@/utils/auth'

// token 过期或不存在时，先把残留的 user_name / user_role 清干净，
// 否则首页会在"未登录"状态下显示上一次登录的姓名与角色。
if (!hasValidSession()) clearAuth()

export const useUserStore = defineStore('user', () => {
  const id = ref(Number(localStorage.getItem('user_id')) || 0)
  const name = ref(localStorage.getItem('user_name') || '')
  const username = ref(localStorage.getItem('user_username') || '')
  const role = ref(localStorage.getItem('user_role') || 'student')
  const className = ref('')
  const direction = ref('')
  const progress = ref(Number(localStorage.getItem('user_progress')) || 0)
  const stars = ref(0)
  const totalStudyTime = ref(0)
  const consecutiveDays = ref(0)

  const prefs = ref<UserPrefs>({
    sql_exec_count: 0,
    growth_data: '[]',
    ai_recommend_cache: '',
    ai_name: 'AI 学习助手',
    ai_avatar: '/ai-avatar.png',
    guide_done: false,
  })

  // 登录态 = 有 user_id 且 token 仍然有效；只看 user_id 会把过期登录当成已登录。
  // token 用 ref 持有：hasValidSession() 读 localStorage 本身非响应式，仅依赖它
  // 会让 computed 永久缓存。登录/登出/401 清态时改 token.value 触发重新求值。
  const token = ref(getToken())
  const isLoggedIn = computed(() => id.value > 0 && !!token.value && hasValidSession())

  const starDisplay = computed(() => {
    const level = Math.min(5, Math.ceil(progress.value / 20))
    return '★'.repeat(level) + '☆'.repeat(5 - level)
  })

  function setAuth(data: { user_id: number; name: string; username: string; role?: string; token: string }) {
    id.value = data.user_id
    token.value = data.token
    name.value = data.name
    username.value = data.username
    role.value = data.role || 'student'
    localStorage.setItem('user_id', String(data.user_id))
    localStorage.setItem('user_name', data.name)
    localStorage.setItem('user_username', data.username)
    localStorage.setItem('user_role', role.value)
    localStorage.setItem('token', data.token)
  }

  /**
   * 改密后换新 token：后端把 token_version +1，旧 token 立刻全平台失效，
   * 只有这次响应里的新 token 能继续用。不落盘的话刷新就会被登出。
   */
  function applyToken(next: string) {
    if (!next) return
    token.value = next
    localStorage.setItem('token', next)
  }

  function logout() {
    id.value = 0
    token.value = ''
    name.value = ''
    username.value = ''
    role.value = 'student'
    className.value = ''
    direction.value = ''
    progress.value = 0
    stars.value = 0
    totalStudyTime.value = 0
    consecutiveDays.value = 0
    prefs.value = {
      sql_exec_count: 0, growth_data: '[]', ai_recommend_cache: '',
      ai_name: 'AI 学习助手', ai_avatar: '/ai-avatar.png', guide_done: false,
    }
    clearAuth()
    localStorage.removeItem('ai-hint-cache')
  }

  async function login(uname: string, pwd: string) {
    const result = await apiLogin(uname, pwd)
    if (result.success) {
      setAuth(result)
      await fetchUser()
      await fetchPrefs()
    }
    return result
  }

  async function register(uname: string, pwd: string, displayName: string, roleVal: string = 'student') {
    const result = await apiRegister(uname, pwd, displayName, roleVal)
    if (result.success) {
      setAuth(result)
      await fetchUser()
      await fetchPrefs()
    }
    return result
  }

  async function fetchUser() {
    if (!id.value) return
    try {
      const data = await getUser(id.value)
      name.value = data.name
      if (data.role) {
        role.value = data.role
        localStorage.setItem('user_role', data.role)
      }
      className.value = data.class_name || ''
      direction.value = data.direction || ''
      progress.value = data.progress ?? 0
      localStorage.setItem('user_progress', String(progress.value))
      stars.value = data.stars ?? 0
      totalStudyTime.value = data.total_study_time ?? 0
      consecutiveDays.value = data.consecutive_days ?? 0
    } catch (error) {
      console.error('获取用户信息失败:', error)
    }
  }

  async function fetchPrefs() {
    if (!id.value) return
    try {
      prefs.value = await getUserPrefs(id.value)
    } catch (error) {
      console.error('获取用户偏好失败:', error)
    }
  }

  async function savePrefs(data: Partial<UserPrefs>) {
    if (!id.value) return
    try {
      await updateUserPrefs(id.value, data)
      Object.assign(prefs.value, data)
    } catch (error) {
      console.error('保存用户偏好失败:', error)
    }
  }

  async function updateUserInfo(data: { name?: string; class_name?: string; direction?: string }) {
    try {
      await updateUser(id.value, data)
      await fetchUser()
    } catch (error) {
      console.error('更新用户信息失败:', error)
    }
  }

  async function resetUserProgress() {
    try {
      await resetProgress(id.value)
      await fetchUser()
    } catch (error) {
      console.error('重置进度失败:', error)
    }
  }

  // 401 时 api/http.ts 派发 dsh:auth-expired：必须真正登出（清 id/token），
  // 否则 isLoggedIn 缓存为 true，界面停在已登录态。用事件解耦，避免
  // http.ts 反向 import store 造成循环依赖。
  if (typeof window !== 'undefined') {
    window.addEventListener('dsh:auth-expired', () => logout())
  }

  return {
    id, name, username, role, className, direction, progress, stars,
    totalStudyTime, consecutiveDays, isLoggedIn, starDisplay, prefs,
    applyToken, login, register, logout, fetchUser, fetchPrefs, savePrefs,
    updateUserInfo, resetUserProgress
  }
})
