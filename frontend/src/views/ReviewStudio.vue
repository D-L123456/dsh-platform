<script setup lang="ts">
/**
 * 审核中心（可视化）：AI 出的题默认是草稿，学生看不到。
 * 这里用学生视角逐题预览，一键放行或驳回，不再回旧后台的表格里勾选。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { approveDrafts, deleteItem, getAdminPack, type QuestionItem } from '@/api/admin'
import { getRenderer } from '@/question-types'
import FlowSteps from '@/components/studio/FlowSteps.vue'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => String(route.params.courseId || ''))

const loading = ref(true)
const error = ref('')
const toast = ref('')
const courseName = ref('')
const stages = ref<Record<string, any[]>>({})
const taskNames = ref<Record<string, string>>({})
const busy = ref('')
/** 待确认驳回的题目 id（二次点击确认，替代原生 confirm） */
const confirmRejectId = ref('')

type Row = { taskId: string; stage: number; item: QuestionItem }
const rows = ref<Row[]>([])
const selected = ref<Set<string>>(new Set())

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2400)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const p = await getAdminPack(courseId.value)
    courseName.value = p.course?.name || ''
    stages.value = p.stages || {}
    const names: Record<string, string> = {}
    for (const lv of p.levels || []) {
      for (const t of (lv as any).tasks || []) names[t.id] = t.name
    }
    taskNames.value = names

    const out: Row[] = []
    for (const [taskId, sts] of Object.entries(stages.value)) {
      for (const st of sts || []) {
        for (const it of st.items || []) {
          if ((it as any).draft !== false) out.push({ taskId, stage: st.stage, item: it as QuestionItem })
        }
      }
    }
    // 草稿且未被软删除（deleteItem 只是打 deleted 标记，不过滤会把驳回的题又显示出来）
    rows.value = out.filter((r) => (r.item as any).draft === true && !(r.item as any).deleted)
    selected.value = new Set(rows.value.map((r) => r.item.id))
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

function toggle(id: string) {
  const s = new Set(selected.value)
  if (s.has(id)) s.delete(id)
  else s.add(id)
  selected.value = s
}

function toggleAll() {
  if (selected.value.size === rows.value.length) selected.value = new Set()
  else selected.value = new Set(rows.value.map((r) => r.item.id))
}

async function approve(ids: string[]) {
  if (!ids.length) return
  busy.value = 'approve'
  try {
    const r = await approveDrafts(courseId.value, ids)
    flash(`已放行 ${(r as any)?.approved ?? ids.length} 道题`)
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '放行失败')
  } finally {
    busy.value = ''
  }
}

function reject(id: string) {
  // 原生 confirm 在无障碍/自动化上都别扭，改成按钮二次确认
  if (confirmRejectId.value !== id) {
    confirmRejectId.value = id
    setTimeout(() => {
      if (confirmRejectId.value === id) confirmRejectId.value = ''
    }, 3000)
    return
  }
  confirmRejectId.value = ''
  void doReject(id)
}

async function doReject(id: string) {
  busy.value = id
  try {
    await deleteItem(courseId.value, id)
    flash('已驳回')
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '驳回失败')
  } finally {
    busy.value = ''
  }
}

const rendererFor = (t: string) => getRenderer(t)
const byTask = computed(() => {
  const map: Record<string, Row[]> = {}
  for (const r of rows.value) (map[r.taskId] ||= []).push(r)
  return map
})

onMounted(load)
</script>

<template>
  <div class="rv-page theme-book">
    <header class="rv-head">
      <div class="rv-title">
        <button class="rv-back" type="button" @click="router.push(`/studio/${courseId}/levels`)">←</button>
        <div>
          <div class="rv-course">{{ courseName || '未命名课程' }}</div>
          <div class="rv-sub">审核中心 · {{ rows.length }} 道待审</div>
        </div>
      </div>
      <div class="rv-ops">
        <button class="rv-btn" type="button" @click="toggleAll">
          {{ selected.size === rows.length && rows.length ? '取消全选' : '全选' }}
        </button>
        <button
          class="rv-btn rv-primary"
          type="button"
          :disabled="!selected.size || !!busy"
          @click="approve([...selected])"
        >{{ busy === 'approve' ? '放行中…' : `放行选中（${selected.size}）` }}</button>
      </div>
    </header>

    <FlowSteps current="levels" />

    <div v-if="loading" class="rv-state">正在加载…</div>
    <div v-else-if="error" class="rv-state rv-err">{{ error }}</div>

    <div v-else-if="!rows.length" class="rv-empty">
      <div class="rv-empty-icon">✅</div>
      <p>没有待审的题目</p>
      <p class="rv-empty-hint">AI 出的题会先落成草稿出现在这里，老师放行后学生才看得到。</p>
    </div>

    <main v-else class="rv-list">
      <section v-for="(list, taskId) in byTask" :key="taskId" class="rv-group">
        <div class="rv-group-head">
          <span class="rv-task">{{ taskId }} {{ taskNames[taskId] || '' }}</span>
          <span class="rv-count">{{ list.length }} 道待审</span>
        </div>

        <div v-for="r in list" :key="r.item.id" class="rv-card" :class="{ picked: selected.has(r.item.id) }">
          <div class="rv-card-head">
            <label class="rv-check">
              <input type="checkbox" :checked="selected.has(r.item.id)" @change="toggle(r.item.id)" />
            </label>
            <span class="rv-type">{{ r.item.title || r.item.type }}</span>
            <span class="rv-pts">{{ r.item.points }} 分</span>
            <span class="rv-stage">阶段 {{ r.stage }}</span>
            <span class="rv-actions">
              <button class="rv-btn rv-btn-sm" type="button" @click="router.push(`/studio/${courseId}/levels`)">去改</button>
              <button
                class="rv-btn rv-btn-sm rv-danger"
                :class="{ arming: confirmRejectId === r.item.id }"
                type="button"
                :disabled="busy === r.item.id"
                @click="reject(r.item.id)"
              >{{ confirmRejectId === r.item.id ? '确认删除？' : '驳回' }}</button>
              <button class="rv-btn rv-btn-sm rv-primary" type="button" :disabled="!!busy" @click="approve([r.item.id])">放行</button>
            </span>
          </div>
          <div class="rv-card-body">
            <component
              :is="rendererFor(r.item.type)"
              v-if="rendererFor(r.item.type)"
              :item="r.item"
              :model-value="undefined"
              :disabled="true"
            />
            <pre v-else class="rv-raw">{{ JSON.stringify(r.item.payload, null, 2) }}</pre>
          </div>
        </div>
      </section>
    </main>

    <transition name="rv-fade">
      <div v-if="toast" class="rv-toast">{{ toast }}</div>
    </transition>
  </div>
</template>

<style scoped>
/* P0-7：scoped 蓝青变量 → 全局 token 别名（视觉规范 §2.10.1） */
.rv-page {
  --ink: var(--ink-900); --line: var(--paper-400); --brand: var(--paper-accent, #0c8599); --brand2: var(--paper-500);
  height: 100vh; display: flex; flex-direction: column;
  background: var(--paper-200); color: var(--ink); font-size: 13px;
  font-family: var(--font-sans);
}
.rv-head {
  display: flex; align-items: center; justify-content: space-between;
  min-height: 56px; padding: 0 var(--sp-6);
  background: var(--paper-50); border-bottom: 1px solid var(--line);
}
.rv-title { display: flex; align-items: center; gap: 10px; }
.rv-back {
  border: 1px solid var(--line); background: var(--paper-50); width: 30px; height: 30px;
  border-radius: var(--r-sm); cursor: pointer; font-size: 15px; color: var(--ink-500);
}
.rv-course { font-size: 17px; font-weight: 700; }
.rv-sub { font-size: 12px; color: var(--ink-400); margin-top: 2px; }
.rv-ops { display: flex; gap: 8px; }
.rv-btn {
  border: 1px solid var(--line); background: var(--paper-100); color: var(--ink);
  padding: 7px 14px; border-radius: var(--r-sm); cursor: pointer; font-size: 13px;
}
.rv-btn:disabled { opacity: 0.5; cursor: default; }
/* 「放行」走 ok 系语义色实底 —— 审核页是唯一允许语义色实底按钮的页面（视觉规范 §2.10.3） */
.rv-page .rv-head .rv-ops .rv-primary,
.rv-page .rv-list .rv-actions .rv-primary {
  background: var(--ok) !important;
  border-color: var(--ok) !important;
  color: var(--paper-50) !important;
  font-weight: 600;
}
.rv-page .rv-head .rv-ops .rv-primary:hover:not(:disabled),
.rv-page .rv-list .rv-actions .rv-primary:hover:not(:disabled) {
  background: var(--ok) !important;
  border-color: var(--ok) !important;
  box-shadow: var(--ring-focus);
  transform: none;
}
.rv-page .rv-head .rv-ops .rv-primary:active:not(:disabled),
.rv-page .rv-list .rv-actions .rv-primary:active:not(:disabled) {
  box-shadow: inset 0 1px 2px rgba(var(--ok-rgb), 0.35) !important;
}
.rv-page .rv-head .rv-ops .rv-primary:disabled,
.rv-page .rv-list .rv-actions .rv-primary:disabled {
  background: var(--paper-300) !important;
  border-color: var(--paper-400) !important;
  color: var(--ink-400) !important;
}
/* 「驳回」danger 形制，二次确认（arming）反白 + 过渡 */
.rv-danger { color: var(--danger); transition: background var(--dur-1) var(--ease-std); }
.rv-danger.arming { background: var(--danger); border-color: var(--danger); color: var(--paper-50); }
.rv-btn-sm { padding: 4px 10px; font-size: 12px; }

.rv-state { padding: 40px; text-align: center; color: var(--ink-500); }
.rv-err { color: var(--danger); }
.rv-empty { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 6px; color: var(--ink-500); }
/* 空队列：ok 色藏书章，给完成感（视觉规范 §2.10.6） */
.rv-page .rv-empty-icon { border-color: var(--ok); color: var(--ok); }
.rv-empty-hint { font-size: 12px; color: var(--ink-400); }

.rv-list { flex: 1; overflow: auto; padding: 16px 20px 40px; display: flex; flex-direction: column; gap: 18px; }
.rv-group-head { display: flex; align-items: baseline; gap: 10px; margin-bottom: 8px; }
.rv-task { font-weight: 600; color: var(--brand); }
/* 待审数：warn 系 2px 徽章（视觉规范 §2.10.2） */
.rv-count {
  font-size: 11px; color: var(--warn); background: var(--warn-soft);
  border: 1px solid var(--warn); border-radius: var(--r-seal);
  padding: 1px 7px; letter-spacing: 0.5px;
}

.rv-card { background: var(--paper-50); border: 1px solid var(--line); border-radius: var(--r-md); margin-bottom: 10px; overflow: hidden; }
/* 选中：brand 边 + focus 环（视觉规范 §2.10.4） */
.rv-page .rv-list .rv-card.picked {
  border-color: var(--brand) !important;
  box-shadow: var(--ring-focus) !important;
}
/* 待审卡头：warn-soft 底 + 下界栏（视觉规范 §2.10.4） */
.rv-page .rv-card .rv-card-head {
  display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
  padding: 8px 12px; background: var(--warn-soft) !important;
  border-bottom: 1px solid var(--paper-400) !important; font-size: 12px;
}
.rv-check input { width: 15px; height: 15px; cursor: pointer; }
.rv-type { color: var(--ink-500); }
.rv-pts, .rv-stage { color: var(--ink-400); }
.rv-actions { margin-left: auto; display: flex; gap: 6px; }
/* 题干/解析引用区：批注形制 —— paper-300 底 + paper-500 左缘（视觉规范 §2.10.5） */
.rv-card-body {
  padding: 10px 14px;
  background: var(--paper-300);
  box-shadow: inset 3px 0 0 var(--paper-500);
}
.rv-raw { font-size: 11px; color: var(--ink-700); margin: 0; white-space: pre-wrap; }

.rv-toast {
  position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%);
  background: rgba(var(--ink-rgb), 0.92); color: var(--paper-50); padding: 9px 18px;
  border-radius: var(--r-sm); font-size: 13px; z-index: 4000;
}
.rv-fade-enter-active, .rv-fade-leave-active { transition: opacity 0.2s; }
.rv-fade-enter-from, .rv-fade-leave-to { opacity: 0; }
</style>
