from pathlib import Path

p = Path('D:/DSH/frontend/src/components/graph/ForceGraph.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) Sim 增加预计算的两行文字 ----------
old = """  /** 中心节点：钉死在画布中心，拖完自动回位 */
  pinned?: boolean
}"""
new = """  /** 中心节点：钉死在画布中心，拖完自动回位 */
  pinned?: boolean
  /** 圆内文字：中文名 6~8 字很常见，折成两行比截断成"函数的基本性…"好读 */
  lines: string[]
}"""
if old in s:
    s = s.replace(old, new)
    done.append('type')

# ---------- 2) 文字折行 ----------
old = """/** 长名字截断：圆里放不下整句 */
function shortName(name: string, r: number): string {
  const s = (name || '').trim()
  const max = Math.max(3, Math.floor(r / 5.2) * 2)
  return s.length <= max ? s : s.slice(0, max - 1) + '…'
}"""
new = """/** 圆内文字：能一行放下一行，放不下折两行，两行还放不下才截断。
 *
 *  按圆直径算每行容量（一个汉字≈1 个字号宽），别用固定的字符数 ——
 *  r=26 和 r=15 能放的字数差一倍，写死会把大节点的字挤出圆外。
 */
function splitName(name: string, r: number, fontSize: number): string[] {
  const s = (name || '').trim()
  if (!s) return ['']
  // 圆内可用宽度约为直径的 0.86
  const per = Math.max(2, Math.floor((r * 2 * 0.86) / fontSize))
  if (s.length <= per) return [s]
  if (s.length <= per * 2) {
    const mid = Math.ceil(s.length / 2)
    return [s.slice(0, mid), s.slice(mid)]
  }
  return [s.slice(0, per - 1) + '…']
}"""
if old in s:
    s = s.replace(old, new)
    done.append('split')

# ---------- 3) reseed 时算好 lines ----------
old = """    return {
      ...n,
      x: W.value / 2 + Math.cos(ang) * rad * (0.6 + Math.random() * 0.5),
      y: H.value / 2 + Math.sin(ang) * rad * (0.6 + Math.random() * 0.5),
      vx: 0,
      vy: 0,
      r: radiusOf(n),
      fx: null,
      fy: null,
    }"""
new = """    const rr = radiusOf(n)
    return {
      ...n,
      x: W.value / 2 + Math.cos(ang) * rad * (0.6 + Math.random() * 0.5),
      y: H.value / 2 + Math.sin(ang) * rad * (0.6 + Math.random() * 0.5),
      vx: 0,
      vy: 0,
      r: rr,
      fx: null,
      fy: null,
      lines: splitName(n.name, rr, rr >= 24 ? 11 : 9.5),
    }"""
if old in s:
    s = s.replace(old, new)
    done.append('lines')

# ---------- 4) 模板：tspan 两行 ----------
old = """            <text class="fg-label" text-anchor="middle" :dy="n.r * 0.34" :style="{ fontSize: (n.r >= 24 ? 11 : 9.5) + 'px' }">
              {{ shortName(n.name, n.r) }}
            </text>"""
new = """            <text class="fg-label" text-anchor="middle" :style="{ fontSize: (n.r >= 24 ? 11 : 9.5) + 'px' }">
              <tspan
                v-for="(ln, li) in n.lines" :key="li" :x="0"
                :dy="n.lines.length > 1 ? (li === 0 ? -1 : 12) : 4"
              >{{ ln }}</tspan>
            </text>"""
if old in s:
    s = s.replace(old, new)
    done.append('tspan')

# ---------- 5) 参数：铺开得更满 ----------
s = s.replace('const CENTER_PULL = 0.004', 'const CENTER_PULL = 0.0022')
s = s.replace('const rest = (a.r + b.r) * 2.2 + 86 + (e.kind === \'related\' ? 70 : 0)',
              "const rest = (a.r + b.r) * 2.6 + 106 + (e.kind === 'related' ? 80 : 0)")

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
