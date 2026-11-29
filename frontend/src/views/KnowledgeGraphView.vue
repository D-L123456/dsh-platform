<template>
  <div class="kg">
    <!-- 顶部：返回 + 上下文（极简单行，不做大页头） -->
    <header class="kg-head">
      <button class="kg-back" type="button" @click="goBack">← 返回闯关</button>
      <div class="kg-title">
        <h1>知识图谱</h1>
        <p v-if="contextText">{{ contextText }}</p>
      </div>
      <div class="kg-legend">
        <span class="kg-lg"><i class="kg-sw kg-sw-focus" />本任务涉及</span>
        <span class="kg-lg"><i class="kg-sw kg-sw-done" />已掌握</span>
        <span class="kg-lg"><i class="kg-sw kg-sw-dim" />能力维度</span>
      </div>
    </header>

    <p v-if="error" class="kg-error">{{ error }}</p>
    <p v-else-if="loading" class="kg-loading">正在加载知识图谱…</p>

    <main v-else class="kg-body">
      <!-- 图谱区：SVG 连线层 + HTML 节点层 -->
      <section class="kg-stage">
        <div class="kg-canvas" :style="{ width: canvasW + 'px', height: canvasH + 'px' }">
          <svg class="kg-links" :viewBox="`0 0 ${canvasW} ${canvasH}`" aria-hidden="true">
            <path
              v-for="e in linkPaths"
              :key="e.key"
              :d="e.d"
              class="kg-link"
              :class="{ 'kg-link-focus': e.focus }"
            />
          </svg>
          <button
            v-for="n in nodeList"
            :key="n.id"
            type="button"
            class="kg-node"
            :class="{
              dim: n.isDim,
              focus: focusIds.has(n.id),
              done: n.mastered && !n.isDim,
              picked: pickedId === n.id,
            }"
            :style="{ left: n.x + 'px', top: n.y + 'px', width: n.w + 'px' }"
            @click="pick(n.id)"
          >
            <span v-if="n.isDim" class="kg-node-dim-name">{{ n.name }}</span>
            <span v-else class="kg-node-name">{{ n.name }}</span>
            <span v-if="n.isDim && n.dimScore !== null" class="kg-node-score">{{ n.dimScore }}</span>
            <span v-if="n.mastered && !n.isDim" class="kg-node-tick">✓</span>
          </button>
        </div>
      </section>

      <!-- 详情卡：选中节点 -->
      <aside v-if="picked" class="kg-detail">
        <span class="kg-detail-dim">{{ picked.parentName }}</span>
        <h2 class="kg-detail-name">{{ picked.name }}</h2>
        <p class="kg-detail-desc">{{ picked.description || '（学科包未填写该点的描述）' }}</p>

        <h3 class="kg-detail-sub">覆盖任务</h3>
        <ul class="kg-tasks">
          <li v-if="!picked.tasks.length" class="kg-task-none">暂无任务覆盖该知识点</li>
          <li v-for="t in picked.tasks" :key="t.id">
            <button
              type="button"
              class="kg-task-chip"
              :class="{ done: completedSet.has(t.id), here: t.id === focusTaskId }"
              :title="completedSet.has(t.id) ? '已通关，去复习' : '去做这个任务'"
              @click="goTask(t.id)"
            >
              <span class="kg-task-id">{{ t.id }}</span>
              {{ t.name }}
              <b v-if="completedSet.has(t.id)" class="kg-task-done">✓</b>
              <b v-else-if="t.id === focusTaskId" class="kg-task-here">当前</b>
            </button>
          </li>
        </ul>

        <h3 class="kg-detail-sub">
          学习资源
          <span v-if="picked.resources.length" class="kg-res-count">{{ picked.resources.length }} 个</span>
        </h3>
        <ul class="kg-res">
          <li v-for="(r, i) in picked.resources" :key="i">
            <a
              class="kg-res-item"
              :href="r.url"
              target="_blank"
              rel="noopener"
              :title="r.description || r.title"
            >
              <span class="kg-res-type" :data-t="r.type">{{ resTypeLabel(r.type) }}</span>
              <span class="kg-res-title">{{ r.title }}</span>
            </a>
          </li>
          <li v-if="!picked.resources.length" class="kg-res-none">
            教师还没有为这个知识点上传讲解资源
          </li>
        </ul>
      </aside>
      <aside v-else class="kg-detail kg-detail-empty">
        <p>点击任意知识点查看详情</p>
      </aside>
    </main>
  </div>
</template>

<script setup lang="ts">
/**
 * 知识图谱（2D 层级树）——**已弃用，路由不再引用**。
 *
 * 2026-11-08 起 /graph/:cid 直接复用教师端 StudioView 的只读模式：
 * 这套两列布局只画「能力 → 直接子节点」，教材导入后的
 * 能力→章→知识点 三层树会吞掉第三层，和老师编辑的图对不上。
 * 留档备查，勿在新页面里引用本组件。
 *
 * 构筑方式：
 *   - 数据全部来自学科包：knowledge.nodes（parent 指向能力维度 → 天然两级树）
 *     + knowledge.task_node_map / tasks[].knowledge_nodes（任务 ↔ 知识点双向映射）。
 *   - 布局用"分列树"而不是力导向：维度做根排一列、知识点排一列，位置稳定不抖，
 *     17 个节点一屏放下，也和闯关页的"关卡→任务"心智对齐。
 *   - 高亮口径：?task=x.x 带进来的任务所覆盖的知识点 = focus（印章描边）；
 *     该任务覆盖的所有任务都通关 = 掌握（✓）；维度节点显示真实维度分（/progress）。
 *   - 全部走主题 token，book / duo / journey 三套皮肤自动适配。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { getProgress } from '@/api/course'

const route = useRoute()
const router = useRouter()
const { manifest, loading, error, load, currentCourseId } = useSubjectPack()

const courseId = computed(() => String(route.params.courseId || currentCourseId.value || ''))
/** ?task=x.x：从闯关页跳进来时带的任务上下文 */
const focusTaskId = computed(() => (typeof route.query.task === 'string' ? route.query.task : ''))

const completedSet = ref<Set<string>>(new Set())
const dimScores = ref<Record<string, number>>({})

// ---------------- 图数据 ----------------

interface KNode {
  id: string; name: string; parent: string; description?: string; short?: string
  resources?: { type: string; title: string; url: string; description?: string }[]
}

/** 资源类型 → 中文标签（类型由教师端按扩展名推断：doc/pdf/ppt/video/image/link） */
function resTypeLabel(t: string): string {
  const map: Record<string, string> = {
    doc: '文档', pdf: 'PDF', ppt: '课件', video: '视频', image: '图片', link: '链接',
  }
  return map[t] ?? '资料'
}

const nodesById = computed<Record<string, KNode>>(() => {
  const out: Record<string, KNode> = {}
  for (const n of manifest.value?.knowledge?.nodes ?? []) out[n.id] = n
  return out
})

/** task → knowledge node ids（task_node_map 优先，缺失时从 tasks 反推） */
const taskNodeMap = computed<Record<string, string[]>>(() => {
  const fromMap = manifest.value?.knowledge?.task_node_map ?? {}
  if (Object.keys(fromMap).length) return fromMap
  const out: Record<string, string[]> = {}
  for (const lv of manifest.value?.levels ?? []) {
    for (const t of lv.tasks ?? []) out[t.id] = t.knowledge_nodes ?? []
  }
  return out
})

/** node → tasks（详情卡用） */
const tasksByNode = computed<Record<string, { id: string; name: string }[]>>(() => {
  const out: Record<string, { id: string; name: string }[]> = {}
  for (const [tid, nids] of Object.entries(taskNodeMap.value)) {
    const t = findTask(tid)
    for (const nid of nids) {
      ;(out[nid] ??= []).push({ id: tid, name: t?.name ?? tid })
    }
  }
  return out
})

function findTask(tid: string): { id: string; name: string } | null {
  for (const lv of manifest.value?.levels ?? []) {
    for (const t of lv.tasks ?? []) if (t.id === tid) return { id: t.id, name: t.name }
  }
  return null
}

const focusIds = computed<Set<string>>(() => new Set(taskNodeMap.value[focusTaskId.value] ?? []))

// ---------------- 布局：分列树 ----------------

const COL1_X = 24, COL1_W = 208   // 能力维度列
const COL2_X = 300, COL2_W = 236  // 知识点列
const ROW_H = 52, GAP = 18, GROUP_GAP = 26

const nodeList = ref<(KNode & {
  x: number; y: number; w: number; isDim: boolean
  dimScore: number | null; mastered: boolean; parentName: string; tasks: { id: string; name: string }[]
})[]>([])
const canvasW = ref(600)
const canvasH = ref(400)
const linkPaths = ref<{ key: string; d: string; focus: boolean }[]>([])

/**
 * 当前选中的节点。
 * 必须声明在 buildLayout 之前：下面的 watch 带 immediate，setup 阶段就会同步执行，
 * 而回调里要读写 pickedId。放在后面会撞上 TDZ（Cannot access before initialization），
 * 表现是整页白屏 —— 直连时 manifest 还是空、buildLayout 提前 return 所以看不出来，
 * 从别的页面点进来时 manifest 有缓存，一进来就炸。
 */
const pickedId = ref('')

function buildLayout() {
  const nodes = manifest.value?.knowledge?.nodes ?? []
  if (!nodes.length) return
  const byId = nodesById.value
  const childrenOf: Record<string, KNode[]> = {}
  const roots: KNode[] = []
  for (const n of nodes) {
    if (n.parent && byId[n.parent]) (childrenOf[n.parent] ??= []).push(n)
    else roots.push(n)
  }
  const completed = completedSet.value
  const list: typeof nodeList.value = []
  const links: { key: string; d: string; focus: boolean }[] = []
  let y = 14

  for (const root of roots) {
    const kids = childrenOf[root.id] ?? []
    const blockH = kids.length ? kids.length * ROW_H + (kids.length - 1) * GAP : 0
    const rootY = y + (blockH ? (blockH - 44) / 2 : 0)
    list.push({
      ...root, x: COL1_X, y: rootY, w: COL1_W, isDim: true,
      dimScore: dimScores.value[root.id] ?? null,
      mastered: false, parentName: '能力维度',
      tasks: tasksByNode.value[root.id] ?? [],
    })
    let childY = y
    for (const kid of kids) {
      const tasks = tasksByNode.value[kid.id] ?? []
      const mastered = tasks.length > 0 && tasks.every((t) => completed.has(t.id))
      list.push({
        ...kid, x: COL2_X, y: childY, w: COL2_W, isDim: false,
        dimScore: null, mastered, parentName: root.name,
        tasks,
      })
      const fromY = rootY + 22, toY = childY + 20
      const midX = (COL1_X + COL1_W + COL2_X) / 2
      links.push({
        key: root.id + '->' + kid.id,
        d: `M ${COL1_X + COL1_W} ${fromY} C ${midX} ${fromY}, ${midX} ${toY}, ${COL2_X} ${toY}`,
        focus: focusIds.value.has(kid.id),
      })
      childY += ROW_H + GAP
    }
    y += Math.max(blockH, 44) + GROUP_GAP
  }

  nodeList.value = list
  linkPaths.value = links
  canvasW.value = COL2_X + COL2_W + 24
  canvasH.value = Math.max(y - GROUP_GAP + 14, 300)

  // 默认选中：任务上下文里的第一个知识点；否则第一个知识点；选中失效时兜底
  if (!list.find((n) => n.id === pickedId.value)) {
    const first = focusIds.value.values().next().value
    pickedId.value = first ?? list.find((n) => !n.isDim)?.id ?? ''
  }
}

// 数据任意一环变化（学科包 / 完成态 / 任务上下文）都重建布局
watch([manifest, completedSet, focusIds, dimScores], buildLayout, { immediate: true })

// ---------------- 选中 / 跳转 ----------------

const picked = computed(() => nodeList.value.find((n) => n.id === pickedId.value) ?? null)

const contextText = computed(() => {
  const t = focusTaskId.value ? findTask(focusTaskId.value) : null
  const cnt = focusIds.value.size
  if (t && cnt) return `${t.id}《${t.name}》· 涉及 ${cnt} 个知识点`
  const total = nodeList.value.filter((n) => !n.isDim).length
  return total ? `共 ${total} 个知识点 · ${nodeList.value.length - total} 个能力维度` : ''
})

function pick(id: string) {
  pickedId.value = id
}

function goTask(tid: string) {
  router.push({ path: '/play/' + courseId.value, query: { task: tid } })
}

function goBack() {
  router.push({ path: '/play/' + courseId.value, query: focusTaskId.value ? { task: focusTaskId.value } : undefined })
}

// ---------------- 数据加载 ----------------

async function loadAll() {
  const id = courseId.value
  if (!id) return
  await load(id)
  if (!manifest.value) return
  try {
    const { data: p } = await getProgress(id)
    completedSet.value = new Set(p?.completed_tasks ?? [])
    const scores: Record<string, number> = {}
    for (const a of p?.abilities ?? []) scores[a.id] = Number(a.score) || 0
    dimScores.value = scores
  } catch {
    /* 未登录/失败：图谱结构照常展示，掌握态留空 */
  }
}

onMounted(loadAll)
watch(() => route.params.courseId, loadAll)
</script>

<style scoped>
.kg {
  min-height: 100vh; background: var(--paper-200); color: var(--ink-900);
  font-family: var(--font-sans); display: flex; flex-direction: column;
  padding: 14px 22px 18px;
}
.kg-head {
  display: flex; align-items: center; gap: 14px;
  padding: 10px 14px; border-radius: var(--r-md);
  background: var(--paper-50); border: 1px solid var(--paper-400); box-shadow: var(--shadow-1);
}
.kg-back {
  border: 1px solid var(--paper-400); background: transparent; color: var(--ink-500);
  border-radius: var(--r-sm); padding: 6px 12px; font-size: 12.5px; cursor: pointer; font-family: inherit;
  transition: background var(--dur-2) var(--ease-out), border-color var(--dur-2) var(--ease-out), color var(--dur-2) var(--ease-out);
}
.kg-back:hover { background: var(--brand-soft); border-color: var(--brand); color: var(--brand-deep); }
.kg-title h1 { margin: 0; font-size: 17px; font-weight: 700; }
.kg-title p { margin: 2px 0 0; font-size: 12px; color: var(--ink-400); }
.kg-legend { margin-left: auto; display: flex; gap: 14px; font-size: 11.5px; color: var(--ink-500); }
.kg-lg { display: inline-flex; align-items: center; gap: 5px; }
.kg-sw { width: 12px; height: 12px; border-radius: 3px; display: inline-block; }
.kg-sw-focus { background: var(--seal-soft); border: 2px solid var(--seal); }
.kg-sw-done { background: var(--ok-soft); border: 1px solid var(--ok); }
.kg-sw-dim { background: var(--paper-100); border: 1px solid var(--paper-500); }

.kg-error, .kg-loading {
  margin: 18px 0; padding: 14px 16px; border-radius: var(--r-md); font-size: 13px;
  background: var(--paper-100); color: var(--ink-500); border: 1px solid var(--paper-400);
}
.kg-error { border-color: var(--danger); background: var(--danger-soft); color: var(--danger); }

.kg-body {
  flex: 1; min-height: 0; display: grid; gap: 14px; margin-top: 12px;
  grid-template-columns: minmax(0, 1fr) 320px; align-items: start;
}
.kg-stage {
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md);
  box-shadow: var(--shadow-1); padding: 8px; overflow: auto; max-height: calc(100vh - 120px);
}
.kg-canvas { position: relative; margin: 0 auto; }
.kg-links { position: absolute; inset: 0; width: 100%; height: 100%; }
.kg-link { fill: none; stroke: var(--paper-500); stroke-width: 1.6; }
.kg-link-focus { stroke: var(--seal); stroke-width: 2.2; }

.kg-node {
  position: absolute; display: flex; align-items: center; gap: 7px;
  padding: 9px 12px; border-radius: var(--r-md); text-align: left;
  border: 1px solid var(--paper-400); background: var(--paper-50); color: var(--ink-900);
  font-family: inherit; cursor: pointer; box-shadow: var(--shadow-1);
  transition: box-shadow var(--dur-2) var(--ease-out), border-color var(--dur-2) var(--ease-out), transform var(--dur-2) var(--ease-out);
}
.kg-node:hover { box-shadow: var(--shadow-2); border-color: var(--paper-500); transform: translateY(-1px); }
.kg-node.dim {
  background: var(--paper-100); border-color: var(--paper-500);
  justify-content: space-between; font-weight: 700; min-height: 44px;
}
.kg-node-dim-name { font-size: 13px; line-height: 1.35; }
.kg-node-name { font-size: 12.5px; line-height: 1.35; flex: 1 1 auto; }
.kg-node-score {
  flex: 0 0 auto; min-width: 26px; height: 20px; padding: 0 5px;
  display: grid; place-items: center; border-radius: var(--r-seal);
  background: var(--paper-300); color: var(--ink-700);
  font-size: 11px; font-weight: 700; font-family: var(--font-serif); font-variant-numeric: tabular-nums;
}
.kg-node-tick {
  flex: 0 0 auto; width: 17px; height: 17px; border-radius: var(--r-seal);
  display: grid; place-items: center; background: var(--ok); color: var(--paper-50);
  font-size: 10.5px; font-weight: 700;
}
/* 本任务涉及：印章描边 + 淡印章底 */
.kg-node.focus { border: 2px solid var(--seal); background: var(--seal-soft); box-shadow: var(--ring-seal); }
.kg-node.picked { border-color: var(--brand); box-shadow: var(--ring-focus); }

.kg-detail {
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md);
  box-shadow: var(--shadow-1); padding: 16px 18px 18px; position: sticky; top: 12px;
  /* 详情卡在 grid 列里默认 min-width:auto，长资源名会把整页撑出横向滚动条 */
  min-width: 0; overflow: hidden;
}
.kg-detail-empty { display: grid; place-items: center; color: var(--ink-400); font-size: 12.5px; min-height: 120px; }
.kg-detail-dim {
  display: inline-block; font-size: 10.5px; letter-spacing: 1px; color: var(--ink-500);
  padding: 2px 8px; border-radius: var(--r-seal); background: var(--paper-100); border: 1px solid var(--paper-400);
}
.kg-detail-name { margin: 9px 0 6px; font-size: 17px; font-family: var(--font-serif); }
.kg-detail-desc { margin: 0; font-size: 12.5px; line-height: 1.7; color: var(--ink-700); }
.kg-detail-sub {
  margin: 14px 0 8px; font-size: 12px; color: var(--ink-500);
  padding-top: 10px; border-top: 1px dashed var(--paper-400);
}
.kg-tasks { list-style: none; margin: 0; padding: 0; display: grid; gap: 7px; }
.kg-task-chip {
  width: 100%; display: flex; align-items: center; gap: 8px; text-align: left;
  padding: 8px 11px; border-radius: var(--r-sm); border: 1px solid var(--paper-400);
  background: var(--paper-100); color: var(--ink-900); font-size: 12.5px; font-family: inherit; cursor: pointer;
  transition: border-color var(--dur-2) var(--ease-out), background var(--dur-2) var(--ease-out);
}
.kg-task-chip:hover { border-color: var(--brand); background: var(--brand-soft); }
.kg-task-id {
  flex: 0 0 auto; font-family: var(--font-serif); font-weight: 700; font-size: 11px;
  color: var(--ink-500);
}
.kg-task-done { margin-left: auto; color: var(--ok); font-size: 12px; }
.kg-task-here {
  margin-left: auto; font-size: 10.5px; color: var(--seal); font-weight: 700;
  padding: 1px 7px; border-radius: var(--r-seal); background: var(--seal-soft); border: 1px solid var(--seal);
}
.kg-task-none { font-size: 12px; color: var(--ink-400); }

/* 学习资源列表 */
.kg-res-count {
  font-size: 10.5px; color: var(--ink-400); font-weight: 400; margin-left: 4px;
}
.kg-res { list-style: none; margin: 0; padding: 0; display: grid; gap: 7px; }
.kg-res-item {
  display: flex; align-items: center; gap: 8px; text-decoration: none;
  padding: 8px 11px; border-radius: var(--r-sm); border: 1px solid var(--paper-400);
  background: var(--paper-100); color: var(--ink-900); font-size: 12.5px;
  min-width: 0; overflow: hidden;
  transition: border-color var(--dur-2) var(--ease-out), background var(--dur-2) var(--ease-out);
}
.kg-res-item:hover { border-color: var(--brand); background: var(--brand-soft); }
.kg-res-type {
  flex: 0 0 auto; font-size: 10px; font-weight: 700; letter-spacing: 0.5px;
  padding: 2px 7px; border-radius: var(--r-seal);
  background: var(--brand-soft); color: var(--brand-deep);
}
.kg-res-type[data-t='video'] { background: var(--warn-soft); color: var(--warn); }
.kg-res-type[data-t='ppt'] { background: rgba(var(--danger-rgb), 0.1); color: var(--danger); }
.kg-res-title {
  flex: 1 1 auto; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.kg-res-none { font-size: 12px; color: var(--ink-400); }

@media (max-width: 1080px) {
  .kg-body { grid-template-columns: minmax(0, 1fr); }
  .kg-detail { position: static; }
  .kg-legend { display: none; }
}
@media (prefers-reduced-motion: reduce) {
  .kg-node, .kg-back, .kg-task-chip { transition: none; }
}
</style>
