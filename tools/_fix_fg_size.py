from pathlib import Path

# ---------- 1) 组件：半径与字号 ----------
p = Path('D:/DSH/frontend/src/components/graph/ForceGraph.vue')
s = p.read_text(encoding='utf-8')
done = []

old = """  const lv = n.level ?? 1
  return lv === 0 ? 34 : lv === 1 ? 24 : 15"""
new = """  const lv = n.level ?? 1
  return lv === 0 ? 40 : lv === 1 ? 30 : 19"""
if old in s:
    s = s.replace(old, new)
    done.append('radius')

# 字号：二级从 9.5 提到 10（9.5 时 4 个字就撑破圆）
s = s.replace("rr >= 24 ? 11 : 9.5", "rr >= 24 ? 11 : 10")
s = s.replace(":style=\"{ fontSize: (n.r >= 24 ? 11 : 9.5) + 'px' }\"",
              ":style=\"{ fontSize: (n.r >= 24 ? 11 : 10) + 'px' }\"")

p.write_text(s, encoding='utf-8')
print('force:', done if done else 'NONE')

# ---------- 2) 页面：节点半径同步 ----------
p2 = Path('D:/DSH/frontend/src/views/BookGraphView.vue')
s2 = p2.read_text(encoding='utf-8')
done2 = []

old2 = """    level: 0,
    r: 40,"""
if old2 in s2:
    s2 = s2.replace(old2, """    level: 0,
    r: 42,""")
    done2.append('root')

old3 = """      level: isChapter ? 1 : 2,
      r: isChapter ? 26 : 15,"""
if old3 in s2:
    s2 = s2.replace(old3, """      level: isChapter ? 1 : 2,
      r: isChapter ? 30 : 19,""")
    done2.append('nodes')

p2.write_text(s2, encoding='utf-8')
print('page:', done2 if done2 else 'NONE')
