# -*- coding: utf-8 -*-
"""知识图谱加「两级视图」：默认只看章，点开某一章看它下面的节。

原因：一本 27 章 163 节的书，全铺在一屏里每个圆只有 19px，
标题互相压住，一个字都看不清（截图实测）。分两级之后：
  - 全书视图：27 个大圆，一屏读完，就是"这本书的目录"；
  - 章视图：1 个章 + 它下面十几个节，环上排得开；
  - 全部展开：保留原来的整图，用于"看整体结构"。
"""
from pathlib import Path

p = Path("frontend/src/views/BookGraphView.vue")
s = p.read_text(encoding="utf-8")


def rep(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, f"count={s.count(a)} for {a[:70]!r}"
    s = s.replace(a, b)


# ---------------- 1) 状态 ----------------
rep(
    """function onSelect(n: FGNode | null) {
  picked.value = n
}""",
    """function onSelect(n: FGNode | null) {
  picked.value = n
}

// ---------------- 两级视图 ----------------
/**
 * ''    全书：只画章（点开某一章才看节）
 * 'ALL' 全部展开：章 + 节一起画，节点多时会很挤，但能看整体
 * 其他  某个章 id：只画这一章和它下面的节
 */
const drillId = ref('')

const drillName = computed(() => {
  if (drillId.value === 'ALL') return '全部展开'
  if (!drillId.value) return '全书'
  return rawNodes.value.find((n) => n.id === drillId.value)?.name || '章节'
})

/** 当前视图要画哪些节点 */
const visibleRaw = computed<any[]>(() => {
  const all = rawNodes.value
  if (drillId.value === 'ALL') return all
  if (drillId.value) return all.filter((n) => n.id === drillId.value || n.parent === drillId.value)
  return all.filter((n) => !n.parent)
})

/** 点章进章视图，点节看详情 */
function onSelectDrill(n: FGNode | null) {
  picked.value = n
  if (n && (n as any).level === 1 && !drillId.value && rawNodes.value.some((x) => x.parent === n.id)) {
    drillId.value = n.id
    picked.value = null
  }
}""",
)

# ---------------- 2) 节点来源换成 visibleRaw ----------------
rep(
    """const nodes = computed<FGNode[]>(() => {
  const out: FGNode[] = []
  if (!rawNodes.value.length) return out

  for (const n of rawNodes.value) {""",
    """const nodes = computed<FGNode[]>(() => {
  const out: FGNode[] = []
  if (!rawNodes.value.length) return out

  for (const n of visibleRaw.value) {""",
)

rep(
    """const edges = computed<FGEdge[]>(() => {""",
    """const edges = computed<FGEdge[]>(() => {""",
)

# ---------------- 3) 模板：画布上方加面包屑 ----------------
rep(
    """      <section class="bg-stage">
        <div v-if="!rawNodes.length" class="bg-empty">""",
    """      <section class="bg-stage">
        <!-- 面包屑：全书 ⇄ 某一章。没有它，点进去就迷路了 -->
        <div v-if="rawNodes.length" class="bg-crumb">
          <button type="button" class="bg-crumb-back" :disabled="!drillId" @click="drillId = ''; picked = null">
            ← {{ drillId ? '返回全书' : '全书' }}
          </button>
          <span class="bg-crumb-sep">/</span>
          <b>{{ drillName }}</b>
          <span class="bg-crumb-count">
            {{ nodes.length }} 个节点{{ drillId ? '' : ' · 点章展开' }}
          </span>
          <button
            type="button" class="bg-crumb-toggle"
            @click="drillId = drillId === 'ALL' ? '' : 'ALL'; picked = null"
          >
            {{ drillId === 'ALL' ? '只看章' : '全部展开' }}
          </button>
        </div>

        <div v-if="!rawNodes.length" class="bg-empty">""",
)

# ClusterGraph 的 select 换成带下钻的处理
rep(
    """        <ClusterGraph
          v-else
          :nodes="nodes"
          :colors="colors"
          @select="onSelect"
        />""",
    """        <ClusterGraph
          v-else
          :nodes="nodes"
          :colors="colors"
          @select="onSelectDrill"
        />""",
)

# ---------------- 4) 样式 ----------------
rep(
    """.bg-stage { min-width: 0; align-self: stretch; display: flex; flex-direction: column; }""",
    """/* 面包屑 */
.bg-crumb {
  display: flex; align-items: center; gap: 8px;
  padding: 0 2px 8px;
  font-size: var(--fs-sm); color: var(--ink-500);
}
.bg-crumb-back {
  border: 1px solid var(--paper-400); background: var(--paper-50);
  border-radius: var(--r-sm); padding: 3px 10px;
  font-family: inherit; font-size: var(--fs-xs); color: var(--ink-700); cursor: pointer;
}
.bg-crumb-back:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
.bg-crumb-back:disabled { color: var(--ink-400); cursor: default; }
.bg-crumb-sep { color: var(--ink-300); }
.bg-crumb b { font-size: var(--fs-h3); color: var(--ink-900); font-weight: 600; }
.bg-crumb-count { font-size: var(--fs-xs); color: var(--ink-400); font-variant-numeric: tabular-nums; }
.bg-crumb-toggle {
  margin-left: auto;
  border: 1px solid var(--paper-400); background: var(--paper-50);
  border-radius: var(--r-sm); padding: 3px 10px;
  font-family: inherit; font-size: var(--fs-xs); color: var(--ink-700); cursor: pointer;
}
.bg-crumb-toggle:hover { border-color: var(--brand); color: var(--brand); }

.bg-stage { min-width: 0; align-self: stretch; display: flex; flex-direction: column; }""",
)

p.write_text(s, encoding="utf-8")
print("ok, lines:", len(s.splitlines()))
