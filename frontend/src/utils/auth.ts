/**
 * 登录态的唯一判定与清理入口。
 *
 * 背景（踩过的坑）：早期各页面自己写 `!!localStorage.getItem('token')` 或
 * `user_id > 0` 来判断是否登录，清理时又只删 `token` 和 `user_id`。
 * 结果是 localStorage 里残留 `user_name` / `user_role`，首页右上角会在
 * **未登录状态下**显示「老师 · 某某」这种假登录信息。
 *
 * 所以这里统一两条规则：
 *   1. 判断登录 = token 存在 **且** 没过期（不是只看 user_id）
 *   2. 清理登录 = 把 auth 相关键**全部**删掉（不是只删两个）
 */

/** 所有与登录态相关的 localStorage 键，清理时必须一起删 */
const AUTH_KEYS = [
  'token',
  'user_id',
  'user_name',
  'user_username',
  'user_role',
  'user_progress',
  'auth_expired',
] as const

export function getToken(): string {
  try {
    return localStorage.getItem('token') || ''
  } catch {
    return '' // 隐私模式 / 存储被禁用
  }
}

/** 解析 JWT 的 exp（不校验签名，只用于本地判断是否过期）。 */
export function isTokenExpired(token: string): boolean {
  if (!token) return true
  const parts = token.split('.')
  if (parts.length < 2) return true
  try {
    // base64url -> base64
    const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
    const padded = b64 + '='.repeat((4 - (b64.length % 4)) % 4)
    const payload = JSON.parse(atob(padded))
    if (typeof payload.exp !== 'number') return false // 无 exp 视为不过期
    return payload.exp * 1000 <= Date.now()
  } catch {
    return true // 解不开就当作无效
  }
}

/** 是否处于有效登录态：token 存在且未过期。 */
export function hasValidSession(): boolean {
  const token = getToken()
  return !!token && !isTokenExpired(token)
}

/**
 * 取当前会话的角色：优先读 JWT 里的 role 声明，读不到再退回 localStorage。
 *
 * 为什么不信 localStorage：清得不干净时会残留 user_role（历史上真出过
 * "未登录却显示老师"），而 JWT 是后端签的，改了也没用。
 */
export function getSessionRole(): string {
  const token = getToken()
  if (token) {
    const parts = token.split('.')
    if (parts.length >= 2) {
      try {
        const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
        const padded = b64 + '='.repeat((4 - (b64.length % 4)) % 4)
        const payload = JSON.parse(atob(padded))
        if (payload?.role) return String(payload.role)
      } catch {
        /* 解不开就走下面的兜底 */
      }
    }
  }
  try {
    return localStorage.getItem('user_role') || ''
  } catch {
    return ''
  }
}

/** 彻底清空登录态（含残留的 name / role）。 */
export function clearAuth(): void {
  try {
    for (const k of AUTH_KEYS) localStorage.removeItem(k)
  } catch {
    /* 存储不可用时无需处理 */
  }
}
