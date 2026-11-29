// 门户冒烟用的 @/api/user 桩：登录按用户名硬编码角色，方便端侧校验测试
// 规则：用户名里含 "teacher" → 教师；否则一律学生。
const prefs = {
  sql_exec_count: 0, growth_data: '[]', ai_recommend_cache: '',
  ai_name: 'AI 学习助手', ai_avatar: '/ai-avatar.png', guide_done: false,
}
function roleOf(username: string): string {
  return username.includes('teacher') ? 'teacher' : 'student'
}
function authResult(username: string, role: string) {
  return {
    success: true,
    user_id: 1000 + (username.charCodeAt(0) || 0),
    name: '测试' + username,
    username,
    role,
    token: 'stub-token-' + username,
    error: '',
  }
}

export async function login(username: string, _password: string): Promise<any> {
  return authResult(username, roleOf(username))
}
export async function register(username: string, _password: string, _name: string, role: string): Promise<any> {
  return authResult(username, role || roleOf(username))
}
export async function getUser(_userId: number): Promise<any> {
  return { id: 1001, name: '测试用户', role: 'student', class_name: 'AI 班', direction: '数据库开发',
    progress: 50, stars: 12, total_study_time: 120, consecutive_days: 3 }
}
export async function getUserPrefs(): Promise<any> { return { ...prefs } }
export async function updateUserPrefs(_d: any): Promise<any> { return { ...prefs, ..._d } }
export async function updateUser(_i: number, _d: any): Promise<any> { return _d }
export async function resetProgress(_i: number): Promise<any> { return { ok: true } }
export async function getUserStats(_i: number): Promise<any> { return {} }
