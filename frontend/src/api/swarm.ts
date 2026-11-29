/** 5C 专家团（蜂群协作）前端接口层。
 *
 * 三条动作各自一条 SSE 流：入场 / 追问 / 生成报告。
 * 用 fetch + ReadableStream 而不是 EventSource —— 需要 POST 和 Authorization。
 */
import { getToken } from '@/utils/auth'

const BASE = '/api/v1/swarm'

export interface SwarmSeat {
  key: 'host' | 'scout' | 'analyst' | 'examiner' | 'judge' | string
  name: string
  role_label: string
  glyph: string
  duty: string
  opening: string
}

export interface SwarmTeam {
  category: string
  label: string
  title: string
  subtitle: string
  glyph: string
  color: string
  enabled: boolean
  focus: string
  target_hint: string
  interview: { label: string; question_label: string; rounds: number; dimensions: string[] }
  rubric: { key: string; label: string; max: number }[]
  seats: SwarmSeat[]
}

export interface SwarmEvent {
  seq?: number
  type: string
  agent?: string
  to?: string
  text?: string
  ts?: string
  payload?: Record<string, any>
}

export interface SwarmBriefing {
  online: boolean
  sources: { title: string; url: string; snippet: string; source: string }[]
  findings: { claim: string; source_nos: number[]; urls: string[]; origin: string; confidence: string }[]
  summary: string
  degraded: boolean
  reason?: string
}

export interface SwarmReport {
  sid: string
  score: number
  rubric: { key: string; label: string; max: number; score: number; reason: string; evidence: string; estimated?: boolean }[]
  content: string
  strengths: string[]
  gaps: string[]
  actions: string[]
  evidence: { kind: string; text: string; url?: string; items?: InterviewRecord[] }[]
  confidence: string
  degraded: boolean
  disclaimer: string
  mode?: 'chat' | 'interview'
  transcript?: InterviewRecord[]
}

export interface InterviewQuestion {
  dimension: string
  question: string
  rationale: string
}

export interface InterviewRecord extends InterviewQuestion {
  index: number
  answer: string
  score: number
  comment: string
  better: string
  hits: string[]
  miss: string[]
  confidence: string
  degraded: boolean
}

export interface InterviewState {
  state: 'idle' | 'asking' | 'finished'
  index: number
  questions: InterviewQuestion[]
  transcript: InterviewRecord[]
  target?: string
  label?: string
  question_label?: string
}

export interface SwarmSessionInfo {
  sid: string
  course_id: string
  category: string
  status: string
  briefing: SwarmBriefing
  student_snapshot: Record<string, any>
  meta: Record<string, any>
  mode: 'chat' | 'interview'
  target: string
  interview: InterviewState
  created_at: string
}

export interface SwarmSessionDetail {
  session: SwarmSessionInfo
  events: SwarmEvent[]
  report: SwarmReport | null
  team: SwarmTeam | null
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken()
  const resp = await fetch(BASE + path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init.headers || {}),
    },
  })
  if (!resp.ok) {
    if (resp.status === 401) window.dispatchEvent(new CustomEvent('dsh:auth-expired'))
    let msg = `请求失败 (${resp.status})`
    try {
      const data = await resp.json()
      if (data?.detail) msg = String(data.detail)
    } catch { /* 忽略非 JSON 错误体 */ }
    throw new Error(msg)
  }
  return resp.json() as Promise<T>
}

export function getSwarmTeams() {
  return request<{ teams: SwarmTeam[]; enabled: string[]; note: string }>('/teams')
}

export function createSwarmSession(
  courseId: string,
  category: string,
  opts: { target?: string; mode?: 'chat' | 'interview' } = {},
) {
  return request<{ ok: boolean; sid: string; session: Record<string, any> }>('/sessions', {
    method: 'POST',
    body: JSON.stringify({
      course_id: courseId,
      category,
      target: opts.target || '',
      mode: opts.mode || 'chat',
    }),
  })
}

export function getSwarmTargets(courseId: string, category: string) {
  return request<{ targets: string[]; course_name: string; target_hint: string }>(
    `/targets?course_id=${encodeURIComponent(courseId)}&category=${encodeURIComponent(category)}`,
  )
}

export function getSwarmSession(sid: string) {
  return request<SwarmSessionDetail>(`/sessions/${encodeURIComponent(sid)}`)
}

export function listSwarmSessions(courseId: string) {
  return request<{ sessions: SwarmSessionInfo[] }>(
    `/sessions?course_id=${encodeURIComponent(courseId)}&limit=20`,
  )
}

async function stream(
  path: string,
  body: Record<string, unknown>,
  onEvent: (ev: SwarmEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken()
  const resp = await fetch(BASE + path, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify(body),
    signal,
  })
  if (!resp.ok || !resp.body) {
    if (resp.status === 401) window.dispatchEvent(new CustomEvent('dsh:auth-expired'))
    let msg = `请求失败 (${resp.status})`
    try {
      const data = await resp.json()
      if (data?.detail) msg = String(data.detail)
    } catch { /* 忽略 */ }
    throw new Error(msg)
  }
  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split('\n')
    buffer = lines.pop() || ''
    for (const line of lines) {
      if (!line.startsWith('data:')) continue
      const raw = line.slice(5).trim()
      if (!raw || raw === '[DONE]') continue
      try {
        onEvent(JSON.parse(raw) as SwarmEvent)
      } catch { /* 跳过坏帧 */ }
    }
  }
}

export const streamBoot = (sid: string, onEvent: (ev: SwarmEvent) => void, signal?: AbortSignal) =>
  stream(`/sessions/${encodeURIComponent(sid)}/boot`, {}, onEvent, signal)

export const streamMessage = (sid: string, content: string, onEvent: (ev: SwarmEvent) => void, signal?: AbortSignal) =>
  stream(`/sessions/${encodeURIComponent(sid)}/message`, { content }, onEvent, signal)

export const streamReport = (sid: string, onEvent: (ev: SwarmEvent) => void, signal?: AbortSignal) =>
  stream(`/sessions/${encodeURIComponent(sid)}/report`, {}, onEvent, signal)

export const streamInterviewStart = (sid: string, onEvent: (ev: SwarmEvent) => void, signal?: AbortSignal) =>
  stream(`/sessions/${encodeURIComponent(sid)}/interview/start`, {}, onEvent, signal)

export const streamInterviewAnswer = (sid: string, content: string, onEvent: (ev: SwarmEvent) => void, signal?: AbortSignal) =>
  stream(`/sessions/${encodeURIComponent(sid)}/interview/answer`, { content }, onEvent, signal)
