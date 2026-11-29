from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CoursePickerView.vue')
s = p.read_text(encoding='utf-8')

NEW_TPL = """      <!-- ============ 我的课程 ============ -->
      <section v-if="loggedIn" class="cp-block">
        <div class="sec-head">
          <h2>我的课程</h2>
          <span class="sec-meta" v-if="mine.length">{{ mine.length }} 门在学</span>
          <span class="sec-meta" v-else>尚未选课</span>
        </div>

        <p v-if="!mine.length" class="cp-empty">还没有选课，从下面挑一门开始。</p>

        <div v-else class="rows rows-mine">
          <div
            v-for="(c, i) in mine"
            :key="'mine-' + c.id"
            class="row"
            @click="enter(c.id)"
          >
            <span class="row-idx">{{ String(i + 1).padStart(2, '0') }}</span>
            <div class="row-main">
              <b>{{ c.name }}</b>
              <span>{{ c.description || '暂无课程简介' }}</span>
            </div>
            <div class="row-prog">
              <div class="bar"><i :style="{ width: (c.progress_percent ?? 0) + '%' }" /></div>
              <span class="row-pct">{{ c.progress_percent ?? 0 }}<i>%</i></span>
            </div>
            <span class="row-meta">{{ c.tasks_completed ?? 0 }} 个任务已完成</span>
            <div class="row-act">
              <button class="cp-btn" @click.stop="enter(c.id)">继续学习</button>
              <button class="cp-btn-ghost" :disabled="busy === c.id" @click.stop="doUnenroll(c.id)">
                {{ busy === c.id ? '处理中…' : '退课' }}
              </button>
            </div>
          </div>
        </div>
      </section>

      <!-- ============ 选课中心 ============ -->
      <section class="cp-block">
        <div class="sec-head">
          <h2>选课中心</h2>
          <span class="sec-meta">{{ cards.length }} 门课程</span>
        </div>

        <p v-if="!cards.length" class="cp-state">
          还没有学科包。可以用 <code>tools/generate_pack.py</code> 生成一门课。
        </p>

        <div v-else class="rows rows-pick">
          <!-- 表头：只在需要横向比较的列表上出现一次 -->
          <div class="rows-head">
            <span />
            <span>课程</span>
            <span class="c">方向</span>
            <span class="n">关卡</span>
            <span class="n">任务</span>
            <span class="n">题目</span>
            <span />
          </div>

          <div v-for="(c, i) in cards" :key="c.id" class="row" :class="{ taken: c.enrolled }">
            <span class="row-idx">{{ String(i + 1).padStart(2, '0') }}</span>

            <div class="row-main">
              <b>
                {{ c.name }}
                <span v-if="c.enrolled" class="cp-tag">已选</span>
              </b>
              <span>{{ c.description || '暂无课程简介' }}</span>
            </div>

            <span class="row-dir c">{{ c.direction || '—' }}</span>
            <span class="row-num">{{ c.stats?.levels ?? '—' }}</span>
            <span class="row-num">{{ c.stats?.tasks ?? '—' }}</span>
            <span class="row-num">{{ c.stats?.items ?? '—' }}</span>

            <div class="row-act">
              <button v-if="c.enrolled" class="cp-btn" @click="enter(c.id)">继续学习</button>
              <button
                v-else-if="loggedIn"
                class="cp-btn cp-btn-soft"
                :disabled="busy === c.id"
                @click="openEnroll(c)"
              >
                {{ busy === c.id ? '处理中…' : '选择这门课' }}
              </button>
              <!-- 项目里没有独立登录页，登录入口在门户首页 -->
              <button v-else class="cp-btn-ghost" @click="router.push('/')">去首页登录</button>
            </div>
          </div>
        </div>
      </section>
"""

NEW_CSS = """.cp-block { margin-bottom: 40px; }

/* ---- 区块头：只有标题 + 右侧统计，没有竖条、没有小标题副行 ---- */
.sec-head {
  display: flex; align-items: baseline; gap: 12px;
  margin: 0 0 10px;
  padding-bottom: 9px;
  border-bottom: 1px solid var(--ink-900);
}
.sec-head h2 {
  margin: 0;
  font-size: var(--fs-h2);
  font-weight: 600;
  color: var(--ink-900);
}
.sec-meta {
  margin-left: auto;
  font-size: var(--fs-xs);
  color: var(--ink-400);
  font-variant-numeric: tabular-nums;
}

.cp-empty {
  margin: 0; padding: 20px 0;
  font-size: var(--fs-sm); color: var(--ink-400);
}

.cp-state {
  padding: 22px 16px; margin: 0;
  color: var(--ink-500); font-size: var(--fs-sm);
  border-bottom: 1px solid var(--paper-300);
}
.cp-state code { color: var(--brand); font-size: var(--fs-xs); }
.cp-error {
  color: var(--danger);
  border-left: 2px solid var(--danger);
  background: var(--danger-soft);
  padding: 10px 14px;
}

/* ---- 行列表：教务数据的默认形态 ----
   需要横向比较的一组东西一律用行：列对齐、行间 1px 线、hover 整行变色。
   不做圆角卡片，也不做阴影——那会把该对齐的数字切碎。 */
.rows { border-top: 1px solid var(--paper-300); }

.rows-pick .row,
.rows-pick .rows-head {
  grid-template-columns: 30px minmax(0, 1fr) 96px 54px 54px 54px 132px;
}
.rows-mine .row {
  grid-template-columns: 30px minmax(0, 1fr) 168px 116px 176px;
}

.rows-head {
  display: grid;
  align-items: center;
  gap: 14px;
  padding: 7px 8px;
  font-size: var(--fs-xs);
  color: var(--ink-400);
  border-bottom: 1px solid var(--paper-300);
}
.rows-head .n { text-align: right; }

.row {
  display: grid;
  align-items: center;
  gap: 14px;
  padding: 12px 8px;
  border-bottom: 1px solid var(--paper-300);
  transition: background var(--dur-1) var(--ease-std);
}
.row:hover { background: var(--paper-100); }
.rows-mine .row { cursor: pointer; }
.row.taken { background: var(--paper-100); }

/* 序号：黄铜，等宽数字，作为纸面上唯一的小面积彩色 */
.row-idx {
  font-size: var(--fs-xs);
  font-weight: 500;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.06em;
}

.row-main { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row-main b {
  font-size: var(--fs-h3);
  font-weight: 600;
  color: var(--ink-900);
  display: flex; align-items: center; gap: 7px;
}
.row-main > span {
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--ink-500);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}

.row-dir { font-size: var(--fs-sm); color: var(--ink-500); }
.row-meta { font-size: var(--fs-sm); color: var(--ink-400); font-variant-numeric: tabular-nums; }

/* 数字列：右对齐 + 等宽数字，比同行的辅助文字大一档 —— 这是成绩单的主角 */
.row-num {
  text-align: right;
  font-size: var(--fs-h3);
  font-weight: 600;
  color: var(--ink-900);
  font-variant-numeric: tabular-nums;
}

.row-act { display: flex; justify-content: flex-end; gap: 8px; }

/* 已选徽章：2px 方角小印，不用胶囊 */
.cp-tag {
  font-size: 10px;
  padding: 1px 5px;
  border-radius: var(--r-seal);
  border: 1px solid var(--ok);
  color: var(--ok);
  font-weight: 500;
  letter-spacing: 0.04em;
}

/* 进度：细条 + 数字，条只做背景提示 */
.row-prog { display: flex; align-items: center; gap: 10px; }
.bar {
  flex: 1 1 auto; height: 3px;
  background: var(--paper-300);
  overflow: hidden;
}
.bar i { display: block; height: 100%; background: var(--brand); transition: width var(--dur-4) var(--ease-out); }
.row-pct {
  flex: 0 0 auto; min-width: 42px; text-align: right;
  font-size: var(--fs-h3); font-weight: 600; color: var(--ink-900);
  font-variant-numeric: tabular-nums;
}
.row-pct i { font-style: normal; font-size: var(--fs-xs); font-weight: 400; color: var(--ink-400); margin-left: 1px; }

"""

start = s.index('      <!-- ============ 我的课程 ============ -->')
end = s.index('    </template>', start)
s = s[:start] + NEW_TPL + s[end:]

s_start = s.index('.cp-block { margin-bottom: 40px; }')
s_end = s.index('/* ---- 选课弹窗（模态规范） ---- */')
s = s[:s_start] + NEW_CSS + s[s_end:]

# 顶栏：去阴影
s = s.replace("""  border-bottom: 1px solid var(--paper-400);
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.04);
}""", """  border-bottom: 1px solid var(--paper-400);
}""")

# 顶栏标记：墨色小方印
s = s.replace(""".cp-logo {
  width: 34px; height: 34px;
  display: grid; place-items: center;
  border-radius: var(--r-sm);
  background: var(--brand); color: #fff;
}""", """/* 顶栏标记：一枚墨色小方印。彩色渐变方块做 logo 是模板感最重的一处 */
.cp-logo {
  width: 26px; height: 26px;
  display: grid; place-items: center;
  border-radius: 2px;
  background: var(--ink-900); color: var(--paper-50);
}""")

s = s.replace(".cp-title { font-size: 16px; font-weight: 700; letter-spacing: 0.2px; color: var(--ink-900); }",
              ".cp-title { font-size: var(--fs-h2); font-weight: 600; color: var(--ink-900); }")
s = s.replace(".cp-sub { font-size: 12px; color: var(--ink-400); margin-top: 4px; }",
              ".cp-sub { font-size: var(--fs-xs); color: var(--ink-400); margin-top: 3px; }")
s = s.replace('<BookOpen :size="17" :stroke-width="1.9" />',
              '<BookOpen :size="14" :stroke-width="2" />')

p.write_text(s, encoding='utf-8')
print('ok', len(s.splitlines()), 'lines')
