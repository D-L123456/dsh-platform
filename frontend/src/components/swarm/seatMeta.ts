/** 5C 专家团席位与消息类型的视觉常量。
 *
 * 设置页的席位预览条、入场页的点亮动画、右栏的协作拓扑共用同一份颜色/字形，
 * 保证「选团 → 入场 → 交流 → 报告」整条链路是同一套视觉语言。
 */
export const SEAT_KEYS = ['host', 'scout', 'analyst', 'examiner', 'judge'] as const

export interface SeatMeta {
  color: string
  soft: string
  glyph: string
  label: string
}

export const SEAT_META: Record<string, SeatMeta> = {
  host: { color: '#0c8599', soft: '#e6f4f6', glyph: '主', label: '主理' },
  scout: { color: '#185fa5', soft: '#e8f0fb', glyph: '探', label: '情报' },
  analyst: { color: '#0f6e56', soft: '#e1f5ee', glyph: '析', label: '学情' },
  examiner: { color: '#993c1d', soft: '#faece7', glyph: '考', label: '考核' },
  judge: { color: '#854f0b', soft: '#faeeda', glyph: '评', label: '评审' },
  user: { color: '#475569', soft: '#eef1f5', glyph: '你', label: '你' },
  web: { color: '#7f77dd', soft: '#eeebfb', glyph: '网', label: '外网' },
}

/** 消息飞点颜色＝事件类型，三处视图共用 */
export const EVENT_COLOR: Record<string, string> = {
  delegate: '#7c5cc4',
  handoff: '#7f77dd',
  opinion: '#0f766e',
  thought: '#0f766e',
  debate: '#ba7517',
  tool: '#378add',
  stage: '#94a3b8',
  merge: '#0c8599',
  message: '#0c8599',
  report: '#854f0b',
  interview_question: '#993c1d',
  interview_score: '#993c1d',
  interview_done: '#854f0b',
  error: '#c2413a',
}
