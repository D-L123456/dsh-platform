from pathlib import Path

p = Path('D:/DSH/frontend/src/views/CapabilityView.vue')
s = p.read_text(encoding='utf-8')
done = []

# ---------- 1) 网格：单列 → 2×2 ----------
old = """/* 5C 用单列「行」而不是 2×2 卡片：
   五个通道（课/赛/证/研/岗）本来就是一串并列项，横向铺成网格后
   每张卡只有两条内容，撑高会裂开、不撑又留死白。单列排下来高度刚好填满右栏，
   也更容易上下比较各通道的达成数。 */
.c5 { display: grid; grid-template-columns: 1fr; gap: 0; }"""
new = """.c5 { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: stretch; }"""
if old in s:
    s = s.replace(old, new)
    done.append('grid-2x2')

# ---------- 2) 卡片：通道条 → 卡片（四边描边 + 顶部 3px 分类色） ----------
old = """/* 5C 卡片：顶部一道 2px 分类条 + 一枚彩色图标，其余全是纸白。
   原来四张卡各有 3px 亮色顶边 + 彩色图标底块，一屏四块高饱和色，
   比数字还抢眼 —— 颜色应该只用来"指认分类"，不用来"装饰卡片"。 */
.c5-card {
  display: flex; flex-direction: column; gap: 7px; min-width: 0;
  padding: 9px 11px 8px; border-radius: 0; cursor: pointer; text-align: left;
  /* 通道条：左侧一道分类色 + 底部分隔线。
     原来每张卡四面描边 + 彩色顶边，四张叠起来像"组件库演示页"。 */
  border: 0; border-left: 2px solid var(--c5, var(--brand));
  border-bottom: 1px solid var(--paper-300);
  background: transparent; color: var(--cap-text);
  transition: border-color var(--dur-1) var(--ease-std), background var(--dur-1) var(--ease-std);
}
.c5-card:hover { background: var(--paper-100); }
/* 选中：只换底色 + 左侧色条加深，不做描边 */
.c5-card.on { background: var(--brand-soft); border-left-color: var(--brand); }"""
new = """.c5-card {
  display: flex; flex-direction: column; gap: 7px; min-width: 0;
  padding: 10px 11px 8px; border-radius: var(--r-md); cursor: pointer; text-align: left;
  border: 1px solid var(--paper-400); border-top: 3px solid var(--c5, var(--brand));
  background: var(--paper-50); color: var(--cap-text);
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}
.c5-card:hover { transform: none; box-shadow: var(--shadow-2); }
/* 选中：brand 边 + brand-soft 底 */
.c5-card.on { border-color: var(--brand); background: var(--brand-soft); box-shadow: var(--shadow-1); }"""
if old in s:
    s = s.replace(old, new)
    done.append('card')

# ---------- 3) 图标：恢复 24px 色块 ----------
old = """.c5-icon {
  width: 20px; height: 20px; flex: 0 0 auto; border-radius: var(--r-seal);
  display: grid; place-items: center;
  color: var(--c5, var(--brand));
}"""
new = """.c5-icon {
  width: 24px; height: 24px; flex: 0 0 auto; border-radius: var(--r-seal);
  display: grid; place-items: center; font-size: 13px;
  background: color-mix(in srgb, var(--c5, var(--brand)) 16%, transparent);
}"""
if old in s:
    s = s.replace(old, new)
    done.append('icon')

# ---------- 4) 条目：恢复 3px 间距 + 虚线分隔 ----------
old = """.c5-list {
  list-style: none; margin: 0; padding: 0;
  display: grid; gap: 1px;
}
/* 条目分隔：细实线（虚线和 5C 之间的虚线框混在一起会显得脏） */
.c5-list li { display: flex; align-items: baseline; gap: 6px; min-width: 0; font-size: 11px; padding: 3px 0; border-bottom: 1px solid var(--paper-300); }"""
new = """.c5-list { list-style: none; margin: 0; padding: 0; display: grid; gap: 3px; }
/* 条目分隔：虚线 */
.c5-list li { display: flex; align-items: baseline; gap: 6px; min-width: 0; font-size: 11px; padding: 2px 0; border-bottom: 1px dotted var(--paper-300); }"""
if old in s:
    s = s.replace(old, new)
    done.append('list')

# ---------- 5) 中心「课」：恢复原尺寸与阴影 ----------
old = """.c5-center { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; margin: 2px 0; }"""
new = """.c5-center { grid-column: 1 / -1; display: flex; align-items: center; gap: 10px; }"""
if old in s:
    s = s.replace(old, new)
    done.append('center')

old = """  padding: 5px 16px; border-radius: var(--r-seal); text-align: center;
  border: 1.5px solid var(--c5, var(--brand));
  background: var(--paper-50);
}"""
new = """  padding: 7px 18px; border-radius: var(--r-seal); text-align: center;
  border: 2px solid var(--c5, var(--brand));
  background: color-mix(in srgb, var(--c5, var(--brand)) 12%, var(--paper-50));
  box-shadow: var(--shadow-1);
}"""
if old in s:
    s = s.replace(old, new)
    done.append('core')

# ---------- 6) 汇总面板：修掉重复声明，内容顶对齐 + 说明贴底 ----------
old = """.c5-sum {
  /* 贴在栏底：单列 5C 之后剩余的高度由它吸收，避免右栏底部悬一块空白 */
  margin-top: auto; flex: 1 1 auto; min-height: 88px;
  display: flex; flex-direction: column; gap: 10px;
  justify-content: space-between;
  justify-content: space-between;
  padding: 16px 16px 14px;"""
new = """.c5-sum {
  /* 停在 2×2 卡片下方，剩余高度由它吸收，右栏底部不留悬空 */
  margin-top: 14px; flex: 1 1 auto; min-height: 96px;
  display: flex; flex-direction: column; gap: 10px;
  justify-content: flex-start;
  padding: 16px 16px 14px;"""
if old in s:
    s = s.replace(old, new)
    done.append('sum')

old = """.c5-sum-note { margin: 0; font-size: 11.5px; line-height: 1.6; color: var(--ink-500); }"""
new = """.c5-sum-note { margin: auto 0 0; font-size: 11.5px; line-height: 1.6; color: var(--ink-500); }"""
if old in s:
    s = s.replace(old, new)
    done.append('sum-note')

# ---------- 7) 模板：每卡恢复列 3 条 ----------
if 'c.items.slice(0, 2)' in s:
    s = s.replace('c.items.slice(0, 2)', 'c.items.slice(0, 3)')
    s = s.replace('c.items.length > 2', 'c.items.length > 3')
    s = s.replace('还有 {{ c.items.length - 2 }} 项', '还有 {{ c.items.length - 3 }} 项')
    done.append('slice3')

p.write_text(s, encoding='utf-8')
print('restored:', done if done else 'NONE')
