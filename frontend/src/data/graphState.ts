import { ref, shallowRef } from 'vue'
import type { GraphNode } from './knowledgeGraph'

export const selectedNode = ref<GraphNode | null>(null)
export const focusNode = ref<GraphNode | null>(null)
export const expandedPlanet = ref<string | null>(null)
export const controlsTarget = ref<[number, number, number]>([0, 0, 0])
export const orbitEnabled = ref(true)
export const labelNodeIds = ref<Set<string>>(new Set())
export const controlsInstance = shallowRef<any>(null)
export const testEcoLevel = ref<number | null>(null)
export const jumpHighlight = ref(false)
