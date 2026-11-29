from pathlib import Path

p = Path('D:/DSH/frontend/src/views/TeacherHome.vue')
s = p.read_text(encoding='utf-8')

# ============ 1) 模板：卡片网格 → 行列表 ============
start = s.index('      <div v-else class="th-grid">')
end = s.index('    </main>', start)

NEW = """      <div v-else class="rows">
        <div class="rows-head">
          <span />
          <span>课程</span>
          <span class="n">关卡</span>
          <span class="n">任务</span>
          <span class="n">学生</span>
          <span />
        </div>

        <div
          v-for="(c, i) in filtered"
          :key="c.id"
          class="row"
          @click="enter(c)"
        >
          <span class="row-idx">{{ String(i + 1).padStart(2, '0') }}</span>

          <div class="row-main">
            <b>
              {{ c.name || '未命名课程' }}
              <em v-if="c.direction" class="row-dir">{{ c.direction }}</em>
            </b>
            <span>{{ c.description || '还没有课程说明' }}</span>
          </div>

          <!-- 数据来自 /courses/ 的 stats 摘要 -->
          <span class="row-num">{{ c.stats?.levels ?? '—' }}</span>
          <span class="row-num">{{ c.stats?.tasks ?? '—' }}</span>
          <span class="row-num">{{ c.stats?.students ?? '—' }}</span>

          <span class="row-go">进入工作台</span>
        </div>
      </div>
"""
s = s[:start] + NEW + s[end:]

# ============ 2) 样式：替换卡片段 ============
c_start = s.index('.th-grid {')
c_end = s.index('.th-empty { text-align: center;')

NEW_CSS = """.rows {
  max-width: 1180px;
  border-top: 1px solid var(--paper-300);
}
.rows-head,
.row {
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr) 56px 56px 64px 96px;
  align-items: center;
  gap: 14px;
}
.rows-head {
  padding: 7px 8px;
  font-size: var(--fs-xs);
  color: var(--ink-400);
  border-bottom: 1px solid var(--paper-300);
}
.rows-head .n { text-align: right; }

.row {
  padding: 13px 8px;
  border-bottom: 1px solid var(--paper-300);
  cursor: pointer;
  transition: background var(--dur-1) var(--ease-std);
}
/* hover 只换底色：不做抬起、不加阴影 —— 列表不是卡片，不该"飘" */
.row:hover { background: var(--paper-100); }

.row-idx {
  font-size: var(--fs-xs);
  font-weight: 600;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.06em;
}

.row-main { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row-main b {
  display: flex; align-items: center; gap: 8px;
  font-size: var(--fs-h2);
  font-weight: 600;
  letter-spacing: -0.005em;
  color: var(--ink-900);
}
.row-main > span {
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--ink-500);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* 方向跟着课程名，不再独占一列 */
.row-dir {
  font-size: var(--fs-xs);
  font-style: normal;
  font-weight: 400;
  color: var(--ink-400);
  padding-left: 7px;
  border-left: 1px solid var(--paper-400);
  line-height: 1.2;
}

.row-num {
  text-align: right;
  font-size: var(--fs-h3);
  font-weight: 600;
  color: var(--ink-900);
  font-variant-numeric: tabular-nums;
}

/* 操作不是按钮，是这一行的去处：字重靠颜色，不靠填充 */
.row-go {
  text-align: right;
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--brand);
  opacity: 0.75;
  transition: opacity var(--dur-1) var(--ease-std);
}
.row:hover .row-go { opacity: 1; }

"""
s = s[:c_start] + NEW_CSS + s[c_end:]

# ============ 3) 顶栏与按钮 ============
s = s.replace(".th-title { font-size: 17px; margin: 0; letter-spacing: 0.5px; font-weight: 700; }",
              ".th-title { font-size: var(--fs-h2); margin: 0; font-weight: 600; }")
s = s.replace(".th-sub { font-size: 12px; color: var(--ink-400); margin: 2px 0 0; }",
              ".th-sub { font-size: var(--fs-xs); color: var(--ink-400); margin: 2px 0 0; }")
# scoped 里把 primary 写成 seal（绿）；实际由主题覆盖成墨蓝，这里改正确
s = s.replace(".th-primary { background: var(--seal); border-color: var(--seal); color: var(--paper-50); font-weight: 600; }\n.th-primary:hover { background: var(--seal-deep); border-color: var(--seal-deep); color: var(--paper-50); }",
              ".th-primary { background: var(--brand); border-color: var(--brand); color: var(--paper-50); font-weight: 600; }\n.th-primary:hover { background: var(--brand-deep); border-color: var(--brand-deep); color: var(--paper-50); }")
s = s.replace("""  padding: 7px 14px; border-radius: var(--r-sm); cursor: pointer;
  font-size: 12.5px; font-family: var(--font-sans); letter-spacing: 0.5px;""",
"""  padding: 7px 14px; border-radius: var(--r-sm); cursor: pointer;
  font-size: var(--fs-sm); font-family: var(--font-sans);""")
s = s.replace(".th-body { padding: var(--sp-5) var(--sp-6) 40px; max-width: 1320px; }",
              ".th-body { padding: 22px var(--sp-6) 40px; max-width: 1320px; }")

p.write_text(s, encoding='utf-8')
print('ok', len(s.splitlines()), 'lines')
