/**
 * 肉鸽小游戏数据层。
 *
 * 口径（已定稿）：纯练习不入账。
 * - 能力值只从 /submit/{cid}/abilities 读取，永不回写；
 * - 题目取学生可见的 manifest.stages，判分走 practice/eval（只判分、不写 stage_submissions）；
 * - 游戏进度、遗物、图鉴全部只存 localStorage。
 */
import api from './http'
import { evalPractice } from './practice'

export interface RogueAbility {
  id: string
  name: string
  desc: string
  score: number
}

export interface RogueItem {
  id: string
  type: 'choice' | 'judge' | 'multi_choice'
  title: string
  payload: Record<string, any>
  task_id: string
  stage: number
  tags: string[]
}

/** 能力向量（能力图谱的唯一只读出口） */
export async function getAbilities(courseId: string): Promise<RogueAbility[]> {
  const { data } = await api.get(`/submit/${encodeURIComponent(courseId)}/abilities`)
  return (data?.dims ?? []).map((d: any) => ({
    id: String(d.id),
    name: String(d.name || d.id),
    desc: String(d.desc || ''),
    score: Math.max(0, Math.min(100, Number(d.score) || 0)),
  }))
}

/** 只用可快速自动判分的题型，避免 code_run / short_answer 拖慢战斗节奏 */
const LIGHT_TYPES = new Set(['choice', 'judge', 'multi_choice'])

/** 从学生可见清单构建题池：草稿、已删除、变式题都不进游戏 */
export function buildQuestionPool(manifest: any): RogueItem[] {
  const out: RogueItem[] = []
  const seen = new Set<string>()
  for (const [taskId, stages] of Object.entries(manifest?.stages ?? {}) as [string, any[]][]) {
    for (const st of stages ?? []) {
      for (const it of st?.items ?? []) {
        if (!it || !LIGHT_TYPES.has(it.type) || it.draft || it.deleted) continue
        if ((it.tags ?? []).includes('variant')) continue
        const payload = it.payload ?? {}
        if (it.type !== 'judge' && !Array.isArray(payload.options)) continue
        if (seen.has(String(it.id))) continue
        seen.add(String(it.id))
        out.push({
          id: String(it.id),
          type: it.type,
          title: String(it.title || ''),
          payload,
          task_id: taskId,
          stage: Number(st.stage) || 0,
          tags: it.tags ?? [],
        })
      }
    }
  }
  return out
}

/** 练习判分：只判分、不入账 */
export async function judgeAnswer(
  courseId: string,
  q: RogueItem,
  answer: any
): Promise<{ correct: boolean; feedback: string }> {
  const r = await evalPractice(courseId, {
    task_id: q.task_id,
    stage: q.stage,
    item_id: q.id,
    answer,
  })
  return { correct: !!r?.correct, feedback: String(r?.feedback || '') }
}
