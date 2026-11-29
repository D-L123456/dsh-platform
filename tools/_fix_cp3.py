from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CoursePickerView.vue')
s = p.read_text(encoding='utf-8')

# ---------- 1) 方向并入课程名行，去掉独立的一列 ----------
old = """            <div class="row-main">
              <b>
                {{ c.name }}
                <span v-if="c.enrolled" class="cp-tag">已选</span>
              </b>
              <span>{{ c.description || '暂无课程简介' }}</span>
            </div>

            <span class="row-dir c">{{ c.direction || '—' }}</span>
            <span class="row-num">{{ c.stats?.levels ?? '—' }}</span>"""
new = """            <div class="row-main">
              <b>
                {{ c.name }}
                <span v-if="c.enrolled" class="cp-tag">已选</span>
                <em v-if="c.direction" class="row-dir">{{ c.direction }}</em>
              </b>
              <span>{{ c.description || '暂无课程简介' }}</span>
            </div>

            <span class="row-num">{{ c.stats?.levels ?? '—' }}</span>"""
assert old in s
s = s.replace(old, new)

# 表头去掉「方向」列
old = """            <span />
            <span>课程</span>
            <span class="c">方向</span>
            <span class="n">关卡</span>"""
new = """            <span />
            <span>课程</span>
            <span class="n">关卡</span>"""
assert old in s
s = s.replace(old, new)

# ---------- 2) 列宽：课程列收到 1fr，其余固定 ----------
old = """.rows-pick .row,
.rows-pick .rows-head {
  grid-template-columns: 30px minmax(0, 1fr) 96px 54px 54px 54px 132px;
}"""
new = """.rows-pick .row,
.rows-pick .rows-head {
  grid-template-columns: 30px minmax(0, 1fr) 52px 52px 52px 128px;
}"""
assert old in s
s = s.replace(old, new)

# ---------- 3) 行距放宽一点，让"行"读起来像表格而不是列表 ----------
s = s.replace("""  gap: 14px;
  padding: 12px 8px;
  border-bottom: 1px solid var(--paper-300);""",
"""  gap: 14px;
  padding: 13px 8px;
  border-bottom: 1px solid var(--paper-300);""")

# ---------- 4) 方向：紧跟课程名的小号灰字，不做独立列 ----------
s = s.replace(""".row-dir { font-size: var(--fs-sm); color: var(--ink-500); }""",
"""/* 方向跟着课程名走：它是对课程的一句话归类，不值得独占一列 96px */
.row-dir {
  font-size: var(--fs-xs);
  font-style: normal;
  font-weight: 400;
  color: var(--ink-400);
  padding-left: 4px;
  border-left: 1px solid var(--paper-400);
  line-height: 1.2;
}""")

# ---------- 5) 文案：去中点 ----------
s = s.replace('<div class="cp-sub">本学期开设的课程 · 选课后进度计入成绩</div>',
              '<div class="cp-sub">选课后学习进度计入成绩</div>')

# ---------- 6) 顶栏与内容之间多一点呼吸 ----------
s = s.replace("  margin: 0 calc(clamp(16px, 4vw, 54px) * -1) 22px;",
              "  margin: 0 calc(clamp(16px, 4vw, 54px) * -1) 30px;")

p.write_text(s, encoding='utf-8')
print('ok')
