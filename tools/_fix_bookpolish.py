from pathlib import Path

# ---------- 1) 图例去重：章名本身带"第N章"就不再拼前缀 ----------
p = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s = p.read_text(encoding='utf-8')
done = []

old = """function groupNameOf(key: string): string {
  if (key.startsWith('ch-')) {
    const no = key.slice(3)
    const head = rawNodes.value.find((x) => !x.parent && String(x.chapter) === no)
    return head ? '第 ' + no + ' 章 · ' + head.name : '第 ' + no + ' 章'
  }
  return rawNodes.value.find((x) => x.id === key)?.name || key
}"""
new = """function groupNameOf(key: string): string {
  if (key.startsWith('ch-')) {
    const no = key.slice(3)
    const head = rawNodes.value.find((x) => !x.parent && String(x.chapter) === no)
    if (!head) return '第 ' + no + ' 章'
    // 教材导入的章节点名往往已经是"第1章 线性表"，再拼一次就成"第1章 · 第1章 线性表"
    const bare = head.name.replace(/^第\\s*\\d+\\s*章\\s*/, '').replace(/^Chapter\\s*\\d+\\s*/i, '')
    return bare ? '第 ' + no + ' 章 · ' + bare : head.name
  }
  return rawNodes.value.find((x) => x.id === key)?.name || key
}"""
if old in s:
    s = s.replace(old, new)
    done.append('legend')

# ---------- 2) 导入按钮不换行 ----------
old2 = """.bg-import {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 0 10px; height: 24px; margin-right: 2px;"""
new2 = """.bg-import {
  display: inline-flex; align-items: center; gap: 5px;
  padding: 0 10px; height: 24px; margin-right: 2px;
  white-space: nowrap;   /* 不给 nowrap 会被挤成竖排的四个字 */"""
if old2 in s:
    s = s.replace(old2, new2)
    done.append('nowrap')

p.write_text(s, encoding='utf-8')
print('page:', done if done else 'NONE')

# ---------- 3) 连线加深一档 ----------
p2 = Path('D:/DSH/frontend/src/components/graph/ForceGraph.vue')
s2 = p2.read_text(encoding='utf-8')
if 'stroke: var(--paper-500);\n  stroke-width: 1.1;' in s2:
    s2 = s2.replace("stroke: var(--paper-500);\n  stroke-width: 1.1;",
                    "stroke: var(--paper-500);\n  stroke-width: 1.3;")
    print('edges: ok')
p2.write_text(s2, encoding='utf-8')
