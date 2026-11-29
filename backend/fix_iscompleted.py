import pathlib, re

p = pathlib.Path(r'D:\codearts\codearts_projects\open2\frontend\src\views\ChallengeView.vue')
txt = p.read_text('utf-8')

# Add :is-completed prop to each Task component usage
# Pattern: after :saved-answers="currentAnswers" line, add :is-completed line
txt = txt.replace(
    '        :saved-answers="currentAnswers"\n        @complete=',
    '        :saved-answers="currentAnswers"\n        :is-completed="completedTasks.has(currentTask.id)"\n        @complete='
)

p.write_text(txt, 'utf-8')
print('Done. Checking count...')
count = txt.count(':is-completed=')
print(f'is-completed occurrences: {count}')