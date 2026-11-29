<template>
  <div class="kg-root">
    <div class="kg-left">
      <TresCanvas clear-color="#0B1F19">
        <TresPerspectiveCamera :position="[0, 8, 20]" :fov="50" :near="0.1" :far="400" />
        <TresFogExp2 :args="['#0B1F19', 0.012]" />
        <TresAmbientLight :intensity="0.5" color="#1a3a5a" />
        <TresDirectionalLight :position="[6, 10, 6]" :intensity="0.8" color="#3ee2bc" />
        <TresPointLight :position="[0, 6, 0]" :intensity="2" color="#3ee2bc" :distance="30" />
        <TresPointLight :position="[-8, 3, 8]" :intensity="1" color="#33b398" :distance="25" />
        <TresPointLight :position="[8, 3, -8]" :intensity="1" color="#A78BFA" :distance="25" />
        <primitive :object="stars" />

        <KnowledgeGraph3D v-if="ready" :key="String(currentCourseId)" />
        <CameraControls ref="ccRef" make-default :min-distance="3" :max-distance="40" :enable-pan="false" :smooth-time="1.2" />
      </TresCanvas>
      <div class="kg-hint">拖动旋转 · 滚轮缩放 · 点击球体查看详情</div>

      <button class="kg-back-btn" @click="goBack">← {{ fromPlay ? '返回闯关' : '返回' }}</button>

    </div>
    <div class="kg-right">
      <KnowledgeDetail
        :node="selectedNode"
        @open-textbook="onOpenTextbook"
        @open-video="onOpenVideo"
        @open-ppt="onOpenPpt"
        @go-exercise="onGoExercise"
      />
    </div>

    <transition name="fade">
      <div v-if="textbookModal.visible" class="tb-modal-mask" @click.self="closeTextbookModal">
        <div class="tb-modal">
          <div class="tb-modal-head">
            <div class="tb-modal-title">
              <span class="tb-chapter">{{ textbookModal.nodeId }} · {{ textbookModal.nodeName }}</span>
              <span class="tb-section">教材内容</span>
            </div>
            <button class="tb-close" @click="closeTextbookModal">✕</button>
          </div>
          <div class="tb-modal-body">
            <div v-if="textbookModal.loading" class="tb-loading">加载教材中...</div>
            <div v-else-if="textbookModal.siblingNodes.length > 0" class="tb-sections-wrap">
              <div class="tb-section-nav">
                <div
                  v-for="node in textbookModal.siblingNodes"
                  :key="node.id"
                  class="tb-nav-item"
                  :class="{ active: textbookModal.selectedSiblingId === node.id }"
                  @click="selectSiblingNode(node)"
                >
                  <span class="tb-nav-num">{{ node.id }}</span>
                  <span class="tb-nav-title">{{ node.label }}</span>
                </div>
              </div>
              <div class="tb-section-content">
                <div v-if="textbookModal.loading" class="tb-loading">加载中...</div>
                <div v-else-if="textbookModal.siblingSections.length > 0">
                  <div class="tb-content" v-html="currentTextbookHtml"></div>
                </div>
                <div v-else class="tb-empty">
                  <div class="tb-empty-icon">📚</div>
                  <div class="tb-empty-text">该知识点暂无电子教材</div>
                </div>
              </div>
            </div>
            <div v-else class="tb-empty">
              <div class="tb-empty-icon">📚</div>
              <div class="tb-empty-text">该知识点暂无电子教材</div>
            </div>
          </div>
        </div>
      </div>
    </transition>

    <transition name="fade">
      <div v-if="videoModal.visible" class="tb-modal-mask" @click.self="videoModal.visible = false">
        <div class="tb-modal">
          <div class="tb-modal-head">
            <div class="tb-modal-title">
              <span class="tb-section">教学视频</span>
            </div>
            <button class="tb-close" @click="videoModal.visible = false">✕</button>
          </div>
          <div class="tb-modal-body">
            <div class="video-placeholder">
              <div class="video-frame">
                <div class="play-icon">▶</div>
                <div class="video-label">VIDEO // {{ videoModal.nodeId }}</div>
              </div>
              <div class="video-hint">视频资源建设中</div>
            </div>
          </div>
        </div>
      </div>
    </transition>

    <transition name="fade">
      <div v-if="pptModal.visible" class="tb-modal-mask" @click.self="pptModal.visible = false">
        <div class="tb-modal">
          <div class="tb-modal-head">
            <div class="tb-modal-title">
              <span class="tb-section">课件 PPT</span>
            </div>
            <button class="tb-close" @click="pptModal.visible = false">✕</button>
          </div>
          <div class="tb-modal-body">
            <div class="ppt-preview">
              <div class="ppt-slide">
                <div class="ppt-title">{{ selectedNode?.label || '知识点' }}</div>
                <div class="ppt-bullets">
                  <div class="ppt-bullet">▸ 内容建设中</div>
                </div>
                <div class="ppt-footer">数据库 训练营 · {{ pptModal.nodeId }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </transition>
  </div>
</template>

<script setup lang="ts">
import { TresCanvas } from '@tresjs/core'
import { CameraControls } from '@tresjs/cientos'
import KnowledgeGraph3D from '@/components/KnowledgeGraph3D.vue'
import KnowledgeDetail from '@/components/KnowledgeDetail.vue'
import { selectedNode, focusNode, controlsInstance, testEcoLevel, labelNodeIds, expandedPlanet, jumpHighlight } from '@/data/graphState'
import { GraphNode, buildGraph } from '@/data/knowledgeGraph'
import { getTextbookSection } from '@/api/course'
import { useGraphSource } from '@/composables/useGraphSource'
import { goBackOrHome } from '@/utils/nav'
import { renderMarkdown } from '@/utils/markdown'
import * as THREE from 'three'
import { ref, reactive, watch, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'

import { useSubjectPack } from '@/composables/useSubjectPack'

const router = useRouter()
const { currentCourseId } = useSubjectPack()

/** 是不是从闯关页跳过来的（带 ?from=play） */
const fromPlay = computed(() => route.query.from === 'play')

/**
 * 返回：回到「来的地方」。
 * 原来不管从哪进来都跳课程主页 —— 从闯关页点进来再点返回，就被扔回课程主页了。
 */
function goBack() {
  if (fromPlay.value) {
    const task = typeof route.query.task === 'string' ? route.query.task : ''
    router.push({ path: '/play/' + String(currentCourseId.value || ''), query: task ? { task } : {} })
    return
  }
  // 站内还有上一页就退回去；直接打开链接时回这门课的能力页
  goBackOrHome(
    router,
    currentCourseId.value ? '/capability/' + String(currentCourseId.value) : '/courses'
  )
}
const route = useRoute()

// 学科包驱动的图谱数据（原来这里是写死的数据库能力/思维导图）
const { abilities, knowledge, graphInput, ensureLoaded } = useGraphSource()
const ready = ref(false)
const graphNodes = computed(() => buildGraph(graphInput.value).nodes)

/** 学科包里的知识点（含教材 resources） */
const kpById = computed<Record<string, any>>(() => {
  const out: Record<string, any> = {}
  for (const n of graphInput.value.knowledge) out[n.id] = n
  return out
})
const packResources = computed<Record<string, any[]>>(() => {
  const out: Record<string, any[]> = {}
  for (const n of useSubjectPack().manifest.value?.knowledge?.nodes ?? []) out[n.id] = n.resources ?? []
  return out
})
const resourcesOf = (id: string) => packResources.value[id] ?? []
const sectionIdOf = (url: string) => {
  const m = String(url || '').match(/\/textbook\/([^/?#]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}

/** 教材小节（学科包自带资产，走 /courses/{id}/textbook/{section}） */
interface TextbookSection {
  section_id: number
  chapter_id: number
  chapter_number: number
  section_number: string
  title: string
  content_md: string
  node_ids: string[]
}

const ccRef = ref<any>(null)
watch(() => ccRef.value?.instance, (inst) => {
  if (inst) controlsInstance.value = inst
}, { immediate: true })

const starCount = 800
const starPos = new Float32Array(starCount * 3)
for (let i = 0; i < starCount; i++) {
  const r = 60 + Math.random() * 90
  const theta = Math.random() * Math.PI * 2
  const phi = Math.acos(2 * Math.random() - 1)
  starPos[i * 3] = r * Math.sin(phi) * Math.cos(theta)
  starPos[i * 3 + 1] = r * Math.cos(phi)
  starPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta)
}
const starGeo = new THREE.BufferGeometry()
starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3))
const stars = new THREE.Points(
  starGeo,
  new THREE.PointsMaterial({ size: 0.5, color: 0x88ddff, transparent: true, opacity: 0.7, sizeAttenuation: true, depthWrite: false })
)

const textbookModal = reactive({
  visible: false,
  loading: false,
  nodeId: '',
  nodeName: '',
  siblingNodes: [] as GraphNode[],
  selectedSiblingId: '',
  siblingSections: [] as TextbookSection[],
  activeIdx: 0,
})
const videoModal = reactive({ visible: false, nodeId: '' })
const pptModal = reactive({ visible: false, nodeId: '' })

/** 教材入口来自学科包：知识点上挂的 resources（url 形如 /textbook/<sectionId>） */
async function loadPackSection(id: string) {
  const res = resourcesOf(id).find((r: any) => sectionIdOf(r.url))
  if (!res) {
    textbookModal.siblingSections = []
    return
  }
  const sec = await getTextbookSection(String(currentCourseId.value || ''), sectionIdOf(res.url))
  textbookModal.siblingSections = [
    {
      section_id: 0,
      chapter_id: 0,
      chapter_number: 0,
      section_number: '',
      title: sec.title || res.title || id,
      content_md: sec.content || '',
      node_ids: sec.node_ids ?? [],
    },
  ] as any
}

async function onOpenTextbook(nodeId: string, nodeName: string) {
  textbookModal.nodeId = nodeId
  textbookModal.nodeName = nodeName
  textbookModal.visible = true
  textbookModal.loading = true
  textbookModal.siblingNodes = []
  textbookModal.selectedSiblingId = nodeId
  textbookModal.siblingSections = []
  textbookModal.activeIdx = 0
  try {
    const self = kpById.value[nodeId]
    const withTextbook = (id: string) => resourcesOf(id).some((r: any) => sectionIdOf(r.url))
    // 同一个父知识点（或同一个维度）下、所有带教材的兄弟，做成左侧小导航
    const siblingIds = self?.parentId
      ? Object.keys(kpById.value).filter((id) => kpById.value[id]?.parentId === self.parentId)
      : Object.keys(kpById.value).filter((id) => kpById.value[id]?.dimId === self?.dimId)
    const candidates = siblingIds.filter(withTextbook).sort()
    const ids = candidates.length ? candidates : [nodeId]
    textbookModal.siblingNodes = ids.map(
      (id) =>
        ({
          id,
          level: 2,
          label: kpById.value[id]?.name || id,
          parentId: null,
          position: [0, 0, 0],
          radius: 0,
          color: '#2a8d9a',
          emissiveIntensity: 0,
        }) as GraphNode
    )
    const selected = ids.includes(nodeId) ? nodeId : ids[0]
    textbookModal.selectedSiblingId = selected
    await loadPackSection(selected)
  } catch {
    textbookModal.siblingSections = []
  } finally {
    textbookModal.loading = false
  }
}

function onOpenVideo(nodeId: string) {
  videoModal.nodeId = nodeId
  videoModal.visible = true
}

function onOpenPpt(nodeId: string) {
  pptModal.nodeId = nodeId
  pptModal.visible = true
}

function closeTextbookModal() {
  textbookModal.visible = false
}

async function selectSiblingNode(node: GraphNode) {
  textbookModal.selectedSiblingId = node.id
  textbookModal.activeIdx = 0
  textbookModal.loading = true
  try {
    await loadPackSection(node.id)
  } catch {
    textbookModal.siblingSections = []
  } finally {
    textbookModal.loading = false
  }
}

const currentTextbookHtml = computed(() => {
  const sec = textbookModal.siblingSections[textbookModal.activeIdx]
  if (!sec?.content_md) return '<p>暂无内容</p>'
  return renderMarkdown(sec.content_md)
})

/** 「去练习」→ 学科包版闯关页（带上该知识点关联的任务，不再是写死的 /challenge/lv/idx） */
function onGoExercise(nodeId: string) {
  const kp = knowledge.value.find((k) => k.id === nodeId)
  let taskId = kp?.taskIds?.[0] || ''
  if (!taskId) {
    const ab = abilities.value.find((a) => a.id === nodeId)
    if (ab && ab.tasks.length) taskId = ab.tasks[0]
  }
  const id = String(currentCourseId.value || '')
  router.push({ path: '/play/' + id, query: taskId ? { task: taskId } : undefined })
}

function setEco(level: number | null) {
  testEcoLevel.value = level
}

onMounted(async () => {
  await ensureLoaded()
  ready.value = true

  const focusNodeId = route.params.focusNodeId as string | undefined
  if (!focusNodeId) return
  const nodes = graphNodes.value
  const node = nodes.find(n => n.id === focusNodeId)
  if (!node) return

  if (node.level === 2) {
    expandedPlanet.value = node.parentId
  } else if (node.level === 1) {
    expandedPlanet.value = node.id
  } else if (node.level === 3) {
    const parent = nodes.find(n => n.id === node.parentId)
    if (parent) expandedPlanet.value = parent.parentId
  }

  setTimeout(() => {
    selectedNode.value = node
    focusNode.value = node
    jumpHighlight.value = true
    labelNodeIds.value = new Set([node.id, ...nodes.filter(n => n.parentId === node.id || n.parentId?.startsWith(node.id)).map(n => n.id)])
  }, 300)
})
</script>

<style scoped>
.kg-root { width: 100vw; height: 100vh; display: flex; overflow: hidden; background: #0B1F19; }
.kg-left { width: 80%; height: 100%; position: relative; overflow: hidden; z-index: 1; }
.kg-left :deep(canvas) { position: absolute; inset: 0; }
.kg-hint {
  position: absolute; bottom: 16px; left: 50%; transform: translateX(-50%);
  /* 深色 3D 背景上，浅青半透明几乎看不见，提亮到可读 */
  font-size: 11px; color: rgba(226, 232, 240, 0.78); letter-spacing: 2px;
  font-family: 'Inter', 'Noto Sans SC', sans-serif; pointer-events: none; z-index: 10;
}
.kg-right { width: 20%; height: 100%; padding: 16px; box-sizing: border-box; z-index: 10; position: relative; }
.kg-back-btn {
  position: absolute; top: 16px; left: 16px; z-index: 20;
  /* 原来白底 + 浅青字，对比度低到看不清；改白底深字 */
  padding: 8px 18px; background: rgba(255, 255, 255, 0.94); border: 1px solid rgba(14, 116, 144, 0.35);
  border-radius: 8px; color: #0F172A; font-size: 13px; font-weight: 600;
  cursor: pointer; letter-spacing: 1px;
  box-shadow: 0 4px 14px rgba(0, 0, 0, 0.28);
  font-family: 'Inter', 'Noto Sans SC', sans-serif; transition: all 0.2s;
}
.kg-back-btn:hover {
  background: #fff; border-color: rgba(14, 116, 144, 0.7);
  box-shadow: 0 6px 20px rgba(0, 0, 0, 0.34); transform: translateY(-1px);
}
.kg-test-panel {
  position: absolute; top: 16px; right: 16px; z-index: 20;
  background: rgba(255, 255, 255, 0.85); border: 1px solid rgba(0, 229, 255, 0.3); border-radius: 8px;
  padding: 10px 12px; pointer-events: auto;
  font-family: 'Inter', 'Noto Sans SC', sans-serif;
}
.kg-test-title { font-size: 10px; color: rgba(0, 229, 255, 0.6); margin-bottom: 6px; letter-spacing: 1px; }
.kg-test-btns { display: flex; flex-wrap: wrap; gap: 4px; max-width: 180px; }
.kg-test-btns button {
  background: rgba(0, 229, 255, 0.08); border: 1px solid rgba(0, 229, 255, 0.25); border-radius: 4px;
  color: #6B7280; font-size: 10px; padding: 3px 7px; cursor: pointer; transition: all 0.2s;
  font-family: inherit;
}
.kg-test-btns button:hover { background: rgba(0, 229, 255, 0.2); border-color: rgba(0, 229, 255, 0.5); }
.kg-test-btns button.active { background: rgba(0, 229, 255, 0.35); border-color: #111827; color: #fff; box-shadow: 0 0 8px rgba(0, 229, 255, 0.4); }

.tb-modal-mask {
  position: fixed; inset: 0; z-index: 100; background: rgba(0, 0, 0, 0.5);
  display: flex; align-items: center; justify-content: center; backdrop-filter: blur(4px);
}
.tb-modal {
  width: 70vw; max-width: 900px; height: 80vh; background: #fff; border-radius: 12px;
  box-shadow: 0 20px 60px rgba(0, 0, 0, 0.3); display: flex; flex-direction: column; overflow: hidden;
}
.tb-modal-head {
  display: flex; align-items: center; justify-content: space-between; padding: 14px 20px;
  border-bottom: 1px solid #e2e8f0; background: #f8fafc; flex-shrink: 0;
}
.tb-modal-title { display: flex; flex-direction: column; gap: 2px; }
.tb-chapter { font-size: 11px; color: #64748b; letter-spacing: 1px; }
.tb-section { font-size: 16px; color: #0f172a; font-weight: 600; }
.tb-close {
  width: 32px; height: 32px; border: none; background: rgba(0, 0, 0, 0.05); border-radius: 8px;
  font-size: 16px; color: #64748b; cursor: pointer; transition: all 0.2s;
}
.tb-close:hover { background: rgba(0, 0, 0, 0.1); color: #1e293b; }
.tb-modal-body { flex: 1; overflow: hidden; padding: 0; }
.tb-loading { flex: 1; display: flex; align-items: center; justify-content: center; font-size: 14px; color: #64748b; }
.tb-sections-wrap { display: flex; height: 100%; }
.tb-section-nav { width: 200px; border-right: 2px solid #e2e8f0; overflow-y: auto; padding: 8px; flex-shrink: 0; background: #f8fafc; }
.tb-nav-item { display: flex; align-items: center; gap: 6px; padding: 8px 10px; border-radius: 6px; cursor: pointer; transition: background 0.15s; }
.tb-nav-item:hover { background: rgba(17, 24, 39, 0.08); }
.tb-nav-item.active { background: rgba(17, 24, 39, 0.15); }
.tb-nav-num { font-size: 11px; color: #00838f; font-weight: 600; flex-shrink: 0; }
.tb-nav-title { font-size: 12px; color: #1e293b; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tb-section-content { flex: 1; overflow-y: auto; padding: 20px; }
.tb-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; }
.tb-empty-icon { font-size: 48px; opacity: 0.5; }
.tb-empty-text { font-size: 16px; color: #64748b; }
.tb-content { font-size: 14px; color: #1e293b; line-height: 1.8; }
.tb-content :deep(h1) { font-size: 22px; margin: 16px 0 8px; color: #0f172a; }
.tb-content :deep(h2) { font-size: 18px; margin: 14px 0 6px; color: #1e293b; }
.tb-content :deep(h3) { font-size: 16px; margin: 12px 0 4px; color: #334155; }
.tb-content :deep(p) { margin: 8px 0; }
.tb-content :deep(ul), .tb-content :deep(ol) { padding-left: 24px; margin: 8px 0; }
.tb-content :deep(li) { margin: 4px 0; }
.tb-content :deep(code) { background: #f1f5f9; padding: 2px 6px; border-radius: 4px; font-size: 13px; color: #be185d; }
.tb-content :deep(pre) { background: #F3F4F6; color: #0f172a; padding: 12px 16px; border-radius: 8px; overflow-x: auto; margin: 12px 0; }
.tb-content :deep(pre code) { background: none; color: inherit; padding: 0; }
.tb-content :deep(table) { border-collapse: collapse; width: 100%; margin: 12px 0; }
.tb-content :deep(th), .tb-content :deep(td) { border: 1px solid #e2e8f0; padding: 8px 12px; text-align: left; }
.tb-content :deep(th) { background: #f8fafc; font-weight: 600; }

.video-placeholder, .ppt-preview { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 16px; min-height: 300px; }
.video-frame {
  width: 480px; max-width: 100%; height: 270px; background: #F3F4F6; border-radius: 12px;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px;
}
.play-icon { font-size: 48px; color: #111827; }
.video-label { font-size: 12px; color: rgba(0, 229, 255, 0.6); letter-spacing: 2px; }
.video-hint { font-size: 14px; color: #64748b; }
.ppt-slide {
  width: 480px; max-width: 100%; min-height: 320px; background: #fff; border: 2px solid #e2e8f0; border-radius: 12px;
  padding: 32px; display: flex; flex-direction: column; gap: 16px;
}
.ppt-title { font-size: 24px; font-weight: 700; color: #0f172a; }
.ppt-bullets { display: flex; flex-direction: column; gap: 8px; }
.ppt-bullet { font-size: 14px; color: #334155; }
.ppt-footer { font-size: 11px; color: #94a3b8; margin-top: auto; }

.fade-enter-active, .fade-leave-active { transition: opacity 0.25s; }
.fade-enter-from, .fade-leave-to { opacity: 0; }
</style>
