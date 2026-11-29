<script setup lang="ts">
/**
 * 班级名单导入面板（弹窗）
 *
 * 三步：
 *   1. 选文件 / 粘贴  → 解析（只预览，不落库）
 *   2. 核对学号与姓名 → 生成账号
 *   3. 拿到学号 + 初始密码 → 复制 / 下载 CSV 下发
 *
 * 为什么要"先预览再生成"：一次导错列会造出几十个脏账号，
 * 清理成本远高于多看一眼。密码只在这一步出现一次，关掉就找不回来。
 */
import { computed, ref } from 'vue'
import {
  importRoster,
  parseRoster,
  type RosterAccount,
  type RosterImportResult,
  type RosterRow,
} from '@/api/classes'

const props = defineProps<{
  classId: number | string
  className: string
  courseName: string
}>()
const emit = defineEmits<{ close: []; done: [] }>()

type Step = 'input' | 'preview' | 'done'
const step = ref<Step>('input')
const busy = ref(false)
const error = ref('')
const fileName = ref('')
const text = ref('')
const picked = ref<File | null>(null)
const rows = ref<RosterRow[]>([])
const issues = ref<string[]>([])
const resetPasswords = ref(false)
const result = ref<RosterImportResult | null>(null)
const toast = ref('')

function flash(msg: string) {
  toast.value = msg
  setTimeout(() => { if (toast.value === msg) toast.value = '' }, 2200)
}

function onFile(e: Event) {
  const f = (e.target as HTMLInputElement).files?.[0] || null
  picked.value = f
  fileName.value = f?.name || ''
  if (f) text.value = ''
}

async function doParse() {
  error.value = ''
  if (!picked.value && !text.value.trim()) {
    error.value = '请选择 Excel / CSV 文件，或粘贴名单文本'
    return
  }
  busy.value = true
  try {
    const r = await parseRoster(props.classId, { file: picked.value || undefined, text: text.value })
    rows.value = r.rows
    issues.value = r.issues
    if (!r.rows.length) {
      error.value = r.issues[0] || '没有解析到任何学生，请检查文件内容'
      return
    }
    step.value = 'preview'
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '解析失败'
  } finally {
    busy.value = false
  }
}

async function doImport() {
  error.value = ''
  busy.value = true
  try {
    const r = await importRoster(props.classId, rows.value, resetPasswords.value)
    result.value = r
    step.value = 'done'
    emit('done')
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || '生成账号失败'
  } finally {
    busy.value = false
  }
}

function backToInput() {
  step.value = 'input'
  rows.value = []
  issues.value = []
  error.value = ''
}

const accounts = computed<RosterAccount[]>(() => result.value?.accounts || [])
const withPassword = computed(() => accounts.value.filter((a) => a.password))

const summary = computed(() => {
  const c = result.value?.counts
  if (!c) return ''
  const parts = [`新建 ${c.created} 个账号`]
  if (c.reset) parts.push(`重置 ${c.reset} 个密码`)
  if (c.existing) parts.push(`${c.existing} 个已有账号沿用原密码`)
  if (c.skipped) parts.push(`${c.skipped} 个学号不可用已跳过`)
  return parts.join(' · ')
})

function credentialText(): string {
  const head = '学号\t姓名\t初始密码'
  const lines = withPassword.value.map((a) => `${a.student_no}\t${a.name || ''}\t${a.password}`)
  const rest = accounts.value
    .filter((a) => !a.password)
    .map((a) => `${a.student_no}\t${a.name || ''}\t（沿用原密码）`)
  return [head, ...lines, ...rest].join('\n')
}

async function copyAll() {
  try {
    await navigator.clipboard.writeText(credentialText())
    flash('已复制账号密码表')
  } catch {
    flash('复制失败，请用「下载 CSV」')
  }
}

function downloadCsv() {
  const esc = (v: string) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const lines = [
    ['学号', '姓名', '初始密码', '状态'].map(esc).join(','),
    ...accounts.value.map((a) =>
      [
        a.student_no,
        a.name || '',
        a.password || '（沿用原密码）',
        a.status === 'created' ? '新建' : a.status === 'reset' ? '密码已重置' : a.status === 'existing' ? '已有账号' : '已跳过',
      ].map(esc).join(',')
    ),
  ]
  // 带 BOM，Excel 直接双击打开不乱码
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${props.className || '班级'}-账号密码.csv`
  a.click()
  URL.revokeObjectURL(url)
}
</script>

<template>
  <div class="ri-mask" @click.self="emit('close')">
    <section class="ri-panel" role="dialog" aria-modal="true">
      <header class="ri-head">
        <div>
          <h2>导入班级名单</h2>
          <p>{{ className }} · {{ courseName || '本班课程' }} · 账号即学号，密码随机生成</p>
        </div>
        <button class="ri-x" type="button" title="关闭" @click="emit('close')">✕</button>
      </header>

      <!-- 步骤 1：给名单 -->
      <div v-if="step === 'input'" class="ri-body">
        <div class="ri-steps">
          <span class="on">1 选名单</span><i></i><span>2 核对</span><i></i><span>3 发账号</span>
        </div>

        <label class="ri-file" :class="{ picked: !!picked }">
          <input type="file" accept=".xlsx,.xlsm,.csv,.txt" hidden @change="onFile" />
          <b>{{ picked ? fileName : '选择 Excel / CSV 文件' }}</b>
          <span>{{ picked ? '点击可重新选择' : '支持 .xlsx / .csv / .txt；旧格式 .xls 请先另存为 .xlsx' }}</span>
        </label>

        <div class="ri-or">或直接粘贴</div>
        <textarea
          v-model="text"
          class="ri-text"
          rows="6"
          placeholder="每行一个学生，学号在前、姓名在后：&#10;2023010101,张三&#10;2023010102 李四&#10;（逗号、空格、Tab 都能识别；第一行写「学号,姓名」也认）"
          @input="picked = null; fileName = ''"
        ></textarea>

        <p v-if="error" class="ri-err">{{ error }}</p>

        <footer class="ri-foot">
          <span class="ri-hint">导入后学生凭学号 + 初始密码登录，直接进入本班课程，无需自己选课。</span>
          <button class="ri-btn ri-primary" type="button" :disabled="busy" @click="doParse">
            {{ busy ? '解析中…' : '解析名单' }}
          </button>
        </footer>
      </div>

      <!-- 步骤 2：核对 -->
      <div v-else-if="step === 'preview'" class="ri-body">
        <div class="ri-steps">
          <span>1 选名单</span><i></i><span class="on">2 核对</span><i></i><span>3 发账号</span>
        </div>

        <div class="ri-stat">
          <b>{{ rows.length }}</b> 名学生待建号
          <span v-if="issues.length"> · {{ issues.length }} 行被跳过</span>
        </div>

        <div class="ri-table-wrap">
          <table class="ri-table">
            <thead><tr><th>#</th><th>学号（= 登录账号）</th><th>姓名</th></tr></thead>
            <tbody>
              <tr v-for="(r, i) in rows" :key="r.student_no">
                <td>{{ i + 1 }}</td>
                <td class="mono">{{ r.student_no }}</td>
                <td>{{ r.name || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <details v-if="issues.length" class="ri-issues" open>
          <summary>{{ issues.length }} 行未导入</summary>
          <ul><li v-for="(m, i) in issues" :key="i">{{ m }}</li></ul>
        </details>

        <label class="ri-check">
          <input v-model="resetPasswords" type="checkbox" />
          <span>名单里已存在的账号，也重置为新密码 <em>（不勾选则沿用学生原来的密码）</em></span>
        </label>

        <p v-if="error" class="ri-err">{{ error }}</p>

        <footer class="ri-foot">
          <button class="ri-btn" type="button" :disabled="busy" @click="backToInput">← 换一份名单</button>
          <button class="ri-btn ri-primary" type="button" :disabled="busy" @click="doImport">
            {{ busy ? '生成中…（约 10 秒）' : `生成 ${rows.length} 个账号并加入班级` }}
          </button>
        </footer>
      </div>

      <!-- 步骤 3：发账号 -->
      <div v-else class="ri-body">
        <div class="ri-steps">
          <span>1 选名单</span><i></i><span>2 核对</span><i></i><span class="on">3 发账号</span>
        </div>

        <div class="ri-done">
          <b>已加入「{{ className }}」</b>
          <span>{{ summary }}</span>
          <span class="ri-warn">初始密码只显示这一次，关闭后无法再查看；请立即复制或下载。</span>
        </div>

        <div class="ri-table-wrap">
          <table class="ri-table">
            <thead><tr><th>#</th><th>学号</th><th>姓名</th><th>初始密码</th><th>状态</th></tr></thead>
            <tbody>
              <tr v-for="(a, i) in accounts" :key="a.student_no" :class="{ dim: a.status === 'skipped' }">
                <td>{{ i + 1 }}</td>
                <td class="mono">{{ a.student_no }}</td>
                <td>{{ a.name || '—' }}</td>
                <td class="mono">{{ a.password || '—' }}</td>
                <td class="ri-tag" :data-s="a.status">{{ a.reason }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <footer class="ri-foot">
          <span class="ri-hint">把这张表发给学生：账号是学号。密码遗失时，把这个学号重新导入并勾选「重置密码」即可换新。</span>
          <div class="ri-acts">
            <button class="ri-btn" type="button" @click="copyAll">复制账号密码</button>
            <button class="ri-btn" type="button" @click="downloadCsv">下载 CSV</button>
            <button class="ri-btn ri-primary" type="button" @click="emit('close')">完成</button>
          </div>
        </footer>
      </div>

      <div v-if="toast" class="ri-toast">{{ toast }}</div>
    </section>
  </div>
</template>

<style scoped>
.ri-mask {
  position: fixed; inset: 0; z-index: 90;
  display: grid; place-items: center;
  padding: 24px;
  background: rgba(24, 20, 14, 0.42);
  backdrop-filter: blur(2px);
}
.ri-panel {
  position: relative;
  width: min(760px, 100%);
  max-height: 88vh;
  display: flex; flex-direction: column;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-3, 0 18px 48px rgba(0, 0, 0, 0.18));
  overflow: hidden;
}
.ri-head {
  display: flex; align-items: flex-start; justify-content: space-between; gap: 16px;
  padding: 18px 22px 14px;
  border-bottom: 1px solid var(--paper-300);
}
.ri-head h2 { margin: 0; font-size: 17px; font-weight: 700; color: var(--ink-900); }
.ri-head p { margin: 5px 0 0; font-size: 12.5px; color: var(--ink-500); }
.ri-x {
  border: 1px solid transparent; background: transparent; cursor: pointer;
  color: var(--ink-400); font-size: 14px; padding: 4px 8px; border-radius: var(--r-sm);
}
.ri-x:hover { color: var(--danger); border-color: var(--danger); }

.ri-body { padding: 16px 22px 18px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; }

.ri-steps { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--ink-400); }
.ri-steps span { padding: 3px 9px; border-radius: var(--r-pill); background: var(--paper-200); }
.ri-steps span.on { background: var(--brand-soft); color: var(--brand-deep); font-weight: 600; }
.ri-steps i { width: 16px; height: 1px; background: var(--paper-400); }

.ri-file {
  display: flex; flex-direction: column; gap: 4px;
  padding: 18px; cursor: pointer;
  border: 1px dashed var(--paper-500); border-radius: var(--r-sm);
  background: var(--paper-100, var(--paper-200));
  text-align: center;
  transition: border-color var(--dur-1) var(--ease-std), background var(--dur-1) var(--ease-std);
}
.ri-file:hover { border-color: var(--brand); background: var(--brand-soft); }
.ri-file b { font-size: 13.5px; color: var(--ink-900); }
.ri-file span { font-size: 11.5px; color: var(--ink-400); }
.ri-file.picked { border-style: solid; border-color: var(--brand); background: var(--brand-soft); }

.ri-or { text-align: center; font-size: 11.5px; color: var(--ink-400); }
.ri-text {
  width: 100%; box-sizing: border-box; resize: vertical;
  padding: 10px 12px; font-size: 12.5px; line-height: 1.7;
  font-family: var(--font-mono);
  color: var(--ink-900); background: var(--paper-50);
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  outline: none;
}
.ri-text:focus { border-color: var(--brand); box-shadow: var(--ring-focus); }

.ri-err { margin: 0; padding: 8px 11px; font-size: 12.5px; color: var(--danger); background: var(--danger-soft, #fdecea); border-radius: var(--r-sm); }
.ri-hint { font-size: 11.5px; color: var(--ink-400); line-height: 1.6; }
.ri-foot {
  display: flex; align-items: center; justify-content: space-between; gap: 14px;
  padding-top: 10px; border-top: 1px solid var(--paper-300);
  flex-wrap: wrap;
}
.ri-acts { display: flex; gap: 8px; }
.ri-btn {
  padding: 8px 15px; font: inherit; font-size: 13px; cursor: pointer;
  color: var(--ink-700); background: var(--paper-50);
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
}
.ri-btn:hover:not(:disabled) { border-color: var(--brand); color: var(--brand-deep); }
.ri-btn:disabled { opacity: 0.55; cursor: default; }
.ri-primary { background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600; }
.ri-primary:hover:not(:disabled) { background: var(--brand-deep); color: #fff; }

.ri-stat { font-size: 13px; color: var(--ink-700); }
.ri-stat b { font-size: 19px; color: var(--brand-deep); margin-right: 2px; }

.ri-table-wrap { max-height: 320px; overflow: auto; border: 1px solid var(--paper-300); border-radius: var(--r-sm); }
.ri-table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
.ri-table th {
  position: sticky; top: 0; z-index: 1;
  padding: 8px 10px; text-align: left; font-weight: 600; font-size: 11.5px;
  color: var(--ink-500); background: var(--paper-200);
  border-bottom: 1px solid var(--paper-400);
}
.ri-table td { padding: 7px 10px; border-bottom: 1px solid var(--paper-200); color: var(--ink-900); }
.ri-table tr.dim td { color: var(--ink-400); }
.ri-table .mono { font-family: var(--font-mono); letter-spacing: 0.4px; }
.ri-tag { color: var(--ink-500); font-size: 11.5px; }
.ri-tag[data-s='created'] { color: var(--ok, #2f7d32); }
.ri-tag[data-s='reset'] { color: var(--warn); }
.ri-tag[data-s='skipped'] { color: var(--danger); }

.ri-issues {
  border: 1px solid rgba(var(--warn-rgb, 200, 150, 0), 0.3);
  background: var(--warn-soft); border-radius: var(--r-sm);
  padding: 8px 11px; font-size: 12px; color: var(--warn);
}
.ri-issues summary { cursor: pointer; font-weight: 600; }
.ri-issues ul { margin: 6px 0 0; padding-left: 18px; line-height: 1.7; color: var(--ink-600, var(--ink-700)); }

.ri-check { display: flex; align-items: flex-start; gap: 8px; font-size: 12.5px; color: var(--ink-700); }
.ri-check em { font-style: normal; color: var(--ink-400); }

.ri-done {
  display: flex; flex-direction: column; gap: 4px;
  padding: 11px 13px; border-radius: var(--r-sm);
  background: var(--brand-soft); border: 1px solid rgba(var(--brand-rgb), 0.18);
}
.ri-done b { font-size: 13.5px; color: var(--brand-deep); }
.ri-done span { font-size: 12px; color: var(--ink-600, var(--ink-700)); }
.ri-warn { color: var(--warn) !important; font-weight: 600; }

.ri-toast {
  position: absolute; left: 50%; bottom: 14px; transform: translateX(-50%);
  padding: 7px 14px; border-radius: var(--r-pill);
  font-size: 12px; color: #fff; background: var(--ink-900);
  opacity: 0.94;
}
</style>
