<script setup lang="ts">
/**
 * 课程设置：旧后台里最后三块表单功能的可视化替代。
 * 课程名称/说明 + 能力维度 + 5C 目标，全部就地编辑，改完即存。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { getAdminPack, saveAbilityDims, saveCourse, saveOutcomes } from '@/api/admin'
import FlowSteps from '@/components/studio/FlowSteps.vue'

const route = useRoute()
const router = useRouter()
const courseId = computed(() => String(route.params.courseId || ''))

const loading = ref(true)
const error = ref('')
const toast = ref('')
const busy = ref('')

const meta = ref<any>({ name: '', description: '' })
const dims = ref<any[]>([])
const outcomes = ref<any[]>([])

const CATS = [
  { id: 'competition', label: '竞赛', icon: '🏆' },
  { id: 'certificate', label: '证书', icon: '🎖️' },
  { id: 'research', label: '科研', icon: '🔬' },
  { id: 'position', label: '岗位', icon: '💼' },
]

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => {
    if (toast.value === msg) toast.value = ''
  }, 2200)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const p: any = await getAdminPack(courseId.value)
    meta.value = {
      name: p.course?.name || '',
      description: p.course?.description || '',
    }
    dims.value = (p.ability_dims || []).map((d: any) => ({ ...d }))
    outcomes.value = (p.outcomes || []).map((o: any) => ({
      ...o,
      requirements: { ...(o.requirements || {}) },
    }))
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '加载失败'
  } finally {
    loading.value = false
  }
}

async function saveMeta() {
  if (!meta.value.name.trim()) return flash('课程名称不能为空')
  busy.value = 'meta'
  try {
    await saveCourse(courseId.value, {
      name: meta.value.name.trim(),
      description: meta.value.description || '',
    } as any)
    flash('课程信息已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  } finally {
    busy.value = ''
  }
}

async function saveDims() {
  if (dims.value.some((d) => !String(d.name || '').trim())) return flash('维度名称不能为空')
  busy.value = 'dims'
  try {
    await saveAbilityDims(courseId.value, dims.value as any)
    flash('能力维度已保存')
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  } finally {
    busy.value = ''
  }
}

function addDim() {
  let i = dims.value.length + 1
  while (dims.value.some((d) => d.id === `dim-${i}`)) i += 1
  dims.value.push({ id: `dim-${i}`, name: '', description: '' })
}

function removeDim(i: number) {
  if (dims.value.length <= 1) return flash('至少保留一个能力维度')
  dims.value.splice(i, 1)
}

async function saveOutcomeList() {
  busy.value = 'outcomes'
  try {
    await saveOutcomes(courseId.value, outcomes.value as any)
    flash('5C 目标已保存')
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  } finally {
    busy.value = ''
  }
}

/** Vue 模板不支持 delete 表达式，勾选/取消必须走方法 */
function toggleReq(o: any, dimId: string, on: boolean) {
  if (on) o.requirements[dimId] = 60
  else delete o.requirements[dimId]
}

function addOutcome(cat: string) {
  let i = outcomes.value.length + 1
  while (outcomes.value.some((o) => o.id === `o-${i}`)) i += 1
  outcomes.value.push({ id: `o-${i}`, title: '', category: cat, requirements: {} })
}

const dimName = (id: string) => dims.value.find((d) => d.id === id)?.name || id

onMounted(load)
</script>

<template>
  <div class="set-page theme-soft">
    <header class="set-head">
      <div class="set-title">
        <button class="set-back" type="button" @click="router.push('/teacher')">←</button>
        <div>
          <div class="set-course">{{ meta.name || '课程设置' }}</div>
          <div class="set-sub">课程信息 · 能力维度 · 5C 目标</div>
        </div>
      </div>
      <div class="set-ops">
        <router-link class="set-link" :to="`/studio/${courseId}`">能力图谱</router-link>
      </div>
    </header>

    <FlowSteps current="settings" />

    <div v-if="loading" class="set-state">正在加载…</div>
    <div v-else-if="error" class="set-state set-err">{{ error }}</div>

    <main v-else class="set-body">
      <!-- 课程信息 -->
      <section class="set-card">
        <h3 class="set-card-title">课程信息</h3>
        <label class="set-field">
          <span>课程名称</span>
          <input v-model="meta.name" class="set-input" maxlength="40" />
        </label>
        <label class="set-field">
          <span>一句话说明</span>
          <textarea v-model="meta.description" class="set-input" rows="2" placeholder="这门课讲什么、面向谁" />
        </label>
        <button class="set-btn set-primary" type="button" :disabled="busy === 'meta'" @click="saveMeta">
          {{ busy === 'meta' ? '保存中…' : '保存课程信息' }}
        </button>
      </section>

      <!-- 能力维度 -->
      <section class="set-card">
        <h3 class="set-card-title">
          能力维度
          <span class="set-hint">看板雷达与 5C 要求都用这几维</span>
        </h3>
        <div v-for="(d, i) in dims" :key="d.id" class="set-dim">
          <span class="set-dim-id">{{ d.id }}</span>
          <input v-model="d.name" class="set-input" placeholder="维度名称，如 逻辑推理" />
          <input v-model="d.description" class="set-input" placeholder="说明（可选）" />
          <button class="set-del" type="button" @click="removeDim(i)">✕</button>
        </div>
        <div class="set-row">
          <button class="set-btn" type="button" @click="addDim">+ 维度</button>
          <button class="set-btn set-primary" type="button" :disabled="busy === 'dims'" @click="saveDims">
            {{ busy === 'dims' ? '保存中…' : '保存维度' }}
          </button>
        </div>
      </section>

      <!-- 5C 目标 -->
      <section class="set-card">
        <h3 class="set-card-title">
          5C 目标
          <span class="set-hint">每个目标勾选它要求的维度</span>
        </h3>
        <div v-for="cat in CATS" :key="cat.id" class="set-cat">
          <div class="set-cat-head">
            <span>{{ cat.icon }} {{ cat.label }}</span>
            <button class="set-mini" type="button" @click="addOutcome(cat.id)">+ 目标</button>
          </div>
          <div
            v-for="o in outcomes.filter(x => (x.category || 'course') === cat.id)"
            :key="o.id"
            class="set-out"
          >
            <input v-model="o.title" class="set-input" placeholder="目标名称" />
            <div class="set-req">
              <label v-for="d in dims" :key="d.id" class="set-check">
                <input
                  type="checkbox"
                  :checked="!!o.requirements[d.id]"
                  @change="toggleReq(o, d.id, ($event.target as HTMLInputElement).checked)"
                />
                <span>{{ d.name }}</span>
              </label>
            </div>
          </div>
          <p v-if="!outcomes.filter(x => (x.category || 'course') === cat.id).length" class="set-empty">
            还没有{{ cat.label }}类目标
          </p>
        </div>
        <button class="set-btn set-primary" type="button" :disabled="busy === 'outcomes'" @click="saveOutcomeList">
          {{ busy === 'outcomes' ? '保存中…' : '保存 5C 目标' }}
        </button>
      </section>
    </main>

    <transition name="set-fade">
      <div v-if="toast" class="set-toast">{{ toast }}</div>
    </transition>
  </div>
</template>

<style scoped>
.set-page {
  --ink: #12232e; --line: #d7e3ea; --brand: #1e4e8c; --brand2: #14b8a6;
  min-height: 100vh; display: flex; flex-direction: column;
  background: #f6fafc; color: var(--ink); font-size: 13px;
}
.set-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 10px 18px; background: #fff; border-bottom: 1px solid var(--line);
}
.set-title { display: flex; align-items: center; gap: 10px; }
.set-back {
  border: 1px solid var(--line); background: #fff; width: 30px; height: 30px;
  border-radius: 8px; cursor: pointer; color: #46606f;
}
.set-course { font-size: 15px; font-weight: 700; }
.set-sub { font-size: 12px; color: #6c8291; margin-top: 2px; }
.set-link { font-size: 12.5px; color: var(--brand); text-decoration: none; }

.set-state { padding: 40px; text-align: center; color: #6c8291; }
.set-err { color: #b91c1c; }

.set-body {
  flex: 1; overflow: auto; padding: 16px;
  display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
  gap: 14px; align-content: start;
}
.set-card { background: #fff; border: 1px solid var(--line); border-radius: 12px; padding: 14px; }
.set-card-title {
  font-size: 13px; font-weight: 700; color: var(--brand);
  margin: 0 0 12px; display: flex; align-items: baseline; gap: 8px;
}
.set-hint { font-size: 11px; color: #8ba3b1; font-weight: 400; }

.set-field { display: block; margin-bottom: 12px; }
.set-field > span { display: block; font-size: 12px; color: #5b7382; margin-bottom: 5px; }
.set-input {
  width: 100%; border: 1px solid var(--line); border-radius: 8px;
  padding: 7px 10px; font-size: 13px; color: var(--ink);
  background: #fbfdfe; outline: none; font-family: inherit; box-sizing: border-box;
}
.set-input:focus { border-color: var(--brand2); background: #fff; }

.set-btn {
  border: 1px solid var(--line); background: #fff; color: var(--ink);
  padding: 7px 14px; border-radius: 8px; cursor: pointer; font-size: 12.5px;
}
.set-primary { background: var(--brand); border-color: var(--brand); color: #fff; }
.set-row { display: flex; gap: 8px; }

.set-dim { display: grid; grid-template-columns: 62px 1fr 1fr 24px; gap: 8px; margin-bottom: 8px; align-items: center; }
.set-dim-id { font-size: 11px; color: #8ba3b1; }
.set-del { border: none; background: transparent; color: #c2410c; cursor: pointer; }

.set-cat { margin-bottom: 14px; }
.set-cat-head {
  display: flex; align-items: center; justify-content: space-between;
  font-size: 12px; color: #46606f; padding-bottom: 5px; margin-bottom: 7px;
  border-bottom: 1px dashed #eaf2f7;
}
.set-mini {
  border: 1px solid var(--line); background: #fff; border-radius: 6px;
  padding: 2px 8px; font-size: 11px; cursor: pointer; color: #46606f;
}
.set-out { margin-bottom: 10px; }
.set-req { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 6px; }
.set-check { display: flex; align-items: center; gap: 4px; font-size: 11.5px; color: #5b7382; }
.set-check input { width: 13px; height: 13px; }
.set-empty { font-size: 11.5px; color: #a8bcc8; margin: 2px 0 0; }

.set-toast {
  position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%);
  background: rgba(18, 35, 46, 0.92); color: #fff; padding: 9px 18px;
  border-radius: 9px; font-size: 13px; z-index: 4000;
}
.set-fade-enter-active, .set-fade-leave-active { transition: opacity 0.2s; }
.set-fade-enter-from, .set-fade-leave-to { opacity: 0; }
</style>
