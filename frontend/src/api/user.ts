import api from './http'

// 本机 Python 装在 D:\python（依赖都在那里），启动脚本是 backend/run_server.py。
// 原来这里写的是 .venv/Scripts/python.exe，这个仓库并不存在那个虚拟环境，照着敲会失败。
const BACKEND_DOWN_MSG = '后端服务未启动。请在项目根执行 start.bat，或运行：cd backend && D:\\python\\python.exe run_server.py'

api.interceptors.response.use(undefined, (error) => {
  if (!error.response) {
    throw new Error(BACKEND_DOWN_MSG)
  }
  return Promise.reject(error)
})

export interface User {
  id: number
  name: string
  role: string
  class_name: string
  direction: string
  progress: number
  stars: number
  total_study_time: number
  consecutive_days: number
}

export interface UserUpdate {
  name?: string
  class_name?: string
  direction?: string
}

export async function getUser(userId: number): Promise<User> {
  const response = await api.get(`/user/${userId}`)
  return response.data
}

export async function updateUser(userId: number, data: UserUpdate): Promise<User> {
  const response = await api.put(`/user/${userId}`, data)
  return response.data
}

export async function resetProgress(userId: number): Promise<any> {
  const response = await api.post(`/user/${userId}/reset`)
  return response.data
}

export async function getUserStats(userId: number): Promise<any> {
  const response = await api.get(`/user/${userId}/stats`)
  return response.data
}

export interface AuthResult {
  success: boolean
  user_id: number
  name: string
  username: string
  role: string
  token: string
  error: string
}

export async function login(username: string, password: string): Promise<AuthResult> {
  const response = await api.post('/auth/login', { username, password })
  return response.data
}

/**
 * 修改自己的密码。必须带旧密码：学号是公开信息（名单里就有），
 * 只凭登录态就能改密等于谁拿到学生手机都能接管账号。
 * 成功后旧 token 全平台失效，响应里给一条新的用于本设备继续用。
 */
export async function changePassword(oldPassword: string, newPassword: string): Promise<{ ok: boolean; token: string }> {
  const response = await api.post('/auth/password', {
    old_password: oldPassword,
    new_password: newPassword,
  })
  return response.data
}

export async function register(username: string, password: string, name: string, role: string = 'student'): Promise<AuthResult> {
  const response = await api.post('/auth/register', { username, password, name, role })
  return response.data
}

export interface UserPrefs {
  sql_exec_count: number
  growth_data: string
  ai_recommend_cache: string
  ai_name: string
  ai_avatar: string
  guide_done: boolean
}

export async function getUserPrefs(userId: number): Promise<UserPrefs> {
  const response = await api.get(`/user/${userId}/prefs`)
  return response.data
}

export async function updateUserPrefs(userId: number, data: Partial<UserPrefs>): Promise<any> {
  const response = await api.put(`/user/${userId}/prefs`, data)
  return response.data
}