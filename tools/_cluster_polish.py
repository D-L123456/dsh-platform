from pathlib import Path

p = Path('D:/DSH/frontend/src/components/graph/ClusterGraph.vue')
s = p.read_text(encoding='utf-8')
done = []

# 1) 主/子节点尺寸拉开比例（参考图主节点明显更大）
if 'put(ch, x, y, 34, 12)' in s:
    s = s.replace('put(ch, x, y, 34, 12)', 'put(ch, x, y, 36, 12.5)')
    done.append('chapter-size')

if 'const kidR = m > 8 ? 18 : 20' in s:
    s = s.replace('const kidR = m > 8 ? 18 : 20', 'const kidR = m > 8 ? 20 : 22')
    done.append('kid-size')

# 2) 环绕半径再放大，卫星才"散得开"成放射状
if '* 0.34' in s:
    s = s.replace('const maxByCell = Math.min(cellW, cellH) * 0.34',
                  'const maxByCell = Math.min(cellW, cellH) * 0.42')
    done.append('ring')

# 3) 最后一行不满时居中
old = """  chapters.forEach((ch, i) => {
    const c = i % cols
    const r = Math.floor(i / cols)
    const x = cellW * (c + 0.5)
    const y = cellH * (r + 0.5)
    chapterPos[ch.id] = { x, y }
    put(ch, x, y, 36, 12.5)
  })"""
new = """  // 按行切片：最后一行不满时整行居中，别让右边空出一大块
  for (let ri = 0; ri * cols < chapters.length; ri++) {
    const rowItems = chapters.slice(ri * cols, ri * cols + cols)
    const offset = ((cols - rowItems.length) * cellW) / 2
    rowItems.forEach((ch, ci) => {
      const x = cellW * (ci + 0.5) + offset
      const y = cellH * (ri + 0.5)
      chapterPos[ch.id] = { x, y }
      put(ch, x, y, 36, 12.5)
    })
  }"""
if old in s:
    s = s.replace(old, new)
    done.append('last-row-center')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
