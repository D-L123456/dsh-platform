# -*- coding: utf-8 -*-
"""P0 前端：StatsStudio 变成可嵌入、可按班/全课切换的看板。"""
import io

P = r'D:\DSH\frontend\src\views\StatsStudio.vue'
s = io.open(P, encoding='utf-8').read()


def rep(old, new, tag):
    global s
    assert s.count(old) == 1, f'{tag}: count={s.count(old)}'
    s = s.replace(old, new, 1)
    print('ok', tag)


rep("""import { computed, onMounted, ref } from 'vue'""",
    """import { computed, onMounted, ref, watch } from 'vue'""", 'import watch')

rep("""const courseId = computed(() => String(route.params.courseId || ''))""",
    """const props = defineProps<{
  /** 嵌入「班级详情」时由父组件传课程 / 班级；独立打开时从路由取 */
  courseId?: string
  classId?: number
  /** 嵌入态：隐藏自己的页头、流程条与编辑动作 */
  embedded?: boolean
}>()
const courseId = computed(() => props.courseId || String(route.params.courseId || ''))
/** 默认按班看；可切到整门课汇总 */
const scope = ref<'class' | 'course'>(props.classId ? 'class' : 'course')
const activeClassId = computed(() => scope.value === 'class' ? props.classId : undefined)
function setScope(next: 'class' | 'course') {
  if (scope.value === next) return
  scope.value = next
  load()
}""", 'props + scope')

rep("""    const { data: d } = await api.get(`/admin/${courseId.value}/stats/overview`)""",
    """    const { data: d } = await api.get(`/admin/${courseId.value}/stats/overview`, {
      params: activeClassId.value ? { class_id: activeClassId.value } : {},
    })""", 'load with class_id')

rep("""function analyzeOutcomes() {""",
    """watch(() => props.classId, (v) => {
  scope.value = v ? 'class' : 'course'
  load()
})

function analyzeOutcomes() {""", 'watch classId')

# 模板：独立页头与流程条只在非嵌入态出现，嵌入态给一条范围切换
rep("""    <header class="db-head">""", """    <header v-if="!embedded" class="db-head">""", 'head only standalone')

rep("""    <FlowSteps current="stats" />""",
    """    <FlowSteps v-if="!embedded" current="stats" />

    <div v-if="embedded" class="db-scope">
      <span class="db-scope-label">学情范围</span>
      <button type="button" :class="{ on: scope === 'class' }" :disabled="!classId" @click="setScope('class')">本班</button>
      <button type="button" :class="{ on: scope === 'course' }" @click="setScope('course')">全课汇总</button>
      <button class="db-scope-refresh" type="button" @click="load">刷新</button>
      <span class="db-scope-hint">
        {{ scope === 'class' ? `只统计「${data?.class_name || '本班'}」成员` : '统计这门课全部学生' }}
      </span>
    </div>""", 'scope bar')

# 样式追加到最后一个 style 块
assert s.rstrip().endswith('</style>'), 'style block anchor'
scope_css = """
/* 嵌入班级详情时的范围切换条 */
.db-scope {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin-bottom: 12px; padding: 8px 12px;
  background: var(--paper-100); border: 1px solid var(--paper-400); border-radius: var(--r-sm);
}
.db-scope-label { font-size: 11.5px; color: var(--ink-400); margin-right: 2px; }
.db-scope button {
  padding: 5px 13px; border-radius: 999px; cursor: pointer; font: inherit; font-size: 12px;
  border: 1px solid var(--paper-400); background: var(--paper-50); color: var(--ink-500);
}
.db-scope button.on {
  background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600;
}
.db-scope button:disabled { opacity: 0.45; cursor: default; }
.db-scope .db-scope-refresh { margin-left: 6px; background: transparent; }
.db-scope-hint { margin-left: auto; font-size: 11.5px; color: var(--ink-400); }
"""
idx = s.rfind('</style>')
s = s[:idx] + scope_css + '\n' + s[idx:]
print('ok scope css')

io.open(P, 'w', encoding='utf-8').write(s)
print('StatsStudio.vue written')
