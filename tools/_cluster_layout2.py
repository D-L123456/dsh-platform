from pathlib import Path

# ---------- 1) 页面布局：图占满宽，图例横排，详情浮层 ----------
p = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s = p.read_text(encoding='utf-8')
done = []

old = """.bg-body {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr) 268px;
  gap: 14px;
  align-items: start;
}"""
new = """/* 单列：图必须占满可用宽度。
   三栏时图例 200 + 详情 268 会把画布挤到 660px，
   1240 逻辑宽的概念图缩下来节点只有 19px，字全糊。 */
.bg-body { position: relative; display: block; }"""
if old in s:
    s = s.replace(old, new)
    done.append('body')

old2 = """.bg-legend { display: flex; flex-direction: column; gap: 1px; }
.bg-legend-title {
  font-size: var(--fs-xs); color: var(--ink-400);
  padding: 0 0 7px; margin-bottom: 3px;
  border-bottom: 1px solid var(--ink-900);
}"""
new2 = """/* 图例横排成一行 chip，不再独占一列 */
.bg-legend {
  display: flex; flex-direction: row; flex-wrap: wrap;
  align-items: center; gap: 4px; margin-bottom: 8px;
}
.bg-legend-title {
  font-size: var(--fs-xs); color: var(--ink-400);
  padding-right: 6px; margin-right: 2px;
  border-right: 1px solid var(--paper-400);
}"""
if old2 in s:
    s = s.replace(old2, new2)
    done.append('legend')

old3 = """.bg-lg {
  display: grid; grid-template-columns: 9px minmax(0, 1fr) auto;
  align-items: center; gap: 8px;
  padding: 7px 8px; border: none; border-bottom: 1px solid var(--paper-300);
  background: transparent; cursor: pointer; text-align: left; font-family: inherit;
}"""
new3 = """.bg-lg {
  display: inline-flex; align-items: center; gap: 6px;
  padding: 3px 9px 3px 7px;
  border: 1px solid var(--paper-400); border-radius: var(--r-pill);
  background: var(--paper-50); cursor: pointer; font-family: inherit;
}"""
if old3 in s:
    s = s.replace(old3, new3)
    done.append('lg')

old4 = """.bg-detail { padding: 12px 14px; background: var(--paper-50); border: 1px solid var(--paper-300); border-radius: var(--r-md); min-height: 200px; }"""
new4 = """/* 详情浮在图的右下角：既不挤占画布，选中节点时又一眼能看到 */
.bg-detail {
  position: absolute; right: 12px; bottom: 12px; z-index: 5;
  width: 272px; max-height: 60%;
  overflow: auto;
  padding: 12px 14px;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-2);
}"""
if old4 in s:
    s = s.replace(old4, new4)
    done.append('detail')

# 空态文案里的宽屏适配（媒体查询原来把三栏改成单列，现在不需要了）
s = s.replace("""@media (max-width: 1180px) {
  .bg-body { grid-template-columns: 1fr; }
  .bg-legend { flex-direction: row; flex-wrap: wrap; }
  .bg-lg { border-bottom: none; border-right: 1px solid var(--paper-300); }
}""", "")

p.write_text(s, encoding='utf-8')
print('page:', done if done else 'NONE')

# ---------- 2) 布局留边距，防节点贴边被裁 ----------
p2 = Path('D:/DSH/frontend/src/components/graph/ClusterGraph.vue')
s2 = p2.read_text(encoding='utf-8')
old5 = """  const cellW = W.value / cols
  const cellH = H.value / rows"""
new5 = """  // 留边距：最外圈节点离画布边至少 44，否则会被裁掉半个圆
  const PAD = 44
  const cellW = (W.value - PAD * 2) / cols
  const cellH = (H.value - PAD) / rows"""
if old5 in s2:
    s2 = s2.replace(old5, new5)
    s2 = s2.replace("""      const x = cellW * (ci + 0.5) + offset""", """      const x = PAD + cellW * (ci + 0.5) + offset""")
    s2 = s2.replace("""      const y = cellH * (ri + 0.5)""", """      const y = PAD / 2 + cellH * (ri + 0.5)""")
    p2.write_text(s2, encoding='utf-8')
    print('cluster: padding ok')
else:
    print('cluster: already')
