/**
 * 老师后台（Teacher Admin）接口封装。
 *
 * 设计理念：**老师只填教学内容，不写代码**。
 *   - 关卡 / 题目 / 5C 条目 → 老师在可视化表单里编辑
 *   - 能力维度拆分、任务权重、5C 门槛映射、出题 → 智能体生成后老师审核
 *
 * 所有 `apply=false` 的智能体接口只返回**建议稿**（不落盘），
 * 老师确认后再用 `apply=true` 写回学科包 —— 两步审核流。
 *
 * 复用 ./http 里已配好的 axios 实例（baseURL = /api/v1，自动带 token）。
 */
import api from './http'
import type { CourseMeta, QuestionItem, StageDef } from './course'

export type { CourseMeta, QuestionItem, StageDef }

// --------------------------------------------------------------------------
// 关卡与任务
// --------------------------------------------------------------------------

export interface TaskReward {
  base: number
  bonus: number
}

export interface PackTask {
  id: string
  name: string
  description?: string
  reward?: TaskReward
  estimate_minutes?: number
  knowledge_nodes?: string[]
}

export interface PackLevel {
  lv: number
  /** 段位名，如 初窥门径 */
  title: string
  stars: number
  /** 关卡背景（渐变 CSS 或图片 URL） */
  bg?: string
  /** 关卡目标描述 */
  goal?: string
  badge?: string | null
  tasks: PackTask[]
}

// --------------------------------------------------------------------------
// 能力维度
// --------------------------------------------------------------------------

export interface AbilityDim {
  /** ascii 标识，如 logic */
  id: string
  /** 中文名，如 逻辑推理 */
  name: string
  desc?: string
  color?: string
  generated_by?: string | null
}

/** task_id -> { dim_id: 权重 }（后端会自动归一化到 1） */
export type TaskAbilityMap = Record<string, Record<string, number>>

// --------------------------------------------------------------------------
// 5C 目标库
// --------------------------------------------------------------------------

export type OutcomeCategory =
  | 'course'
  | 'competition'
  | 'certificate'
  | 'research'
  | 'position'

export type Confidence = 'high' | 'medium' | 'low'

/** 智能体产出的溯源信息 —— 强制要求，杜绝凭空编造 */
export interface Provenance {
  agent?: string
  researched_at?: string
  source_urls?: string[]
  evidence?: string
  confidence?: Confidence
}

export interface OutcomeItem {
  id: string
  category: OutcomeCategory | string
  title: string
  desc?: string
  /** 级别 / 颁发机构 / 学分 / 可立项 等 */
  meta?: string
  /** 能力门槛：dim_id -> 0-100 */
  requirements: Record<string, number>
  /** 权重：dim_id -> 0.05-3.0 */
  weights: Record<string, number>
  provenance?: Provenance | null
}

/** 智能体返回的 5C 建议稿：溯源字段直接平铺在条目上 */
export interface OutcomeProposal {
  id?: string
  category: string
  title: string
  desc?: string
  meta?: string
  requirements?: Record<string, number>
  weights?: Record<string, number>
  source_urls?: string[]
  evidence?: string
  confidence?: Confidence
  research_date?: string
}

export interface OutcomeValidation {
  ok: boolean
  dead_items: { id?: string; title?: string; reason?: string }[]
  unreachable: {
    id?: string
    title?: string
    dim?: string
    dim_name?: string
    required?: number
    max_reachable?: number
  }[]
}

/** 5C 五类通道的展示元数据 */
export interface CategoryMeta {
  label: string
  icon?: string
  color?: string
  desc?: string
  researchable?: boolean
}

// --------------------------------------------------------------------------
// 学科包（后台编辑态）
// --------------------------------------------------------------------------

export interface PackStats {
  levels: number
  tasks: number
  stages: number
  items: number
  items_by_type: Record<string, number>
  ability_dims: number
  outcomes: number
  outcomes_by_category: Record<string, number>
  knowledge_nodes: number
  max_score: number
}

export interface AgentConfig {
  search_providers?: string[]
  outcome_cache_days?: number
  min_outcomes_per_category?: number
  require_review?: boolean
  audience?: string
  research_hints?: string[]
}

export interface EnvTemplate {
  id: string
  kind?: string
  image?: string
  language?: string
  description?: string
  [key: string]: any
}

/** GET /admin/{course}/pack 的返回，字段与 manifest 同构 */
export interface AdminPack {
  course: CourseMeta
  levels: PackLevel[]
  ability_dims: AbilityDim[]
  task_ability: TaskAbilityMap
  outcomes: OutcomeItem[]
  categories: Record<string, CategoryMeta>
  knowledge: any
  stages: Record<string, StageDef[]>
  env_templates: EnvTemplate[]
  agents: AgentConfig
  stats: PackStats
}

/** 写操作统一返回 */
export interface SaveResult {
  ok: boolean
  stats?: PackStats
  /** 各接口额外返回的字段（applied / dims / proposal …） */
  [key: string]: any
}

// --------------------------------------------------------------------------
// 学情总览
// --------------------------------------------------------------------------

export interface GradebookStudent {
  user_id: number | string
  name: string
  avg_score: number
  tasks_completed: number
  progress_percent: number
}

export interface Gradebook {
  /** 数据库不可用时为 false，原因见 reason */
  available: boolean
  reason?: string
  course?: string
  tasks_total?: number
  students: GradebookStudent[]
}

// --------------------------------------------------------------------------
// 判题预览
// --------------------------------------------------------------------------

/** POST /admin/{course}/items/preview 的返回（比 Verdict 少了 item_id/type） */
export interface AdminVerdict {
  item_id?: string
  type?: string
  correct: boolean
  score: number
  feedback?: string
  breakdown?: Record<string, any>
  detail?: Record<string, any>
}

// --------------------------------------------------------------------------
// 智能体
// --------------------------------------------------------------------------

/** 通用建议稿信封：applied=false 时为不落盘的建议 */
export interface AgentProposal<T> {
  ok: boolean
  applied: boolean
  proposal: T
}

export interface AbilitySplitProposal {
  dims: AbilityDim[]
  task_ability: TaskAbilityMap
  agent?: string
  rationale?: string
}

export interface AbilitySplitResult extends SaveResult {
  applied: boolean
  proposal?: AbilitySplitProposal
  dims?: AbilityDim[]
  task_ability?: TaskAbilityMap
}

export interface OutcomeResearchResult extends SaveResult {
  applied: boolean
  proposal?: OutcomeProposal[]
  notes?: string
  validation?: OutcomeValidation
  found?: number
}

export interface OutcomeImportResult extends SaveResult {
  applied: boolean
  proposal?: OutcomeProposal[]
  validation?: OutcomeValidation
  dropped?: { title?: string; reason?: string }[]
  imported?: number
}

/** 智能体产出的题目草稿 */
export interface GeneratedItem {
  title?: string
  type: string
  payload: Record<string, any>
  /** 分值：老师可以在候选抽屉里批量改（默认 100） */
  points?: number
}

export interface GenerateItemsResult extends SaveResult {
  applied: boolean
  items?: GeneratedItem[]
  rejected?: { title?: string; problems?: string[]; payload?: Record<string, any> }[]
  generated?: number
  accepted?: number
}

export interface GenerateItemsBody {
  task_id: string
  knowledge_point: string
  type_id: string
  count: number
  difficulty: number
  extra_hint: string
  apply: boolean
}

export interface OutcomeImportBody {
  subject: string
  items: Record<string, any>[]
  research_date: string
  require_sources: boolean
  apply: boolean
}

// --------------------------------------------------------------------------
// 内部工具
// --------------------------------------------------------------------------

function base(courseId: string): string {
  return `/admin/${encodeURIComponent(courseId)}`
}

// --------------------------------------------------------------------------
// 读取
// --------------------------------------------------------------------------

// --------------------------------------------------------------------------
// 乐观锁：后台写操作统一带上 "我读到的那一版" 的 rev
//
// 后端所有写接口都是「读整个学科包 → 改 → 写盘」。如果老师 A 打开页面后，
// 老师 B 先改了并保存，A 再保存就会把 B 的改动整份覆盖掉。
// 这里把 recent 的 rev 附在每个写请求上，后端发现对不上就回 409。
// 用拦截器做，省得十几处保存函数各写一遍。
// --------------------------------------------------------------------------
let adminPackRev: string | null = null

api.interceptors.request.use((cfg) => {
  const url = String(cfg.url || '')
  const method = String(cfg.method || '').toLowerCase()
  if (!adminPackRev || !url.startsWith('/admin/')) return cfg
  if (method !== 'put' && method !== 'post' && method !== 'delete') return cfg
  cfg.params = { ...(cfg.params || {}), rev: adminPackRev }
  return cfg
})

api.interceptors.response.use((res) => {
  const url = String(res.config?.url || '')
  const rev = (res.data as any)?.rev
  if (url.startsWith('/admin/') && typeof rev === 'string' && rev) adminPackRev = rev
  return res
})

/** 读取学科包（后台编辑用，字段与 manifest 同构） */
export async function getAdminPack(courseId: string): Promise<AdminPack> {
  const { data } = await api.get(`${base(courseId)}/pack`)
  // 记下这一版的 rev，后续写操作都按它校验
  adminPackRev = typeof (data as any)?.rev === 'string' ? (data as any).rev : null
  return data
}

/** 当前持有的学科包版本号（调试/展示用） */
export function currentAdminRev(): string | null {
  return adminPackRev
}

/** 难点题（学生最后一次作答仍没做对的题，按错的人数排序）—— 教学闭环的入口 */
export interface HardItem {
  item_id: string
  type: string
  title?: string
  stem?: string
  task_id: string
  stage: number
  draft?: boolean
  attempts: number
  wrong: number
  wrong_rate: number
  avg_score: number
  node_ids: string[]
  node_names: string[]
}

export interface HardItemsResult {
  available: boolean
  reason?: string
  course?: string
  total?: number
  items?: HardItem[]
}

export async function getHardItems(courseId: string, limit = 10): Promise<HardItemsResult> {
  const { data } = await api.get(`${base(courseId)}/hard-items`, { params: { limit } })
  return data
}

/** 当前老师带的班级（学情总览按班级筛选用） */
export interface TeacherClass {
  id: number
  name: string
  code: string
  member_count: number
}

export async function getMyClasses(userId: number): Promise<TeacherClass[]> {
  try {
    const { data } = await api.get('/classes/', { params: { user_id: userId } })
    return data?.classes ?? []
  } catch {
    return []
  }
}

/** 学情总览（学生进度 / 平均分） */
export async function getGradebook(
  courseId: string,
  classId?: number | string
): Promise<Gradebook> {
  const { data } = await api.get(`${base(courseId)}/gradebook`, {
    params: classId !== undefined && classId !== null ? { class_id: classId } : undefined,
  })
  return data
}

// --------------------------------------------------------------------------
// 编辑：课程 / 关卡 / 阶段 / 题目
// --------------------------------------------------------------------------

/** 修改课程元信息（不允许改 id） */
export async function saveCourse(courseId: string, meta: CourseMeta): Promise<SaveResult> {
  const { data } = await api.put(`${base(courseId)}/course`, meta)
  return data
}

/** 整体替换关卡与任务 */
export async function saveLevels(courseId: string, levels: PackLevel[]): Promise<SaveResult> {
  const { data } = await api.put(`${base(courseId)}/levels`, levels)
  return data
}

/** 替换某任务的阶段（含题目） */
export async function saveStages(
  courseId: string,
  taskId: string,
  stages: StageDef[]
): Promise<SaveResult> {
  const { data } = await api.put(
    `${base(courseId)}/stages/${encodeURIComponent(taskId)}`,
    stages
  )
  return data
}

/** 批量放行草稿（不传 itemIds = 全部放行）；一次读改写，替代"按任务逐个 PUT" */
export async function approveDrafts(
  courseId: string,
  itemIds?: string[]
): Promise<{ ok: boolean; approved: number }> {
  const { data } = await api.post(`${base(courseId)}/drafts/approve`, {
    item_ids: itemIds ?? null,
  })
  return data
}

/** 向某任务的指定阶段追加一道题 */
export async function addItem(
  courseId: string,
  taskId: string,
  stage: number,
  item: QuestionItem
): Promise<SaveResult> {
  const { data } = await api.post(
    `${base(courseId)}/tasks/${encodeURIComponent(taskId)}/items`,
    item,
    { params: { stage } }
  )
  return data
}

/** 删除题目（按 id 全局查找） */
export async function deleteItem(courseId: string, itemId: string): Promise<SaveResult> {
  const { data } = await api.delete(`${base(courseId)}/items/${encodeURIComponent(itemId)}`)
  return data
}

/** 老师试答预览：不落盘，直接返回判分结果 */
export async function previewAdminItem(
  courseId: string,
  typeId: string,
  payload: Record<string, any>,
  answer: any
): Promise<AdminVerdict> {
  const { data } = await api.post(`${base(courseId)}/items/preview`, {
    type_id: typeId,
    payload,
    answer,
  })
  return data
}

// --------------------------------------------------------------------------
// 编辑：能力维度 / 权重 / 5C
// --------------------------------------------------------------------------

/** 替换能力维度（老师审核后保存；后端会同步清理引用） */
export async function saveAbilityDims(
  courseId: string,
  dims: AbilityDim[]
): Promise<SaveResult> {
  const { data } = await api.put(`${base(courseId)}/ability-dims`, dims)
  return data
}

/** 替换任务 × 能力权重矩阵（后端自动归一化） */
export async function saveTaskAbility(
  courseId: string,
  weights: TaskAbilityMap
): Promise<SaveResult> {
  const { data } = await api.put(`${base(courseId)}/task-ability`, weights)
  return data
}

/** 替换 5C 目标库 */
export async function saveOutcomes(
  courseId: string,
  outcomes: OutcomeItem[]
): Promise<SaveResult> {
  const { data } = await api.put(`${base(courseId)}/outcomes`, outcomes)
  return data
}

/** 修改 5C 分类元数据 */
export async function saveCategories(
  courseId: string,
  cats: Record<string, CategoryMeta>
): Promise<SaveResult> {
  const { data } = await api.put(`${base(courseId)}/categories`, cats)
  return data
}

// --------------------------------------------------------------------------
// 智能体（apply=false 拿建议 → 老师确认 → apply=true 落盘）
// --------------------------------------------------------------------------

/** 重新拆分能力维度 + 生成任务权重 */
export async function agentAbilitySplit(
  courseId: string,
  maxDims = 6,
  apply = false
): Promise<AbilitySplitResult> {
  const { data } = await api.post(`${base(courseId)}/agent/ability-split`, null, {
    params: { max_dims: maxDims, apply },
  })
  return data
}

/** 导入外部智能体调研好的 5C 条目并做能力映射 */
export async function agentOutcomeImport(
  courseId: string,
  body: OutcomeImportBody
): Promise<OutcomeImportResult> {
  const { data } = await api.post(`${base(courseId)}/agent/outcome-import`, body)
  return data
}

/** 联网实时探查 5C（需要后端配置搜索 API） */
export async function agentOutcomeResearch(
  courseId: string,
  minPerCategory = 4,
  apply = false
): Promise<OutcomeResearchResult> {
  const { data } = await api.post(`${base(courseId)}/agent/outcome-research`, null, {
    params: { min_per_category: minPerCategory, apply },
  })
  return data
}

/** 智能体出题（apply=false 返回建议稿供老师挑选 / 编辑） */
export async function agentGenerateItems(
  courseId: string,
  body: GenerateItemsBody
): Promise<GenerateItemsResult> {
  const { data } = await api.post(`${base(courseId)}/agent/generate-items`, body)
  return data
}
/** 上传教材文件（Word/PDF/Markdown）→ 解析 → 挂知识点资源 */
export async function uploadTextbook(courseId: string, file: File, replace = true): Promise<any> {
  const form = new FormData()
  form.append('file', file)
  form.append('replace', String(replace))
  const { data } = await api.post(`${base(courseId)}/textbook/upload`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

/** 手动添加知识点（parent 传现有节点 id 时作为其子节点，id 编排为 <父id>.<序号>） */
export async function addKnowledgeNode(
  courseId: string,
  body: { name: string; chapter?: number | null; description?: string; parent?: string | null },
): Promise<any> {
  const { data } = await api.post(`${base(courseId)}/knowledge/nodes`, body)
  return data
}

/** 删除知识点（级联删除其子节点，后端自动清理任务/图谱里的引用） */
export async function deleteKnowledgeNode(courseId: string, nodeId: string): Promise<any> {
  const { data } = await api.delete(`${base(courseId)}/knowledge/nodes/${encodeURIComponent(nodeId)}`)
  return data
}

// --------------------------------------------------------------------------
// 知识图谱：知识点资源（PPT / 视频 / 文档 / 链接）
// --------------------------------------------------------------------------

export interface NodeResource {
  type: string
  title: string
  url: string
  description?: string
}

/** 整体替换某个知识点的资源列表 */
export async function saveNodeResources(
  courseId: string,
  nodeId: string,
  resources: NodeResource[]
): Promise<SaveResult> {
  const { data } = await api.put(
    `${base(courseId)}/knowledge/${encodeURIComponent(nodeId)}/resources`,
    resources
  )
  return data
}
/** 上传资源文件（PPT/视频/文档等）→ 后端存 static/uploads，返回 {type,title,url} */
export async function uploadResourceFile(courseId: string, file: File): Promise<any> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post(`${base(courseId)}/knowledge/upload-resource`, form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}
