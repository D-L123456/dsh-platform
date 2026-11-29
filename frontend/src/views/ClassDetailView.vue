<script setup lang="ts">
import FxNumber from '@/components/common/FxNumber.vue'
/**
 * 班级详情 · 教学运营域
 *
 * 三块内容对应老师带班时的三件事：
 *   学情看板  —— 这个班学得怎么样（按班聚合，可切全课）
 *   动态调整内容 —— 这个班上哪些、什么时候上、上到什么难度（只存差异，不复制课程包）
 *   成员      —— 谁在班里
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  bindClassCourse,
  deleteClass,
  getClassDetail,
  getClassPolicy,
  removeClassMember,
  importRoster,
  saveClassPolicy,
  type ClassDetail,
  type ClassMemberInfo,
  type ClassPolicy,
  type ClassPolicyPayload,
  type PolicyOutlineLevel,
} from '@/api/classes'
import { getCourses } from '@/api/course'
import StatsStudio from '@/views/StatsStudio.vue'
import ClassRosterWall from '@/components/class/ClassRosterWall.vue'
import RosterImportPanel from '@/components/class/RosterImportPanel.vue'

const route = useRoute()
const router = useRouter()
const classId = computed(() => String(route.params.classId || ''))
const cls = ref<ClassDetail | null>(null)
const loading = ref(true)
const error = ref('')
const toast = ref('')
const tab = ref<'stats' | 'roster' | 'content' | 'members'>('stats')
//: 导入名单弹窗：账号=学号、随机初始密码、入班即选课
const showImport = ref(false)
async function onRosterImported() {
  await load()
  flash('名单已导入，账号密码请在弹窗里复制或下载')
}

// --------------------------------------------------------------------------
// 单独补录一个学生：一次导入几十人时总有个别漏掉/后转来的，
// 为了一个人重跑整份名单不值得，所以给一个"学号 + 姓名 → 添加"的入口。
// 走的是同一个 import_students 内核（建号 + join_class + 自动选课），
// 所以不会出现"手工加的号进不了班、选不上课"这种两套逻辑各写一遍的老问题。
// --------------------------------------------------------------------------
const one = ref({ no: '', name: '', busy: false, reset: false })
const oneMsg = ref('')
const oneBad = ref(false)
const onePwd = ref('')
const oneWho = ref('')

async function addOne() {
  if (!cls.value || one.value.busy) return
  const no = one.value.no.trim()
  const name = one.value.name.trim()
  if (!no) {
    oneBad.value = true
    oneMsg.value = '请先填学号'
    onePwd.value = ''
    return
  }
  one.value.busy = true
  oneMsg.value = ''
  onePwd.value = ''
  try {
    const r = await importRoster(cls.value.id, [{ student_no: no, name }], one.value.reset)
    const a = r.accounts?.[0]
    if (!a) {
      oneBad.value = true
      oneMsg.value = r.issues?.[0] || '没有添加成功'
      return
    }
    const who = a.name || a.student_no
    oneWho.value = who
    if (a.status === 'created' || a.status === 'reset') {
      oneBad.value = false
      onePwd.value = a.password || ''
      oneMsg.value = (a.status === 'reset' ? `已重置 ${who} 的密码：` : `已添加 ${who}（${a.student_no}），初始密码：`)
    } else if (a.status === 'skipped') {
      oneBad.value = true
      oneMsg.value = `${who} 未添加：${a.reason}`
    } else if (a.in_class) {
      oneBad.value = true
      oneMsg.value = `${who} 已经在本班了，无需重复添加`
    } else {
      // 学号在平台已有账号（别的班/以前选过课）：直接入班，密码沿用原密码
      oneBad.value = false
      oneMsg.value = `${who} 已有账号，已加入本班；密码沿用原密码，忘记密码可勾选「重置密码」再添加一次`
    }
    if (a.status === 'reset') one.value.reset = false
    await load()
  } catch (e: any) {
    oneBad.value = true
    oneMsg.value = e?.response?.data?.detail || e?.message || '添加失败'
  } finally {
    one.value.busy = false
  }
}

/** 补录后把初始密码复制给老师，避免手抄 */
async function copyOnePwd() {
  if (!onePwd.value) return
  try {
    await navigator.clipboard.writeText(onePwd.value)
    flash(`已复制 ${oneWho.value} 的初始密码`)
  } catch {
    flash(`初始密码：${onePwd.value}`)
  }
}

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => { if (toast.value === msg) toast.value = '' }, 2600)
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    cls.value = await getClassDetail(classId.value)
    if (!cls.value.course_id) await loadBindCourses()
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '班级加载失败'
  } finally {
    loading.value = false
  }
}

// --------------------------------------------------------------------------
// 存量班级补绑课程：没有课程就既看不了学情、也配不了投放
// --------------------------------------------------------------------------
const bindCourses = ref<{ id: string; name: string }[]>([])
const bindCourse = ref('')
const binding = ref(false)

async function loadBindCourses() {
  try {
    // 同建班：能绑的课 = 我能管理的课程，不是"我选的课"
    const r = await getCourses()
    bindCourses.value = (r.courses || []).map((c: any) => ({ id: String(c.id), name: c.name || c.id }))
    if (!bindCourse.value) bindCourse.value = bindCourses.value[0]?.id || ''
  } catch {
    bindCourses.value = []
  }
}

async function doBind() {
  if (!cls.value || !bindCourse.value || binding.value) return
  binding.value = true
  try {
    const r = await bindClassCourse(cls.value.id, bindCourse.value)
    flash(`已绑定「${r.course_name}」，${r.enrolled} 名学生同步选课`)
    await load()
  } catch (e: any) {
    flash(e?.response?.data?.detail || '绑定失败')
  } finally {
    binding.value = false
  }
}

/** 移出班级：后端会同时断开选课记录里的班级归属（不撤销选课本身） */
async function removeMember(m: ClassMemberInfo) {
  if (!cls.value) return
  const who = m.name || m.username || `#${m.user_id}`
  if (!window.confirm(`把「${who}」移出「${cls.value.name}」？\n\n他不会退选这门课，但会失去本班的投放规则与班级学情归属。`)) return
  try {
    await removeClassMember(cls.value.id, m.user_id)
    await load()
    flash(`已把 ${who} 移出班级`)
  } catch (e: any) {
    flash(e?.response?.data?.detail || '移出失败')
  }
}

async function copyCode() {
  if (!cls.value) return
  try {
    await navigator.clipboard.writeText(cls.value.code)
    flash(`已复制班级码 ${cls.value.code}`)
  } catch {
    flash(`班级码：${cls.value.code}`)
  }
}

// --------------------------------------------------------------------------
// 删除班级：建错课、学期结束清理时用；不撤销学生选课
// --------------------------------------------------------------------------
const deleting = ref(false)
async function removeClass() {
  const c = cls.value
  if (!c) return
  if (!window.confirm(
    `删除班级「${c.name}」？\n\n` +
    `· ${c.member_count} 名学生会被移出这个班；\n` +
    '· 学生已选的课程与学习记录保留，不会退课；\n' +
    '· 本班的投放规则（隐藏内容、时间窗）一并删除。'
  )) return
  deleting.value = true
  try {
    await deleteClass(c.id)
    router.push('/classes')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '删除失败')
    deleting.value = false
  }
}

// --------------------------------------------------------------------------
// 动态调整内容：班级内容投放
// --------------------------------------------------------------------------

const EMPTY: ClassPolicyPayload = {
  hidden_levels: [],
  hidden_tasks: [],
  open_at: null,
  due_at: null,
  sequential: false,
  stage_limit: null,
  items_per_stage: null,
}

const outline = ref<PolicyOutlineLevel[]>([])
const policy = ref<ClassPolicy | null>(null)
const draft = ref<ClassPolicyPayload>({ ...EMPTY })
const savedJson = ref(JSON.stringify(EMPTY))
const policyLoading = ref(false)
const policyError = ref('')
const saving = ref(false)

/** datetime-local ↔ ISO(UTC)。库里存 UTC，界面显示老师本机时间。 */
function toLocalInput(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
function fromLocalInput(v: string | null): string | null {
  if (!v) return null
  const d = new Date(v)
  return Number.isNaN(d.getTime()) ? null : d.toISOString()
}

function normalize(p: ClassPolicy | null): ClassPolicyPayload {
  if (!p) return { ...EMPTY }
  return {
    hidden_levels: [...(p.hidden_levels || [])].sort((a, b) => a - b),
    hidden_tasks: [...(p.hidden_tasks || [])].sort(),
    open_at: p.open_at ? toLocalInput(p.open_at) : null,
    due_at: p.due_at ? toLocalInput(p.due_at) : null,
    sequential: !!p.sequential,
    stage_limit: p.stage_limit ?? null,
    items_per_stage: p.items_per_stage ?? null,
  }
}

async function loadPolicy() {
  if (!classId.value) return
  policyLoading.value = true
  policyError.value = ''
  try {
    const data = await getClassPolicy(classId.value)
    policy.value = data.policy
    outline.value = data.outline || []
    draft.value = normalize(data.policy)
    savedJson.value = JSON.stringify(draft.value)
  } catch (e: any) {
    policyError.value = e?.response?.data?.detail || e?.message || '内容策略加载失败'
  } finally {
    policyLoading.value = false
  }
}

const dirty = computed(() => JSON.stringify(draft.value) !== savedJson.value)

function isLevelOff(lv: number): boolean {
  return draft.value.hidden_levels.includes(lv)
}
function isTaskOff(id: string): boolean {
  return draft.value.hidden_tasks.includes(id)
}
function toggleLevel(lv: number) {
  const i = draft.value.hidden_levels.indexOf(lv)
  if (i >= 0) draft.value.hidden_levels.splice(i, 1)
  else draft.value.hidden_levels.push(lv)
  draft.value.hidden_levels.sort((a, b) => a - b)
}
function toggleTask(id: string) {
  const i = draft.value.hidden_tasks.indexOf(id)
  if (i >= 0) draft.value.hidden_tasks.splice(i, 1)
  else draft.value.hidden_tasks.push(id)
  draft.value.hidden_tasks.sort()
}
function visibleTaskCount(lv: PolicyOutlineLevel): number {
  if (isLevelOff(lv.lv)) return 0
  return lv.tasks.filter((t) => !isTaskOff(t.id)).length
}

/** 本班实际会看到的内容规模（用于顶部摘要，改一项就跟着变） */
const effective = computed(() => {
  const levels = outline.value.filter((lv) => !isLevelOff(lv.lv))
  const tasks = levels.flatMap((lv) => lv.tasks.filter((t) => !isTaskOff(t.id)))
  const stageText = draft.value.stage_limit
    ? `每任务 ${draft.value.stage_limit} 个阶段`
    : '阶段跟随课程包'
  const itemText = draft.value.items_per_stage
    ? `每阶段 ${draft.value.items_per_stage} 题`
    : '题量跟随课程包'
  return { levels: levels.length, tasks: tasks.length, stageText, itemText }
})

const stageOptions = computed(() => [
  { v: null as number | null, label: '跟随课程包', hint: '不改阶段' },
  { v: 1, label: '基础', hint: '只做第一阶段' },
  { v: 2, label: '标准', hint: '基础 + 进阶' },
  { v: 3, label: '挑战', hint: '全部阶段' },
])

async function save() {
  if (saving.value) return
  if (draft.value.open_at && draft.value.due_at && draft.value.due_at <= draft.value.open_at) {
    flash('截止时间要晚于开放时间')
    return
  }
  saving.value = true
  try {
    const payload: ClassPolicyPayload = {
      hidden_levels: [...draft.value.hidden_levels],
      hidden_tasks: [...draft.value.hidden_tasks],
      open_at: fromLocalInput(draft.value.open_at),
      due_at: fromLocalInput(draft.value.due_at),
      sequential: !!draft.value.sequential,
      stage_limit: draft.value.stage_limit ?? null,
      items_per_stage:
        draft.value.items_per_stage === null || String(draft.value.items_per_stage) === ''
          ? null
          : Number(draft.value.items_per_stage),
    }
    const res = await saveClassPolicy(classId.value, payload)
    policy.value = res.policy
    draft.value = normalize(res.policy)
    savedJson.value = JSON.stringify(draft.value)
    flash(res.message || '已保存')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '保存失败')
  } finally {
    saving.value = false
  }
}

async function resetPolicy() {
  if (saving.value) return
  saving.value = true
  try {
    const res = await saveClassPolicy(classId.value, { ...EMPTY })
    policy.value = res.policy
    draft.value = { ...EMPTY }
    savedJson.value = JSON.stringify(draft.value)
    flash(res.message || '已恢复为跟随课程包')
  } catch (e: any) {
    flash(e?.response?.data?.detail || '恢复失败')
  } finally {
    saving.value = false
  }
}

watch(tab, (v) => {
  if (v === 'content' && !policy.value && !policyLoading.value) loadPolicy()
})

onMounted(async () => {
  await load()
  // 深链：?tab=roster|content|members 直接落到对应页签（老师从别处跳进来时省一次点击）
  const t = String(route.query.tab || '')
  if (t === 'roster' || t === 'content' || t === 'members') tab.value = t
  if (t === 'content') loadPolicy()
})
</script>

<template>
  <div class="cd-page theme-book">
    <header class="cd-head">
      <div class="cd-brand">
        <router-link class="cd-back" to="/classes" title="回我的班级">←</router-link>
        <div>
          <h1>{{ cls?.name || '班级详情' }}</h1>
          <p>{{ cls?.course_name || '课程加载中' }} · <FxNumber :value="Number(cls?.member_count ?? 0)" /> 名学生</p>
        </div>
      </div>
      <div class="cd-ops">
        <button v-if="cls" class="cd-code" type="button" title="点击复制班级码" @click="copyCode">
          班级码 <b>{{ cls.code }}</b>
        </button>
        <button
          v-if="cls"
          class="cd-del"
          type="button"
          :disabled="deleting"
          title="删除班级（学生选课与学习记录保留）"
          @click="removeClass"
        >{{ deleting ? '删除中…' : '删除班级' }}</button>
      </div>
    </header>

    <div v-if="loading" class="cd-state">正在加载班级…</div>
    <div v-else-if="error" class="cd-state cd-err">{{ error }}</div>
    <template v-else-if="cls">
      <div class="cd-tabbar">
        <nav class="cd-tabs">
          <button type="button" :class="{ on: tab === 'stats' }" @click="tab = 'stats'">学情看板</button>
          <button type="button" :class="{ on: tab === 'roster' }" @click="tab = 'roster'">花名册</button>
          <button type="button" :class="{ on: tab === 'content' }" @click="tab = 'content'">动态调整内容</button>
          <button type="button" :class="{ on: tab === 'members' }" @click="tab = 'members'">成员</button>
        </nav>
      </div>

      <main class="cd-body">
        <!-- 存量班级：没绑课程就先绑，否则后面两块都是死路 -->
        <section v-if="!cls.course_id && tab !== 'members'" class="cd-bind">
          <h2>给这个班绑定课程</h2>
          <p>
            这是早期建的班，还没绑定课程，所以看不了学情、也配不了投放规则。
            绑好后班内 <b>{{ cls.member_count }}</b> 名学生会自动选上这门课。
          </p>
          <div class="cd-bind-row">
            <select v-model="bindCourse">
              <option value="" disabled>选择课程</option>
              <option v-for="c in bindCourses" :key="c.id" :value="c.id">{{ c.name }}</option>
            </select>
            <button class="cd-btn cd-primary" type="button" :disabled="!bindCourse || binding" @click="doBind">
              {{ binding ? '绑定中…' : '绑定课程' }}
            </button>
          </div>
          <p v-if="!bindCourses.length" class="cd-tip">你名下还没有可绑的课程，先去建课工作台新建或申请授权。</p>
        </section>

        <!-- 花名册：工牌墙，点一下翻面看每个学生的学情账本 -->
        <section v-else-if="tab === 'roster'" class="cd-roster">
          <div v-if="!cls.member_count" class="cd-empty">
            <div class="cd-empty-mark">◇</div>
            <h2>还没有学生加入</h2>
            <p>把班级码 <b>{{ cls.code }}</b> 发给学生，加入后他们的工牌就会挂上这面墙，翻过来就是学情账本；也可以直接导入名单，一次性建好全班账号。</p>
            <div class="cd-empty-acts">
              <button class="cd-btn cd-primary" type="button" @click="showImport = true">导入名单</button>
              <button class="cd-btn" type="button" @click="copyCode">复制班级码</button>
            </div>
          </div>
          <ClassRosterWall
            v-else
            :members="cls.members"
            :course-id="cls.course_id"
            :class-id="classId"
            :course-name="cls.course_name"
          />
        </section>

        <!-- 学情：按班聚合，可切整门课汇总 -->
        <section v-else-if="tab === 'stats'" class="cd-stats">
          <!-- 空班不画一屏全 0 的图表：先让老师把班级码发出去 -->
          <div v-if="!cls.member_count" class="cd-empty">
            <div class="cd-empty-mark">◇</div>
            <h2>还没有学生加入</h2>
            <p>把班级码 <b>{{ cls.code }}</b> 发给学生，他们加入后这里会按班聚合成能力、进度与 5C 达成；也可以导入名单批量建号。</p>
            <div class="cd-empty-acts">
              <button class="cd-btn cd-primary" type="button" @click="showImport = true">导入名单</button>
              <button class="cd-btn" type="button" @click="copyCode">复制班级码</button>
            </div>
          </div>
          <StatsStudio
            v-else
            :course-id="cls.course_id"
            :class-id="cls.id"
            embedded
          />
        </section>

        <!-- 内容投放：只存本班差异，课程包仍是唯一内容源 -->
        <section v-else-if="tab === 'content'" class="cd-content">
          <div class="cd-pol-head">
            <div>
              <h2>动态调整内容</h2>
              <p>课程包是唯一内容源，这里只保存「本班怎么上」的差异：改一道题，所有班同步生效。</p>
            </div>
            <div class="cd-pol-sum">
              <span>本班看到 <b>{{ effective.levels }}</b> 关 · <b>{{ effective.tasks }}</b> 个任务</span>
              <span>{{ effective.stageText }}</span>
              <span>{{ effective.itemText }}</span>
            </div>
          </div>

          <div v-if="policyLoading" class="cd-state">正在加载投放规则…</div>
          <div v-else-if="policyError" class="cd-state cd-err">{{ policyError }}</div>

          <template v-else>
            <div class="cd-pol-grid">
              <section class="cd-card cd-select">
                <header class="cd-card-head">
                  <h3>1 · 开放哪些内容</h3>
                  <p>取消勾选的关卡 / 任务，本班学生看不到，题目也不会下发。</p>
                </header>
                <div class="cd-lv-list">
                  <div
                    v-for="lv in outline"
                    :key="lv.lv"
                    class="cd-lv"
                    :class="{ off: isLevelOff(lv.lv) }"
                  >
                    <label class="cd-lv-head">
                      <input
                        type="checkbox"
                        :checked="!isLevelOff(lv.lv)"
                        @change="toggleLevel(lv.lv)"
                      />
                      <b>第 {{ lv.lv }} 关 · {{ lv.title }}</b>
                      <span>{{ visibleTaskCount(lv) }} / {{ lv.tasks.length }} 个任务</span>
                    </label>
                    <div class="cd-chips">
                      <button
                        v-for="t in lv.tasks"
                        :key="t.id"
                        type="button"
                        class="cd-chip"
                        :class="{ off: isTaskOff(t.id) }"
                        :disabled="isLevelOff(lv.lv)"
                        :title="`${t.stages} 个阶段 · ${t.items} 道题`"
                        @click="toggleTask(t.id)"
                      >
                        <b>{{ t.id }}</b>{{ t.name }}
                      </button>
                    </div>
                  </div>
                </div>
              </section>

              <div class="cd-pol-side">
              <section class="cd-card">
                <header class="cd-card-head">
                  <h3>2 · 节奏与解锁</h3>
                  <p>同一门课带快慢班：错开开放时间，或要求一关一关来。</p>
                </header>
                <div class="cd-times">
                  <label>
                    <span>开放时间</span>
                    <input v-model="draft.open_at" type="datetime-local" />
                  </label>
                  <label>
                    <span>截止时间</span>
                    <input v-model="draft.due_at" type="datetime-local" />
                  </label>
                </div>
                <label class="cd-switch">
                  <input v-model="draft.sequential" type="checkbox" />
                  <span>
                    <b>按关卡顺序解锁</b>
                    <i>上一关任务全部完成后，才能进入下一关</i>
                  </span>
                </label>
                <p class="cd-tip">时间留空 = 一直开放；填写后学生端会显示倒计时/截止提示，提交也会被拦住。</p>
              </section>

              <section class="cd-card">
                <header class="cd-card-head">
                  <h3>3 · 差异化难度</h3>
                  <p>基础班只做基础阶段，挑战班全做；也可控制每阶段题量。</p>
                </header>
                <div class="cd-seg">
                  <button
                    v-for="opt in stageOptions"
                    :key="String(opt.v)"
                    type="button"
                    :class="{ on: draft.stage_limit === opt.v }"
                    @click="draft.stage_limit = opt.v"
                  >
                    <b>{{ opt.label }}</b>
                    <i>{{ opt.hint }}</i>
                  </button>
                </div>
                <label class="cd-num">
                  <span>每阶段题量</span>
                  <input
                    v-model.number="draft.items_per_stage"
                    type="number"
                    min="1"
                    max="50"
                    placeholder="全部"
                  />
                  <em>题（留空 = 全部）</em>
                </label>
                <p class="cd-tip">阶段与题量只影响本班；老师在建课工作台加题，所有班同时更新。</p>
              </section>
              </div>
            </div>

            <div class="cd-savebar">
              <span class="cd-save-hint" :class="{ dirty }">
                {{ dirty ? '有未保存的调整' : policy?.is_default ? '当前跟随课程包' : '已保存' }}
              </span>
              <button class="cd-btn" type="button" :disabled="saving" @click="resetPolicy">
                恢复跟随课程包
              </button>
              <button class="cd-btn cd-primary" type="button" :disabled="saving || !dirty" @click="save">
                {{ saving ? '保存中…' : '保存并生效' }}
              </button>
            </div>
          </template>
        </section>

        <!-- 成员 -->
        <section v-else class="cd-members">
          <div class="cd-lead cd-lead-row">
            <div>
              <h2>班级成员 · {{ cls.members.length }} 人</h2>
              <p>导入名单后学生凭「学号 + 初始密码」登录，自动选上「{{ cls.course_name }}」；也可以把班级码 <b>{{ cls.code }}</b> 发给学生自助加入。</p>
            </div>
            <button class="cd-btn cd-primary" type="button" @click="showImport = true">导入名单</button>
          </div>
          <div class="cd-add-one">
            <span class="cd-add-label">单独添加</span>
            <input v-model="one.no" class="cd-add-input" placeholder="学号" @keyup.enter="addOne" />
            <input v-model="one.name" class="cd-add-input" placeholder="姓名（可留空）" @keyup.enter="addOne" />
            <label class="cd-add-reset" title="学号已有账号时，把密码换成新的随机密码（旧登录会失效）">
              <input v-model="one.reset" type="checkbox" /> 重置密码
            </label>
            <button class="cd-btn cd-primary" type="button" :disabled="one.busy || !one.no.trim()" @click="addOne">
              {{ one.busy ? '添加中…' : '添加学生' }}
            </button>
            <span v-if="oneMsg" class="cd-add-msg" :class="{ bad: oneBad }">
              {{ oneMsg }}<b v-if="onePwd">{{ onePwd }}</b>
              <button v-if="onePwd" class="cd-btn" type="button" @click="copyOnePwd">复制</button>
            </span>
            <span v-else class="cd-add-tip">导入整份名单漏了一个、后转来的学生，用这里补；同样自动入班并选上这门课。</span>
          </div>
          <div v-if="!cls.members.length" class="cd-notice">
            还没有学生。导入一份名单就能把全班账号一次性建好（账号是学号，密码随机生成）。
            <button class="cd-btn cd-primary" type="button" @click="showImport = true">导入名单</button>
          </div>
          <table v-else class="cd-table">
            <thead>
              <tr><th>#</th><th>姓名</th><th>学号 / 账号</th><th>课程进度</th><th>加入时间</th><th></th></tr>
            </thead>
            <tbody>
              <tr v-for="(m, i) in cls.members" :key="m.user_id" class="fx-fade" :style="{ '--fx-i': i }">
                <td>{{ i + 1 }}</td>
                <td>{{ m.name || '—' }}</td>
                <td>{{ m.username || '—' }}</td>
                <td>
                  <span class="cd-prog">
                    <!-- 0% 就是空条：原来写死 Math.max(2, …)，0 分也画 2% 的青色小段，
                         学生明明没做过却像"做了一点"。非 0 才给 2% 下限保证细条可见。 -->
                    <i class="fx-bar" :style="{ width: (m.progress ? Math.max(2, m.progress) : 0) + '%' }"></i>
                  </span>
                  <em><FxNumber :value="Number(m.progress || 0)" suffix="%" /></em>
                </td>
                <td>{{ m.joined_at ? m.joined_at.slice(0, 10) : '—' }}</td>
                <td class="cd-row-act">
                  <button type="button" @click="removeMember(m)">移出</button>
                </td>
              </tr>
            </tbody>
          </table>
        </section>
      </main>
    </template>

    <RosterImportPanel
      v-if="showImport && cls"
      :class-id="cls.id"
      :class-name="cls.name"
      :course-name="cls.course_name || ''"
      @close="showImport = false"
      @done="onRosterImported"
    />

    <div v-if="toast" class="cd-toast">{{ toast }}</div>
  </div>
</template>

<style scoped>
.cd-page { min-height: 100vh; background: var(--paper-200); color: var(--ink-900); font-family: var(--font-sans); }
/* 成员页标题与「导入名单」同一行；空态里两个按钮并排 */
.cd-lead-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 18px; flex-wrap: wrap; }
.cd-lead-row > div { min-width: 0; }
.cd-empty-acts { display: flex; gap: 10px; flex-wrap: wrap; justify-content: center; }
/* 成员页的单人补录条：一行放下，窄屏自动换行 */
.cd-add-one {
  display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
  margin: 0 0 14px; padding: 10px 12px;
  background: var(--paper-50); border: 1px dashed var(--paper-400); border-radius: var(--r-sm);
}
.cd-add-label { font-size: 12px; color: var(--ink-500); letter-spacing: 0.04em; }
.cd-add-reset {
  display: inline-flex; align-items: center; gap: 5px;
  font-size: 12px; color: var(--ink-500); cursor: pointer; user-select: none;
}
.cd-add-reset input { width: 13px; height: 13px; accent-color: var(--brand); cursor: pointer; }
.cd-add-input {
  height: 30px; padding: 0 8px; min-width: 120px;
  border: 1px solid var(--paper-400); border-radius: var(--r-seal);
  background: var(--paper-50); color: var(--ink-900);
  font: inherit; font-size: 13px;
}
.cd-add-input:focus { outline: none; border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-soft); }
.cd-add-msg { font-size: 12.5px; color: var(--ink-700); display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.cd-add-msg b {
  font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 13px;
  color: var(--ink-900); background: var(--brand-soft); padding: 2px 6px; border-radius: var(--r-seal);
  letter-spacing: 0.04em;
}
.cd-add-msg.bad { color: var(--danger); }
.cd-add-tip { font-size: 12px; color: var(--ink-400); }
.cd-notice .cd-btn { margin-left: 10px; }
.cd-head {
  display: flex; align-items: center; justify-content: space-between; gap: 16px;
  padding: 12px 28px; background: var(--paper-50); border-bottom: 1px solid var(--paper-400);
}
.cd-brand { display: flex; align-items: center; gap: 12px; }
.cd-back, .cd-btn, .cd-code {
  border: 1px solid var(--paper-400); background: var(--paper-50); color: var(--ink-700);
  border-radius: var(--r-sm); font: inherit; font-size: 13px;
}
.cd-back { width: 32px; height: 32px; display: grid; place-items: center; text-decoration: none; }
.cd-back:hover { border-color: var(--brand); color: var(--brand-deep); }
.cd-brand h1 { margin: 0; font-size: 20px; }
.cd-brand p { margin: 3px 0 0; font-size: 12px; color: var(--ink-400); }
.cd-ops { display: flex; align-items: center; gap: 10px; }
.cd-btn { padding: 8px 15px; text-decoration: none; cursor: pointer; }
.cd-btn:hover { border-color: var(--brand); color: var(--brand-deep); }
.cd-btn:disabled { opacity: 0.5; cursor: default; }
.cd-primary { background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600; }
.cd-primary:hover { background: var(--brand-deep); color: #fff; }
.cd-code { padding: 7px 12px; cursor: pointer; }
.cd-code b { font-family: var(--font-mono); letter-spacing: 1.5px; color: var(--brand-deep); }
/* 删除班级：克制样式，悬停才提示危险 */
.cd-del {
  font: inherit; font-size: 12px; color: var(--ink-400);
  background: transparent; border: 1px solid transparent;
  border-radius: var(--r-sm); padding: 7px 9px; cursor: pointer;
}
.cd-del:hover:not(:disabled) { color: var(--danger); border-color: var(--danger); }
.cd-del:disabled { opacity: 0.6; cursor: default; }

/* 页签：和全站一致的分段控件，而不是"文件夹页签" */
.cd-tabbar { padding: 10px 28px 0; background: var(--paper-50); border-bottom: 1px solid var(--paper-400); }
.cd-tabs {
  display: inline-flex; gap: 2px; padding: 3px; background: var(--paper-100);
  border: 1px solid var(--paper-300); border-radius: var(--r-md);
}
.cd-tabs button {
  border: 0; background: transparent; color: var(--ink-500);
  padding: 7px 16px; border-radius: calc(var(--r-md) - 1px); cursor: pointer; font: inherit; font-size: 13px;
}
.cd-tabs button:hover { color: var(--ink-900); }
.cd-tabs button.on {
  background: var(--paper-50); color: var(--brand-deep); font-weight: 600;
  box-shadow: var(--shadow-1);
}

.cd-body { padding: 12px 28px 24px; max-width: 1320px; margin: 0 auto; }
.cd-state { padding: 48px; text-align: center; color: var(--ink-400); }
.cd-err { color: var(--danger); }
.cd-notice {
  padding: 16px 18px; background: var(--warn-soft); color: var(--warn);
  border: 1px solid var(--paper-400); border-radius: var(--r-md); font-size: 13px;
}
.cd-bind {
  padding: 24px 26px; background: var(--paper-50);
  border: 1px solid var(--paper-400); border-left: 3px solid var(--brand);
  border-radius: var(--r-md); box-shadow: var(--shadow-1);
}
.cd-bind h2 { margin: 0 0 6px; font-size: 16px; }
.cd-bind p { margin: 0 0 14px; font-size: 12.5px; line-height: 1.7; color: var(--ink-500); max-width: 640px; }
.cd-bind p b { color: var(--ink-900); }
.cd-bind-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.cd-bind-row select {
  min-width: 260px; border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  padding: 8px 10px; font: inherit; font-size: 13px; background: var(--paper-50); color: var(--ink-900);
}
.cd-empty {
  text-align: center; padding: 56px 20px; background: var(--paper-50);
  border: 1px dashed var(--paper-400); border-radius: var(--r-md);
}
.cd-empty-mark { font-size: 30px; color: var(--brand); }
.cd-empty h2 { margin: 10px 0 6px; font-size: 16px; }
.cd-empty p { margin: 0 auto 16px; max-width: 460px; font-size: 12.5px; line-height: 1.7; color: var(--ink-500); }
.cd-empty p b { font-family: var(--font-mono); letter-spacing: 1px; color: var(--ink-900); }
.cd-lead h2 { margin: 0 0 6px; font-size: 16px; }
.cd-lead p { margin: 0 0 16px; font-size: 12.5px; line-height: 1.7; color: var(--ink-500); }

/* ---- 内容投放 ---- */
.cd-pol-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 16px;
  margin-bottom: 8px; flex-wrap: wrap;
}
.cd-pol-head h2 { margin: 0 0 5px; font-size: 16px; }
.cd-pol-head p { margin: 0; font-size: 12.5px; color: var(--ink-500); max-width: 560px; line-height: 1.6; }
.cd-pol-sum { display: flex; gap: 8px; flex-wrap: wrap; }
.cd-pol-sum span {
  font-size: 11.5px; color: var(--ink-500); background: var(--paper-50);
  border: 1px solid var(--paper-400); border-radius: 999px; padding: 5px 12px;
}
.cd-pol-sum b { color: var(--ink-900); font-variant-numeric: tabular-nums; }
.cd-pol-grid {
  display: grid; grid-template-columns: minmax(0, 1.12fr) minmax(0, 1fr);
  gap: 14px; align-items: start;
}
.cd-pol-side { display: flex; flex-direction: column; gap: 14px; }
.cd-card {
  background: var(--paper-50); border: 1px solid var(--paper-400); border-radius: var(--r-md);
  padding: 14px 16px; box-shadow: var(--shadow-1);
}
.cd-card-head h3 { margin: 0 0 4px; font-size: 14px; }
.cd-card-head p { margin: 0 0 9px; font-size: 11.5px; color: var(--ink-500); line-height: 1.6; }

.cd-lv-list { display: flex; flex-direction: column; gap: 6px; }
.cd-lv {
  border: 1px solid var(--paper-300); border-radius: var(--r-sm);
  padding: 7px 10px; background: var(--paper-100);
}
.cd-lv.off { opacity: 0.62; }
.cd-lv-head { display: flex; align-items: center; gap: 8px; font-size: 12.5px; cursor: pointer; }
.cd-lv-head input { accent-color: var(--brand); }
.cd-lv-head b { font-weight: 600; }
.cd-lv-head span { margin-left: auto; font-size: 11px; color: var(--ink-500); }
.cd-chips { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 6px; }
.cd-chip {
  display: inline-flex; align-items: center; gap: 5px; max-width: 250px;
  border: 1px solid var(--paper-300); background: var(--paper-50); color: var(--ink-700);
  border-radius: 999px; padding: 4px 10px; font: inherit; font-size: 11.5px;
  cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.cd-chip b { font-family: var(--font-mono); font-size: 10.5px; color: var(--brand-deep); }
.cd-chip:hover:not(:disabled) { border-color: var(--brand); }
.cd-chip.off { text-decoration: line-through; color: var(--ink-400); background: transparent; }
.cd-chip:disabled { cursor: default; opacity: 0.5; }

.cd-times { display: flex; gap: 12px; flex-wrap: wrap; }
.cd-times label { display: flex; flex-direction: column; gap: 5px; font-size: 11.5px; color: var(--ink-500); }
.cd-times input, .cd-num input {
  border: 1px solid var(--paper-400); border-radius: var(--r-sm); padding: 7px 9px;
  font: inherit; font-size: 12.5px; background: var(--paper-50); color: var(--ink-900);
}
.cd-switch { display: flex; gap: 9px; align-items: flex-start; margin-top: 14px; cursor: pointer; }
.cd-switch input { margin-top: 3px; accent-color: var(--brand); }
.cd-switch b { display: block; font-size: 12.5px; }
.cd-switch i { display: block; margin-top: 2px; font-size: 11px; font-style: normal; color: var(--ink-500); }
.cd-tip { margin: 9px 0 0; font-size: 11px; color: var(--ink-500); line-height: 1.6; }

.cd-seg { display: grid; grid-template-columns: repeat(2, 1fr); gap: 6px; }
.cd-seg button {
  display: flex; flex-direction: column; gap: 2px; align-items: flex-start;
  border: 1px solid var(--paper-300); background: var(--paper-50); border-radius: var(--r-sm);
  padding: 8px 11px; cursor: pointer; font: inherit; text-align: left;
}
.cd-seg button b { font-size: 12.5px; font-weight: 600; color: var(--ink-700); }
.cd-seg button i { font-size: 10.5px; font-style: normal; color: var(--ink-500); }
.cd-seg button:hover { border-color: var(--brand); }
.cd-seg button.on { border-color: var(--brand); background: var(--brand-soft); }
.cd-seg button.on b { color: var(--brand-deep); }
.cd-num { display: flex; align-items: center; gap: 8px; margin-top: 14px; font-size: 11.5px; color: var(--ink-500); }
.cd-num input { width: 76px; }
.cd-num em { font-style: normal; font-size: 11px; color: var(--ink-500); }

/* 保存条走正常文档流：内容本来就是一屏，sticky 反而会压住右栏最后一行 */
.cd-savebar {
  display: flex; align-items: center; gap: 10px;
  margin-top: 8px; padding: 10px 14px;
  background: var(--paper-50); border: 1px solid var(--paper-400);
  border-radius: var(--r-md); box-shadow: var(--shadow-2);
}
.cd-save-hint { font-size: 12px; color: var(--ink-400); margin-right: auto; }
.cd-save-hint.dirty { color: var(--warn); font-weight: 600; }

.cd-table { width: 100%; border-collapse: collapse; background: var(--paper-50); border-radius: var(--r-md); overflow: hidden; }
.cd-table th, .cd-table td { padding: 10px 14px; text-align: left; font-size: 12.5px; border-bottom: 1px solid var(--paper-300); }
.cd-table th { background: var(--paper-100); color: var(--ink-500); font-weight: 600; }
.cd-table tr:hover td { background: var(--paper-100); }
.cd-prog {
  display: inline-block; width: 88px; height: 6px; margin-right: 8px;
  background: var(--paper-300); border-radius: 999px; overflow: hidden; vertical-align: middle;
}
.cd-prog i { display: block; height: 100%; background: var(--brand); border-radius: 999px; }
.cd-table em { font-style: normal; font-size: 11.5px; color: var(--ink-500); font-variant-numeric: tabular-nums; }
.cd-row-act { text-align: right; }
.cd-row-act button {
  border: 1px solid transparent; background: transparent; color: var(--ink-500);
  border-radius: var(--r-sm); padding: 4px 9px; font: inherit; font-size: 11.5px; cursor: pointer;
}
.cd-row-act button:hover { border-color: var(--danger); color: var(--danger); background: var(--danger-soft, #fef2f2); }
.cd-toast {
  position: fixed; left: 50%; bottom: 32px; transform: translateX(-50%); z-index: 9995;
  background: var(--ink-900); color: #fff; padding: 9px 18px; border-radius: 999px; font-size: 12.5px;
}
/* 嵌入的看板不要带自己那套整页底色与最小高度 */
.cd-stats :deep(.db-page) { min-height: 0; background: transparent; padding: 0; }

@media (max-width: 900px) {
  .cd-pol-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .cd-head, .cd-tabbar { padding-left: 16px; padding-right: 16px; }
  .cd-body { padding: 16px; }
  .cd-seg { grid-template-columns: 1fr; }
}
</style>
