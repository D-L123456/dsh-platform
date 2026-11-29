/**
 * 学科包主题 → CSS 变量。
 *
 * 契约（见《产品构想与交接.md》§4.3）：
 *   老师只改 course.theme（primary / secondary / accent / background），界面就要跟着变，不许写死颜色。
 *
 * 现状修复：在本次改动之前，course.theme 只是数据 + 后台里的一个表单，
 *   前端从来没人读它（--meta-* 永远是 main.css 里写死的那一套），
 *   所以"换学科包/改主题"在界面上看不出任何变化。
 *
 * 这里的做法：
 *   - 把主题写到 <html> 的行内自定义属性上，覆盖 main.css / 各页面里 --meta-* 的默认值；
 *   - 同时导出 --meta-cyan-rgb / --meta-gold-rgb，让 rgba(var(--meta-cyan-rgb), .18) 这种写法也能跟随主题；
 *   - primary 用作"强调文字色"时会先做对比度校正（自动朝与底色相反的方向调整到 WCAG AA 4.5:1）。
 */

export interface CourseTheme {
  primary?: string
  secondary?: string
  accent?: string
  background?: string
  [key: string]: unknown
}

export interface Rgb { r: number; g: number; b: number }

/** 平台默认主题（main.css 里 :root 的那一套，薄荷青绿浅色） */
export const DEFAULT_THEME: Required<Pick<CourseTheme, 'primary' | 'secondary' | 'accent' | 'background'>> = {
  primary: '#0E7490',
  secondary: '#14B8A6',
  accent: '#E8A317',
  background: '#F7FBFC',
}

/** 本模块负责写入/清理的变量清单（reset 时按这个表删） */
export const MANAGED_VARS = [
  '--meta-bg',
  '--meta-cyan',
  '--meta-cyan-soft',
  '--meta-cyan-rgb',
  '--meta-blue',
  '--meta-gold',
  '--meta-gold-rgb',
  '--meta-border',
] as const

export function hexToRgb(hex?: string | null): Rgb | null {
  if (!hex) return null
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(String(hex).trim())
  if (!m) return null
  let h = m[1]
  if (h.length === 3) h = h.split('').map((c) => c + c).join('')
  return { r: parseInt(h.slice(0, 2), 16), g: parseInt(h.slice(2, 4), 16), b: parseInt(h.slice(4, 6), 16) }
}

export function rgbCsv(rgb: Rgb | null): string | null {
  return rgb ? rgb.r + ', ' + rgb.g + ', ' + rgb.b : null
}

/** rgba(...) 字符串；解析失败时退回 fallback */
export function rgba(hex: string | undefined | null, alpha: number, fallback: string): string {
  const c = hexToRgb(hex)
  return c ? 'rgba(' + c.r + ', ' + c.g + ', ' + c.b + ', ' + alpha + ')' : fallback
}

function channel(c: number): number {
  const s = c / 255
  return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4)
}

/** WCAG 相对亮度 */
export function luminance(rgb: Rgb): number {
  return 0.2126 * channel(rgb.r) + 0.7152 * channel(rgb.g) + 0.0722 * channel(rgb.b)
}

/** WCAG 对比度（1~21） */
export function contrast(a: Rgb, b: Rgb): number {
  const la = luminance(a), lb = luminance(b)
  const hi = Math.max(la, lb), lo = Math.min(la, lb)
  return (hi + 0.05) / (lo + 0.05)
}

function toHex(rgb: Rgb): string {
  const h = (n: number) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, '0')
  return '#' + h(rgb.r) + h(rgb.g) + h(rgb.b)
}

/** 朝"与底色相反"的方向线性调整，直到与底色对比度达标（默认 4.5:1）：
 *  底色偏亮 → 朝黑压暗；底色偏暗 → 朝白提亮。 */
export function ensureContrast(hex: string, bgHex: string, minRatio = 4.5): string {
  const fg = hexToRgb(hex)
  const bg = hexToRgb(bgHex) ?? hexToRgb(DEFAULT_THEME.background)!
  if (!fg) return hex
  if (contrast(fg, bg) >= minRatio) return hex
  const target = luminance(bg) > 0.5 ? 0 : 255
  let cur = { ...fg }
  for (let i = 0; i < 100; i++) {
    cur = {
      r: cur.r + (target - cur.r) * 0.05,
      g: cur.g + (target - cur.g) * 0.05,
      b: cur.b + (target - cur.b) * 0.05,
    }
    if (contrast(cur, bg) >= minRatio) break
  }
  return toHex(cur)
}

function lighten(hex: string, amount: number): string {
  const c = hexToRgb(hex)
  if (!c) return hex
  return toHex({
    r: c.r + (255 - c.r) * amount,
    g: c.g + (255 - c.g) * amount,
    b: c.b + (255 - c.b) * amount,
  })
}

function merged(theme?: CourseTheme | null): { primary: string; secondary: string; accent: string; background: string } {
  return {
    primary: (theme?.primary as string) || DEFAULT_THEME.primary,
    secondary: (theme?.secondary as string) || DEFAULT_THEME.secondary,
    accent: (theme?.accent as string) || DEFAULT_THEME.accent,
    background: (theme?.background as string) || DEFAULT_THEME.background,
  }
}

/** 把学科包主题写到 <html> 上；不传/字段缺失时按默认值补齐 */
export function applyCourseTheme(theme?: CourseTheme | null): void {
  if (typeof document === 'undefined') return
  const t = merged(theme)
  const accentText = ensureContrast(t.primary, t.background)
  const root = document.documentElement.style
  root.setProperty('--meta-bg', t.background)
  root.setProperty('--meta-cyan', accentText)
  root.setProperty('--meta-cyan-soft', lighten(accentText, 0.35))
  root.setProperty('--meta-cyan-rgb', rgbCsv(hexToRgb(t.primary)) ?? '0, 229, 255')
  root.setProperty('--meta-blue', t.secondary)
  root.setProperty('--meta-gold', t.accent)
  root.setProperty('--meta-gold-rgb', rgbCsv(hexToRgb(t.accent)) ?? '245, 158, 11')
  root.setProperty('--meta-border', rgba(t.primary, 0.4, 'rgba(0, 229, 255, 0.4)'))
}

/** 还原成 main.css 的默认值 */
export function resetCourseTheme(): void {
  if (typeof document === 'undefined') return
  for (const v of MANAGED_VARS) document.documentElement.style.removeProperty(v)
}
