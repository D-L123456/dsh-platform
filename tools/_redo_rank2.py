from pathlib import Path

p = Path('D:/DSH/frontend/src/styles/theme-studio-book.css')
s = p.read_text(encoding='utf-8')

old = """.theme-book.theme-book .db-rank li.top { background: var(--brand-soft) !important; }
.theme-book.theme-book .db-rank li.top .db-rank-no {
  background: var(--seal) !important;
  color: #fffdf7 !important;
  border-radius: var(--r-seal) !important;
  font-family: var(--paper-serif) !important;
}"""
new = """/* 名次用黄铜，不用绿：绿在本系统里专指「达成 / 正确」，
   拿它标第 1 名会让人以为"绿色 = 已完成"这类语义。 */
.theme-book.theme-book .db-rank li.top { background: var(--accent-soft) !important; }
.theme-book.theme-book .db-rank li.top .db-rank-no {
  background: transparent !important;
  color: var(--accent) !important;
  font-weight: 700 !important;
  border-radius: var(--r-seal) !important;
  font-variant-numeric: tabular-nums !important;
}"""
if old in s:
    s = s.replace(old, new)
    print('rank color: patched')
else:
    print('rank color: already')

p.write_text(s, encoding='utf-8')
