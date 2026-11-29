from pathlib import Path

p = Path('D:/DSH/frontend/src/views/StudioView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 中心节点：绿 → 墨蓝 ----------
old = """  padding: 14px 18px;
  border-radius: var(--r-sm);
  background: var(--seal);
  color: var(--paper-50);"""
new = """  padding: 13px 18px;
  border-radius: var(--r-sm);
  /* 中心节点用墨蓝：绿在本系统里专指「达成 / 正确」，
     把它当"结构节点"的底色，会让画布看起来像"全部已完成"。 */
  background: var(--brand);
  color: var(--paper-50);"""
if old in s:
    s = s.replace(old, new)
    done.append('center')

# ---------- 2) 节点：去掉投影 ----------
old = """  cursor: pointer;
  max-width: 210px;
  box-shadow: var(--shadow-1);
  transition: border-color 0.5s, background-color 0.5s, box-shadow 0.5s, transform 0.12s;"""
new = """  cursor: pointer;
  max-width: 210px;
  transition: border-color 0.5s, background-color 0.5s, box-shadow 0.5s, transform 0.12s;"""
if old in s:
    s = s.replace(old, new)
    done.append('node-shadow')

s = s.replace(".st-node:hover { border-color: var(--brand); box-shadow: var(--shadow-2); }",
              ".st-node:hover { border-color: var(--brand); }")

# ---------- 3) 选中态：seal 环 → brand 环 ----------
old = """.st-node.on {
  border-color: var(--seal);
  box-shadow: var(--ring-seal);
}"""
new = """.st-node.on {
  border-color: var(--brand);
  box-shadow: var(--ring-focus);
}"""
if old in s:
    s = s.replace(old, new)
    done.append('node-on')

# ---------- 4) 一级能力的左缘印：seal → 黄铜（"这是一级能力"是分类信息，不是达成信息） ----------
old = """/* 一级节点＝能力：左缘 3px seal 印（与 journey 对齐，主题层用 inset 影实现） */
.st-node.cap {
  padding: 11px 14px 11px 12px;
  border-left: 3px solid var(--seal);"""
new = """/* 一级节点＝能力：左缘 2px 黄铜印。
   黄铜在这里做「层级标记」，和绿色（达成）分开，一眼能看出哪些是一级能力。 */
.st-node.cap {
  padding: 11px 14px 11px 12px;
  border-left: 2px solid var(--accent);"""
if old in s:
    s = s.replace(old, new)
    done.append('cap-border')

old = """.st-node-tag {
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.6px;
  color: var(--seal-deep);"""
new = """.st-node-tag {
  font-size: 9.5px;
  font-weight: 600;
  letter-spacing: 0.04em;
  color: var(--accent);"""
if old in s:
    s = s.replace(old, new)
    done.append('tag')

# ---------- 5) 面板主按钮：seal → brand ----------
s = s.replace(".st-primary { background: var(--seal); border-color: var(--seal); color: var(--paper-50); font-weight: 600; }",
              ".st-primary { background: var(--brand); border-color: var(--brand); color: var(--paper-50); font-weight: 600; }")

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
