/**
 * /knowledge-graph（3D 星空图谱）的数据源：把当前**学科包**换成 buildGraph 需要的形状。
 *
 * 原来这张图整张是写死的：
 *   - data/knowledgeGraph.ts 里 8 个"能够使用数据库 / 能够进行数据库设计…"的星球
 *   - data/mindmap.ts 里一棵数据库思维导图
 *   - DONE_TASKS = new Set(['1.1','1.2','2.1'])  —— 完成度也是写死的
 * 换成离散数学/小学数学之后，画面上还是数据库。
 *
 * 现在：能力维度 = 行星，知识点 = 卫星，完成度 = 这个学生在**这门课**下的 task_completions。
 * 学科包没声明 ability_dims 时，用章节当行星兜底（这样任何学科包都有图可看）。
 */
import { computed, ref } from 'vue'
import { useSubjectPack } from '@/composables/useSubjectPack'
import { getProgress } from '@/api/course'
import type { GraphAbility, GraphKnowledgeNode } from '@/data/knowledgeGraph'

/** 学生在这门课下已完成的任务（模块级共享，图谱页和详情面板共用一份） */
const completedTasks = ref<string[]>([])
/** 通过（任务总分 ≥60）的任务：解锁口径，与 completed_tasks（作答完成口径）分离 */
const passedTasks = ref<string[]>([])
/** 各任务分阶段得分（/progress 原始字符串键保留：task_id -> { "<stage_no>": score }） */
const stageScores = ref<Record<string, Record<string, number>>>({})
/** 关卡锁表（键为关卡号字符串）：缺失视为全解锁 */
const levelLocks = ref<Record<string, boolean>>({})

const PALETTE = ['#111827', '#374151', '#22D3EE', '#6B7280', '#A78BFA', '#F87171', '#FB7185', '#5EEAD4']

export function useGraphSource() {
  const { manifest, currentCourseId, load } = useSubjectPack()

  const courseName = computed(() => manifest.value?.course?.name ?? '知识图谱')
  const rawNodes = computed<any[]>(() => manifest.value?.knowledge?.nodes ?? [])
  const abilityDims = computed<any[]>(() => manifest.value?.ability_dims ?? [])
  const taskAbility = computed<Record<string, Record<string, number>>>(() => manifest.value?.task_ability ?? {})
  const taskNodeMap = computed<Record<string, string[]>>(() => manifest.value?.knowledge?.task_node_map ?? {})

  /** 知识点 -> 关联任务 */
  const tasksOfNode = computed<Record<string, string[]>>(() => {
    const out: Record<string, string[]> = {}
    for (const [tid, ids] of Object.entries(taskNodeMap.value)) {
      for (const nid of ids) (out[nid] = out[nid] ?? []).push(tid)
    }
    return out
  })

  /** 任务 -> 权重最大的能力维度 */
  const dimOfTask = computed<Record<string, string>>(() => {
    const out: Record<string, string> = {}
    for (const [tid, w] of Object.entries(taskAbility.value)) {
      const dims = Object.keys(w ?? {})
      if (!dims.length) continue
      out[tid] = dims.sort((a, b) => (Number(w[b]) || 0) - (Number(w[a]) || 0))[0]
    }
    return out
  })

  const abilityById = computed<Record<string, GraphAbility>>(() => {
    const out: Record<string, GraphAbility> = {}
    for (const a of abilities.value) out[a.id] = a
    return out
  })

  /** 行星：优先能力维度，学科包没写就退化成章节 */
  const abilities = computed<GraphAbility[]>(() => {
    const dims = abilityDims.value
    if (dims.length) {
      return dims.map((d: any, i: number) => ({
        id: String(d.id),
        label: d.name || String(d.id),
        color: d.color || PALETTE[i % PALETTE.length],
        tasks: Object.keys(dimOfTask.value).filter((t) => dimOfTask.value[t] === String(d.id)),
      }))
    }
    const chapters = [...new Set(rawNodes.value.map((n: any) => n.chapter).filter((c: any) => typeof c === 'number'))]
      .sort((a: any, b: any) => a - b) as number[]
    return chapters.map((c, i) => ({
      id: 'chapter-' + c,
      label: '第 ' + c + ' 章',
      color: PALETTE[i % PALETTE.length],
      tasks: [],
    }))
  })

  /** 知识点树：子节点索引 */
  const childrenOf = computed<Record<string, string[]>>(() => {
    const out: Record<string, string[]> = {}
    for (const n of rawNodes.value) {
      if (n.parent) (out[n.parent] = out[n.parent] ?? []).push(n.id)
    }
    return out
  })

  /** 一个知识点及其整棵子树的关联任务 —— 上层节点常常自己没有 task 映射 */
  function subtreeTasks(id: string, seen: Set<string> = new Set()): string[] {
    if (seen.has(id)) return []
    seen.add(id)
    const out = [...(tasksOfNode.value[id] ?? [])]
    for (const c of childrenOf.value[id] ?? []) out.push(...subtreeTasks(c, seen))
    return out
  }

  /** 卫星：知识点（dimId 决定挂在哪个行星下） */
  const knowledge = computed<GraphKnowledgeNode[]>(() => {
    const list = abilities.value
    const fallbackOf = (i: number) => (list.length ? list[i % list.length].id : null)
    const byChapter = list.length > 0 && list[0].id.startsWith('chapter-')
    const ids = new Set(rawNodes.value.map((n: any) => n.id))
    return rawNodes.value.map((n: any, i: number) => {
      const tids = subtreeTasks(n.id)
      let dimId: string | null
      if (byChapter) {
        dimId = typeof n.chapter === 'number' ? 'chapter-' + n.chapter : fallbackOf(i)
      } else {
        // 关联任务的维度里投票，取出现最多的那个
        const votes: Record<string, number> = {}
        for (const t of tids) {
          const d = dimOfTask.value[t]
          if (d) votes[d] = (votes[d] ?? 0) + 1
        }
        dimId = Object.keys(votes).sort((a, b) => votes[b] - votes[a])[0] || fallbackOf(i)
      }
      return {
        id: n.id,
        name: n.name || n.id,
        parentId: n.parent && ids.has(n.parent) ? n.parent : null,
        desc: n.description || '',
        hint: n.goal || '',
        taskIds: tids,
        dimId,
      }
    })
  })

  const graphInput = computed(() => ({
    courseName: courseName.value,
    abilities: abilities.value,
    knowledge: knowledge.value,
    completedTasks: completedTasks.value,
  }))

  /** 进页面时调一次：确保学科包与本人进度都到位 */
  async function ensureLoaded() {
    const id = currentCourseId.value
    if (!id) return
    await load(id)
    try {
      const p = await getProgress(id)
      completedTasks.value = p?.completed_tasks ?? []
      passedTasks.value = p?.passed_tasks ?? []
      stageScores.value = p?.stage_scores ?? {}
      levelLocks.value = p?.level_locks ?? {}
    } catch {
      completedTasks.value = []
      passedTasks.value = []
      stageScores.value = {}
      levelLocks.value = {}
    }
  }

  return {
    manifest,
    currentCourseId,
    courseName,
    abilities,
    abilityById,
    knowledge,
    graphInput,
    completedTasks,
    passedTasks,
    stageScores,
    levelLocks,
    ensureLoaded,
  }
}
