<script setup lang="ts">
/**
 * 教师工作台首页：我的课程 + 新建课程。
 *
 * 老师进来第一眼应该是"我在教什么、要开什么"，而不是学生视角的选课中心。
 * 新建只填一个名字，其余结构（图谱/关卡/题目）在工作台里可视化搭建。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { createCourse, deleteCourse, duplicateCourse, getCourses, setCourseStatus } from '@/api/course'

const router = useRouter()

const loading = ref(true)
const error = ref('')
const courses = ref<any[]>([])
const keyword = ref('')

const showCreate = ref(false)
const creating = ref(false)
const createError = ref('')
const form = ref({ name: '', mode: 'blank' as 'blank' | 'copy' })
const copiedFrom = ref('')
/** 发布状态切换：当前正在提交的课程 id + 结果提示 */
const publishing = ref('')
const deleting = ref('')
const tip = ref('')

const filtered = computed(() => {
  const k = keyword.value.trim().toLowerCase()
  if (!k) return courses.value
  return courses.value.filter((c) => String(c.name || '').toLowerCase().includes(k))
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await getCourses()
    courses.value = res.courses ?? []
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '课程列表加载失败'
  } finally {
    loading.value = false
  }
}

function statusLabel(s: string) {
  if (s === 'draft') return '草稿'
  if (s === 'archived') return '已下架'
  return '已发布'
}

function actionLabel(s: string) {
  if (s === 'draft') return '发布'
  if (s === 'archived') return '重新发布'
  return '下架'
}

/** 发布/下架：说清楚会影响到谁，避免老师以为发布=把学生踢出班级 */
async function togglePublish(c: any) {
  const from = c.status || 'published'
  const to = from === 'published' ? 'archived' : 'published'
  const words = to === 'published'
    ? `发布「${c.name}」？\n\n发布后学生能在选课中心看到并自由选修；\n已经通过班级码入班的学生不受影响，仍按班级投放规则学习。`
    : `下架「${c.name}」？\n\n下架后不再出现在选课中心，也不能自由选修；\n已经入班或选过课的学生仍可以继续学习，班级投放规则不变。`
  if (!confirm(words)) return
  publishing.value = c.id
  tip.value = ''
  try {
    const r = await setCourseStatus(c.id, to)
    await load()
    tip.value = to === 'published'
      ? `「${c.name}」已发布，学生现在可以在选课中心选修。`
      : `「${c.name}」已下架，已入班学生不受影响。`
    if (r.warnings?.length) tip.value += ` 提示：${r.warnings.join('；')}`
  } catch (e: any) {
    tip.value = e?.response?.data?.detail || e?.message || '操作失败'
  } finally {
    publishing.value = ''
  }
}

/** 删除课程：课程包内容不可恢复，二次确认；有班级/学生在学时后端会拦下并提示下架 */
async function removeCourse(c: any) {
  const name = c.name || c.id
  if (!window.confirm(
    `删除课程「${name}」？\n\n` +
    '教材、能力图谱、关卡、题目、5C 目标会一并删除，且不可恢复。\n' +
    '已经有班级或学生在学时不能删除，请改用「下架」。'
  )) return
  if (!window.confirm(`再次确认：删除「${name}」后无法恢复。确定吗？`)) return
  deleting.value = c.id
  tip.value = ''
  try {
    await deleteCourse(c.id)
    await load()
    tip.value = `已删除「${name}」`
  } catch (e: any) {
    tip.value = e?.response?.data?.detail || e?.message || '删除失败'
  } finally {
    deleting.value = ''
  }
}

function openCreate() {  form.value = { name: '', mode: 'blank' }
  copiedFrom.value = courses.value[0]?.id ?? ''
  createError.value = ''
  showCreate.value = true
}

function autoId(): string {
  let id = 'c-' + Date.now().toString(36).slice(-6)
  while (courses.value.some((c) => c.id === id)) id = 'c-' + Math.random().toString(36).slice(2, 8)
  return id
}

function blankPack(id: string, name: string) {
  return {
    pack_version: 1,
    course: {
      id,
      name,
      direction: '',
      description: '',
      institution: '',
      term: '',
      theme: { primary: '#3d2f22', secondary: '#8b5e34', accent: '#a8896a', background: '#f7f2e8' },
      tags: [],
    },
    levels: [],
    ability_dims: [
      { id: 'dim-1', name: '基础概念', description: '' },
      { id: 'dim-2', name: '分析建模', description: '' },
      { id: 'dim-3', name: '实践应用', description: '' },
    ],
    task_ability: {},
    outcomes: [],
    // 5C = 课/赛/证/研/岗：少一类，5C 专区就只剩四栏。
    // 这门课暂时用不上也没关系——分类存在，栏位就在，老师往里加条目即可。
    categories: {
      course: { label: '课程', icon: '📘', desc: '进阶课程 / 先修后续 / 考研方向' },
      competition: { label: '竞赛', icon: '🏆', desc: '学科竞赛 / 级别与主办单位' },
      certificate: { label: '证书', icon: '🎖️', desc: '职业资格 / 1+X 认证' },
      research: { label: '科研', icon: '🔬', desc: '科研方向 / 大创与课题' },
      position: { label: '岗位', icon: '💼', desc: '目标岗位 / 任职要求' },
    },
    knowledge: { nodes: [], edges: [], task_node_map: {} },
    stages: {},
    env_templates: [],
    agents: {},
  }
}

async function doCreate() {
  const name = form.value.name.trim()
  if (!name) {
    createError.value = '请填写课程名称'
    return
  }
  creating.value = true
  createError.value = ''
  try {
    const id = autoId()
    // blank = 我们的标准骨架（四步流程留空，老师自己填）
    // copy  = 复制一门现有课程（含教材资产），换名字就能开新学期
    const res =
      form.value.mode === 'copy' && copiedFrom.value
        ? await duplicateCourse(copiedFrom.value, id, name)
        : await createCourse(blankPack(id, name))
    const newId = res.course_id || id
    showCreate.value = false
    await load()
    router.push(`/studio/${newId}`)
  } catch (e: any) {
    createError.value = e?.response?.data?.detail || e?.message || '创建失败'
  } finally {
    creating.value = false
  }
}

function enter(c: any) {
  router.push(`/studio/${c.id}`)
}

onMounted(load)
</script>

<template>
  <div class="th-page theme-book">
    <header class="th-head">
      <div class="th-brand">
        <div class="th-logo">◈</div>
        <div>
          <h1 class="th-title">建课工作台</h1>
          <p class="th-sub">我的课程 · 共 {{ courses.length }} 门</p>
        </div>
      </div>
      <div class="th-ops">
        <!-- 教学运营域：建班、成员、按班内容与学情，不属于建课流程 -->
        <router-link class="th-btn th-nav" to="/classes">我的班级</router-link>
        <input v-model="keyword" class="th-search" placeholder="搜索课程名称" />
        <button class="th-btn th-primary" type="button" @click="openCreate">+ 新建课程</button>
      </div>
    </header>

    <div v-if="loading" class="th-state">正在加载课程…</div>
    <div v-else-if="error" class="th-state th-err">{{ error }}</div>

    <main v-else class="th-body">
      <p v-if="tip" class="th-tip">{{ tip }}</p>
      <div v-if="!filtered.length" class="th-empty">
        <div class="th-empty-icon">◈</div>
        <p>{{ keyword ? '没有匹配的课程' : '还没有课程' }}</p>
        <button v-if="!keyword" class="th-btn th-primary" type="button" @click="openCreate">创建第一门课程</button>
      </div>

      <div v-else class="rows">
        <div class="rows-head">
          <span />
          <span>课程</span>
          <span class="n">关卡</span>
          <span class="n">任务</span>
          <span class="n">学生</span>
          <span />
        </div>

        <div
          v-for="(c, i) in filtered"
          :key="c.id"
          class="row"
          @click="enter(c)"
        >
          <span class="row-idx">{{ String(i + 1).padStart(2, '0') }}</span>

          <div class="row-main">
            <b>
              {{ c.name || '未命名课程' }}
              <em v-if="c.direction" class="row-dir">{{ c.direction }}</em>
              <em class="row-status" :class="'is-' + (c.status || 'published')">
                {{ statusLabel(c.status) }}
              </em>
            </b>
            <span :title="c.description || ''">{{ c.description || '暂无简介' }}</span>
          </div>

          <!-- 数据来自 /courses/ 的 stats 摘要 -->
          <span class="row-num">{{ c.stats?.levels ?? '—' }}</span>
          <span class="row-num">{{ c.stats?.tasks ?? '—' }}</span>
          <span class="row-num">{{ c.stats?.students ?? '—' }}</span>

          <div class="row-acts">
            <button
              v-if="c.owned"
              class="row-publish"
              :class="{ 'is-live': c.status === 'published' }"
              type="button"
              :disabled="publishing === c.id"
              title="发布后学生可在选课中心选修；下架不影响已入班学生"
              @click.stop="togglePublish(c)"
            >{{ publishing === c.id ? '处理中' : actionLabel(c.status) }}</button>
            <button
              v-if="c.owned"
              class="row-del"
              type="button"
              :disabled="deleting === c.id"
              title="删除课程（有班级/学生在学时不可删，请先下架）"
              @click.stop="removeCourse(c)"
            >{{ deleting === c.id ? '删除中' : '删除' }}</button>
            <span class="row-go">进入工作台</span>
          </div>
        </div>
      </div>
    </main>

    <!-- 新建课程 -->
    <div v-if="showCreate" class="th-mask" @click.self="showCreate = false">
      <div class="th-modal">
        <header class="th-modal-head">
          <b>新建课程</b>
          <button class="th-btn" type="button" @click="showCreate = false">关闭</button>
        </header>
        <div class="th-modal-body">
          <label class="th-field">
            <span>课程名称</span>
            <input
              v-model="form.name"
              class="th-input"
              placeholder="如 数据结构与算法"
              maxlength="40"
              @keyup.enter="doCreate"
            />
            <em class="th-hint">只需要填名称，课程标识会自动生成。建完直接进工作台画图谱。</em>
          </label>
          <label class="th-field">
            <span>起始内容</span>
            <div class="th-radio-row">
              <button
                class="th-radio"
                :class="{ on: form.mode === 'blank' }"
                type="button"
                @click="form.mode = 'blank'"
              >从零开始（推荐）</button>
              <button
                class="th-radio"
                :class="{ on: form.mode === 'copy' }"
                type="button" :disabled="!courses.length"
                @click="form.mode = 'copy'"
              >复制现有课程</button>
            </div>
            <em v-if="form.mode === 'blank'" class="th-hint">
              标准骨架：教材、能力、关卡、5C 全部留空，按工作台的四步往下填
            </em>
            <select v-else v-model="copiedFrom" class="th-input th-select">
              <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}（{{ c.id }}）</option>
            </select>
          </label>
          <p v-if="createError" class="th-err-msg">{{ createError }}</p>
          <button class="th-btn th-primary th-full" type="button" :disabled="creating" @click="doCreate">
            {{ creating ? '创建中…' : '创建并进入工作台' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* P0-7：局部变量全部别名化到主题 token（视觉规范 §2.6.1） */
.th-page {
  --paper: var(--paper-200);
  --card: var(--paper-50);
  --line: var(--paper-400);
  --ink: var(--ink-900);
  --ink2: var(--ink-700);
  --ink3: var(--ink-500);
  --accent: var(--brand);
  --serif: var(--font-serif);
  min-height: 100vh;
  background: var(--paper);
  color: var(--ink);
  font-family: var(--font-sans); /* 页面正文无衬线，衬线只留给标题/数字 */
}
.th-head {
  display: flex; align-items: center; justify-content: space-between;
  gap: 20px; min-height: 56px; padding: 0 var(--sp-6);
  border-bottom: 1px solid var(--line);
}
.th-brand { display: flex; align-items: center; gap: 12px; }
.th-logo {
  width: 38px; height: 38px; border-radius: var(--r-sm);
  border: 1px solid var(--accent); color: var(--accent);
  display: grid; place-items: center; font-size: 18px;
}
.th-title { font-size: var(--fs-h2); margin: 0; font-weight: 600; }
.th-sub { font-size: var(--fs-xs); color: var(--ink-500); margin: 2px 0 0; }

.th-ops { display: flex; align-items: center; gap: 10px; }
.th-search {
  width: 190px; border: 1px solid var(--line); border-radius: var(--r-sm);
  padding: 7px 10px; font-size: 12.5px; background: var(--card);
  color: var(--ink); font-family: var(--font-sans); outline: none;
}
.th-search:focus { border-color: var(--brand); box-shadow: var(--ring-focus); }
/* 按钮统一无衬线（视觉规范 §3.2）；primary 为 seal 印章钮 */
.th-btn {
  border: 1px solid var(--line); background: var(--card); color: var(--ink2);
  padding: 7px 14px; border-radius: var(--r-sm); cursor: pointer;
  font-size: var(--fs-sm); font-family: var(--font-sans);
}
.th-btn:hover { border-color: var(--brand); color: var(--ink); background: var(--card); }
.th-nav { text-decoration: none; white-space: nowrap; display: inline-flex; align-items: center; }
.th-primary { background: var(--brand); border-color: var(--brand); color: var(--paper-50); font-weight: 600; }
.th-primary:hover { background: var(--brand-deep); border-color: var(--brand-deep); color: var(--paper-50); }
.th-full { width: 100%; margin-top: 6px; }

.th-state { padding: var(--sp-12) var(--sp-4); text-align: center; color: var(--ink-500); }
.th-err { color: var(--danger); }

.th-body { padding: 22px var(--sp-6) 40px; max-width: 1320px; }
.rows {
  max-width: 1180px;
  border-top: 1px solid var(--paper-300);
}
.rows-head,
.row {
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr) 56px 56px 64px 152px;
  align-items: center;
  gap: 14px;
}
.rows-head {
  padding: 7px 8px;
  font-size: var(--fs-xs);
  color: var(--ink-500);
  border-bottom: 1px solid var(--paper-300);
}
.rows-head .n { text-align: right; }

.row {
  padding: 13px 8px;
  border-bottom: 1px solid var(--paper-300);
  cursor: pointer;
  transition: background var(--dur-1) var(--ease-std);
}
/* hover 只换底色：不做抬起、不加阴影 —— 列表不是卡片，不该"飘" */
.row:hover { background: var(--paper-100); }

.row-idx {
  font-size: var(--fs-xs);
  font-weight: 600;
  color: var(--accent);
  font-variant-numeric: tabular-nums;
  letter-spacing: 0.06em;
}

.row-main { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.row-main b {
  display: flex; align-items: center; gap: 8px;
  font-size: var(--fs-h2);
  font-weight: 600;
  letter-spacing: -0.005em;
  color: var(--ink-900);
}
.row-main > span {
  font-size: var(--fs-sm);
  line-height: 1.55;
  color: var(--ink-500);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
/* 方向跟着课程名，不再独占一列 */
.row-dir {
  font-size: var(--fs-xs);
  font-style: normal;
  font-weight: 400;
  color: var(--ink-500);
  padding-left: 7px;
  border-left: 1px solid var(--paper-400);
  line-height: 1.2;
}

.row-num {
  text-align: right;
  font-size: var(--fs-h3);
  font-weight: 600;
  color: var(--ink-900);
  font-variant-numeric: tabular-nums;
}

/* 操作不是按钮，是这一行的去处：字重靠颜色，不靠填充 */
.row-status {
  font-size: var(--fs-xs);
  font-style: normal;
  font-weight: 500;
  margin-left: 8px;
  padding: 2px 7px;
  border-radius: 999px;
  border: 1px solid var(--paper-400);
  color: var(--ink-500);
  background: var(--paper-100);
  white-space: nowrap;
}
.row-status.is-draft { color: var(--warn); border-color: var(--warn); background: transparent; }
.row-status.is-published { color: var(--seal); border-color: var(--seal); background: transparent; }
.row-status.is-archived { color: var(--ink-400); }

.row-acts {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  white-space: nowrap;
}
.row-publish {
  font: inherit;
  font-size: var(--fs-xs);
  color: var(--brand);
  background: var(--paper-50);
  border: 1px solid var(--brand);
  border-radius: var(--r-sm);
  padding: 4px 9px;
  cursor: pointer;
  transition: background var(--dur-1) var(--ease-std), transform var(--dur-1) var(--ease-std);
}
.row-publish:hover { background: var(--brand-soft, var(--paper-100)); transform: translateY(-1px); }
.row-publish:active { transform: scale(0.98); }
.row-publish.is-live { color: var(--ink-500); border-color: var(--paper-400); }
/* 删除：平时克制（灰），悬停才显红，避免误触 */
.row-del {
  font: inherit;
  font-size: var(--fs-xs);
  color: var(--ink-500);
  background: transparent;
  border: 1px solid transparent;
  border-radius: var(--r-sm);
  padding: 4px 7px;
  cursor: pointer;
}
.row-del:hover:not(:disabled) { color: var(--danger); border-color: var(--danger); background: var(--paper-50); }
.row-del:disabled { cursor: default; opacity: 0.6; }
.row-publish:disabled { opacity: 0.55; cursor: default; transform: none; }

.row-go {
  text-align: right;
  font-size: var(--fs-sm);
  font-weight: 500;
  color: var(--brand);
  opacity: 0.75;
  transition: opacity var(--dur-1) var(--ease-std);
}
.row:hover .row-go { opacity: 1; }

.th-tip {
  margin: 0 0 14px;
  padding: 9px 12px;
  font-size: var(--fs-sm);
  color: var(--ink-700);
  background: var(--paper-100);
  border: 1px solid var(--paper-400);
  border-left: 3px solid var(--brand);
  border-radius: var(--r-sm);
}

.th-empty { text-align: center; padding: 70px 0; color: var(--ink-500); }
.th-empty-icon { font-size: 20px; color: var(--ink-300); margin-bottom: 8px; }
.th-empty p { margin: 0 0 14px; font-size: 13px; }

.th-mask {
  position: fixed; inset: 0; background: rgba(var(--ink-rgb), 0.4);
  backdrop-filter: blur(3px);
  display: flex; align-items: center; justify-content: center; z-index: 3000;
}
.th-modal {
  width: min(430px, 94vw); background: var(--card);
  border: 1px solid var(--line); border-radius: var(--r-lg);
  box-shadow: var(--shadow-modal); overflow: hidden;
}
.th-modal-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 12px 16px; border-bottom: 1px solid var(--line); font-size: 13.5px;
}
.th-modal-body { padding: 16px; }
.th-field { display: block; margin-bottom: 14px; }
.th-field > span { display: block; font-size: 12px; color: var(--ink3); margin-bottom: 6px; }
.th-input {
  width: 100%; border: 1px solid var(--line); border-radius: var(--r-sm);
  padding: 8px 10px; font-size: 13px; background: var(--paper-50);
  color: var(--ink); font-family: var(--font-sans); outline: none; box-sizing: border-box;
}
.th-input:focus { border-color: var(--brand); box-shadow: var(--ring-focus); }
.th-select { margin-top: 6px; height: 34px; }
.th-hint { display: block; font-size: 11px; color: var(--ink3); margin-top: 6px; font-style: normal; }
.th-radio-row { display: flex; gap: 8px; }
.th-radio {
  flex: 1; border: 1px solid var(--line); background: var(--paper-50); border-radius: var(--r-sm);
  padding: 9px 10px; font-size: 12px; color: var(--ink2); cursor: pointer;
  font-family: var(--font-sans);
}
.th-radio.on { border-color: var(--accent); color: var(--ink); background: var(--brand-soft); font-weight: 600; }
.th-err-msg { font-size: 12px; color: var(--danger); margin: 0 0 10px; }
</style>
