import axios from 'axios'
import { clearAuth, getToken } from '@/utils/auth'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

/**
 * 调 LLM / 联网检索的接口必须单独放宽超时。
 *
 * 默认 30s 是给普通 CRUD 的，但「AI 分析 5C」这类接口实测：
 *   outcome-research（联网探查 + 能力映射）≈ 137s
 *   outcome-suggest（纯模型生成）≈ 38s
 * 一律用 30s 会在浏览器侧先被 abort，页面弹出「生成失败，请确认后端 LLM 可用」——
 * 而后端其实还在正常跑，问题只在客户端等不及。
 */
export const LONG_TIMEOUT = 300000

api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

/**
 * 哪些路由在"登录过期"时该被弹回旧版登录页。
 *
 * 这里必须按路由区分：早期代码是"只要 401 就 window.location.href = '/'"，而
 * '/' 是旧版 3D 主页（MetaverseView，带登录框）。平台新页面（/play /admin
 * /courses）自己就能表达"没登录"——闯关页进空态、选课中心提示先登录、后台
 * 显示需要老师账号——所以不该被静默踢回旧首页（否则老师在后台点一下就没影了）。
 */
// /challenge 与 /knowledge 已下线（改成重定向），从名单里去掉
const LEGACY_GUARDED = ['/knowledge-graph', '/leaderboard']

function shouldBounceToLegacyLogin(pathname: string): boolean {
  if (pathname === '/') return false
  return LEGACY_GUARDED.some((p) => pathname.startsWith(p))
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      // 必须整套清：只删 token/user_id 会留下 user_name、user_role，
      // 首页会把它当成"已登录"显示出来。
      clearAuth()
      // 让页面有机会自己提示"请先登录"（新页面会监听这个事件）
      window.dispatchEvent(new CustomEvent('dsh:auth-expired'))
      if (shouldBounceToLegacyLogin(window.location.pathname)) {
        localStorage.setItem('auth_expired', '1')
        window.location.href = '/'
      }
    }
    return Promise.reject(error)
  }
)

export default api