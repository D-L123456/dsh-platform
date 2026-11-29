/**
 * 渲染器共享工具：作答空值判定、verdict 展示、代码编辑器的 Tab 缩进。
 */
import type { Verdict } from '@/api/course'

// --------------------------------------------------------------------------
// 作答空值判定（用于「未作答」时禁用提交）
// --------------------------------------------------------------------------

/**
 * 判断某个题型的作答是否为空。
 * - choice: 未选是 -1
 * - multi_choice / fill_blank / order 等：空数组 / 全空元素
 * - judge: false 是合法作答，不算空
 */
export function isAnswerEmpty(value: any): boolean {
  if (value === null || value === undefined) return true
  if (typeof value === 'string') return value.trim() === ''
  if (typeof value === 'number') return value < 0
  if (typeof value === 'boolean') return false
  if (Array.isArray(value)) return value.length === 0 || value.every(isAnswerEmpty)
  if (typeof value === 'object') {
    const keys = Object.keys(value)
    if (!keys.length) return true
    return keys.every((k) => isAnswerEmpty((value as Record<string, any>)[k]))
  }
  return false
}

// --------------------------------------------------------------------------
// verdict 展示
// --------------------------------------------------------------------------

export type VerdictState = 'none' | 'ok' | 'partial' | 'bad'

/** 正确 / 部分正确 / 错误 */
export function verdictState(verdict?: Verdict | null): VerdictState {
  if (!verdict) return 'none'
  if (verdict.correct) return 'ok'
  return (verdict.score ?? 0) > 0 ? 'partial' : 'bad'
}

/** 统一的判题结果标题：图标 + 反馈文案 + 得分 */
export function verdictHead(verdict?: Verdict | null): string {
  const st = verdictState(verdict)
  if (st === 'none') return ''
  const icon = st === 'ok' ? '✅' : st === 'partial' ? '⚠️' : '❌'
  const text = verdict?.feedback || (st === 'ok' ? '回答正确' : '回答错误')
  const score = typeof verdict?.score === 'number' ? `（${verdict.score} 分）` : ''
  return `${icon} ${text}${score}`
}

const MAX_LEN = 80

function short(v: any): string {
  const s = String(v)
  return s.length > MAX_LEN ? `${s.slice(0, MAX_LEN - 1)}…` : s
}

/**
 * 从 `verdict.detail` 里提取值得展示的关键信息。
 * 各题型 detail 结构不同，这里做统一收敛；`exclude` 可屏蔽由组件自己渲染的字段。
 */
export function verdictLines(
  verdict?: Verdict | null,
  opts: { exclude?: string[] } = {}
): string[] {
  const detail = verdict?.detail
  if (!detail || typeof detail !== 'object') return []
  const skip = new Set(opts.exclude ?? [])
  const out: string[] = []

  const push = (key: string, label: string, v: any) => {
    if (skip.has(key)) return
    if (v === undefined || v === null || v === '') return
    if (Array.isArray(v)) {
      if (!v.length) return
      // 只展示标量数组，避免把 cases/points 这类对象数组塞进一行文本
      if (v.some((x) => x !== null && typeof x === 'object')) return
      out.push(`${label}：${v.map(short).join('、')}`)
      return
    }
    if (typeof v === 'object') return
    out.push(`${label}：${short(v)}`)
  }

  push('missing_keywords', '缺少关键字', detail.missing_keywords)
  push('extra_keywords', '多余关键字', detail.extra_keywords)
  push('missing', '缺少', detail.missing)
  push('expected_columns', '期望列', detail.expected_columns)
  push('got_columns', '实际列', detail.got_columns)
  push('expected_rows', '期望行数', detail.expected_rows)
  push('got_rows', '实际行数', detail.got_rows)
  push('row_count', '返回行数', detail.row_count)
  push('hit', '命中关键词', detail.hit)
  push('miss', '未命中', detail.miss)
  push('error', '错误', detail.error)

  return out
}

/** verdict 里被明确标为「正确/错误」的子项（fill_blank 的 hits、code_run 的 cases 等） */
export function verdictBooleanHits(verdict?: Verdict | null, key = 'hits'): boolean[] | null {
  const v = verdict?.detail?.[key]
  if (!Array.isArray(v)) return null
  return v.map((x) => Boolean(x))
}

// --------------------------------------------------------------------------
// 代码编辑器的 Tab 缩进
// --------------------------------------------------------------------------

/** Tab 键：无选区插入两个空格；有选区给每一行加缩进 */
export function applyIndent(
  el: HTMLTextAreaElement,
  indent = '  '
): { value: string; caret: number } | null {
  const start = el.selectionStart ?? 0
  const end = el.selectionEnd ?? 0
  const value = el.value
  if (start === end) {
    return {
      value: value.slice(0, start) + indent + value.slice(end),
      caret: start + indent.length,
    }
  }
  const lineStart = value.lastIndexOf('\n', Math.max(0, start - 1)) + 1
  const block = value.slice(lineStart, end)
  const shifted = block
    .split('\n')
    .map((l) => indent + l)
    .join('\n')
  return {
    value: value.slice(0, lineStart) + shifted + value.slice(end),
    caret: lineStart + shifted.length,
  }
}
