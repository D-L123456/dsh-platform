from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CapabilityView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 中栏：能力行内容居中，行高变大时读起来像表格而不是"四行字飘着" ----------
old = ".cap-dim-grid .cap-dim-row { padding: 2px 0; }"
if old in s:
    s = s.replace(old, ".cap-dim-grid .cap-dim-row { padding: 2px 0; align-items: center; }")
    done.append('dim-row')

# 雷达填充再实一点：0.16 在纸白底上几乎看不出面积
old = ".cap-shape { fill: rgba(var(--brand-rgb), 0.16); stroke: var(--brand); stroke-width: 2; }"
if old in s:
    s = s.replace(old, ".cap-shape { fill: rgba(var(--brand-rgb), 0.22); stroke: var(--brand); stroke-width: 1.8; }")
    done.append('radar-fill')

# ---------- 2) 5C：卡片堆 → 一列通道条 ----------
old = """.c5 { display: grid; grid-template-columns: 1fr; gap: 8px; }"""
new = """.c5 { display: grid; grid-template-columns: 1fr; gap: 0; }"""
if old in s:
    s = s.replace(old, new)
    done.append('c5-gap')

old = """  padding: 9px 11px 8px; border-radius: var(--r-md); cursor: pointer; text-align: left;
  border: 1px solid var(--paper-400); border-top: 2px solid var(--c5, var(--brand));
  background: var(--paper-50); color: var(--cap-text);"""
new = """  padding: 9px 11px 8px; border-radius: 0; cursor: pointer; text-align: left;
  /* 通道条：左侧一道分类色 + 底部分隔线。
     原来每张卡四面描边 + 彩色顶边，四张叠起来像"组件库演示页"。 */
  border: 0; border-left: 2px solid var(--c5, var(--brand));
  border-bottom: 1px solid var(--paper-300);
  background: transparent; color: var(--cap-text);"""
if old in s:
    s = s.replace(old, new)
    done.append('c5-row')

old = """.c5-card:hover { border-color: var(--paper-500); }
/* 选中：整卡换成极淡底 + 墨蓝边，不再叠阴影 */
.c5-card.on { border-color: var(--brand); background: var(--brand-soft); }"""
new = """.c5-card:hover { background: var(--paper-100); }
/* 选中：只换底色 + 左侧色条加深，不做描边 */
.c5-card.on { background: var(--brand-soft); border-left-color: var(--brand); }"""
if old in s:
    s = s.replace(old, new)
    done.append('c5-hover')

# ---------- 3) 5C 标题里的中点串 ----------
old = '<span class="cap-sub">课 · 赛 · 证 · 研 · 岗</span>'
if old in s:
    s = s.replace(old, '<span class="cap-sub">课 / 赛 / 证 / 研 / 岗</span>')
    done.append('c5-sub')

p.write_text(s, encoding='utf-8')
print('done:', done if done else 'NONE')
