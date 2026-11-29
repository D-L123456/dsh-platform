import api from './http'

/** 知识库规模：教材切块 / 能力点 / 章节各多少，向量建了多少 */
export interface KbStats {
  ok: boolean
  course_id: string
  textbook_chunks: number
  ability_nodes: number
  chapters: number
  vectors: number
  ready: boolean
  error?: string
}

export interface KbHit {
  no: number
  id: string
  /** textbook 教材正文 / ability 能力图谱 / section 章节 */
  kind: 'textbook' | 'ability' | 'section' | string
  title: string
  chapter?: string
  section?: string
  page?: number
  score: number
  text: string
}

export async function getKbStats(courseId: string): Promise<KbStats> {
  const { data } = await api.get(`/kb/${encodeURIComponent(courseId)}/stats`)
  return data
}

/** 调试 / 预览用：看某个问题会检索到哪些片段（正式回答由 /ai/chat 内部调用） */
export async function searchKb(
  courseId: string,
  q: string,
  k = 6
): Promise<{ ok: boolean; query: string; hits: KbHit[] }> {
  const { data } = await api.get(`/kb/${encodeURIComponent(courseId)}/search`, {
    params: { q, k },
  })
  return data
}
