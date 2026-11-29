from pathlib import Path

p = Path('D:/DSH/frontend/src/styles/theme-studio-book.css')
s = p.read_text(encoding='utf-8')
done = []

old = """.theme-book.theme-book .st-node.cap {
  box-shadow: inset 3px 0 0 var(--seal) !important;
}
.theme-book.theme-book .st-center {
  background: var(--seal) !important;
  color: #fffdf7 !important;
  border-radius: var(--r-sm) !important;
  box-shadow: none !important;
  font-family: var(--paper-sans) !important;
  letter-spacing: 0.8px;
}"""
new = """/* 一级能力：左缘黄铜印 —— 层级信息用黄铜，不用绿（绿=达成） */
.theme-book.theme-book .st-node.cap {
  box-shadow: inset 2px 0 0 var(--accent) !important;
}
/* 课程中心节点：墨蓝实底。绿色留给"已达成的节点"。 */
.theme-book.theme-book .st-center {
  background: var(--brand) !important;
  color: #ffffff !important;
  border-radius: var(--r-sm) !important;
  box-shadow: none !important;
  font-family: var(--paper-sans) !important;
  letter-spacing: 0;
}"""
if old in s:
    s = s.replace(old, new)
    done.append('center+cap')

# 选中环 / 学情档位里的 seal 也不要抢戏：选中用墨蓝
old2 = """  box-shadow: var(--ring-seal) !important;
}"""
if old2 in s:
    s = s.replace(old2, """  box-shadow: var(--ring-focus) !important;
}""", 1)
    done.append('ring')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
