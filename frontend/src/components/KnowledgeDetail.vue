<template>
  <div class="kd-panel">
    <div v-if="!node" class="kd-empty">
      <div class="empty-icon">◉</div>
      <div class="empty-text">选择左侧知识节点</div>
      <div class="empty-sub">点击球体查看详情与学习资源</div>
    </div>
    <template v-else>
      <div class="kd-header">
        <span class="kd-badge" :style="{ borderColor: node.color, color: node.color }">L{{ node.level }}</span>
        <div class="kd-title-area">
          <div class="kd-title">{{ node.label }}</div>
        </div>
      </div>

      <div class="kd-modules">
        <div class="module-card mod-textbook">
          <div class="mod-head">
            <span class="mod-icon">📖</span>
            <span class="mod-name">知识点</span>
          </div>
          <div class="mod-body">
            <template v-if="textbookEntries.length > 0">
              <div
                v-for="entry in textbookEntries"
                :key="entry.id"
                class="mod-item"
                @click="$emit('openTextbook', entry.id, entry.name)"
              >
                <span class="item-num">{{ entry.id }}</span>
                <span class="item-title">{{ entry.name }}</span>
                <span class="item-arrow">→</span>
              </div>
            </template>
            <div v-else class="mod-empty">暂无教材</div>
          </div>
        </div>

        <div class="module-card mod-video">
          <div class="mod-head">
            <span class="mod-icon">🎬</span>
            <span class="mod-name">视频</span>
          </div>
          <div class="mod-body">
            <template v-if="resVideo.length">
              <div v-for="(r, i) in resVideo" :key="'v' + i" class="mod-item" @click="openRes(r)">
                <span class="item-title">{{ r.title || '未命名视频' }}</span>
                <span class="item-arrow">▶</span>
              </div>
            </template>
            <div v-else class="mod-empty">暂无视频（老师可在后台添加）</div>
          </div>
        </div>

        <div class="module-card mod-ppt">
          <div class="mod-head">
            <span class="mod-icon">📊</span>
            <span class="mod-name">PPT</span>
          </div>
          <div class="mod-body">
            <template v-if="resPpt.length">
              <div v-for="(r, i) in resPpt" :key="'p' + i" class="mod-item" @click="openRes(r)">
                <span class="item-title">{{ r.title || '未命名课件' }}</span>
                <span class="item-arrow">→</span>
              </div>
            </template>
            <div v-else class="mod-empty">暂无 PPT（老师可在后台添加）</div>
          </div>
        </div>

        <div class="module-card mod-doc">
          <div class="mod-head">
            <span class="mod-icon">📄</span>
            <span class="mod-name">文档资料</span>
          </div>
          <div class="mod-body">
            <template v-if="resDoc.length">
              <div v-for="(r, i) in resDoc" :key="'d' + i" class="mod-item" @click="openRes(r)">
                <span class="item-title">{{ r.title || '未命名文档' }}</span>
                <span class="item-arrow">→</span>
              </div>
            </template>
            <div v-else class="mod-empty">暂无文档（老师可在后台添加）</div>
          </div>
        </div>

        <div class="module-card mod-exercise">
          <div class="mod-head">
            <span class="mod-icon">✍</span>
            <span class="mod-name">练习题</span>
          </div>
          <div class="mod-body">
            <div class="mod-item" @click="$emit('goExercise', resolveNodeId())">
              <span class="item-title">{{ node.label }} 闯关练习</span>
              <span class="item-arrow">→</span>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>

  <Teleport to="body">
    <PptPreview
      v-if="pptPreview"
      :url="pptPreview.url"
      :title="pptPreview.title"
      @close="pptPreview = null"
    />
  </Teleport>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { GraphNode } from '@/data/knowledgeGraph'
import { useGraphSource } from '@/composables/useGraphSource'
import { useSubjectPack } from '@/composables/useSubjectPack'
import PptPreview from '@/components/PptPreview.vue'

const props = defineProps<{ node: GraphNode | null }>()
defineEmits<{
  (e: 'openTextbook', nodeId: string, nodeName: string): void
  (e: 'openVideo', nodeId: string): void
  (e: 'openPpt', nodeId: string): void
  (e: 'goExercise', nodeId: string): void
}>()

const node = computed(() => props.node)


/** 行星/知识点都来自当前学科包（原来读的是写死的 ABILITIES / 数据库思维导图） */
const { abilities, knowledge } = useGraphSource()
const { manifest } = useSubjectPack()

/** 这个知识点在学科包里挂的资源（老师在后台「知识点资源」里编辑） */
const resAll = computed<any[]>(() => {
  const id = String(props.node?.id || '')
  if (!id) return []
  const list = (manifest.value?.knowledge?.nodes ?? []) as any[]
  return list.find((n) => n.id === id)?.resources ?? []
})
const resVideo = computed(() => resAll.value.filter((r) => r.type === 'video'))
const resPpt = computed(() => resAll.value.filter((r) => r.type === 'ppt'))
//: 文档 / 其他资料。原来只渲染 video 与 ppt，老师上传的 .md/.pdf/.docx（type=doc）
//: 在知识点详情里根本没有入口 —— 后端明明返回了，学生却看不到。
//: 教材小节（/textbook/）有独立的「教材」阅读入口，这里排除掉避免重复。
/** 在线预览中的 PPT（null 表示未打开） */
const pptPreview = ref<{ url: string; title: string } | null>(null)

const resDoc = computed(() =>
  resAll.value.filter((r) => {
    const t = String(r?.type || '')
    const u = String(r?.url || '')
    if (t === 'video' || t === 'ppt') return false
    if (/\/textbook\//.test(u)) return false
    return true
  })
)

/** 点资源：教材走内置阅读器，其余新开标签页 */
function openRes(r: any) {
  const url = String(r?.url || '')
  if (!url) return
  if (/\/textbook\//.test(url)) {
    emit('openTextbook', resolveNodeId(), props.node?.label || '')
    return
  }
  // PPT 在站内渲染成幻灯片，不再让浏览器弹下载框
  if (/\.pptx?(\?|$)/i.test(url) || String(r?.type || '') === 'ppt') {
    pptPreview.value = { url, title: String(r?.title || '课件') }
    return
  }
  window.open(url, '_blank')
}

function resolveNodeId(): string {
  const n = node.value
  if (!n) return ''
  if (n.level === 0) {
    for (const a of abilities.value) if (a.tasks.length) return a.tasks[0]
    for (const k of knowledge.value) if (k.taskIds.length) return k.taskIds[0]
    return ''
  }
  if (n.level === 1) {
    const ab = abilities.value.find((a) => a.id === n.id)
    if (ab && ab.tasks.length > 0) return ab.tasks[0]
    return n.id
  }
  if (n.level === 3) return n.parentId || n.id
  return n.id
}

const textbookEntries = computed(() => {
  const n = node.value
  if (!n) return []
  // 太阳：列出所有行星
  if (n.level === 0) return abilities.value.map((a) => ({ id: a.id, name: a.label }))
  // 行星：挂在它下面的顶层知识点（用 dimId 认领，不是 parentId）
  if (n.level === 1) {
    const owned = knowledge.value.filter((k) => k.dimId === n.id)
    if (owned.length) return owned.map((k) => ({ id: k.id, name: k.name }))
    return [{ id: n.id, name: n.label }]
  }
  const children = knowledge.value.filter((k) => k.parentId === n.id)
  if (children.length) return children.map((k) => ({ id: k.id, name: k.name }))
  return [{ id: n.id, name: n.label }]
})
</script>

<style scoped>
.kd-panel {
  height: 100%; background: linear-gradient(180deg, rgba(255, 255, 255, 0.92), rgba(240, 248, 252, 0.95));
  border: 1px solid rgba(17, 24, 39, 0.35); border-radius: 8px; padding: 14px;
  display: flex; flex-direction: column; gap: 12px; overflow-y: auto;
  font-family: 'Inter', 'Noto Sans SC', sans-serif;
}

.kd-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; }
.empty-icon { font-size: 48px; color: #00b8d4; text-shadow: 0 0 20px rgba(17, 24, 39, 0.4); animation: pulse 2s ease-in-out infinite; }
.empty-text { font-size: 15px; color: #0e7490; letter-spacing: 2px; }
.empty-sub { font-size: 11px; color: #475569; letter-spacing: 1px; }

.kd-header { display: flex; align-items: center; gap: 10px; padding-bottom: 10px; border-bottom: 1px solid rgba(17, 24, 39, 0.2); flex-shrink: 0; }
.kd-badge { padding: 2px 8px; border: 1px solid; border-radius: 4px; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
.kd-title-area { flex: 1; min-width: 0; }
.kd-title { font-size: 14px; color: #0f172a; font-weight: 600; }


.kd-modules { display: flex; flex-direction: column; gap: 10px; }

.module-card {
  border: 1px solid; border-radius: 8px; overflow: hidden;
  background: rgba(255, 255, 255, 0.8); transition: box-shadow 0.2s;
}
.module-card:hover { box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08); }
.mod-head {
  display: flex; align-items: center; gap: 8px; padding: 8px 12px;
  font-size: 13px; font-weight: 600; letter-spacing: 1px;
}
.mod-icon { font-size: 16px; }
.mod-body { padding: 4px 0; }

.mod-textbook { border-color: rgba(0, 188, 212, 0.4); }
.mod-textbook .mod-head { background: rgba(0, 188, 212, 0.08); color: #00838f; }
.mod-video { border-color: rgba(245, 158, 11, 0.4); }
.mod-video .mod-head { background: rgba(245, 158, 11, 0.08); color: #b45309; }
.mod-ppt { border-color: rgba(124, 92, 230, 0.4); }
.mod-ppt .mod-head { background: rgba(124, 92, 230, 0.08); color: #6d28d9; }
.mod-exercise { border-color: rgba(52, 211, 153, 0.4); }
.mod-exercise .mod-head { background: rgba(52, 211, 153, 0.08); color: #374151; }

.mod-item {
  display: flex; align-items: center; gap: 8px; padding: 7px 12px; cursor: pointer;
  transition: background 0.15s; border-top: 1px solid rgba(0, 0, 0, 0.04);
}
.mod-item:hover { background: rgba(17, 24, 39, 0.06); }
.item-num { font-size: 11px; color: #00838f; font-weight: 600; flex-shrink: 0; min-width: 36px; }
.item-title { font-size: 12px; color: #1e293b; flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.item-arrow { font-size: 12px; color: #94a3b8; flex-shrink: 0; }
.mod-empty { padding: 12px; font-size: 12px; color: #94a3b8; text-align: center; }

@keyframes pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.4; } }
</style>
