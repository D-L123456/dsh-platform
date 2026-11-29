/**
 * 学科包（Subject Pack）与题型插件接口。
 *
 * 这是「去硬编码」的入口层：
 *   - 一次 GET /courses/{id}/manifest 就能拿到关卡 / 题目 / 能力维度 / 5C / 知识图谱的全部配置
 *   - 题目按题型插件（question-types）下发，作答结构由题型决定
 *
 * 复用 ./http 里已配好的 axios 实例（baseURL = /api/v1，自动带 token）。
 */
import api from './http'
import type { QuestionTypeMeta } from '@/question-types/types'

// --------------------------------------------------------------------------
// 学科包结构
// --------------------------------------------------------------------------

export interface ThemeConfig {
  primary?: string
  secondary?: string
  accent?: string
  background?: string
  [key: string]: any
}

export interface CourseMeta {
  id: string
  name: string
  direction?: string
  description?: string
  institution?: string
  term?: string
  theme?: ThemeConfig
  tags?: string[]
  [key: string]: any
}

export interface QuestionItem {
  id: string
  /** 题型插件 id，如 choice / sql_guide / code_run */
  type: string
  title?: string
  points?: number
  /** 各题型自定义的题目内容与判分配置 */
  payload: Record<string, any>
  tags?: string[]
  /** 草稿：还没审完的题（含"智能体候选先存草稿"）。只存在于后台，学生清单不下发、判分不接收 */
  draft?: boolean
  /** 已删除（软删除）：学生看不到、不判分，但在后台仍可见且可恢复，历史作答不会变成孤儿 */
  deleted?: boolean
  /**
   * 这一轮下发的是「备选（变式）题」，用来顶替哪道原题。
   * 只有学生上次做错那道题时才会出现（服务端按 stage_submissions 判断）。
   */
  retry_of?: string
  /** 原题标题，用于提示文案「上次这道题没做对」 */
  retry_of_title?: string
  /** 服务端给的换题原因，直接展示，前端不自己拼 */
  retry_reason?: string
  /**
   * 上次是用变式题答对的，原题已恢复下发且**算通过**。
   * 前端要据此把这道题标成已作答：否则学生会以为没做、顺手再答一次，分数反被打下去。
   */
  passed_by_variant?: boolean
  passed_note?: string
}

export interface StageDef {
  stage: number
  title: string
  description?: string
  items: QuestionItem[]
}

export interface KnowledgeGraph {
  nodes: any[]
  edges: any[]
  task_node_map: Record<string, string[]>
  [key: string]: any
}

export interface Manifest {
  manifest_version: number
  course: CourseMeta
  levels: any[]
  ability_dims: any[]
  task_ability: Record<string, Record<string, number>>
  outcomes: any[]
  categories: Record<string, any>
  knowledge: KnowledgeGraph
  /** task_id -> 阶段列表 */
  stages: Record<string, StageDef[]>
  env_templates: any[]
  agents: any
  stats: any
  /** 班级内容投放：学生按所属班级自动套用；老师未指定班级时不存在 */
  policy?: ClassPolicyView
}

/** 学生视角的班级投放摘要（不含隐藏项明细） */
export interface ClassPolicyView {
  class_id: number | null
  class_name: string
  open_at: string | null
  due_at: string | null
  sequential: boolean
  stage_limit: number | null
  stage_limit_label: string
  items_per_stage: number | null
  locked: boolean
  lock_reason: string
}

// --------------------------------------------------------------------------
// 判题结果
// --------------------------------------------------------------------------

export interface Verdict {
  item_id: string
  /** 写库用的题目 id：答的是变式题时是原题 id（成绩归原题） */
  stored_item_id?: string
  type: string
  correct: boolean
  score: number
  feedback: string
  breakdown?: Record<string, any>
  detail?: Record<string, any>
  /** 这道题还有没有备选：有就说明"下次进来会换题"，不能再原地重做 */
  has_variant?: boolean
}

/** POST /submit/{courseId}/{taskId}/stage/{stage} 的返回 */
export interface StageSubmitResult {
  task_id: string
  stage: number
  verdicts: Verdict[]
  /** 本阶段得分（0-100） */
  stage_score: number
  /** 重算后的任务总分 */
  task_score: number
  stage_scores: Record<string, number>
  task_completed: boolean
  stars: number
  max_stars: number
}

export interface SubmitState {
  task_id: string
  completed: boolean
  score: number
  stars: number
  answers: {
    stage: number
    /** 题库里的题目 id（答的是变式题时是原题 id） */
    item_id: string
    /** 当时呈现给学生的题目 id：等于 item_id，或变式题 id */
    shown_item_id?: string
    type: string
    answer: any
    score: number
    is_correct: boolean
    attempts: number
  }[]
}

/** 单题适应度统计（教师端进化徽章；仅含有过作答记录的题，无记录的题不在列表中） */
export interface FitnessItemStats {
  item_id: string
  task_id: string
  stage: number
  title: string
  type: string
  attempts: number
  correct: number
  /** 正确率 0~1 */
  acc: number
  /** 适应度：too_easy 0.5 / too_hard 0.6 / 其余 1.0 */
  fitness: number
  /** untested / too_easy / healthy / too_hard */
  band: string
  /** 非空 = 建议人工干预（demote / easier_variant） */
  suggestion: string
}

/** GET /submit/{courseId}/fitness 的返回 */
export interface FitnessStats {
  /** 计入统计的最低作答次数（少于该次数按 untested 处理，不下发） */
  min_attempts: number
  /** 按 fitness 升序：最需要关注的题在前 */
  items: FitnessItemStats[]
}

export interface OutcomeQueryOptions {
  userId?: number | string
  category?: string
  onlyUnlocked?: boolean
  limit?: number
}

// --------------------------------------------------------------------------
// 接口
// --------------------------------------------------------------------------

/** 列出全部学科包 */
export async function getCourses(): Promise<{ courses: any[] }> {
  const { data } = await api.get('/courses/')
  return data
}

export type CourseStatus = 'draft' | 'published' | 'archived'

/** 发布 / 下架课程：published 后学生可在选课中心自由选修 */
export async function setCourseStatus(
  courseId: string,
  status: CourseStatus,
): Promise<{ ok: boolean; course_id: string; status: CourseStatus; warnings: string[] }> {
  const { data } = await api.patch(`/courses/${encodeURIComponent(courseId)}/status`, { status })
  return data
}

/** 获取学科包完整清单（前端主入口） */
export async function getManifest(
  courseId: string,
  classId?: number | string,
  retryItem?: string
): Promise<Manifest> {
  const { data } = await api.get(`/courses/${encodeURIComponent(courseId)}/manifest`, {
    params: {
      // 只有老师"按班预览"时才带；学生由后端按班级自动套用
      ...(classId ? { class_id: classId } : {}),
      // 只把这一道错题换成备选题（学生点"换个变式题重做"时用）
      ...(retryItem ? { retry_item: retryItem } : {}),
    },
  })
  return data
}

/** 列出全部题型插件（含出题表单 Schema） */
export async function getQuestionTypes(): Promise<{ count: number; types: QuestionTypeMeta[] }> {
  const { data } = await api.get('/question-types/')
  return data
}

/** 试答判分（不需要登录，主要用于出题预览） */
export async function previewItem(type: string, payload: any, answer: any): Promise<any> {
  const { data } = await api.post(`/question-types/${encodeURIComponent(type)}/preview`, {
    payload,
    answer,
  })
  return data
}

/** 提交某个阶段的全部作答（answers = item_id -> 该题型的作答内容） */
export async function submitStage(
  courseId: string,
  taskId: string,
  stage: number,
  answers: Record<string, any>,
  elapsedMs = 0
): Promise<StageSubmitResult> {
  const { data } = await api.post(
    `/submit/${encodeURIComponent(courseId)}/${encodeURIComponent(taskId)}/stage/${stage}`,
    { answers, elapsed_ms: elapsedMs }
  )
  return data
}

/** 课程进度 + 能力向量 */
export async function getProgress(courseId: string, userId?: number | string): Promise<any> {
  const { data } = await api.get(`/submit/${encodeURIComponent(courseId)}/progress`, {
    params: userId !== undefined ? { user_id: userId } : undefined,
  })
  return data
}

/** 教师端：题目适应度统计（进化徽章数据源；接口失败由调用方静默处理） */
export async function getFitnessStats(courseId: string): Promise<FitnessStats> {
  const { data } = await api.get(`/submit/${encodeURIComponent(courseId)}/fitness`)
  return data
}

/** 5C（课赛证研岗）匹配结果 */
export async function getOutcomes(courseId: string, opts: OutcomeQueryOptions = {}): Promise<any> {
  const params: Record<string, any> = {}
  if (opts.userId !== undefined) params.user_id = opts.userId
  if (opts.category) params.category = opts.category
  if (opts.onlyUnlocked !== undefined) params.only_unlocked = opts.onlyUnlocked
  if (opts.limit !== undefined) params.limit = opts.limit
  const { data } = await api.get(`/submit/${encodeURIComponent(courseId)}/outcomes`, { params })
  return data
}

/** 课程排行榜（按学科包隔离；scope=class 只看同班，global 看全站） */
export async function getCourseLeaderboard(
  courseId: string,
  opts: { scope?: 'class' | 'global'; limit?: number; userId?: number | string } = {}
): Promise<any> {
  const params: Record<string, any> = { scope: opts.scope ?? 'class', limit: opts.limit ?? 15 }
  if (opts.userId !== undefined) params.user_id = opts.userId
  const { data } = await api.get(`/submit/${encodeURIComponent(courseId)}/leaderboard`, { params })
  return data
}

/** 教材小节正文（学科包自带资产） */
export async function getTextbookSection(
  courseId: string,
  sectionId: string
): Promise<{ id: string; title: string; chapter?: string; content: string; node_ids?: string[] }> {
  const { data } = await api.get(
    `/courses/${encodeURIComponent(courseId)}/textbook/${encodeURIComponent(sectionId)}`
  )
  return data
}

/** 教材目录（章节树，不含正文） */
export async function getTextbookIndex(courseId: string): Promise<any> {
  const { data } = await api.get(`/courses/${encodeURIComponent(courseId)}/textbook`)
  return data
}

/** 某任务的作答状态（断点续做） */
export async function getTaskState(
  courseId: string,
  taskId: string,
  userId?: number | string
): Promise<SubmitState> {
  const { data } = await api.get(
    `/submit/${encodeURIComponent(courseId)}/${encodeURIComponent(taskId)}/state`,
    { params: userId !== undefined ? { user_id: userId } : undefined }
  )
  return data
}
/** 创建学科包（传完整 SubjectPack 结构） */
export async function createCourse(pack: any): Promise<{ ok: boolean; course_id: string; stats: any }> {
  const { data } = await api.post('/courses/', pack)
  return data
}

/** 复制学科包 */
export async function duplicateCourse(
  courseId: string,
  newId: string,
  newName?: string
): Promise<{ ok: boolean; course_id: string; stats: any }> {
  const params: Record<string, any> = { new_id: newId }
  if (newName) params.new_name = newName
  const { data } = await api.post(`/courses/${encodeURIComponent(courseId)}/duplicate`, null, { params })
  return data
}

/** 删除学科包 */
export async function deleteCourse(courseId: string): Promise<{ ok: boolean }> {
  const { data } = await api.delete(`/courses/${encodeURIComponent(courseId)}`)
  return data
}
