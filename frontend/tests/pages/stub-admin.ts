// SSR/DOM 冒烟用的 @/api/admin 桩：读操作返回夹具，写操作返回成功
import manifest from './fixtures/manifest.json'

/** 已被老师通过发布的桩草稿 id —— 通过后再拉 pack 就不该再出现，模拟服务端状态变化 */
const publishedDrafts = new Set<string>()

/** 管理端 pack：把夹具深拷一份，并**注入 1 道草稿题** —— 待审队列/通过发布才测得出来 */
export async function getAdminPack(_id?: string): Promise<any> {
  const pack: any = JSON.parse(JSON.stringify(manifest))
  const taskId = pack.levels?.[0]?.tasks?.[0]?.id
  const stages = pack.stages?.[taskId] ?? []
  const first = stages[0]
  const draftId = `${taskId}-0-990`
  if (first && !publishedDrafts.has(draftId)) {
    first.items = [
      ...(first.items ?? []),
      {
        id: `${taskId}-0-990`,
        type: 'choice',
        title: '桩-待审草稿题',
        points: 100,
        payload: { stem: '桩：这是一道等待老师审核的草稿题', options: ['甲', '乙'], answer: 0 },
        generated_by: 'item-agent',
        draft: true,
      },
    ]
  }
  return pack
}
export async function getGradebook(): Promise<any> {
  return { available: true, course: '离散数学', tasks_total: 10, students: [
    { user_id: 1, name: '张三', avg_score: 88.5, tasks_completed: 4, progress_percent: 40 },
    { user_id: 2, name: '李四', avg_score: 61.0, tasks_completed: 2, progress_percent: 20 },
  ] }
}
/** 难点题桩：给 2 道"错得最多"的题，其中 1 道在别的任务上（用来测"变式题会先切到那个任务"） */
export async function getHardItems(): Promise<any> {
  return {
    available: true,
    course: '离散数学',
    total: 2,
    items: [
      { item_id: '1.1-0-1', type: 'choice', title: '命题符号化', stem: '设命题 P 表示「今天下雨」…',
        task_id: '1.1', stage: 0, attempts: 20, wrong: 12, wrong_rate: 0.6, avg_score: 48.5,
        node_ids: ['kp-1'], node_names: ['命题与联结词'] },
      { item_id: '2.1-0-1', type: 'choice', title: '等价演算', stem: '判断两个逻辑表达式是否等价…',
        task_id: '2.1', stage: 0, attempts: 18, wrong: 9, wrong_rate: 0.5, avg_score: 61.0,
        node_ids: ['kp-2'], node_names: ['等值演算'] },
    ],
  }
}

const ok = async () => ({ ok: true, stats: (manifest as any).stats })
export const saveCourse = ok
export const saveLevels = ok
export const saveStages = async (_c: string, _t: string, stages: any) => {
  ;(globalThis as any).__lastSavedStages = stages
  // 草稿被发布 → 记下来：再拉 pack 时不再注入这道题（否则"通过后队列清空"永远测不出来）
  for (const s2 of stages ?? []) {
    for (const it of s2.items ?? []) {
      if (it?.draft === false && String(it.id).endsWith('-990')) publishedDrafts.add(it.id)
    }
  }
  return ok()
}
export const addItem = async (courseId: string, taskId: string, stage: number, item: any) => {
  // 记录最后一次写入，冒烟用来断言"存草稿写进去的确实是 draft=true"
  ;(globalThis as any).__lastAddedItem = item
  return ok()
}
export const deleteItem = ok
export const saveAbilityDims = ok
export const saveTaskAbility = ok
export const saveOutcomes = ok
export const saveCategories = ok
export async function previewAdminItem(): Promise<any> {
  return { correct: true, score: 100, feedback: '桩-正确', breakdown: {}, detail: {} }
}
export async function agentAbilitySplit(): Promise<any> {
  return { ok: true, applied: false, proposal: { dims: [], task_ability: {} } }
}
/** 出题候选：故意给**混合题型**，这样"只看某题型"的收窄与"勾选不串位"才测得出来 */
export async function agentGenerateItems(): Promise<any> {
  const items = [
    { title: '候选-单选 A', type: 'choice', payload: { stem: '桩题 A', options: ['甲', '乙'], answer: 0 } },
    { title: '候选-单选 B', type: 'choice', payload: { stem: '桩题 B', options: ['甲', '乙'], answer: 1 } },
    { title: '候选-判断 C', type: 'judge', payload: { stem: '桩题 C', answer: true } },
    { title: '候选-多选 D', type: 'multi_choice', payload: { stem: '桩题 D', options: ['甲', '乙', '丙'], answer: [0, 2] } },
  ]
  return { ok: true, applied: false, items, rejected: [], generated: items.length }
}
export async function agentOutcomeImport(): Promise<any> {
  return { ok: true, applied: false, proposal: [], dropped: [], imported: 0 }
}
export async function agentOutcomeResearch(): Promise<any> {
  return { ok: true, applied: false, proposal: [], found: 0 }
}

// ---- 上传教材（冒烟桩：不真正落盘） ----
export async function uploadTextbook(_courseId?: string, _file?: any, _replace?: boolean): Promise<any> {
  return { ok: true, sections: 0, nodes: 0, report: [] }
}
