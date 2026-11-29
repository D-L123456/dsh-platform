import { computed, type ComputedRef, type Ref } from 'vue'

/**
 * 「知识点前置关系」驱动学习路径的公共逻辑（闯关页 / 能力图谱页共用）。
 *
 * 背景：学科包的 knowledge.edges 里 rel="prerequisite" 的边表示「先学 source，再学 target」。
 * 这些边由 tools/generate_prereqs.py 让智能体生成（带 provenance），老师不手写。
 *
 * 三条产品规则（都不做硬锁，学生想跳着做仍然可以）：
 *   1. 任务卡上列出它的前置知识点，并标出「已掌握 / 未掌握」；
 *   2. 推荐节点 = 前置已满足 + 当前能力权重最高的未通关任务（不再是"第一个没通关的"）；
 *   3. 图谱上把"前置还没掌握"的节点标出来，并告诉学生该先做哪个任务。
 *
 * 「动作可达」判定：一个前置知识点只有在**别的任务**教它时才有意义 ——
 * 同任务内的前置（同一关一起学）和没被任何任务覆盖的章节级节点都排除掉，
 * 否则任务会"卡住自己"，学生也点不到任何可跳转的目标。
 */

export interface PrereqChip {
  /** 知识点 id */
  id: string
  name: string
  mastered: boolean
  /** 教这个知识点的任务（保证存在，否则不会出现在结果里） */
  teacherTaskId: string
  teacherTaskName: string
  /** 这个知识点自己的前置（图谱里点开用） */
  prereqIds: string[]
}

export interface Recommendation {
  id: string
  reason: string
}

export function useGraphGuidance(
  manifest: Ref<any>,
  completedTasks: { value: string[] }
): {
  nodeName: (id: string) => string
  prereqOf: ComputedRef<Record<string, string[]>>
  nodeTeacher: ComputedRef<Record<string, string>>
  masteredNodes: ComputedRef<Set<string>>
  prereqsOfTask: (taskId: string) => PrereqChip[]
  blockingPrereqsOfTask: (taskId: string) => PrereqChip[]
  blockedNodeIds: ComputedRef<Set<string>>
  blockedReasonOfNode: (nodeId: string) => PrereqChip[]
  recommendation: ComputedRef<Recommendation>
  recommendationReasonOfTask: (taskId: string) => string
} {
  const kg = computed<any>(() => manifest.value?.knowledge ?? {})

  const nodeList = computed<any[]>(() => kg.value.nodes ?? [])
  const nodeById = computed<Record<string, any>>(() => {
    const out: Record<string, any> = {}
    for (const n of nodeList.value) out[n.id] = n
    return out
  })

  /** nodeId -> 直接前置知识点 id 列表（rel = prerequisite，source 必须先学） */
  const prereqOf = computed<Record<string, string[]>>(() => {
    const out: Record<string, string[]> = {}
    for (const e of kg.value.edges ?? []) {
      if (e?.rel !== 'prerequisite') continue
      if (!nodeById.value[e.source] || !nodeById.value[e.target]) continue
      ;(out[e.target] ||= []).push(e.source)
    }
    return out
  })

  /** 课程里任务的先后顺序（关卡顺序 × 关卡内顺序） */
  const taskOrder = computed<string[]>(() => {
    const out: string[] = []
    for (const lv of manifest.value?.levels ?? []) {
      for (const t of lv.tasks ?? []) out.push(t.id)
    }
    return out
  })
  const taskNameById = computed<Record<string, string>>(() => {
    const out: Record<string, string> = {}
    for (const lv of manifest.value?.levels ?? []) {
      for (const t of lv.tasks ?? []) out[t.id] = t.name || t.id
    }
    return out
  })

  /** nodeId -> 教它的任务（一个知识点可能被多个任务覆盖，取第一个） */
  const nodeTeacher = computed<Record<string, string>>(() => {
    const out: Record<string, string> = {}
    const map: Record<string, string[]> = kg.value.task_node_map ?? {}
    for (const taskId of taskOrder.value) {
      for (const nid of map[taskId] ?? []) if (!out[nid]) out[nid] = taskId
    }
    return out
  })

  /** nodeId -> 覆盖它的所有任务 */
  const nodeTasksAll = computed<Record<string, string[]>>(() => {
    const out: Record<string, string[]> = {}
    const map: Record<string, string[]> = kg.value.task_node_map ?? {}
    for (const taskId of Object.keys(map)) {
      for (const nid of map[taskId] ?? []) (out[nid] ||= []).push(taskId)
    }
    return out
  })

  /** 已掌握的知识点 = 覆盖它的任务全部通关（与能力图谱页的判定保持一致） */
  const masteredNodes = computed<Set<string>>(() => {
    const done = new Set(completedTasks.value)
    const out = new Set<string>()
    for (const nid of Object.keys(nodeTasksAll.value)) {
      const tasks = nodeTasksAll.value[nid] ?? []
      if (tasks.length && tasks.every((t) => done.has(t))) out.add(nid)
    }
    return out
  })

  function nodeName(id: string): string {
    return nodeById.value[id]?.name ?? id
  }

  function chipOf(nodeId: string): PrereqChip | null {
    const teacher = nodeTeacher.value[nodeId]
    if (!teacher) return null // 没被任何任务覆盖：学生无处可补，不进 UI
    return {
      id: nodeId,
      name: nodeName(nodeId),
      mastered: masteredNodes.value.has(nodeId),
      teacherTaskId: teacher,
      teacherTaskName: taskNameById.value[teacher] ?? teacher,
      prereqIds: prereqOf.value[nodeId] ?? [],
    }
  }

  /** 某个任务的（可动作的）前置知识点；同任务内的前置不算 —— 那是同一步里一起学的 */
  function prereqsOfTask(taskId: string): PrereqChip[] {
    const nodeIds: string[] = kg.value.task_node_map?.[taskId] ?? []
    const seen = new Set<string>()
    const out: PrereqChip[] = []
    for (const nid of nodeIds) {
      for (const pid of prereqOf.value[nid] ?? []) {
        if (pid === nid || seen.has(pid)) continue
        const chip = chipOf(pid)
        if (!chip) continue
        if (chip.teacherTaskId === taskId) continue // 同任务自锁，排除
        seen.add(pid)
        out.push(chip)
      }
    }
    return out
  }

  function blockingPrereqsOfTask(taskId: string): PrereqChip[] {
    return prereqsOfTask(taskId).filter((p) => !p.mastered)
  }

  /** 图谱用：前置还没掌握的知识点 */
  const blockedNodeIds = computed<Set<string>>(() => {
    const out = new Set<string>()
    for (const n of nodeList.value) {
      const unmet = (prereqOf.value[n.id] ?? []).filter((pid) => {
        const chip = chipOf(pid)
        return chip ? !chip.mastered : true
      })
      if (unmet.length) out.add(n.id)
    }
    return out
  })

  function blockedReasonOfNode(nodeId: string): PrereqChip[] {
    const out: PrereqChip[] = []
    for (const pid of prereqOf.value[nodeId] ?? []) {
      const chip = chipOf(pid)
      if (chip && !chip.mastered) out.push(chip)
      else if (!chip) {
        out.push({ id: pid, name: nodeName(pid), mastered: false, teacherTaskId: '', teacherTaskName: '', prereqIds: [] })
      }
    }
    return out
  }

  /** 任务的能力权重合计（task_ability 里各维度权重之和），推荐排序用 */
  const taskWeight = computed<Record<string, number>>(() => {
    const ta: Record<string, Record<string, number>> = manifest.value?.task_ability ?? {}
    const out: Record<string, number> = {}
    for (const tid of Object.keys(ta)) {
      let sum = 0
      for (const dim of Object.keys(ta[tid] ?? {})) sum += Number(ta[tid][dim]) || 0
      out[tid] = Math.round(sum * 100) / 100
    }
    return out
  })

  /**
   * 推荐任务：前置已满足的未通关任务里，能力权重最高的那个。
   * 全都被前置卡住时退回"按顺序的第一个未通关任务"，并在 reason 里说清楚。
   */
  const recommendation = computed<Recommendation>(() => {
    const done = new Set(completedTasks.value)
    const pending = taskOrder.value.filter((id) => !done.has(id))
    if (!pending.length) return { id: '', reason: '全部任务已通关，选个任务复习一下。' }

    const open = pending.filter((id) => blockingPrereqsOfTask(id).length === 0)
    if (!open.length) {
      const first = pending[0]
      const miss = blockingPrereqsOfTask(first)
        .map((p) => '《' + p.name + '》')
        .join('、')
      return {
        id: first,
        reason: '每个未通关任务都还有前置没掌握（' + first + ' 缺 ' + miss + '），先按顺序补。',
      }
    }
    const sorted = [...open].sort((a, b) => {
      const d = (taskWeight.value[b] ?? 0) - (taskWeight.value[a] ?? 0)
      if (d !== 0) return d
      return taskOrder.value.indexOf(a) - taskOrder.value.indexOf(b)
    })
    const pick = sorted[0]
    const w = taskWeight.value[pick]
    const why = open.length > 1 ? '，能力权重最高' : ''
    return {
      id: pick,
      reason:
        '前置知识点都已掌握' + why + (w ? '（权重 ' + w + '）' : '') + '，从这里继续最顺。',
    }
  })

  /** 某个任务被推荐的理由（不是推荐任务就返回空串，给 title 用） */
  function recommendationReasonOfTask(taskId: string): string {
    return recommendation.value.id === taskId ? recommendation.value.reason : ''
  }

  return {
    nodeName,
    prereqOf,
    nodeTeacher,
    masteredNodes,
    prereqsOfTask,
    blockingPrereqsOfTask,
    blockedNodeIds,
    blockedReasonOfNode,
    recommendation,
    recommendationReasonOfTask,
  }
}
