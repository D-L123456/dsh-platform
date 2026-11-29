"""全局数据动效改造脚本（幂等、可重放）。

规则来自 tools/ 盘点报告：只对「静态展示型」数字与进度条加动效，
实时值 / v-model / 计时器 / SSE / 自带 rAF 与 infinite 动画的列表一律不动。
每条替换都断言锚点唯一；若 new 已存在则视为已应用并跳过，可重复执行。

用法： D:/python/python.exe tools/apply_fx.py [--check]
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "frontend" / "src"
V = ROOT / "views"
C = ROOT / "components"
IMPORT = "import FxNumber from '@/components/common/FxNumber.vue'"

# (文件, 原文, 新文)。原文必须是文件中唯一出现的精确片段。
RULES: list[tuple[Path, str, str]] = []


def add(path: Path, old: str, new: str) -> None:
    RULES.append((path, old, new))


# --------------------------------------------------------------------------- 能力页
add(V / "CapabilityView.vue",
    '<span>总分 {{ progress?.reward_score ?? 0 }}</span>',
    '<span>总分 <FxNumber :value="Number(progress?.reward_score ?? 0)" /></span>')
add(V / "CapabilityView.vue",
    '<div v-for="(d, i) in dims" :key="d.id" class="p-legend-item" :title="d.name">',
    '<div v-for="(d, i) in dims" :key="d.id" class="p-legend-item fx-rise" :title="d.name" :style="{ \'--fx-i\': i }">')
add(V / "CapabilityView.vue",
    '<div class="p-legend-fill" :style="{ width: Math.max(0, d.score) + \'%\' }" />',
    '<div class="p-legend-fill fx-bar" :style="{ width: Math.max(0, d.score) + \'%\' }" />')
add(V / "CapabilityView.vue",
    '<span class="p-legend-val">{{ d.score }}</span>',
    '<span class="p-legend-val"><FxNumber :value="Number(d.score)" /></span>')
add(V / "CapabilityView.vue",
    'v-for="slot in cornerCats"',
    'v-for="(slot, si) in cornerCats"')
add(V / "CapabilityView.vue",
    'class="p-5c-card"',
    'class="p-5c-card fx-pop"')
add(V / "CapabilityView.vue",
    ':class="[slot.cls, slot.pos]"\n              role="button"',
    ':class="[slot.cls, slot.pos]"\n              :style="{ \'--fx-i\': si }"\n              role="button"')
add(V / "CapabilityView.vue",
    '<span class="p-5c-score" :class="scoreClass(itemScore(o))">{{ itemScore(o) }}%</span>',
    '<span class="p-5c-score" :class="scoreClass(itemScore(o))"><FxNumber :value="itemScore(o)" suffix="%" /></span>')
add(V / "CapabilityView.vue",
    '<i class="p-5c-fill" :class="scoreClass(itemScore(o))" :style="{ width: itemScore(o) + \'%\' }" />',
    '<i class="p-5c-fill fx-bar" :class="scoreClass(itemScore(o))" :style="{ width: itemScore(o) + \'%\' }" />')
add(V / "CapabilityView.vue",
    '<div v-for="o in openCatData.items" :key="o.id" class="p-detail-item" :class="{ done: o.unlocked }">',
    '<div v-for="(o, oi) in openCatData.items" :key="o.id" class="p-detail-item fx-rise" :class="{ done: o.unlocked }" :style="{ \'--fx-i\': oi }">')
add(V / "CapabilityView.vue",
    '<span class="p-detail-score" :class="scoreClass(itemScore(o))">{{ o.unlocked ? \'已达成\' : itemScore(o) + \'%\' }}</span>',
    '<span class="p-detail-score" :class="scoreClass(itemScore(o))"><template v-if="o.unlocked">已达成</template><FxNumber v-else :value="itemScore(o)" suffix="%" /></span>')
add(V / "CapabilityView.vue",
    '<div class="p-detail-bar"><i :style="{ width: itemScore(o) + \'%\' }" /></div>',
    '<div class="p-detail-bar"><i class="fx-bar" :style="{ width: itemScore(o) + \'%\' }" /></div>')

# --------------------------------------------------------------------------- 学情看板
S = V / "StatsStudio.vue"
add(S, '共 {{ data?.students_total ?? 0 }} 名学生 · {{ data?.tasks_total ?? 0 }} 个任务',
    '共 <FxNumber :value="Number(data?.students_total ?? 0)" /> 名学生 · <FxNumber :value="Number(data?.tasks_total ?? 0)" /> 个任务')
add(S, '<li v-for="a in data.ability" :key="a.id">',
    '<li v-for="(a, ai) in data.ability" :key="a.id" class="fx-rise" :style="{ \'--fx-i\': ai }">')
add(S, '<span class="db-legend-bar"><i :style="{ width: a.avg + \'%\' }"></i></span>',
    '<span class="db-legend-bar"><i class="fx-bar" :style="{ width: a.avg + \'%\' }"></i></span>')
add(S, '<b>{{ a.avg }}</b>', '<b><FxNumber :value="Number(a.avg)" /></b>')
add(S, '<div v-for="t in data.tasks" :key="t.id" class="db-prog-row">',
    '<div v-for="(t, ti) in data.tasks" :key="t.id" class="db-prog-row fx-rise" :style="{ \'--fx-i\': ti }">')
add(S, '<i :class="rateLevel(t.rate)" :style="{ width: (t.rate > 0 ? Math.max(2, t.rate) : 0) + \'%\' }"></i>',
    '<i class="fx-bar" :class="rateLevel(t.rate)" :style="{ width: (t.rate > 0 ? Math.max(2, t.rate) : 0) + \'%\' }"></i>')
add(S, '<div v-for="g in outcomeGroupsShown" :key="g.id" class="db-out-group">',
    '<div v-for="(g, gi) in outcomeGroupsShown" :key="g.id" class="db-out-group fx-rise" :style="{ \'--fx-i\': gi }">')
add(S, '<span class="db-out-avg">{{ Math.round(g.items.reduce((n, o) => n + o.rate, 0) / g.items.length) }}%</span>',
    '<span class="db-out-avg"><FxNumber :value="Math.round(g.items.reduce((n, o) => n + o.rate, 0) / g.items.length)" suffix="%" /></span>')
add(S, '<div v-for="o in shownItems(g)" :key="o.id" class="db-out-row" :title="',
    '<div v-for="(o, oi) in shownItems(g)" :key="o.id" class="db-out-row fx-rise" :style="{ \'--fx-i\': oi }" :title="')
add(S, '<i :class="rateLevel(o.rate)" :style="{ width: Math.max(2, o.rate) + \'%\' }"></i>',
    '<i class="fx-bar" :class="rateLevel(o.rate)" :style="{ width: Math.max(2, o.rate) + \'%\' }"></i>')
add(S, '<span class="db-out-rate" :class="rateLevel(o.rate)">{{ o.rate }}%</span>',
    '<span class="db-out-rate" :class="rateLevel(o.rate)"><FxNumber :value="Number(o.rate)" suffix="%" /></span>')
add(S, '{{ studentRow.name }} · 完成 {{ studentRow.done }} 个任务 · 总分 {{ studentRow.score }}',
    '{{ studentRow.name }} · 完成 <FxNumber :value="Number(studentRow.done)" /> 个任务 · 总分 <FxNumber :value="Number(studentRow.score)" />')
add(S, '<li v-for="(r, i) in data.ranking" :key="r.user_id" :class="{ top: Number(i) < 3 }">',
    '<li v-for="(r, i) in data.ranking" :key="r.user_id" class="fx-rise" :class="{ top: Number(i) < 3 }" :style="{ \'--fx-i\': i }">')
add(S, '<b class="db-rank-score">{{ r.score }}</b>',
    '<b class="db-rank-score"><FxNumber :value="Number(r.score)" /></b>')
add(S, '按正确率从低到高（共 {{ data.items_total }} 题有作答）',
    '按正确率从低到高（共 <FxNumber :value="Number(data.items_total)" /> 题有作答）')
add(S, '<div v-for="it in data.items.slice(0, 12)" :key="it.id" class="db-item-row" :title="',
    '<div v-for="(it, ii) in data.items.slice(0, 12)" :key="it.id" class="db-item-row fx-rise" :style="{ \'--fx-i\': ii }" :title="')
add(S, '<i :class="{ low: it.correct_rate < 40 }" :style="{ width: it.correct_rate + \'%\' }"></i>',
    '<i class="fx-bar" :class="{ low: it.correct_rate < 40 }" :style="{ width: it.correct_rate + \'%\' }"></i>')
add(S, '<span class="db-item-rate">{{ it.correct_rate }}%</span>',
    '<span class="db-item-rate"><FxNumber :value="Number(it.correct_rate)" suffix="%" /></span>')

# --------------------------------------------------------------------------- 排行榜
add(V / "LeaderboardView.vue",
    '<tr v-for="item in paged" :key="item.user_id" class="user-row" :class="{ me: item.is_me }">',
    '<tr v-for="(item, ri) in paged" :key="item.user_id" class="user-row fx-fade" :class="{ me: item.is_me }" :style="{ \'--fx-i\': ri }">')
add(V / "LeaderboardView.vue",
    '<td class="score-cell total-cell" :style="{ background: levelColor(0) }">{{ rowTotal(item.task_scores) }}</td>',
    '<td class="score-cell total-cell" :style="{ background: levelColor(0) }"><FxNumber :value="rowTotal(item.task_scores)" /></td>')

# --------------------------------------------------------------------------- 班级详情
add(V / "ClassDetailView.vue",
    '<p>{{ cls?.course_name || \'课程加载中\' }} · {{ cls?.member_count ?? 0 }} 名学生</p>',
    '<p>{{ cls?.course_name || \'课程加载中\' }} · <FxNumber :value="Number(cls?.member_count ?? 0)" /> 名学生</p>')
add(V / "ClassDetailView.vue",
    '<tr v-for="(m, i) in cls.members" :key="m.user_id">',
    '<tr v-for="(m, i) in cls.members" :key="m.user_id" class="fx-fade" :style="{ \'--fx-i\': i }">')
add(V / "ClassDetailView.vue",
    '<i :style="{ width: Math.max(2, m.progress || 0) + \'%\' }"></i>',
    '<i class="fx-bar" :style="{ width: Math.max(2, m.progress || 0) + \'%\' }"></i>')
add(V / "ClassDetailView.vue",
    '<em>{{ m.progress || 0 }}%</em>',
    '<em><FxNumber :value="Number(m.progress || 0)" suffix="%" /></em>')

# --------------------------------------------------------------------------- 跨课程能力骰
add(V / "AbilityAtlasView.vue",
    '<span class="dc-face-avg">{{ f.avg }}<i>%</i></span>',
    '<span class="dc-face-avg"><FxNumber :value="Number(f.avg)" /><i>%</i></span>')
add(V / "AbilityAtlasView.vue",
    '<i :style="{ background: f.color }" />{{ f.course.name }}<b>{{ f.avg }}%</b>',
    '<i :style="{ background: f.color }" />{{ f.course.name }}<b><FxNumber :value="Number(f.avg)" suffix="%" /></b>')
add(V / "AbilityAtlasView.vue",
    'v-for="f in faces.filter((x) => !x.locked)"',
    'v-for="(f, fi) in faces.filter((x) => !x.locked)"')
add(V / "AbilityAtlasView.vue",
    'class="dc-chip"\n          @click="router.push(\'/capability/\' + f.course.id)"',
    'class="dc-chip fx-fade"\n          :style="{ \'--fx-i\': fi }"\n          @click="router.push(\'/capability/\' + f.course.id)"')

# --------------------------------------------------------------------------- 选课进度
add(V / "CoursePickerView.vue",
    '<div class="bar"><i :style="{ width: (c.progress_percent ?? 0) + \'%\' }" /></div>',
    '<div class="bar"><i class="fx-bar" :style="{ width: (c.progress_percent ?? 0) + \'%\' }" /></div>')
add(V / "CoursePickerView.vue",
    '<span class="row-pct">{{ c.progress_percent ?? 0 }}<i>%</i></span>',
    '<span class="row-pct"><FxNumber :value="Number(c.progress_percent ?? 0)" /><i>%</i></span>')

# --------------------------------------------------------------------------- 教师端关卡报告
add(V / "LevelStudio.vue",
    '<b>{{ o.match }}%</b>',
    '<b><FxNumber :value="Number(o.match)" suffix="%" /></b>')
add(V / "LevelStudio.vue",
    '{{ reports[t.id].composite ?? reports[t.id].score }} 分',
    '<FxNumber :value="Number(reports[t.id].composite ?? reports[t.id].score)" /> 分')
add(V / "LevelStudio.vue",
    '<div class="lv-metric"><b>{{ reportOpen.score }}</b><span>答题得分</span></div>',
    '<div class="lv-metric fx-pop" :style="{ \'--fx-i\': 0 }"><b><FxNumber :value="Number(reportOpen.score)" /></b><span>答题得分</span></div>')
add(V / "LevelStudio.vue",
    '<div class="lv-metric"><b>{{ reportOpen.answered }}/{{ reportOpen.total }}</b><span>已答/总题</span></div>',
    '<div class="lv-metric fx-pop" :style="{ \'--fx-i\': 1 }"><b><FxNumber :value="Number(reportOpen.answered)" />/{{ reportOpen.total }}</b><span>已答/总题</span></div>')
add(V / "LevelStudio.vue",
    '<div class="lv-metric"><b>{{ reportOpen.wrong_count ?? 0 }}</b><span>错误次数</span></div>',
    '<div class="lv-metric fx-pop" :style="{ \'--fx-i\': 2 }"><b><FxNumber :value="Number(reportOpen.wrong_count ?? 0)" /></b><span>错误次数</span></div>')
add(V / "LevelStudio.vue",
    '<div class="lv-metric lv-metric-hi"><b>{{ reportOpen.composite ?? reportOpen.score }}</b><span>综合评分</span></div>',
    '<div class="lv-metric lv-metric-hi fx-pop" :style="{ \'--fx-i\': 3 }"><b><FxNumber :value="Number(reportOpen.composite ?? reportOpen.score)" /></b><span>综合评分</span></div>')

# --------------------------------------------------------------------------- 单题得分
add(C / "challenge" / "StageRunner.vue",
    '本题得分 {{ effectiveVerdict.score }} / 100',
    '本题得分 <FxNumber :value="Number(effectiveVerdict.score)" /> / 100')

# --------------------------------------------------------------------------- 闯关页（二期）
# 边界：pp-guide-card 自带 ppGuideIn、pp-result 自带 pp-rise，容器本身不叠动效；
# cosmos 的 transform:none !important 只命中 pp-stage-tab / qt-option，与下列元素无关。
# 禁止：holoAnswered（实时累加）、durationText/wrongText/compositeText（已格式化字符串）、
#       holo-q 题目区（含 v-model）、pp-level-chip（hover transform !important）。
P = V / "PackPlayView.vue"
add(P, 'v-for="c in holoMatchCats"', 'v-for="(c, ci) in holoMatchCats"')
add(P,
    'class="pp-match-card"\n                :style="{ \'--m\': c.color }"',
    'class="pp-match-card fx-fade"\n                :style="{ \'--m\': c.color, \'--fx-i\': ci }"')
add(P,
    '<div class="pp-match-row"><span>{{ o.title }}</span><b>{{ o.match }}%</b></div>',
    '<div class="pp-match-row"><span>{{ o.title }}</span><b><FxNumber :value="Number(o.match)" suffix="%" /></b></div>')
add(P,
    '<div class="pp-match-bar"><i :style="{ width: o.match + \'%\' }"></i></div>',
    '<div class="pp-match-bar"><i class="fx-bar" :style="{ width: o.match + \'%\' }"></i></div>')
add(P,
    '{{ taskState.completed ? \'已通关 · \' + taskState.score + \' 分\' : \'未通关\' }}',
    '<template v-if="taskState.completed">已通关 · <FxNumber :value="Number(taskState.score)" /> 分</template><template v-else>未通关</template>')
add(P,
    '· 已答 {{ reportMeta?.answered ?? answeredIds.size }}/{{ reportMeta?.total ?? currentItems.length }} 题',
    '· 已答 <FxNumber :value="Number(reportMeta?.answered ?? answeredIds.size)" />/<FxNumber :value="Number(reportMeta?.total ?? currentItems.length)" /> 题')
add(P,
    '<div class="pp-metric"><b>{{ durationText }}</b><span>本次用时</span></div>',
    '<div class="pp-metric fx-fade" :style="{ \'--fx-i\': 0 }"><b>{{ durationText }}</b><span>本次用时</span></div>')
add(P,
    '<div class="pp-metric"><b>{{ wrongText }}</b><span>错误次数</span></div>',
    '<div class="pp-metric fx-fade" :style="{ \'--fx-i\': 1 }"><b>{{ wrongText }}</b><span>错误次数</span></div>')
add(P,
    '<div class="pp-metric hi"><b>{{ compositeText }}</b><span>综合评分</span></div>',
    '<div class="pp-metric hi fx-fade" :style="{ \'--fx-i\': 2 }"><b>{{ compositeText }}</b><span>综合评分</span></div>')
add(P,
    '<div v-for="t in levelReport.tasks" :key="t.task_id" class="pp-lt-row">',
    '<div v-for="(t, li) in levelReport.tasks" :key="t.task_id" class="pp-lt-row fx-fade" :style="{ \'--fx-i\': li }">')
add(P,
    '本阶段 {{ doneScore }} 分',
    '本阶段 <FxNumber :value="Number(doneScore)" /> 分')
add(P,
    '<template v-if="doneTaskCompleted"> · 任务总分 {{ taskState?.score ?? doneScore }}</template>',
    '<template v-if="doneTaskCompleted"> · 任务总分 <FxNumber :value="Number(taskState?.score ?? doneScore)" /></template>')
add(P,
    'v-for="t in activeLevel.tasks || []"\n              :key="\'rep\' + t.id"\n              class="pp-report-row"',
    'v-for="(t, ri) in activeLevel.tasks || []"\n              :key="\'rep\' + t.id"\n              class="pp-report-row fx-fade"')
add(P,
    ':class="{ ok: completedTasks.includes(t.id) }"\n              type="button"\n              :disabled="!completedTasks.includes(t.id)"',
    ':class="{ ok: completedTasks.includes(t.id) }"\n              :style="{ \'--fx-i\': ri }"\n              type="button"\n              :disabled="!completedTasks.includes(t.id)"')


def main() -> int:
    check_only = "--check" in sys.argv
    by_file: dict[Path, list[tuple[str, str]]] = {}
    for path, old, new in RULES:
        by_file.setdefault(path, []).append((old, new))

    total_applied = total_skipped = 0
    for path, rules in by_file.items():
        if not path.exists():
            raise SystemExit("文件不存在: " + str(path))
        text = path.read_text(encoding="utf-8")
        original = text
        applied = skipped = 0
        for idx, (old, new) in enumerate(rules, 1):
            if old in text:
                count = text.count(old)
                if count != 1:
                    raise SystemExit(
                        "锚点不唯一 %s #%d count=%d\n  %r" % (path.name, idx, count, old[:120])
                    )
                text = text.replace(old, new, 1)
                applied += 1
            elif new in text:
                skipped += 1
            else:
                raise SystemExit(
                    "锚点缺失 %s #%d\n  %r" % (path.name, idx, old[:160])
                )
        # 用到 FxNumber 的文件补 import（在 <script setup> 后插一行）
        needs_import = any("<FxNumber" in new for _, new in rules)
        if needs_import and IMPORT not in text:
            tag = '<script setup lang="ts">'
            if text.count(tag) != 1:
                raise SystemExit("script setup 标签不唯一: " + path.name)
            text = text.replace(tag, tag + "\n" + IMPORT, 1)
            applied += 1
        elif needs_import:
            skipped += 1
        if not check_only and text != original:
            path.write_text(text, encoding="utf-8")
        total_applied += applied
        total_skipped += skipped
        print("%-28s applied=%-3d already=%-3d" % (path.name, applied, skipped))
    print("TOTAL applied=%d already=%d files=%d %s"
          % (total_applied, total_skipped, len(by_file), "(check only)" if check_only else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
