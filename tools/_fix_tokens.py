from pathlib import Path

# ---------- 1) 字号刻度提到 :root，三套主题共享 ----------
p = Path('D:/DSH/frontend/src/styles/theme-book.css')
s = p.read_text(encoding='utf-8')

if ':root {\n  --fs-display' not in s:
    anchor = """/* ============================================================
   第 1 段 · 变量层（book 主题默认值）
   ============================================================ */"""
    add = """/* ============================================================
   第 0 段 · 全主题共享刻度
   ------------------------------------------------------------
   字号刻度放在 :root 而不是 body[data-theme]：
   duo / journey 两套趣味皮肤没有自己的字号表，
   变量若只挂在 book 上，切皮肤后 var(--fs-h2) 全部失效、字号塌回继承值。
   ============================================================ */
:root {
  --fs-display: 28px;
  --fs-h1: 20px;
  --fs-h2: 15px;
  --fs-h3: 13.5px;
  --fs-body: 13.5px;
  --fs-sm: 12.5px;
  --fs-xs: 11px;
  --fs-num: 26px;
}

""" + anchor
    assert anchor in s
    s = s.replace(anchor, add, 1)
    print('root tokens: added')
else:
    print('root tokens: already')
p.write_text(s, encoding='utf-8')

# ---------- 2) 流程步骤条：当前步骤绿实底 → 墨蓝 ----------
p2 = Path('D:/DSH/frontend/src/styles/theme-studio-book.css')
s2 = p2.read_text(encoding='utf-8')

old = """.theme-book.theme-book .fs-item.on .fs-link {
  background: var(--seal) !important;
  color: #fffdf7 !important;
}
.theme-book.theme-book .fs-item.on .fs-dot {
  background: rgba(255, 253, 247, 0.22) !important;
  border-color: rgba(255, 253, 247, 0.4) !important;
  color: #fffdf7 !important;
}"""
new = """/* 当前步骤＝墨蓝实底。绿色只留给「已完成」的勾，
   不然一条流程里同时出现绿底和蓝底，看不出哪个是"正在做"。 */
.theme-book.theme-book .fs-item.on .fs-link {
  background: var(--brand) !important;
  color: #ffffff !important;
}
.theme-book.theme-book .fs-item.on .fs-dot {
  background: rgba(255, 255, 255, 0.22) !important;
  border-color: rgba(255, 255, 255, 0.4) !important;
  color: #ffffff !important;
}"""
if old in s2:
    s2 = s2.replace(old, new)
    print('flowsteps: patched')
else:
    print('flowsteps: already')

# 已完成步骤：绿勾保留（语义正确），但底色不要再铺满整条
old2 = """.theme-book.theme-book .fs-item.done .fs-label { color: var(--paper-accent) !important; }"""
new2 = """.theme-book.theme-book .fs-item.done .fs-label { color: var(--ink-700) !important; }"""
if old2 in s2:
    s2 = s2.replace(old2, new2)
    print('done label: patched')

p2.write_text(s2, encoding='utf-8')
