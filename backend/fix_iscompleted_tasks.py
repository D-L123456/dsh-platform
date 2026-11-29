import pathlib, glob, re

files = sorted(glob.glob(r'D:\codearts\codearts_projects\open2\frontend\src\components\challenge\Task*Stages.vue'))

for f in files:
    p = pathlib.Path(f)
    txt = p.read_text('utf-8')
    lines = txt.splitlines(keepends=False)
    changed = []

    # 1. Add isCompleted to props
    if 'isCompleted' in txt:
        changed.append('already has isCompleted')
    else:
        # Find defineProps or defineEmits
        has_props = 'defineProps' in txt
        if has_props:
            # Add isCompleted to existing props
            for i, l in enumerate(lines):
                if 'defineProps<' in l:
                    # Find the closing }> and add before it
                    for j in range(i, min(i + 10, len(lines))):
                        if '}>()' in lines[j]:
                            lines[j] = lines[j].replace('}>()', '  isCompleted?: boolean\n}>()')
                            changed.append('added isCompleted to props')
                            break
                    break
        else:
            # No defineProps - add before defineEmits
            for i, l in enumerate(lines):
                if 'defineEmits' in l:
                    lines.insert(i, "const props = defineProps<{ isCompleted?: boolean }>()")
                    changed.append('added defineProps with isCompleted')
                    break

    # 2. Add initialization logic after unlockedStage
    if 'props.isCompleted' in txt:
        changed.append('already uses isCompleted')
    else:
        for i, l in enumerate(lines):
            if l.strip() == 'const unlockedStage = ref(0)':
                lines[i] = 'const unlockedStage = ref(props.isCompleted ? 2 : 0)'
                changed.append('init unlockedStage from isCompleted')
                break

    # 3. Also restore stageStars from savedAnswers on mount (for showing stars)
    # Add watch if not already present
    if 'watch(() => props.savedAnswers' not in txt:
        # Need watch import
        for i, l in enumerate(lines):
            m = re.search(r"(import\s*\{)([^}]+)(\}\s*from\s*['\"]vue['\"])", l)
            if m:
                imports = m.group(2)
                if 'watch' not in imports:
                    new_imports = imports.rstrip() + ', watch'
                    lines[i] = f"import {{{new_imports}}}{m.group(3)}"
                    changed.append('added watch import')
                break

        # Add savedAnswers prop if not present
        if 'savedAnswers' not in txt:
            has_props2 = 'defineProps' in '\n'.join(lines)
            if has_props2:
                for i, l in enumerate(lines):
                    if 'defineProps<' in l:
                        for j in range(i, min(i + 10, len(lines))):
                            if '}>()' in lines[j]:
                                sa_type = "savedAnswers?: { task_id: string; stage: number; sql_code: string; is_correct: boolean }[]"
                                lines[j] = lines[j].replace('}>()', '  ' + sa_type + '\n}>()')
                                changed.append('added savedAnswers prop')
                                break
                        break

        # Add savedForStage if not present
        if 'savedForStage' not in '\n'.join(lines):
            for i, l in enumerate(lines):
                if 'const unlockedStage' in l:
                    lines.insert(i + 1, "const savedForStage = (stage: number) => props.savedAnswers?.find(a => a.stage === stage)?.sql_code || ''")
                    changed.append('added savedForStage')
                    break

        # Add watch after allComplete or stageStars
        watch_code = [
            "watch(() => props.savedAnswers, (answers) => {",
            "  if (!answers?.length) return",
            "  let maxStage = -1",
            "  for (const a of answers) {",
            "    if (a.is_correct && a.stage >= 0 && a.stage <= 2) {",
            "      stageStars[a.stage] = true",
            "      maxStage = Math.max(maxStage, a.stage)",
            "    }",
            "  }",
            "  if (maxStage >= 0) unlockedStage.value = Math.max(unlockedStage.value, maxStage)",
            "}, { immediate: true })"
        ]
        inserted = False
        for i, l in enumerate(lines):
            if 'const allComplete = computed' in l:
                for j, wl in enumerate(watch_code):
                    lines.insert(i + 1 + j, wl)
                changed.append('added watch')
                inserted = True
                break
        if not inserted:
            for i, l in enumerate(lines):
                if 'const stageStars = reactive' in l:
                    for j, wl in enumerate(watch_code):
                        lines.insert(i + 1 + j, wl)
                    changed.append('added watch after stageStars')
                    break

    if changed:
        p.write_text('\n'.join(lines) + '\n', 'utf-8')
        print(f'{p.name}: {", ".join(changed)}')
    else:
        print(f'{p.name}: no changes needed')