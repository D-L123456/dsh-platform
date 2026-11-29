from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CapabilityView.vue')
s = p.read_text(encoding='utf-8')
changed = []

# ---------- 1) 标题里的中点串 ----------
old = '<span class="cap-sub">{{ nodes.length }} 个知识点 · {{ edges.length }} 条关系</span>'
if old in s:
    s = s.replace(old, '<span class="cap-sub">知识点 {{ nodes.length }} 个，关系 {{ edges.length }} 条</span>')
    changed.append('sub')

# ---------- 2) 5C 栏：卡片撑满，条目均分，消灭中间那段空白 ----------
old = """.cap-col-5c { display: flex; flex-direction: column; min-height: 0; }
.cap-col-5c .c5 { flex: 0 0 auto; }
.c5 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: stretch; }"""
new = """.cap-col-5c { display: flex; flex-direction: column; min-height: 0; }
/* 5C 栏要撑满整列：不撑的话，四张小卡下面会留一大块死白，
   整页看起来像"内容没写完"。行高交给 grid 均分，卡片内部条目再均摊。 */
.cap-col-5c .c5 {
  flex: 1 1 auto; min-height: 0;
  grid-template-rows: minmax(0, 1fr) auto minmax(0, 1fr);
}
.c5 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: stretch; }"""
if old in s:
    s = s.replace(old, new)
    changed.append('c5-fill')

# ---------- 3) 5C 卡：去掉彩色顶边和图标色块，颜色只留在图标本身 ----------
old = """.c5-card {
  display: flex; flex-direction: column; gap: 7px; min-width: 0;
  padding: 10px 11px 8px; border-radius: var(--r-md); cursor: pointer; text-align: left;
  border: 1px solid var(--paper-400); border-top: 3px solid var(--c5, var(--brand));
  background: var(--paper-50); color: var(--cap-text);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.c5-card:hover { transform: none; box-shadow: var(--shadow-2); }
/* 选中：brand 边 + brand-soft 底 */
.c5-card.on { border-color: var(--brand); background: var(--brand-soft); box-shadow: var(--shadow-1); }"""
new = """/* 5C 卡片：顶部一道 2px 分类条 + 一枚彩色图标，其余全是纸白。
   原来四张卡各有 3px 亮色顶边 + 彩色图标底块，一屏四块高饱和色，
   比数字还抢眼 —— 颜色应该只用来"指认分类"，不用来"装饰卡片"。 */
.c5-card {
  display: flex; flex-direction: column; gap: 7px; min-width: 0;
  padding: 11px 12px 10px; border-radius: var(--r-md); cursor: pointer; text-align: left;
  border: 1px solid var(--paper-400); border-top: 2px solid var(--c5, var(--brand));
  background: var(--paper-50); color: var(--cap-text);
  transition: border-color var(--dur-1) var(--ease-std), background var(--dur-1) var(--ease-std);
}
.c5-card:hover { border-color: var(--paper-500); }
/* 选中：整卡换成极淡底 + 墨蓝边，不再叠阴影 */
.c5-card.on { border-color: var(--brand); background: var(--brand-soft); }"""
if old in s:
    s = s.replace(old, new)
    changed.append('c5-card')

old = """.c5-icon {
  width: 24px; height: 24px; flex: 0 0 auto; border-radius: var(--r-seal);
  display: grid; place-items: center; font-size: 13px;
  background: color-mix(in srgb, var(--c5, var(--brand)) 16%, transparent);
}"""
new = """.c5-icon {
  width: 20px; height: 20px; flex: 0 0 auto; border-radius: var(--r-seal);
  display: grid; place-items: center;
  color: var(--c5, var(--brand));
}"""
if old in s:
    s = s.replace(old, new)
    changed.append('c5-icon')

# 条目均分卡片剩余高度
old = """.c5-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 3px; }
/* 条目分隔：虚线 */
.c5-list li { display: flex; align-items: baseline; gap: 6px; min-width: 0; font-size: 11px; padding: 2px 0; border-bottom: 1px dotted var(--paper-300); }"""
new = """.c5-list {
  list-style: none; margin: 0; padding: 0;
  display: flex; flex-direction: column; justify-content: space-between;
  flex: 1 1 auto; gap: 2px;
}
/* 条目分隔：细实线（虚线和 5C 之间的虚线框混在一起会显得脏） */
.c5-list li { display: flex; align-items: baseline; gap: 6px; min-width: 0; font-size: 11px; padding: 3px 0; border-bottom: 1px solid var(--paper-300); }"""
if old in s:
    s = s.replace(old, new)
    changed.append('c5-list')

# 中心「课」框：去掉阴影
old = """  border: 2px solid var(--c5, var(--brand));
  background: color-mix(in srgb, var(--c5, var(--brand)) 12%, var(--paper-50));
  box-shadow: var(--shadow-1);
}"""
new = """  border: 1.5px solid var(--c5, var(--brand));
  background: var(--paper-50);
}"""
if old in s:
    s = s.replace(old, new)
    changed.append('c5-core')

p.write_text(s, encoding='utf-8')
print('changed:', changed if changed else 'NONE (already applied)')
