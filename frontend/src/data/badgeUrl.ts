/**
 * 课程包里徽章值的轻量解析（不依赖整套 SVG 徽章图库）。
 *
 * 背景：老学科包存的是 `/assets/badges/badgeN.jpg` —— 构建前的源码路径，
 * 运行时并不存在，浏览器会当成坏图。这里把老值映射回真正打包后的资源。
 *
 * 单独成文件的原因：`badgeLibrary.ts` 会 eager 载入整个 badges/library/*.svg
 * 图库，首屏页面（如能力页）只需要解析一个旧路径，不该为它背上整套图库。
 */
const LEGACY_BADGES: Record<string, string> = {}
const legacyFiles = import.meta.glob('../assets/badges/badge*.jpg', {
  eager: true,
  query: '?url',
  import: 'default',
}) as Record<string, string>
for (const [file, src] of Object.entries(legacyFiles)) {
  const m = /badge(\d+)\.jpg$/.exec(file)
  if (m) LEGACY_BADGES[m[1]] = src
}

/** 解析旧路径 / 外链 / 站内绝对地址；`builtin:` 图库 id 由 badgeLibrary 处理 */
export function resolveBadgeUrl(value?: string | null): string {
  const v = (value ?? '').trim()
  if (!v) return ''
  const legacy = /badge(\d+)\.jpe?g$/i.exec(v)
  if (legacy && LEGACY_BADGES[legacy[1]]) return LEGACY_BADGES[legacy[1]]
  if (/^(https?:)?\/\//.test(v) || v.startsWith('/') || v.startsWith('data:')) return v
  return ''
}
