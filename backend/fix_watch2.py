import pathlib, glob, re

SAVED_ANSWERS_TYPE = "savedAnswers?: { task_id: string; stage: number; sql_code: string; is_correct: boolean }[]"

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

SAVED_FOR_STAGE = "const savedForStage = (stage: number) => props.savedAnswers?.find(a => a.stage === stage)?.sql_code || ''"

files = sorted(glob.glob(r'D:\codearts\codearts_projects\open2\frontend\src\components\challenge\Task*Stages.vue'))

for f in files:
    p = pathlib.Path(f)
    if p.name == 'Task11Stages.vue':
        print(f'{p.name}: SKIP (already fixed)')
        continue
    if p.name == 'Task13Stages.vue':
        # Already has watch added
        print(f'{p.name}: SKIP (already has watch)')
        continue

    txt = p.read_text('utf-8')
    if 'watch(() => props.savedAnswers' in txt:
        print(f'{p.name}: SKIP (already has watch)')
        continue

    lines = txt.splitlines(keepends=False)
    changed = []

    # 1. Add 'watch' to vue import
    for i, l in enumerate(lines):
        m = re.search(r"(import\s*\{)([^}]+)(\}\s*from\s*['\"]vue['\"])", l)
        if m:
            imports = m.group(2)
            if 'watch' not in imports:
                new_imports = imports.rstrip() + ', watch'
                lines[i] = f"import {{{new_imports}}}{m.group(3)}"
                changed.append('added watch import')
            break

    # 2. Check if savedAnswers prop exists
    has_saved_answers = 'savedAnswers' in txt
    has_props = 'defineProps' in txt

    if not has_saved_answers:
        if has_props:
            # Add savedAnswers to existing defineProps
            for i, l in enumerate(lines):
                if 'defineProps<' in l:
                    # Insert savedAnswers prop before the closing >()
                    # Find the line with }>()
                    for j in range(i, min(i+10, len(lines))):
                        if '}>()' in lines[j]:
                            # Insert before }>()
                            lines[j] = lines[j].replace('}>()', '  ' + SAVED_ANSWERS_TYPE + '\n}>()')
                            changed.append('added savedAnswers to existing props')
                            break
                    break
        else:
            # No defineProps at all - add it before defineEmits
            for i, l in enumerate(lines):
                if 'defineEmits' in l:
                    props_code = f"const props = defineProps{{\n  {SAVED_ANSWERS_TYPE}\n}}>()"
                    lines.insert(i, props_code)
                    changed.append('added defineProps with savedAnswers')
                    break

    # 3. Add savedForStage helper if not present
    if 'savedForStage' not in txt:
        # Insert after unlockedStage line
        for i, l in enumerate(lines):
            if 'const unlockedStage = ref(' in l:
                lines.insert(i + 1, SAVED_FOR_STAGE)
                changed.append('added savedForStage')
                break

    # 4. Add watch logic after stageStars/allComplete definition
    # Find the best insertion point: after "const allComplete" or after "const stageStars"
    inserted = False
    for i, l in enumerate(lines):
        if 'const allComplete = computed' in l:
            watch_lines = WATCH_CODE.rstrip().splitlines()
            for j, wl in enumerate(watch_lines):
                lines.insert(i + 1 + j, wl)
            changed.append('added watch after allComplete')
            inserted = True
            break

    if not inserted:
        for i, l in enumerate(lines):
            if 'const stageStars = reactive' in l:
                watch_lines = WATCH_CODE.rstrip().splitlines()
                for j, wl in enumerate(watch_lines):
                    lines.insert(i + 1 + j, wl)
                changed.append('added watch after stageStars')
                inserted = True
                break

    if changed:
        p.write_text('\n'.join(lines) + '\n', 'utf-8')
        print(f'{p.name}: FIXED ({", ".join(changed)})')
    else:
        print(f'{p.name}: NO CHANGES')