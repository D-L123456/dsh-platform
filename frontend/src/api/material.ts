/**
 * 教材接口封装。
 *
 * 页图必须用 axios 取 blob 再转 URL —— 接口要鉴权，
 * `<img src>` 带不了 Authorization 头，直接放 URL 会 401。
 */
import api from './http'

export interface MaterialMeta {
  filename?: string
  pages?: number
  has_text?: boolean
  /** pdf=有页图可翻；text=Word/Markdown，阅读器走文字模式 */
  kind?: 'pdf' | 'text'
  chunks?: number
  embedded?: number
  chapters?: number
  note?: string
  source?: string
  bytes?: number
}

export async function getMaterialMeta(courseId: string): Promise<MaterialMeta> {
  const { data } = await api.get(`/material/${encodeURIComponent(courseId)}/meta`)
  return data
}

export async function getMaterialChapters(courseId: string): Promise<any> {
  const { data } = await api.get(`/material/${encodeURIComponent(courseId)}/chapters`)
  return data
}

/** 取某一页的图片（blob URL）。调用方负责 revokeObjectURL。 */
export async function fetchPageBlobUrl(courseId: string, page: number, dpi = 100): Promise<string> {
  const res = await api.get(`/material/${encodeURIComponent(courseId)}/page/${page}`, {
    params: { dpi, fmt: 'jpeg' },
    responseType: 'blob',
    timeout: 60000,
  })
  return URL.createObjectURL(new Blob([res.data], { type: 'image/jpeg' }))
}

/** Word / Markdown 教材的正文（按章节），阅读器文本模式用 */
export interface MaterialSection {
  title: string
  chapter?: string
  content: string
}

export async function getMaterialText(
  courseId: string,
): Promise<{ kind: string; sections: MaterialSection[]; truncated: boolean }> {
  const { data } = await api.get(`/material/${encodeURIComponent(courseId)}/text`, { timeout: 60000 })
  return data
}

/** 从资源 URL 里取出页码：`.../file#page=42` */
export function pageFromUrl(url?: string): number | null {
  if (!url) return null
  const m = /[#&]page=(\d+)/.exec(url)
  return m ? Number(m[1]) : null
}

// --------------------------------------------------------------------------
// OCR（扫描版教材）
//
// 整本要 25~30 分钟，所以是「起作业 → 轮询进度」，不要写成一次请求等结果。
// --------------------------------------------------------------------------
export interface OcrState {
  status: 'idle' | 'running' | 'done' | 'error' | 'cancelled' | 'interrupted'
  total: number
  done: number
  failed: number
  percent: number
  msg: string
  chapters?: number
  chunks?: number
  embedded?: number
  pages_cached?: number
  failures?: string[]
}

/** 开始 OCR。pages 形如 "1-45" 或 "1-40,60"；不传则整本。 */
export async function startOcr(courseId: string, pages?: string, dpi = 0): Promise<OcrState> {
  const params: Record<string, any> = {}
  if (pages) params.pages = pages
  if (dpi) params.dpi = dpi
  const { data } = await api.post(`/material/${encodeURIComponent(courseId)}/ocr/start`, null, {
    params,
    timeout: 30000,
  })
  return data
}

export async function getOcrStatus(courseId: string): Promise<OcrState> {
  const { data } = await api.get(`/material/${encodeURIComponent(courseId)}/ocr/status`)
  return data
}

export async function cancelOcr(courseId: string): Promise<OcrState> {
  const { data } = await api.post(`/material/${encodeURIComponent(courseId)}/ocr/cancel`)
  return data
}

/** 章节结构（OCR 后由算法 + 模型校正过） */
export async function getStructure(courseId: string): Promise<{
  ok: boolean
  chapters: Array<{ title: string; page: number; part?: string; sections: Array<{ title: string; page: number }> }>
  count: number
  sections: number
}> {
  const { data } = await api.get(`/material/${encodeURIComponent(courseId)}/structure`)
  return data
}

/** 整棵树覆盖保存（老师手动校正 OCR 的章节标题 / 页码 / 层级） */
export async function saveStructure(
  courseId: string,
  chapters: Array<{ title: string; page: number; part?: string; sections: Array<{ title: string; page: number }> }>,
  allowEmpty = false,
): Promise<{ ok: boolean; count: number; sections: number; chapters: any[] }> {
  const { data } = await api.put(`/material/${encodeURIComponent(courseId)}/structure`, {
    chapters,
    allow_empty: allowEmpty,
  })
  return data
}

/** 删除教材导入生成的知识点（按章标题；空数组 = 清掉全部导入产物） */
export async function purgeTextbookNodes(
  courseId: string,
  chapters: string[],
): Promise<{ ok: boolean; removed: number; rev: string }> {
  const { data } = await api.post(
    `/material/${encodeURIComponent(courseId)}/textbook/purge-nodes`,
    { chapters },
  )
  return data
}
