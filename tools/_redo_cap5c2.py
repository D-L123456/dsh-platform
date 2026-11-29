from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CapabilityView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 5C 由 2×2 卡片网格改为单列行 ----------
old = """.cap-col-5c { display: flex; flex-direction: column; min-height: 0; }
/* 5C 栏要撑满整列：不撑的话，四张小卡下面会留一大块死白，
   整页看起来像"内容没写完"。行高交给 grid 均分，卡片内部条目再均摊。 */
.cap-col-5c .c5 {
  flex: 1 1 auto; min-height: 0;
  grid-template-rows: minmax(0, 1fr) auto minmax(0, 1fr);
}
.c5 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: stretch; }"""
new = """.cap-col-5c { display: flex; flex-direction: column; min-height: 0; }
.cap-col-5c .c5 { flex: 0 0 auto; }
/* 5C 用单列「行」而不是 2×2 卡片：
   五个通道（课/赛/证/研/岗）本来就是一串并列项，横向铺成网格后
   每张卡只有两条内容，撑高会裂开、不撑又留死白。单列排下来高度刚好填满右栏，
   也更容易上下比较各通道的达成数。 */
.c5 { display: grid; grid-template-columns: 1fr; gap: 8px; }"""
if old in s:
    s = s.replace(old, new)
    done.append('single-col')

# ---------- 2) 卡片与条目回到紧凑排布 ----------
old = """.c5-list {
  list-style: none; margin: 0; padding: 0;
  display: flex; flex-direction: column; justify-content: space-between;
  flex: 1 1 auto; gap: 2px;
}"""
new = """.c5-list {
  list-style: none; margin: 0; padding: 0;
  display: grid; gap: 1px;
}"""
if old in s:
    s = s.replace(old, new)
    done.append('list-tight')

s = s.replace("""  padding: 11px 12px 10px; border-radius: var(--r-md); cursor: pointer; text-align: left;""",
              """  padding: 9px 11px 8px; border-radius: var(--r-md); cursor: pointer; text-align: left;""")

# ---------- 3) 每条通道只列 2 项，余量给「点开看全部」 ----------
if 'c.items.slice(0, 3)' in s:
    s = s.replace('c.items.slice(0, 3)', 'c.items.slice(0, 2)')
    done.append('slice2')
if 'c.items.length > 3' in s:
    s = s.replace('c.items.length > 3', 'c.items.length > 2')
    s = s.replace('还有 {{ c.items.length - 3 }} 项', '还有 {{ c.items.length - 2 }} 项')
    done.append('more-text')

# ---------- 4) 中心「课」节点：单列下压扁一点 ----------
s = s.replace(""".c5-center { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; }""",
""".c5-center { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; margin: 2px 0; }""")
s = s.replace("""  padding: 7px 18px; border-radius: var(--r-seal); text-align: center;""",
              """  padding: 5px 16px; border-radius: var(--r-seal); text-align: center;""")

# ---------- 5) 汇总面板：贴底，吃掉右栏剩下的高度 ----------
old = """.c5-sum {
  /* 贴底、按内容高度收住：拉满整栏会在面板中间裂开一大块空白 */
  margin-top: auto; flex: 0 0 auto;"""
if old in s and 'flex: 1 1 auto' not in old:
    s = s.replace(old, """.c5-sum {
  /* 贴在栏底：单列 5C 之后剩余的高度由它吸收，避免右栏底部悬一块空白 */
  margin-top: auto; flex: 1 1 auto; min-height: 88px;""")
    done.append('sum-fill')

# 汇总面板内部：内容顶对齐 + 说明贴底
s = s.replace("""  display: flex; flex-direction: column; gap: 10px;""",
              """  display: flex; flex-direction: column; gap: 10px;
  justify-content: space-between;""")

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
