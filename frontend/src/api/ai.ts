import { clearAuth } from '@/utils/auth'

export interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

/**
 * 一条检索引用：AI 这次回答参考了教材哪一页 / 哪个知识点。
 * 后端在 SSE 的第一帧里下发，和正文分开，前端才能做成可点击的角标。
 */
export interface AiSource {
  no: number
  /** textbook 教材正文 / ability 能力图谱 / section 章节 */
  kind: 'textbook' | 'ability' | 'section' | string
  title: string
  chapter?: string
  section?: string
  page?: number
  score?: number
}

export interface ChatOptions {
  /** 当前学科包 id：带上它，后端才会按这门课构建提示词（不带则退回旧的数据库口径） */
  courseId?: string
  /** 当前任务 id：后端据此取这门课的知识点 */
  taskId?: string
  /** 客户端已知的当前任务/题目上下文（学科包下发的题目原文等） */
  context?: string
  /** 知识库引用：后端检索到片段后回传，用于在回答下方显示"参考" */
  onSources?: (sources: AiSource[]) => void
  /**
   * 模型不可用：后端不再把"抱歉…"当正文下发，而是发一条 degraded 事件。
   * 前端要把它渲染成降级态（可重试），而不是一段像回答的文字。
   */
  onDegraded?: (reason: string) => void
}

export async function* streamChatMessage(
  messages: ChatMessage[],
  userId: number = 1,
  opts: ChatOptions = {}
): AsyncGenerator<string, void, unknown> {
  const token = localStorage.getItem('token')
  const response = await fetch('/api/v1/ai/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      messages,
      user_id: userId,
      course_id: opts.courseId || undefined,
      task_id: opts.taskId || undefined,
      context: opts.context || undefined,
    })
  })

  if (!response.ok || !response.body) {
    if (response.status === 401) {
      clearAuth()
      if (window.location.pathname !== '/') {
        localStorage.setItem('auth_expired', '1')
        window.location.href = '/'
      }
      throw new Error('登录已过期，请重新登录')
    }
    if (response.status === 403) {
      throw new Error('无权访问 AI 服务，请检查登录状态')
    }
    if (response.status === 0 || !response.body) {
      throw new Error('后端服务未启动，请先运行后端服务（端口8000）')
    }
    throw new Error(`请求失败 (${response.status})`)
  }

  const reader = response.body.getReader()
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
      const data = line.slice(5).trim()
      if (data === '[DONE]') return
      try {
        const parsed = JSON.parse(data)
        if (Array.isArray(parsed.sources)) opts.onSources?.(parsed.sources as AiSource[])
        if (parsed.degraded) opts.onDegraded?.(String(parsed.degraded_reason || '模型服务暂不可用'))
        if (parsed.content) yield parsed.content
      } catch {
        // skip
      }
    }
  }
}
