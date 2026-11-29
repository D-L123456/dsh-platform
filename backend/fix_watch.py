import pathlib, re, glob

WATCH_CODE = """watch(() => props.savedAnswers, (answers) => {
  if (!answers?.length) return
  let maxStage = -1
  for (const a of answers) {
    if (a.is_correct && a.stage >= 0 && a.stage <= 2) {
      stageStars[a.stage] = true
      maxStage = Math.max(maxStage, a.stage)
    }
  }
  if (maxStage >= 0) unlockedStage.value = Math.max(unlockedStage.value, maxStage)
}, { immediate: true })
"""

files = sorted(glob.glob(r'D:\codearts\codearts_projects\open2\frontend\src\components\challenge\Task*Stages.vue'))
fixed = []
for f in files:
    p = pathlib.Path(f)
    if p.name == 'Task11Stages.vue':
        continue
    txt = p.read_text('utf-8')
    if 'watch(() => props.savedAnswers' in txt:
        fixed.append(p.name + ': already has watch')
        continue
    lines = txt.splitlines(keepends=False)

    # 1. Add watch import if not present
    import_line_idx = -1
    has_watch_import = False
    for i, l in enumerate(lines):
        m = re.search(r"import\s*\{([^}]+)\}\s*from\s*['\"]vue['\"]", l)
        if m:
            import_line_idx = i
            imports = m.group(1)
            if 'watch' in imports:
                has_watch_import = True
            break

    if import_line_idx >= 0 and not has_watch_import:
        old_line = lines[import_line_idx]
        new_line = old_line.replace('ref,', 'ref, watch,')
        if 'watch' not in new_line:
            new_line = old_line.replace('ref ', 'ref, watch ')
        lines[import_line_idx] = new_line

    # 2. Find savedForStage line and insert watch after it
    inserted = False
    for i, l in enumerate(lines):
        if 'const savedForStage' in l and '=' in l:
            watch_lines = WATCH_CODE.rstrip().splitlines()
            for j, wl in enumerate(watch_lines):
                lines.insert(i + 1 + j, wl)
            inserted = True
            break

    if inserted:
        p.write_text('\n'.join(lines) + '\n', 'utf-8')
        fixed.append(p.name + ': FIXED')
    else:
        fixed.append(p.name + ': FAILED')

for r in fixed:
    print(r)