/**
 * 选课（多学科）接口封装。
 *
 * 平台支持多门学科后，用户与课程是多对多：一个学生可以同时学多门课。
 * 课程元信息与统计始终来自学科包（/courses/），这里只负责「我和课的关系」。
 */
import api from './http'

export interface EnrolledCourse {
  id: string
  name: string
  direction?: string
  description?: string
  stats?: Record<string, any>
  role?: string
  enrolled_at?: string
  tasks_completed?: number
  avg_score?: number
  progress_percent?: number
  missing?: boolean
}

/** 我的课程（需登录） */
export async function listMyCourses(): Promise<{ count: number; courses: EnrolledCourse[] }> {
  const { data } = await api.get('/enrollments/mine')
  return data
}

/**
 * 选课（幂等）。
 * @param classCode 选填：填了就加入该班级（自主学习则不填）
 */
export async function enrollCourse(courseId: string, classCode = ''): Promise<any> {
  const { data } = await api.post('/enrollments/' + encodeURIComponent(courseId), {
    class_code: classCode,
  })
  return data
}

/** 我的课程（老师：我创建的 + 我选的；学生：我选的），含进度 */
export async function listMeCourses(): Promise<{ count: number; courses: any[] }> {
  const { data } = await api.get('/me/courses')
  return data
}

/** 选课中心：别人发布的课程摘要 */
export async function listCatalog(): Promise<{ courses: any[] }> {
  const { data } = await api.get('/catalog/courses')
  return data
}

/** 退课（软删除，保留学习记录） */
export async function unenrollCourse(courseId: string): Promise<any> {
  const { data } = await api.delete('/enrollments/' + encodeURIComponent(courseId))
  return data
}

/** 查询单门课的选课状态 */
export async function enrollmentStatus(courseId: string): Promise<{ enrolled: boolean }> {
  const { data } = await api.get('/enrollments/' + encodeURIComponent(courseId))
  return data
}
