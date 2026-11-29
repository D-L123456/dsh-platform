# -*- coding: utf-8 -*-
"""知识图谱页做减法 + 加搜索。

砍掉的：
- 图例色条（章名就标在节点旁边，图例是重复信息，还占一整行）
- 「全部展开」视图（163 个节点摊一屏必然不可读，这个模式本身就是错的）
- 面包屑里的统计和切换按钮，只留「返回」

加上的（解决"知识点多了怎么办"）：
- **搜索直达**：输入关键字 → 列出匹配的知识点及其所在章 → 点一条
  自动下钻到那章并高亮。节点再多也不怕，因为永远不需要"同时看全部"，
  只需要"快速定位某一个"。
"""
from pathlib import Path

p = Path("frontend/src/views/BookGraphView.vue")
s = p.read_text(encoding="utf-8")


def rep(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, f"count={s.count(a)} for {a[:70]!r}"
    s = s.replace(a, b)


# ---------------- 1) Search 图标 ----------------
rep(
    "import { BookOpen, FileText, Loader2, ScanText, Upload } from 'lucide-vue-next'",
    "import { BookOpen, FileText, Loader2, ScanText, Search, Upload } from 'lucide-vue-next'",
)

# ---------------- 2) 去掉 ALL 模式，加搜索 ----------------
rep(
    """// ---------------- 两级视图 ----------------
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
})""",
    """// ---------------- 两级视图 ----------------
/**
 * ''    全书：只画章（点开某一章才看节）
 * 其他  某个章 id：只画这一章和它下面的节
 *
 * 刻意不做"全部展开"：163 个节点摊在一屏上每个名字只有 11px，
 * 这不是布局问题，是"同时看全部"这个需求本身不成立 ——
 * 看全部用搜索定位，看局部用下钻，两层就够了。
 */
const drillId = ref('')

const drillName = computed(() => {
  if (!drillId.value) return '全书'
  return rawNodes.value.find((n) => n.id === drillId.value)?.name || '章节'
})

/** 当前视图要画哪些节点 */
const visibleRaw = computed<any[]>(() => {
  const all = rawNodes.value
  if (drillId.value) return all.filter((n) => n.id === drillId.value || n.parent === drillId.value)
  return all.filter((n) => !n.parent)
})

// ---------------- 搜索直达 ----------------
/**
 * 知识点多了以后，"找某个知识点"靠眼睛扫图是不现实的。
 * 搜索 → 结果里带所属章 → 点一下直接下钻高亮，这是唯一可扩展的路径。
 */
const kw = ref('')
const searching = computed(() => kw.value.trim().length > 0)

const searchResults = computed(() => {
  const key = kw.value.trim()
  if (!key) return []
  const out: Array<{ node: any; chapterName: string }> = []
  for (const n of rawNodes.value) {
    const hit = n.name.includes(key) || (n.description || '').includes(key)
    if (!hit) continue
    const chap = chapterOf.value.get(n.id)
    out.push({
      node: n,
      chapterName: n.parent
        ? rawNodes.value.find((c) => c.id === n.parent)?.name || ''
        : groupNameOf(groupKeyOf(n)),
    })
    if (out.length >= 8) break
  }
  return out
})

function goResult(item: { node: any }) {
  const n = item.node
  kw.value = ''
  const target = n.parent || n.id
  drillId.value = target
  // 在下钻后的节点列表里找到同一个节点，让径向树高亮它
  const fg = nodes.value.find((x) => x.id === n.id)
  picked.value = fg || null
}

function onSearchKey(e: KeyboardEvent) {
  if (e.key === 'Enter' && searchResults.value.length) {
    goResult(searchResults.value[0])
  } else if (e.key === 'Escape') {
    kw.value = ''
  }
}""",
)

# ---------------- 3) 页头加搜索框 ----------------
rep(
    """      <div class="bg-tools">
        <button
          v-if="isTeacher" type="button" title="导入教材，按章节自动生成图谱\"""",
    """      <!-- 搜索直达：知识点多了以后，这是唯一可扩展的"找"的路径 -->
      <div v-if="rawNodes.length" class="bg-search">
        <Search :size="14" class="bg-search-ico" />
        <input
          v-model="kw"
          class="bg-search-input"
          type="text"
          placeholder="搜索知识点，回车直达"
          @keydown="onSearchKey"
        />
        <div v-if="searching && searchResults.length" class="bg-search-dd">
          <button
            v-for="r in searchResults"
            :key="r.node.id"
            type="button"
            class="bg-search-item"
            @click="goResult(r)"
          >
            <b>{{ r.node.name }}</b>
            <span>{{ r.chapterName }}</span>
          </button>
        </div>
        <div v-else-if="searching" class="bg-search-dd">
          <span class="bg-search-none">没有匹配「{{ kw.trim() }}」的知识点</span>
        </div>
      </div>

      <div class="bg-tools">
        <button
          v-if="isTeacher" type="button" title="导入教材，按章节自动生成图谱\"",
)
p.write_text(s, encoding="utf-8")
print("part1 ok")
