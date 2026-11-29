from pathlib import Path

p = Path('D:/DSH/frontend/src/styles/theme-book.css')
lines = p.read_text(encoding='utf-8').split('\n')

TARGET = "body:is([data-theme='book'],[data-theme='journey']) .cp-btn"
changed = 0
for i, ln in enumerate(lines):
    if TARGET not in ln:
        continue
    if any(k in ln for k in (':hover', ':active', ':disabled', ':focus', '.cp-btn-soft', '.cp-btn-ghost', '[class*=')):
        # 只处理 :hover/:active/:disabled 这三种：它们同样要排除 soft
        if ':hover:not(:disabled),' in ln or ':active:not(:disabled),' in ln or ':disabled,' in ln:
            lines[i] = ln.replace(TARGET, TARGET + ':not(.cp-btn-soft)')
            changed += 1
        continue
    if ln.rstrip().endswith(','):
        lines[i] = ln.replace(TARGET, TARGET + ':not(.cp-btn-soft)')
        changed += 1

s = '\n'.join(lines)
print('patched selectors:', changed)

# hover 不再"抬起"
before = s
s = s.replace("""  border-color: var(--brand-deep);
  transform: translateY(-1px);
}""", """  border-color: var(--brand-deep);
}""")
print('translateY removed:', before != s)

anchor = "/* ---------- 3.2 按钮 · primary（品牌靛蓝实底，全站唯一实心按钮） ----------"
soft = """/* 次级行动：列表行内的轻操作。
   不填充、不描边，默认只有文字 —— 一屏 8 个实心按钮会形成"按钮墙"，
   把视线从数字（成绩单真正的主角）上抢走。 */
body:is([data-theme='book'],[data-theme='journey']) .cp-btn.cp-btn-soft {
  background: transparent;
  border-color: transparent;
  color: var(--brand);
  font-weight: 500;
  padding: 6px 10px;
}
body:is([data-theme='book'],[data-theme='journey']) .cp-btn.cp-btn-soft:hover:not(:disabled) {
  background: var(--brand-soft);
  border-color: transparent;
  color: var(--brand-deep);
}

"""
assert anchor in s
s = s.replace(anchor, soft + anchor, 1)
p.write_text(s, encoding='utf-8')
print('theme ok')

p2 = Path('D:/DSH/frontend/src/views/CoursePickerView.vue')
s2 = p2.read_text(encoding='utf-8')

s2 = s2.replace(""".row-main b {
  font-size: var(--fs-h3);
  font-weight: 600;""", """.row-main b {
  font-size: var(--fs-h2);
  font-weight: 600;
  letter-spacing: -0.005em;""")

s2 = s2.replace(""".row-idx {
  font-size: var(--fs-xs);
  font-weight: 500;""", """.row-idx {
  font-size: var(--fs-xs);
  font-weight: 600;""")

s2 = s2.replace('<div class="cp-sub">一门课 = 一个学科包，换课不改一行代码</div>',
                '<div class="cp-sub">本学期开设的课程 · 选课后进度计入成绩</div>')

s2 = s2.replace(""".rows { border-top: 1px solid var(--paper-300); }""",
""".rows { border-top: 1px solid var(--paper-300); max-width: 1180px; }""")

p2.write_text(s2, encoding='utf-8')
print('cp ok')
