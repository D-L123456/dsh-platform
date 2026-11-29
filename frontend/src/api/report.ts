/** 学科包版 AI 闯关报告（服务端持久化，按 course + task 隔离）。 */
import api, { LONG_TIMEOUT } from './http'

export interface TaskReport {
  id: number
  course_id: string
  task_id: string
  score: number
  answered: number
  total: number
  stage_scores: Record<string, number>
  report_text: string
  created_at?: string | null
  updated_at?: string | null
  /** 本次闯关用时（秒） */
  duration_sec?: number
  /** 错误次数（尝试过但判错的次数） */
  wrong_count?: number
  /** 综合评分（答题 60% + 用时 20% + 正确率 20%） */
  composite?: number
  /** 学科包给的预估用时（分钟） */
  estimate_min?: number
}

/** 整关报告里每个子任务的明细 */
export interface LevelTaskStat {
  task_id: string
  name: string
  score: number
  composite: number
  duration_sec: number
  wrong_count: number
  answered: number
  done: boolean
  estimate_min: number
}

export interface LevelReport extends TaskReport {
  kind: 'level'
  lv: number
  title: string
  tasks: LevelTaskStat[]
  done_count: number
  all_done: boolean
  duration_sec: number
  wrong_count: number
  composite: number
}

export interface ReportBody {
  answered?: number
  total?: number
  score?: number
  stage_scores?: Record<string, number>
}

/** 取某个任务已保存的报告；没有（或未登录）返回 null */
export async function getTaskReport(courseId: string, taskId: string): Promise<TaskReport | null> {
  try {
    const { data } = await api.get(
      `/reports/course/${encodeURIComponent(courseId)}/${encodeURIComponent(taskId)}`
    )
    return data
  } catch {
    return null
  }
}

/** 生成 / 重新生成；失败（未登录、AI 不可用）返回 null，由调用方兜底 */
export async function generateTaskReport(
  courseId: string,
  taskId: string,
  body: ReportBody,
  force = false
): Promise<TaskReport | null> {
  try {
    const { data } = await api.post(
      `/reports/course/${encodeURIComponent(courseId)}/${encodeURIComponent(taskId)}`,
      body,
      { params: force ? { force: true } : undefined, timeout: LONG_TIMEOUT }
    )
    return data
  } catch {
    return null
  }
}

/** 我这门课的全部报告 */
export async function listCourseReports(courseId: string): Promise<TaskReport[]> {
  try {
    const { data } = await api.get(`/reports/course/${encodeURIComponent(courseId)}`)
    return data?.reports ?? []
  } catch {
    return []
  }
}

/** 取整关报告；没有返回 null */
export async function getLevelReport(courseId: string, lv: number): Promise<LevelReport | null> {
  try {
    const { data } = await api.get(
      `/reports/course/${encodeURIComponent(courseId)}/level/${lv}`
    )
    return data
  } catch {
    return null
  }
}

/** 生成 / 重新生成整关报告；子任务没全完成时后端返回 409 */
export async function generateLevelReport(
  courseId: string,
  lv: number,
  force = false
): Promise<LevelReport | null> {
  try {
    const { data } = await api.post(
      `/reports/course/${encodeURIComponent(courseId)}/level/${lv}`,
      {},
      { params: force ? { force: true } : undefined, timeout: LONG_TIMEOUT }
    )
    return data
  } catch {
    return null
  }
}
