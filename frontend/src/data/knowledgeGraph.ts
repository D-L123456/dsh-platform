/**
 * 3D 知识图谱的数据模型。
 *
 * 全部数据来自学科包（buildGraph(input)）：能力维度 = 星球，知识点 = 卫星，
 * 完成度 = 学生在**这门课**下的 task_completions。这里不再有任何写死的学科内容。
 */

export interface GraphNode {
  id: string
  level: 0 | 1 | 2 | 3
  label: string
  parentId: string | null
  position: [number, number, number]
  radius: number
  color: string
  emissiveIntensity: number
  desc?: string
  hint?: string
  done?: boolean
  ecoLevel?: number
  hasRing?: boolean
  textureType?: string
}

export interface GraphLink {
  from: [number, number, number]
  to: [number, number, number]
  color: string
  thickness: number
}

// --------------------------------------------------------------------------
// 学科包驱动的图谱输入
// --------------------------------------------------------------------------

/** 一个"星球"：学科包里的一个能力维度（没写维度时退化成章节） */
export interface GraphAbility {
  id: string
  label: string
  color: string
  /** 这个维度下的任务 id，用来算星球生态等级 */
  tasks: string[]
}

/** 一颗"卫星"：学科包里的一个知识点 */
export interface GraphKnowledgeNode {
  id: string
  name: string
  parentId: string | null
  desc?: string
  hint?: string
  /** 关联任务 id（用来判定是否已掌握） */
  taskIds: string[]
  /** 挂在哪个星球下 */
  dimId: string | null
}

export interface GraphBuildInput {
  courseName?: string
  abilities?: GraphAbility[]
  knowledge?: GraphKnowledgeNode[]
  completedTasks?: string[]
}

/** 星球材质轮转（纯视觉，和学科无关） */
const TEXTURE_CYCLE = ['rock', 'ice', 'gasStripe', 'gasSwirl', 'greenRock', 'mars', 'jupiter', 'neptune']

export type EcoLevel = 0 | 1 | 2 | 3 | 4

export const R1 = 7, R2 = 1.8, R3 = 0.7
export const RAD = [1.8, 0.85, 0.32, 0.15]

function cross(a: number[], b: number[]): number[] {
  return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
function len(a: number[]): number { return Math.hypot(a[0], a[1], a[2]) }
function norm(a: number[]): number[] { const l = len(a) || 1; return [a[0] / l, a[1] / l, a[2] / l] }

function perpBasis(dir: number[]): [number[], number[]] {
  let u = cross(dir, [0, 1, 0])
  if (len(u) < 0.01) u = cross(dir, [1, 0, 0])
  u = norm(u)
  const v = cross(dir, u)
  return [u, v]
}

function ringPositions(parentPos: number[], dir: number[], r: number, n: number): number[][] {
  const [u, v] = perpBasis(dir)
  const out: number[][] = []
  for (let j = 0; j < n; j++) {
    const t = (j * 2 * Math.PI) / n
    out.push([
      parentPos[0] + u[0] * r * Math.cos(t) + v[0] * r * Math.sin(t),
      parentPos[1] + u[1] * r * Math.cos(t) + v[1] * r * Math.sin(t),
      parentPos[2] + u[2] * r * Math.cos(t) + v[2] * r * Math.sin(t),
    ])
  }
  return out
}

/**
 * 按学科包构建 3D 图谱：
 *   level 0 = 课程（太阳）
 *   level 1 = 能力维度（行星）
 *   level 2 = 顶层知识点（环绕该维度的卫星）
 *   level 3 = 子知识点
 */
export function buildGraph(input: GraphBuildInput = {}): { nodes: GraphNode[]; links: GraphLink[] } {
  const nodes: GraphNode[] = []
  const links: GraphLink[] = []
  const center: [number, number, number] = [0, 0, 0]
  const abilities = input.abilities ?? []
  const knowledge = input.knowledge ?? []
  const done = new Set(input.completedTasks ?? [])

  nodes.push({
    id: 'center', level: 0, label: input.courseName || '知识图谱', parentId: null,
    position: center, radius: RAD[0], color: '#111827', emissiveIntensity: 0.8,
  })

  const count = Math.max(1, abilities.length)
  abilities.forEach((ab, i) => {
    const angle = (-90 + (i * 360) / count) * Math.PI / 180
    const l1Pos: [number, number, number] = [R1 * Math.cos(angle), 0, R1 * Math.sin(angle)]
    const abDone = ab.tasks.filter((t) => done.has(t)).length

    nodes.push({
      id: ab.id, level: 1, label: ab.label, parentId: 'center',
      position: l1Pos, radius: RAD[1], color: ab.color, emissiveIntensity: 0.5,
      ecoLevel: Math.min(abDone, 4) as EcoLevel,
      hasRing: i % 3 === 1,
      textureType: TEXTURE_CYCLE[i % TEXTURE_CYCLE.length],
    })
    links.push({ from: center, to: l1Pos, color: ab.color, thickness: 0.03 })

    // 顶层知识点 = 没有 parent 的那些
    const children = knowledge.filter((k) => k.dimId === ab.id && !k.parentId)
    const dir1 = norm(l1Pos as unknown as number[])
    const l2Positions = ringPositions(l1Pos as unknown as number[], dir1, R2, Math.max(1, children.length))

    children.forEach((k, j) => {
      const l2Pos = l2Positions[j] as [number, number, number]
      const kDone = k.taskIds.some((t) => done.has(t))
      nodes.push({
        id: k.id, level: 2, label: k.name, parentId: ab.id,
        position: l2Pos, radius: RAD[2], color: '#2a8d9a',
        emissiveIntensity: kDone ? 0.5 : 0.25, desc: k.desc, hint: k.hint, done: kDone,
      })
      links.push({ from: l1Pos, to: l2Pos, color: ab.color, thickness: 0.02 })

      const grand = knowledge.filter((g) => g.parentId === k.id)
      if (!grand.length) return
      const dir2 = norm([l2Pos[0] - l1Pos[0], l2Pos[1] - l1Pos[1], l2Pos[2] - l1Pos[2]])
      const l3Positions = ringPositions(l2Pos as unknown as number[], dir2, R3, grand.length)
      grand.forEach((g, m) => {
        const l3Pos = l3Positions[m] as [number, number, number]
        const gDone = g.taskIds.some((t) => done.has(t))
        nodes.push({
          id: g.id, level: 3, label: g.name, parentId: k.id,
          position: l3Pos, radius: RAD[3], color: '#4a9daa',
          emissiveIntensity: gDone ? 0.5 : 0.25, desc: g.desc, hint: g.hint, done: gDone,
        })
        links.push({ from: l2Pos, to: l3Pos, color: '#2a6d7a', thickness: 0.008 })
      })
    })
  })

  return { nodes, links }
}
