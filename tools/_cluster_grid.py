from pathlib import Path

p = Path('D:/DSH/frontend/src/components/graph/ClusterGraph.vue')
s = p.read_text(encoding='utf-8')
done = []

start = s.index('/** 计算布局：章在椭圆轨道，节围着自己那一章成环 */')
end = s.index('const byId = computed(')

NEW = '''/** 计算布局：网格分格 —— 每个章占一格，节在格内环绕。
 *
 *  之前用"椭圆轨道 + 簇环"的思路，簇一多就互相压：椭圆半径写死，
 *  子节点环半径又只按兄弟数算，两个簇的环直接重叠（截图里三四个圆叠在一起）。
 *  改成先给每章分一块矩形领地，簇内再用领地短边算环绕半径，
 *  几何上就不可能出现跨簇重叠。
 */
const placed = computed<Placed[]>(() => {
  const chapters = props.nodes.filter((n) => n.level <= 1)
  const points = props.nodes.filter((n) => n.level > 1)
  const out: Placed[] = []
  if (!chapters.length && !points.length) return out

  const put = (node: CGNode, x: number, y: number, r: number, fs: number) => {
    out.push({ ...node, x, y, r, fs, lines: splitName(node.name, r, fs), color: colorOf(node.group) })
    return out[out.length - 1]
  }

  // 每章的子节点先分好组，算半径时才知道格子里要塞多少人
  const kidsOf: Record<string, CGNode[]> = {}
  for (const pt of points) {
    const key = pt.parent || chapters[0]?.id || '_'
    ;(kidsOf[key] ||= []).push(pt)
  }

  const n = chapters.length
  const cols = Math.max(1, Math.ceil(Math.sqrt(n * 1.45)))
  const rows = Math.max(1, Math.ceil(n / cols))
  const cellW = W.value / cols
  const cellH = H.value / rows

  const chapterPos: Record<string, { x: number; y: number }> = {}

  chapters.forEach((ch, i) => {
    const c = i % cols
    const r = Math.floor(i / cols)
    const x = cellW * (c + 0.5)
    const y = cellH * (r + 0.5)
    chapterPos[ch.id] = { x, y }
    put(ch, x, y, 34, 12)
  })

  for (const chId of Object.keys(kidsOf)) {
    const kids = kidsOf[chId]
    const base = chapterPos[chId]
    if (!base) continue
    const m = kids.length
    const kidR = m > 8 ? 18 : 20
    // 领地短边的一半，留出圆本身和箭头的余量
    const maxByCell = Math.min(cellW, cellH) * 0.34
    // 环上要放得下 m 个直径：周长 / 2π
    const needByCount = (m * (kidR * 2 + 10)) / (Math.PI * 2)
    const ring = Math.max(maxByCell, needByCount)

    kids.forEach((k, j) => {
      // 从正上方开始均分，位置确定（同一份数据每次算出来都一样）
      const ang = -Math.PI / 2 + (j / m) * Math.PI * 2
      const x = base.x + Math.cos(ang) * ring
      const y = base.y + Math.sin(ang) * ring * 0.9
      put(k, x, y, kidR, kidR >= 20 ? 10 : 9.5)
    })
  }

  return out
})

'''
s = s[:start] + NEW + s[end:]
done.append('layout')

p.write_text(s, encoding='utf-8')
print('done:', done)
