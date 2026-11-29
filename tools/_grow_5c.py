from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CapabilityView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 5C 网格撑满右栏剩余高度；「课」那行保持自身高度 ----------
old = """/* 右栏：卡片保持自然高度（拉高会让卡片内部出现大片断层），
   底部空出来的高度交给「5C 总达成」汇总条吃掉。 */
.cap-col-5c { display: flex; flex-direction: column; min-height: 0; }
.cap-col-5c .c5 { flex: 0 0 auto; }
.c5 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: stretch; }"""
new = """/* 右栏：四个通道卡撑满剩余高度，中间「课」节点按自身高度、不参与拉伸。
   grid 三行 = 上两卡(1fr) / 课(auto) / 下两卡(1fr)。 */
.cap-col-5c { display: flex; flex-direction: column; min-height: 0; }
.cap-col-5c .c5 {
  flex: 1 1 auto; min-height: 0;
  grid-template-rows: minmax(0, 1fr) auto minmax(0, 1fr);
}
.c5 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: stretch; }"""
if old in s:
    s = s.replace(old, new)
    done.append('fill')

# ---------- 2) 卡片：变大后内边距和字号跟着放大一档 ----------
old = """  padding: 10px 11px 8px; border-radius: var(--r-md); cursor: pointer; text-align: left;
  border: 1px solid var(--paper-400); border-top: 3px solid var(--c5, var(--brand));"""
new = """  padding: 12px 13px 10px; border-radius: var(--r-md); cursor: pointer; text-align: left;
  border: 1px solid var(--paper-400); border-top: 3px solid var(--c5, var(--brand));"""
if old in s:
    s = s.replace(old, new)
    done.append('padding')

s = s.replace(".c5-name {\n  font-size: 12.5px; font-weight: 700;", ".c5-name {\n  font-size: 13px; font-weight: 700;")
s = s.replace(".c5-num {\n  margin-left: auto; flex: 0 0 auto; font-size: 11.5px; font-weight: 700;",
              ".c5-num {\n  margin-left: auto; flex: 0 0 auto; font-size: 12px; font-weight: 700;")

# ---------- 3) 条目：占满卡片中段但要「居中」，不能两端拉伸 ----------
old = """.c5-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 3px; }
/* 条目分隔：虚线 */
.c5-list li { display: flex; align-items: baseline; gap: 6px; min-width: 0; font-size: 11px; padding: 2px 0; border-bottom: 1px dotted var(--paper-300); }"""
new = """/* 卡片被撑高后，条目要在中段「居中」，不能 justify-content: space-between ——
   那样两条内容会被顶到卡片上下两端，中间裂开一大块（真踩过）。 */
.c5-list {
  list-style: none; margin: 0; padding: 0;
  display: flex; flex-direction: column; justify-content: center;
  flex: 1 1 auto; min-height: 0; gap: 0;
}
.c5-list li {
  display: flex; align-items: center; gap: 6px; min-width: 0;
  font-size: 11.5px; line-height: 1.5; padding: 5px 0;
  border-bottom: 1px dotted var(--paper-300);
}"""
if old in s:
    s = s.replace(old, new)
    done.append('list-center')

# ---------- 4) 「课」节点：不随网格拉伸，保持原尺寸 ----------
old = """.c5-center { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; }"""
new = """.c5-center {
  grid-column: 1 / -1;
  display: flex; align-items: center; gap: 10px;
  /* 中间这条「课」不参与拉伸：它是枢纽，不是第五个通道卡 */
  align-self: center;
}"""
if old in s:
    s = s.replace(old, new)
    done.append('center')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
