from pathlib import Path

# ---------- 1) 个人雷达：紫 → 墨蓝，班级基准退成灰 ----------
p = Path('D:/DSH/frontend/src/styles/theme-book.css')
s = p.read_text(encoding='utf-8')
old = """/* 个人能力雷达：班级雷达用青，个人改紫罗兰 —— 青绿两色在浅底上分不开 */
body[data-theme='book'] .db-shape-student,
body[data-theme='book'] .theme-book.theme-book .db-shape-student {
  fill: rgba(139, 92, 246, 0.14) !important;
  stroke: #8b5cf6 !important;
}"""
new = """/* 个人能力雷达 vs 班级基准：不引入第二种彩色。
   班级是参照系（灰），个人是本页主角（墨蓝）。原来个人用紫罗兰，
   一页里同时出现墨蓝、墨绿、紫三种线，雷达看起来像从别处抠来的。 */
body[data-theme='book'] .db-shape,
body[data-theme='book'] .theme-book.theme-book .db-shape {
  fill: rgba(var(--ink-rgb), 0.05) !important;
  stroke: rgba(var(--ink-rgb), 0.28) !important;
}
body[data-theme='book'] .db-shape-student,
body[data-theme='book'] .theme-book.theme-book .db-shape-student {
  fill: rgba(var(--brand-rgb), 0.16) !important;
  stroke: var(--brand) !important;
}"""
if old in s:
    s = s.replace(old, new)
    print('radar color ok')
else:
    print('radar color: already')

p.write_text(s, encoding='utf-8')

# ---------- 2) 学情看板：去掉卡片标题左侧的粗竖条 ----------
p2 = Path('D:/DSH/frontend/src/views/StatsStudio.vue')
s2 = p2.read_text(encoding='utf-8')

old = """/* 卡片标题：墨色 + 左侧 3px brand 竖线，建立「章」节奏（视觉规范 §2.9.3） */
.db-card-title {
  font-size: 13px; font-weight: 700; margin: 0 0 10px;
  display: flex; align-items: center; gap: 8px; color: var(--ink-900);
  border-left: 3px solid var(--brand); padding-left: var(--sp-3);
}"""
new = """/* 卡片标题：只靠字号和字重立层级。
   原来左侧有一道 3px 品牌色竖条，六张卡就是六道竖条，
   一屏的彩色面积全被它占掉，反而看不出哪里是重点。 */
.db-card-title {
  font-size: var(--fs-h2); font-weight: 600; margin: 0 0 12px;
  display: flex; align-items: center; gap: 8px; color: var(--ink-900);
  letter-spacing: -0.005em;
}"""
if old in s2:
    s2 = s2.replace(old, new)
    print('card title ok')
else:
    print('card title: already')

p2.write_text(s2, encoding='utf-8')
