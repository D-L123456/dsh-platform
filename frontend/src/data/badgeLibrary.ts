/**
 * 内置徽章图库。
 *
 * 以前关卡徽章只有一个裸 URL 输入框：
 *   - 老师得自己找图、自己传图床，绝大多数人直接留空；
 *   - 而且填了也不显示 —— 学生端 StairProgress 里是写死的 5 张 jpg。
 *
 * 现在资源随应用一起打包，老师从图库里点选即可。
 *
 * 图形来自 Bootstrap Icons（MIT 许可，https://icons.getbootstrap.com），
 * 只做了取色重绘与统一底盘合成，未修改图形本身。
 *
 * 存进学科包的值是 **stable id**（`builtin:gold-star`）而不是打包后的文件路径 ——
 * 后者带 hash，换一次构建就失效，学科包会指向 404。
 */
import { resolveBadgeUrl } from './badgeUrl'

export interface LibraryBadge {
  /** 存进学科包的值 */
  id: string
  /** 中文名，用于搜索与无障碍标签 */
  name: string
  /** 色系分组 */
  palette: string
  /** 图形分组 */
  shape: string
  /** 实际图片地址 */
  src: string
}

const PALETTE_NAMES: Record<string, string> = {
  gold: '黄金',
  emerald: '翡翠',
  azure: '蔚蓝',
  violet: '紫晶',
  rose: '赤霞',
  slate: '玄铁',
}

const SHAPE_NAMES: Record<string, string> = {
  trophy: '奖杯',
  award: '奖章',
  star: '星章',
  diamond: '钻石',
  shield: '盾章',
  patch: '认证标',
  cap: '学士帽',
  bookmark: '星标',
  lightning: '闪电',
  rocket: '火箭',
  compass: '罗盘',
  key: '钥匙',
}

// 打包时把目录下所有 svg 变成 { '相对路径': '最终 URL' }
const files = import.meta.glob('../assets/badges/library/*.svg', {
  eager: true,
  query: '?url',
  import: 'default',
}) as Record<string, string>

function buildLibrary(): LibraryBadge[] {
  const list: LibraryBadge[] = []
  for (const [file, src] of Object.entries(files)) {
    const m = /badge-([a-z]+)-([a-z]+)\.svg$/.exec(file)
    if (!m) continue
    const [, palette, shape] = m
    const paletteName = PALETTE_NAMES[palette] ?? palette
    const shapeName = SHAPE_NAMES[shape] ?? shape
    list.push({
      id: `builtin:${palette}-${shape}`,
      name: paletteName + shapeName,
      palette: paletteName,
      shape: shapeName,
      src,
    })
  }
  // 固定顺序：先按色系、再按图形，避免每次构建顺序漂移
  const paletteOrder = Object.keys(PALETTE_NAMES)
  const shapeOrder = Object.keys(SHAPE_NAMES)
  list.sort((a, b) => {
    const pa = paletteOrder.findIndex((p) => PALETTE_NAMES[p] === a.palette)
    const pb = paletteOrder.findIndex((p) => PALETTE_NAMES[p] === b.palette)
    if (pa !== pb) return pa - pb
    const sa = shapeOrder.findIndex((s) => SHAPE_NAMES[s] === a.shape)
    const sb = shapeOrder.findIndex((s) => SHAPE_NAMES[s] === b.shape)
    return sa - sb
  })
  return list
}

export const BADGE_LIBRARY: LibraryBadge[] = buildLibrary()

/** 色系筛选项 */
export const BADGE_PALETTES: string[] = Array.from(new Set(BADGE_LIBRARY.map((b) => b.palette)))

const BY_ID = new Map(BADGE_LIBRARY.map((b) => [b.id, b.src]))

/**
 * 把学科包里的徽章值解析成可用的图片地址。
 * 支持 `builtin:<id>`、http(s) 链接、站内绝对路径，其它一律返回空串。
 * 旧路径 / 普通地址的解析放在 badgeUrl.ts，首屏页面可只引那个轻量模块。
 */
export function getBadgeUrl(value?: string | null): string {
  const v = (value ?? '').trim()
  if (!v) return ''
  if (v.startsWith('builtin:')) return BY_ID.get(v) ?? ''
  return resolveBadgeUrl(v)
}

/** 值是否来自内置图库 */
export function isLibraryBadge(value?: string | null): boolean {
  return (value ?? '').startsWith('builtin:') && BY_ID.has((value ?? '').trim())
}
