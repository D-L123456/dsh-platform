<template>
  <TresMesh @click="onEmptyClick" :visible="true">
    <TresSphereGeometry :args="[200, 8, 8]" />
    <TresMeshBasicMaterial :side="1" transparent :opacity="0" :depth-write="false" />
  </TresMesh>

  <primitive :object="sunDecorGroup" />
  <primitive :object="l1OrbitGroup" />
  <primitive :object="planetDecorGroup" />
  <primitive :object="selectionGlowGroup" />
  <primitive :object="flowGroup" />

  <TresMesh v-for="(lk, i) in mainLinks" :key="'lk'+i" :position="lk.pos" :rotation="lk.rot">
    <TresCylinderGeometry :args="[lk.thickness, lk.thickness, lk.len, 8]" />
    <TresMeshBasicMaterial :color="lk.color" transparent :opacity="0.35" />
  </TresMesh>

  <TresMesh
    :ref="(el: any) => { sunMeshEl = el }"
    :position="[0, 0, 0]"
    @click="onClick(rootNode)"
    @pointer-enter="onEnter(rootNode)"
    @pointer-leave="onLeave"
  >
    <TresSphereGeometry :args="[RAD[0], 48, 48]" />
    <TresMeshStandardMaterial
      :map="sunTex"
      color="#ffffff"
      :emissive="0xFF8A20"
      :emissive-intensity="1.5"
      :emissive-map="sunTex"
      :metalness="0.1"
      :roughness="0.9"
    />
  </TresMesh>

  <TresMesh
    v-for="node in l1Nodes"
    :key="node.id"
    :ref="(el: any) => { if (el) planetRefs[node.id] = el }"
    :position="node.position"
    @click="onPlanetClick(node)"
    @pointer-enter="onEnter(node)"
    @pointer-leave="onLeave"
  >
    <TresSphereGeometry :args="[node.radius, 32, 32]" />
    <TresMeshStandardMaterial
      :map="getPlanetTextureForNode(node)"
      :normal-map="getPlanetNormalMap(node)"
      :emissive-map="getPlanetEmissiveMap(node)"
      color="#ffffff"
      :emissive="node.color"
      :emissive-intensity="0.2"
      :metalness="0.3"
      :roughness="0.7"
    />
  </TresMesh>

  <TresMesh
    v-for="node in l2Nodes"
    :key="node.id"
    :ref="(el: any) => { if (el) satelliteRefs[node.id] = el }"
    :position="node.position"
    :visible="false"
    @click="onSatelliteClick(node)"
    @pointer-enter="onEnter(node)"
    @pointer-leave="onLeave"
  >
    <TresSphereGeometry :args="[node.radius, 16, 16]" />
    <TresMeshStandardMaterial
      :map="moonTex"
      color="#c0e8f0"
      :emissive="node.color"
      :emissive-intensity="0.25"
      :metalness="0.2"
      :roughness="0.85"
    />
  </TresMesh>

  <TresMesh
    v-for="node in l3Nodes"
    :key="node.id"
    :ref="(el: any) => { if (el) l3Refs[node.id] = el }"
    :position="node.position"
    :visible="false"
    :rotation="l3Rotations[node.id]"
    :scale="l3Scales[node.id]"
    @click="onClick(node)"
    @pointer-enter="onEnter(node)"
    @pointer-leave="onLeave"
  >
    <TresSphereGeometry :args="[node.radius, 12, 12]" />
    <TresMeshStandardMaterial :color="node.color" :emissive="node.color" :emissive-intensity="0.25" :metalness="0.3" :roughness="0.6" />
  </TresMesh>

  <Html v-for="n in labelNodes" :key="'lb'+n.id" :position="[n.position[0], n.position[1] + n.radius + 0.25, n.position[2]]" center>
    <div class="static-label" :style="{ borderColor: n.color, color: n.color }">{{ n.label }}</div>
  </Html>
  <Html v-for="n in l2Nodes" :key="'el'+n.id" :position="[n.position[0], n.position[1] + n.radius + 0.15, n.position[2]]" center>
    <div v-if="expandedPlanet === n.parentId" class="static-label small" :style="{ borderColor: n.color, color: n.color }">{{ n.label }}</div>
  </Html>
  <Html v-for="n in l3Nodes" :key="'l3l'+n.id" :position="[n.position[0], n.position[1] + n.radius + 0.12, n.position[2]]" center>
    <div v-if="isL3Visible(n)" class="static-label tiny" :style="{ borderColor: n.color, color: n.color }">{{ n.label }}</div>
  </Html>
  <Html v-if="hoveredNode && hoveredNode.level === 2" :position="hoveredPos" center>
    <div class="node-label" :style="{ borderColor: hoveredNode.color }">
      <span class="lb-level">L{{ hoveredNode.level }}</span>
      <span class="lb-text">{{ hoveredNode.label }}</span>
      <span v-if="hoveredNode.done !== undefined" class="lb-status" :class="{ done: hoveredNode.done }">
        {{ hoveredNode.done ? '✓ 已完成' : '○ 未完成' }}
      </span>
    </div>
  </Html>
</template>

<script setup lang="ts">
import { Html } from '@tresjs/cientos'
import * as THREE from 'three'
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { buildGraph, GraphNode, GraphLink, R1, RAD } from '@/data/knowledgeGraph'
import { useGraphSource } from '@/composables/useGraphSource'
import { selectedNode, focusNode, labelNodeIds, controlsInstance, testEcoLevel, expandedPlanet, jumpHighlight } from '@/data/graphState'
import {
  sunTexture, moonTexture, glowTexture, saturnRingTexture,
  makeGlow, makeOrbitLine, makeRing, makeTexturedRing, makeCloudSphere, makePlanetTextureLevels,
  type PlanetTextureSet,
} from '@/utils/planetTextures'

// 图谱来自当前学科包（父组件用 :key="courseId" 保证换课时重新挂载）
const { graphInput } = useGraphSource()
const { nodes, links } = buildGraph(graphInput.value)
const rootNode = nodes.find(n => n.level === 0)!
const l1Nodes = nodes.filter(n => n.level === 1)
const l2Nodes = nodes.filter(n => n.level === 2)
const l3Nodes = nodes.filter(n => n.level === 3)
const labelNodes = [rootNode, ...l1Nodes]

const sunTex = sunTexture()
const moonTex = moonTexture()
const glowTex = glowTexture()
const saturnRingTex = saturnRingTexture()
const planetTextureSets: Record<string, PlanetTextureSet> = {}
l1Nodes.forEach(n => {
  planetTextureSets[n.id] = makePlanetTextureLevels(n.textureType || 'rock', n.color)
})

const cloudMeshes: THREE.Mesh[] = []

interface EcoCfg {
  emissive: number
  atmosphere: number
  ring: number
  orbit: number
  satelliteOrbit: number
  asteroidOrbit: number
  selfRotate: number
}

const ECO_CONFIG: EcoCfg[] = [
  { emissive: 0.15, atmosphere: 0, ring: 0, orbit: 0, satelliteOrbit: 0.06, asteroidOrbit: 0.06, selfRotate: 0.02 },
  { emissive: 0.2, atmosphere: 0, ring: 0, orbit: 0.08, satelliteOrbit: 0.08, asteroidOrbit: 0.08, selfRotate: 0.08 },
  { emissive: 0.25, atmosphere: 0.25, ring: 0, orbit: 0.15, satelliteOrbit: 0.1, asteroidOrbit: 0.1, selfRotate: 0.2 },
  { emissive: 0.3, atmosphere: 0.4, ring: 0.4, orbit: 0.2, satelliteOrbit: 0.12, asteroidOrbit: 0.12, selfRotate: 0.4 },
  { emissive: 0.35, atmosphere: 0.6, ring: 0.7, orbit: 0.25, satelliteOrbit: 0.15, asteroidOrbit: 0.15, selfRotate: 0.7 },
]

function effectiveEco(node: GraphNode): number {
  return testEcoLevel.value !== null ? testEcoLevel.value : (node.ecoLevel || 0)
}

function ecoCfgForLevel(level: number): EcoCfg {
  return ECO_CONFIG[Math.max(0, Math.min(4, level))]
}

function ecoCfg(node: GraphNode): EcoCfg {
  return ecoCfgForLevel(effectiveEco(node))
}

function getPlanetTextureForNode(node: GraphNode): THREE.Texture | null {
  const set = planetTextureSets[node.id]
  if (!set) {
    console.warn(`[KG3D] No texture set for node ${node.id} (${node.label})`)
    return null
  }
  const level = effectiveEco(node)
  const tex = set.levels[Math.min(level, 3)]
  if (!tex) console.warn(`[KG3D] No texture at level ${level} for node ${node.id}`)
  return tex
}

function getPlanetNormalMap(node: GraphNode): THREE.Texture | null {
  return planetTextureSets[node.id]?.normalMap || null
}

function getPlanetEmissiveMap(node: GraphNode): THREE.Texture | null {
  if (effectiveEco(node) < 3) return null
  return planetTextureSets[node.id]?.nightLights || null
}

function getPlanetEmissive(node: GraphNode): number {
  return ecoCfg(node).emissive
}

const selectedId = ref<string | null>(null)

function isL3Visible(node: GraphNode): boolean {
  if (!expandedPlanet.value) return false
  const parent = l2Nodes.find(l2 => l2.id === node.parentId)
  return parent?.parentId === expandedPlanet.value
}


const l3Rotations: Record<string, [number, number, number]> = {}
const l3Scales: Record<string, number> = {}
l3Nodes.forEach(n => {
  l3Rotations[n.id] = [Math.random() * Math.PI * 2, Math.random() * Math.PI * 2, Math.random() * Math.PI * 2]
  l3Scales[n.id] = 0.7 + Math.random() * 0.6
})

const satelliteOffset: Record<string, THREE.Vector3> = {}
l2Nodes.forEach(n => {
  const parent = l1Nodes.find(p => p.id === n.parentId)!
  satelliteOffset[n.id] = new THREE.Vector3(
    n.position[0] - parent.position[0],
    n.position[1] - parent.position[1],
    n.position[2] - parent.position[2],
  )
})

const sunDecorGroup = new THREE.Group()

sunDecorGroup.add(makeGlow(glowTex, 0xFFD040, 5, 0.5))
sunDecorGroup.add(makeGlow(glowTex, 0xFF8A20, 7, 0.3))
sunDecorGroup.add(makeGlow(glowTex, 0xE04010, 9, 0.15))

const l0Rings: { mesh: THREE.Mesh; speed: number }[] = []
const ringConfigs = [
  { r: RAD[0] * 1.4, axis: 'x' as const, speed: 0.005 },
  { r: RAD[0] * 1.55, axis: 'y' as const, speed: -0.003 },
  { r: RAD[0] * 1.7, axis: 'z' as const, speed: 0.004 },
]
ringConfigs.forEach(cfg => {
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(cfg.r, 0.02, 8, 64),
    new THREE.MeshBasicMaterial({ color: 0xFFD040, transparent: true, opacity: 0.4, blending: THREE.AdditiveBlending })
  )
  if (cfg.axis === 'x') ring.rotation.x = Math.PI / 2
  else if (cfg.axis === 'y') ring.rotation.y = Math.PI / 2
  else ring.rotation.x = Math.PI / 3
  sunDecorGroup.add(ring)
  l0Rings.push({ mesh: ring, speed: cfg.speed })
})

const planetDecorGroup = new THREE.Group()
const l1OrbitGroup = new THREE.Group()
const selectionGlowGroup = new THREE.Group()

function buildDecorations(expandedId: string | null = expandedPlanet.value) {
  cloudMeshes.length = 0
  l1OrbitGroup.clear()
  planetDecorGroup.clear()
  l1Nodes.forEach(node => {
    const cfg = ecoCfgForLevel(effectiveEco(node))
    if (cfg.orbit > 0) {
      l1OrbitGroup.add(makeOrbitLine(R1, new THREE.Color(node.color).getHex(), cfg.orbit))
    }
  })

  l1Nodes.forEach(node => {
    const group = new THREE.Group()
    group.position.set(node.position[0], node.position[1], node.position[2])
    const level = effectiveEco(node)
    const cfg = ecoCfgForLevel(level)
    const colorHex = new THREE.Color(node.color).getHex()

    if (cfg.atmosphere > 0) {
      const glow = makeGlow(glowTex, colorHex, node.radius * 3.5, cfg.atmosphere)
      group.add(glow)
    }

    const set = planetTextureSets[node.id]
    if (set?.clouds && level >= 2) {
      const cloudOpacity = level === 2 ? 0.35 : (level === 3 ? 0.5 : 0.65)
      const cloudMesh = makeCloudSphere(node.radius * 1.02, set.clouds, cloudOpacity)
      group.add(cloudMesh)
      cloudMeshes.push(cloudMesh)
    }

    if (node.hasRing && cfg.ring > 0) {
      let ring: THREE.Mesh
      if (node.textureType === 'jupiter' || node.textureType === 'gasSwirl') {
        ring = makeTexturedRing(node.radius * 1.4, node.radius * 2.3, saturnRingTex, cfg.ring)
      } else {
        ring = makeRing(node.radius * 1.4, node.radius * 2.3, colorHex, cfg.ring)
      }
      ring.rotation.x = Math.PI / 2 + 0.15
      group.add(ring)
    }

    if (expandedId === node.id && cfg.satelliteOrbit > 0) {
      const satellites = l2Nodes.filter(l2 => l2.parentId === node.id)
      satellites.forEach(sat => {
        const satDir = satelliteOffset[sat.id]
        const satR = satDir.length()
        const satOrbit = makeOrbitLine(satR, colorHex, cfg.satelliteOrbit, 48)
        const up = new THREE.Vector3(0, 1, 0)
        const quat = new THREE.Quaternion().setFromUnitVectors(up, satDir.clone().normalize())
        satOrbit.quaternion.copy(quat)
        group.add(satOrbit)
      })
    }

    planetDecorGroup.add(group)
  })
}

const mainLinks = links.filter(l => l.thickness >= 0.03).map((link: GraphLink) => {
  const from = new THREE.Vector3(link.from[0], link.from[1], link.from[2])
  const to = new THREE.Vector3(link.to[0], link.to[1], link.to[2])
  const dir = new THREE.Vector3().subVectors(to, from)
  const length = dir.length()
  const mid = new THREE.Vector3().addVectors(from, to).multiplyScalar(0.5)
  const quat = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize())
  const euler = new THREE.Euler().setFromQuaternion(quat)
  return {
    pos: [mid.x, mid.y, mid.z] as [number, number, number],
    rot: [euler.x, euler.y, euler.z] as [number, number, number],
    len: length,
    thickness: link.thickness,
    color: link.color,
  }
})

const flowGroup = new THREE.Group()
const flowDots: { mesh: THREE.Mesh; from: THREE.Vector3; to: THREE.Vector3; t: number; speed: number }[] = []
links.filter(l => l.thickness >= 0.03).forEach(link => {
  const from = new THREE.Vector3(link.from[0], link.from[1], link.from[2])
  const to = new THREE.Vector3(link.to[0], link.to[1], link.to[2])
  const dot = new THREE.Mesh(
    new THREE.SphereGeometry(0.06, 8, 8),
    new THREE.MeshBasicMaterial({ color: new THREE.Color(link.color), transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending })
  )
  flowGroup.add(dot)
  flowDots.push({ mesh: dot, from, to, t: Math.random(), speed: 0.004 + Math.random() * 0.003 })
})

const hoveredId = ref<string | null>(null)
const hoveredNode = ref<GraphNode | null>(null)
const hoveredPos = computed<[number, number, number]>(() => {
  if (!hoveredNode.value) return [0, 0, 0]
  const n = hoveredNode.value
  return [n.position[0], n.position[1] + n.radius + 0.2, n.position[2]]
})

function getDescendants(nodeId: string): string[] {
  const result: string[] = [nodeId]
  const queue = [nodeId]
  while (queue.length) {
    const cur = queue.shift()!
    nodes.forEach(n => { if (n.parentId === cur) { result.push(n.id); queue.push(n.id) } })
  }
  return result
}

let sunMeshEl: any = null
const planetRefs: Record<string, any> = {}
const satelliteRefs: Record<string, any> = {}
const l3Refs: Record<string, any> = {}

function updateSatelliteVisibility() {
  const expanded = expandedPlanet.value
  l2Nodes.forEach(n => {
    const mesh = satelliteRefs[n.id]
    if (mesh) mesh.visible = expanded === n.parentId
  })
  l3Nodes.forEach(n => {
    const mesh = l3Refs[n.id]
    if (!mesh) return
    const parent = l2Nodes.find(l2 => l2.id === n.parentId)
    mesh.visible = expanded !== null && parent?.parentId === expanded
  })
}

function updateSelectionStyles() {
  selectionGlowGroup.clear()
  const sel = selectedId.value
  if (!sel) return

  const selNode = nodes.find(n => n.id === sel)
  if (!selNode) return

  // 只给选中的那个球加光圈 —— 顺带把它父行星也点亮会让画面里出现两圈，
  // 分不清到底选的是谁（从闯关页跳过来时尤其明显）。
  const targets: GraphNode[] = [selNode]

  targets.forEach(target => {
    const isSel = target.id === sel
    const glowColor = target.id === rootNode.id ? 0xFFD040 : 0x00e5ff
    const glowSize = target.radius * 2.8
    const glowOpacity = 0.6
    const glow = makeGlow(glowTex, glowColor, glowSize, glowOpacity)
    glow.position.set(target.position[0], target.position[1], target.position[2])
    selectionGlowGroup.add(glow)

    const ringColor = new THREE.Color(glowColor)
    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(target.radius * 1.6, 0.04, 16, 64),
      new THREE.MeshBasicMaterial({ color: ringColor, transparent: true, opacity: 0.8, blending: THREE.AdditiveBlending })
    )
    ring.position.set(target.position[0], target.position[1], target.position[2])
    ring.rotation.x = Math.PI / 2
    selectionGlowGroup.add(ring)
  })
}

function onEnter(node: GraphNode) {
  hoveredId.value = node.id
  hoveredNode.value = node
  if (node.level === 1) {
    const mesh = planetRefs[node.id]
    if (mesh) mesh.scale.set(1.2, 1.2, 1.2)
  } else if (node.level === 2) {
    const mesh = satelliteRefs[node.id]
    if (mesh) mesh.scale.set(1.4, 1.4, 1.4)
  }
}
function onLeave() {
  const prevId = hoveredId.value
  if (prevId) {
    const prevNode = hoveredNode.value
    if (prevNode?.level === 1) {
      const mesh = planetRefs[prevId]
      if (mesh) mesh.scale.set(1, 1, 1)
    } else if (prevNode?.level === 2) {
      const mesh = satelliteRefs[prevId]
      if (mesh) mesh.scale.set(1, 1, 1)
    }
  }
  hoveredId.value = null
  hoveredNode.value = null
}

function onPlanetClick(node: GraphNode) {
  jumpHighlight.value = false
  if (expandedPlanet.value === node.id) {
    expandedPlanet.value = null
  } else {
    expandedPlanet.value = node.id
  }
  updateSatelliteVisibility()
  buildDecorations()
  selectedNode.value = node
  focusNode.value = node
  labelNodeIds.value = new Set(getDescendants(node.id))
}

function onSatelliteClick(node: GraphNode) {
  jumpHighlight.value = false
  selectedNode.value = node
  focusNode.value = node
  labelNodeIds.value = new Set(getDescendants(node.id))
}

function onClick(node: GraphNode) {
  jumpHighlight.value = false
  selectedNode.value = node
  focusNode.value = node
  labelNodeIds.value = new Set(getDescendants(node.id))
}

function onEmptyClick() {
  jumpHighlight.value = false
  selectedNode.value = null
  focusNode.value = null
  expandedPlanet.value = null
  updateSatelliteVisibility()
  buildDecorations()
  labelNodeIds.value = new Set()
  hoveredId.value = null
  hoveredNode.value = null
  const cc = controlsInstance.value
  if (cc) cc.setLookAt(0, 8, 20, 0, 0, 0, true)
}

function computeCamPos(node: GraphNode): THREE.Vector3 {
  if (node.level === 0) return new THREE.Vector3(0, 8, 20)
  const p = node.position
  const distMap: Record<number, number> = { 1: 9, 2: 4.5, 3: 2.5 }
  const dist = distMap[node.level] || 6
  const len = Math.hypot(p[0], p[1], p[2]) || 1
  return new THREE.Vector3(
    p[0] + (p[0] / len) * dist * 0.35,
    p[1] + dist * 0.45,
    p[2] + (p[2] / len) * dist * 0.35 + dist * 0.55,
  )
}

watch(selectedNode, (node) => {
  selectedId.value = node?.id || null
  updateSelectionStyles()
})

watch(focusNode, (node) => {
  if (!node) return
  const cc = controlsInstance.value
  if (!cc) return
  const targetPos = computeCamPos(node)
  cc.setLookAt(
    targetPos.x, targetPos.y, targetPos.z,
    node.position[0], node.position[1], node.position[2],
    true,
  )
})

watch(testEcoLevel, () => buildDecorations())

watch(expandedPlanet, () => {
  updateSatelliteVisibility()
  buildDecorations()
})

watch(jumpHighlight, () => updateSelectionStyles())

let rafId = 0
onMounted(() => {
  buildDecorations()
  updateSatelliteVisibility()
  selectedId.value = selectedNode.value?.id || null
  updateSelectionStyles()


  const tick = () => {
    if (sunMeshEl) sunMeshEl.rotation.y += 0.002

    l0Rings.forEach(r => { r.mesh.rotation.z += r.speed })

    l1Nodes.forEach(n => {
      const mesh = planetRefs[n.id]
      if (mesh) mesh.rotation.y += ecoCfg(n).selfRotate * 0.03
    })

    l2Nodes.forEach(n => {
      const mesh = satelliteRefs[n.id]
      if (mesh) mesh.rotation.y += 0.01
    })

    cloudMeshes.forEach(m => { m.rotation.y += 0.005 })

    l3Nodes.forEach(n => {
      const mesh = l3Refs[n.id]
      if (mesh) mesh.rotation.y += 0.02
    })

    flowDots.forEach(d => {
      d.t += d.speed
      if (d.t > 1) d.t = 0
      d.mesh.position.lerpVectors(d.from, d.to, d.t)
    })

    rafId = requestAnimationFrame(tick)
  }
  rafId = requestAnimationFrame(tick)
})
onBeforeUnmount(() => cancelAnimationFrame(rafId))
</script>

<style scoped>
.static-label {
  background: rgba(255, 255, 255, 0.75); border: 1px solid rgba(0, 229, 255, 0.6); border-radius: 4px;
  padding: 3px 9px; font-size: 11px; white-space: nowrap; pointer-events: none;
  font-family: 'Inter', 'Noto Sans SC', sans-serif; letter-spacing: 1px;
  box-shadow: 0 0 8px rgba(0, 229, 255, 0.3); font-weight: 600; opacity: 0.9; z-index: 1;
}
.static-label.small { font-size: 10px; padding: 2px 6px; opacity: 0.95; }
.static-label.tiny { font-size: 11px; padding: 1px 5px; opacity: 0.9; }
.node-label {
  background: rgba(255, 255, 255, 0.88); border: 1px solid #111827; border-radius: 6px;
  padding: 4px 10px; display: flex; align-items: center; gap: 6px; white-space: nowrap;
  box-shadow: 0 0 12px rgba(0, 229, 255, 0.4); pointer-events: none;
  font-family: 'Inter', 'Noto Sans SC', sans-serif;
}
.lb-level { font-size: 11px; color: #111827; font-weight: 700; opacity: 0.7; }
.lb-text { font-size: 12px; color: #111827; }
.lb-status { font-size: 10px; color: #6B7280; }
.lb-status.done { color: #6B7280; }
</style>
