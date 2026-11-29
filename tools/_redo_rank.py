from pathlib import Path

p = Path('D:/DSH/frontend/src/views/StatsStudio.vue')
s = p.read_text(encoding='utf-8')
done = []

# 前三名：绿色印章 → 黄铜序号。
# 绿在本系统里专指「达成/正确」，拿来标名次会和"已完成/达标"混为一谈。
old = """.db-rank li.top { background: var(--brand-soft); }
.db-rank-no {
  width: 18px; height: 18px; border-radius: var(--r-seal); background: var(--paper-100);
  display: grid; place-items: center; font-size: 10.5px; color: var(--ink-500); flex: 0 0 18px;
  font-family: var(--font-serif);
}
.db-rank li.top .db-rank-no { background: var(--seal); color: var(--paper-50); }"""
new = """.db-rank li.top { background: var(--accent-soft); }
.db-rank-no {
  width: 18px; height: 18px; border-radius: var(--r-seal); background: var(--paper-100);
  display: grid; place-items: center; font-size: 10.5px; color: var(--ink-400); flex: 0 0 18px;
  font-variant-numeric: tabular-nums;
}
/* 名次用黄铜，不用绿：绿在本系统里专指「达成」，标名次会和完成状态混淆 */
.db-rank li.top .db-rank-no { color: var(--accent); font-weight: 700; background: transparent; }"""
if old in s:
    s = s.replace(old, new)
    done.append('rank')

# 第一名的分数不再单独变绿（那是「达成」色），统一用墨色，靠字号和名次体现
old = """/* 排行第一行的分数 = 本页关键数字用印处（视觉规范 §2.9.4） */
.db-page .db-rank li:first-child .db-rank-score { color: var(--seal) !important; }"""
new = """/* 第一名不再单独变绿：分数是数字，靠字重和名次就已经是主角，
   再换一种颜色只会让人以为"绿色 = 及格线"之类的语义。 */"""
if old in s:
    s = s.replace(old, new)
    done.append('rank-score')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
