/**
 * 错题再练（变式题）
 *
 * 学生某道题做错后，从这里取一道「同考点、换了情境」的变式题再练一遍。
 * 判分走 /practice/eval：**只判分、不入账** —— 不写 stage_submissions，
 * 不动任务总分与排行榜（否则反复练同一道变式就能刷分）。
 */
import api from './http'

export interface PracticeItem {
  id: string
  type: string
  title: string
  points: number
  payload: Record<string, any>
  tags?: string[]
}

export interface PracticePick {
  ok: boolean
  kind: 'variant' | 'sibling'
  task_id: string
  stage: number
  source_item_id: string
  item: PracticeItem
  candidates: number
}

/** 取一道同类题：优先老师审过的变式，没有就退回同任务同题型的其他题 */
export async function pickPractice(courseId: string, itemId: string): Promise<PracticePick> {
  const { data } = await api.get(`/submit/${encodeURIComponent(courseId)}/practice/pick`, {
    params: { item_id: itemId },
  })
  return data
}

/** 练习判分（不写库、不计分） */
export async function evalPractice(
  courseId: string,
  body: { task_id: string; stage: number; item_id: string; answer: any }
): Promise<any> {
  const { data } = await api.post(
    `/submit/${encodeURIComponent(courseId)}/practice/eval`,
    body,
    { timeout: 120000 }   // short_answer 走 LLM 批改，别用默认 30s
  )
  return data
}
