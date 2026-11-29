// SSR/DOM 冒烟用的 @/api/course 桩：返回真实后端抓下来的夹具
import courses from './fixtures/courses.json'
import manifest from './fixtures/manifest.json'
import manifestDatabase from './fixtures/manifest-database.json'
import qtypes from './fixtures/qtypes.json'

export interface CourseMeta { [k: string]: any }
export interface QuestionItem { id: string; type: string; payload: any; [k: string]: any }
export interface StageDef { stage: number; title: string; items: QuestionItem[] }
export interface Manifest { [k: string]: any }
export interface Verdict { [k: string]: any }
export interface StageSubmitResult { [k: string]: any }
export interface SubmitState { [k: string]: any }

export async function getCourses(): Promise<any> { return courses as any }
const MANIFESTS: Record<string, any> = { 'discrete-math': manifest, database: manifestDatabase }
const LAST: Record<string, any> = {}
export async function getManifest(id?: string): Promise<any> {
  const m = MANIFESTS[id || 'discrete-math'] || manifest
  LAST.id = id || 'discrete-math'
  LAST.manifest = m
  return m as any
}

/** 桩教材小节：内容来自夹具里那条资源对应的知识点名 */
export async function getTextbookSection(_courseId?: string, sectionId?: string): Promise<any> {
  const m: any = LAST.manifest || manifest
  const hit = (m.knowledge?.nodes || []).find((n: any) =>
    (n.resources || []).some((r: any) => String(r.url).endsWith('/textbook/' + sectionId))
  )
  return {
    id: sectionId,
    title: hit ? (hit.resources[0].title || hit.name) : String(sectionId),
    chapter: '',
    content: '【桩教材正文】知识点：' + (hit ? hit.name : sectionId) + '\n这里是教材正文内容。',
    node_ids: hit ? [hit.id] : [],
  }
}

export async function getTextbookIndex(id?: string): Promise<any> {
  const m: any = MANIFESTS[id || 'discrete-math'] || manifest
  const sections = (m.knowledge?.nodes || []).flatMap((n: any) =>
    (n.resources || []).map((r: any) => ({ id: String(r.url).split('/').pop(), title: r.title, node_ids: [n.id] }))
  )
  return { course_id: id || 'discrete-math', available: sections.length > 0, count: sections.length, sections }
}
export async function getQuestionTypes(): Promise<any> { return qtypes as any }
export async function previewItem(): Promise<any> { return { correct: true, score: 100, feedback: '桩-正确' } }
export async function submitStage(
  _courseId?: string, taskId?: string, stage?: number, answers?: Record<string, any>
): Promise<any> {
  // 实验题（带 sql 作答）给一份"真执行"的结果集，好让页面把执行结果表渲染出来
  const verdicts = Object.entries(answers ?? {}).map(([id, ans]) => {
    const isSql = ans && typeof ans === 'object' && 'sql' in ans
    return {
      item_id: id,
      correct: true,
      score: 100,
      feedback: isSql ? '结果正确' : '桩-正确',
      detail: isSql
        ? {
            row_count: 2,
            runtime: {
              success: true,
              execution_time_ms: 12,
              columns: ['account_no', 'balance'],
              rows: [['6225000100020001', '20000.00'], ['6225000100030001', '15000.00']],
            },
          }
        : {},
    }
  })
  return { task_id: taskId || '1.1', stage: stage ?? 0, verdicts,
           stage_score: 100, task_score: 100,
           stage_scores: { [String(stage ?? 0)]: 100 }, task_completed: true, stars: 3, max_stars: 3 }
}
/** 桩：能力向量（前两个维度给满分，保证至少有一条 5C 能解锁；其余 55 分留缺口） */
function abilityVector(m: any): Record<string, number> {
  const out: Record<string, number> = {}
  const dims: any[] = m?.ability_dims ?? []
  dims.forEach((d: any, i: number) => { out[d.id] = i < 2 ? 100 : 55 })
  return out
}

/** 桩：已通关任务（取有知识点映射的前 3 个，保证图谱里既有已掌握也有学习中） */
function completedTaskIds(m: any): string[] {
  const map: any = m?.knowledge?.task_node_map ?? {}
  const ids = Object.keys(map)
  const fallback = Object.keys(m?.stages ?? {})
  return (ids.length ? ids : fallback).slice(0, 3)
}

/** 桩：课程进度 + 能力向量（形状与后端 /submit/{course}/progress 一致） */
export async function getProgress(_courseId?: string): Promise<any> {
  const m: any = LAST.manifest || manifest
  const abilities = abilityVector(m)
  const completed = completedTaskIds(m)
  return {
    course_id: m?.course?.id,
    completed_tasks: completed,
    abilities: (m?.ability_dims ?? []).map((d: any) => ({
      id: d.id, name: d.name, desc: d.desc || '', score: abilities[d.id] ?? 0,
    })),
    ability_raw: abilities,
    reward_score: completed.length * 120,
    stars: completed.length * 3,
  }
}

/** 桩：5C（课赛证研岗）匹配结果（形状与后端 /submit/{course}/outcomes 一致） */
export async function getOutcomes(_courseId?: string): Promise<any> {
  const m: any = LAST.manifest || manifest
  const abilities = abilityVector(m)
  const items = (m?.outcomes ?? []).map((o: any) => {
    const detail = Object.keys(o.requirements ?? {}).map((dim: string) => {
      const required = Number(o.requirements[dim]) || 0
      const actual = Number(abilities[dim] ?? 0)
      return { dim, actual, required, gap: Math.max(0, required - actual) }
    })
    const unlocked = detail.every((x: any) => x.gap === 0)
    const matchScore = detail.length
      ? Math.round(detail.reduce((a: number, x: any) => a + Math.min(100, (x.actual / Math.max(1, x.required)) * 100), 0) / detail.length)
      : 100
    return {
      id: o.id, category: o.category, title: o.title, desc: o.desc || '', meta: o.meta || '',
      matchScore, matchDetail: detail, unlocked,
      missing: detail.filter((x: any) => x.gap > 0),
      provenance: o.provenance ?? null,
    }
  })
  // 冒烟夹具：给第一个"未解锁"的目标挂一份【补齐清单】——形状严格对齐后端
  // app/services/learning.py:plan_for_outcome（算法正确性由 backend/tests/test_gap_plan.py 保证，
  // 这里只负责验证前端会把它渲染出来、点得动）。步骤里的任务用课程里真实存在的任务。
  const firstUnmet = items.find((x: any) => !x.unlocked)
  if (firstUnmet) {
    const taskIds = Object.keys(m?.knowledge?.task_node_map ?? {})
    const nameOf: Record<string, string> = {}
    for (const lv of m?.levels ?? []) for (const t of lv.tasks ?? []) nameOf[t.id] = t.name || t.id
    const missDims = firstUnmet.missing.map((x: any) => x.dim)
    const d0 = missDims[0] || 'd0'
    const d1 = missDims[1] || d0
    const t0 = taskIds[0] || '1.1'
    const t1 = taskIds[1] || '1.2'
    firstUnmet.plan = {
      outcome_id: firstUnmet.id,
      assume: '满分通过',
      missing_before: firstUnmet.missing,
      steps: [
        { task_id: t0, name: nameOf[t0] || t0, level: 1, level_title: '',
          gain: { [d0]: 40 }, covers: [d0], prereq_missing: [] },
        { task_id: t1, name: nameOf[t1] || t1, level: 1, level_title: '',
          gain: { [d0]: 12.5, [d1]: 20 }, covers: [d0, d1], prereq_missing: [t0] },
      ],
      projected: firstUnmet.matchDetail.reduce((a: any, x: any) => ({ ...a, [x.dim]: x.required }), {}),
      unmet_after: [],
      reachable: true,
    }
  }

  const categories: Record<string, any> = {}
  for (const cid of Object.keys(m?.categories ?? {})) {
    const list = items.filter((o: any) => o.category === cid)
    const unlockedN = list.filter((o: any) => o.unlocked).length
    categories[cid] = {
      ...m.categories[cid],
      progress: { total: list.length, unlocked: unlockedN, percent: list.length ? Math.round((unlockedN / list.length) * 100) : 0 },
    }
  }
  return { abilities, items, categories }
}
export async function getTaskState(_c?: string, taskId?: string): Promise<any> {
  return { task_id: taskId || '', completed: false, score: 0, stars: 0, answers: [] }
}
// ---- 出题台用到的写接口（冒烟桩：不落盘，返回成功结构） ----
export async function createCourse(pack: any): Promise<{ ok: boolean; course_id: string; stats: any }> {
  return { ok: true, course_id: (pack && pack.course && pack.course.id) || 'new-course', stats: {} }
}
export async function duplicateCourse(courseId: string, newId: string, _newName?: string): Promise<{ ok: boolean; course_id: string; stats: any }> {
  return { ok: true, course_id: newId || (courseId + '-copy'), stats: {} }
}

// ---- 课程排行榜（冒烟桩） ----
export async function getCourseLeaderboard(_courseId?: string, _opts?: any): Promise<any> {
  return { scope: 'class', items: [], total: 0 }
}
