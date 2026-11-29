import { marked } from 'marked'

marked.setOptions({
  breaks: true,
  gfm: true,
})

export function normalizeMarkdown(md: string): string {
  if (!md) return ''
  const segments = splitCodeBlocks(md)
  const result: string[] = []
  for (const seg of segments) {
    if (seg.type === 'code') {
      result.push(seg.raw)
    } else {
      result.push(normalizeText(seg.raw))
    }
  }
  return result.join('')
}

interface Segment {
  type: 'text' | 'code'
  raw: string
}

function splitCodeBlocks(md: string): Segment[] {
  const segments: Segment[] = []
  const fenceRegex = /(```[\s\S]*?```)/g
  let lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = fenceRegex.exec(md)) !== null) {
    if (match.index > lastIndex) {
      segments.push({ type: 'text', raw: md.slice(lastIndex, match.index) })
    }
    segments.push({ type: 'code', raw: match[0] })
    lastIndex = match.index + match[0].length
  }
  if (lastIndex < md.length) {
    segments.push({ type: 'text', raw: md.slice(lastIndex) })
  }
  if (segments.length === 0) {
    segments.push({ type: 'text', raw: md })
  }
  return segments
}

function normalizeText(text: string): string {
  let s = text
  s = s.replace(/^(#{1,6})([^ \n#])/gm, '$1 $2')
  s = s.replace(/^(markdown|text|md)\s*(#{1,6})/gim, '$2')
  s = s.replace(/\n---\n/g, '\n\n---\n\n')
  s = s.replace(/\n{3,}/g, '\n\n')
  return s
}

function unwrapCodeBlock(md: string): string {
  const trimmed = md.trim()
  const fenceMatch = trimmed.match(/^```(?:markdown|md|text)?\s*\n([\s\S]*?)\n?```\s*$/)
  if (fenceMatch) {
    return fenceMatch[1]
  }
  return md
}

export function renderMarkdown(md: string): string {
  if (!md) return ''
  const unwrapped = unwrapCodeBlock(md)
  const normalized = normalizeMarkdown(unwrapped)
  return marked(normalized + '\n\n') as string
}

const NAV_ACTION_REGEX = /(\{\{\s*"action"\s*:\s*"nav"[\s\S]*?\}\}|\{\s*"action"\s*:\s*"nav"[\s\S]*?\})/g

export function renderAiResponse(text: string): string {
  if (!text) return ''
  const parts = text.split(NAV_ACTION_REGEX)
  return parts
    .map((part, index) => {
      if (index % 2 === 0) {
        return renderMarkdown(part)
      }
      let jsonStr = part.trim()
      if (jsonStr.startsWith('{{') && jsonStr.endsWith('}}')) {
        jsonStr = jsonStr.slice(2, -2).trim()
      }
      try {
        const data = JSON.parse(jsonStr)
        if (data.action === 'nav' && data.url) {
          const label = data.label || '前往'
          return `<a href="${data.url}" class="ai-nav-btn" data-url="${data.url}">${label}</a>`
        }
      } catch {
        return renderMarkdown(part)
      }
      return renderMarkdown(part)
    })
    .join('')
}