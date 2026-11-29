import api from './http'

/** 班级（老师建班自动生成 6 位班级码，学生凭码加入） */
export interface ClassInfo {
  id: number
  name: string
  code: string
  member_count: number
  role: 'teacher' | 'student'
  joined_at?: string | null
  created_at?: string
}

/** 我的班级：老师 = 所建的班；学生 = 已加入的班 */
export async function getMyClasses(userId: number): Promise<ClassInfo[]> {
  const { data } = await api.get('/classes/', { params: { user_id: userId } })
  return data?.classes ?? []
}

/** 老师建班 → 返回 {id, name, code}（code 是学生加入用的班级码） */
export async function createClass(name: string, teacherId: number): Promise<ClassInfo> {
  const { data } = await api.post('/classes/', { name, teacher_id: teacherId })
  return data
}

/** 学生凭班级码加入 */
export async function joinClass(code: string, userId: number): Promise<ClassInfo> {
  const { data } = await api.post('/classes/join', { code: code.trim().toUpperCase(), user_id: userId })
  return data
}