<script setup lang="ts">
/**
 * 教材导入进度面板（右下角浮层，跟着页面滚动不动）。
 *
 * 解决的是"AI 到底在干嘛"：导入一本教材要几十秒到两分钟，中间如果只有一个转圈，
 * 老师分不清是在读文件、在调模型，还是已经卡死了 —— 于是要么干等，要么重复点导入。
 *
 * 所以这里把后端 import_job 的每一步都摊开：
 * 已完成打勾并给出**实际结论**（「96 节 · 12 章」），当前步显示在做什么 + 已跑了几秒，
 * 还没轮到的步骤给一句"将要做什么"。下面再挂最近几条日志，AI 动手时能立刻看到。
 *
 * 纯展示组件：状态由父级轮询 `getTextbookImport` 喂养，自己不请求。
 */
import { computed } from 'vue'
import { AlertCircle, Check, Loader2, Upload } from 'lucide-vue-next'
import type { ImportJob, ImportStep } from '@/api/admin'

const props = defineProps<{ job: ImportJob }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const running = computed(() => props.job.status === 'running')
const failed = computed(() => props.job.status === 'error')

const sizeText = computed(() => {
  const n = Number(props.job.size || 0)
  if (n < 1024) return `${n} B`
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(0)} KB`
  return `${(n / 1024 / 1024).toFixed(1)} MB`
})

const elapsedText = computed(() => {
  const s = Math.max(0, Math.round(props.job.elapsed || 0))
  return s < 60 ? `${s} 秒` : `${Math.floor(s / 60)} 分 ${s % 60} 秒`
})

/** 当前这一步跑了多久：AI 调模型时进度条几乎不动，这个数字是"还活着"的证据 */
const stepText = computed(() => {
  if (!running.value) return ''
  const s = Math.round(props.job.step_seconds || 0)
  return s >= 3 ? `已用 ${s} 秒` : ''
})

/** 最近三条日志，最新的在上 */
const recentLogs = computed(() => (props.job.logs || []).slice(-3).reverse())

/** 最新一条日志就是"AI 此刻在做的事" */
const lastLogText = computed(() => (props.job.logs || []).slice(-1)[0]?.text || '')

/**
 * 一步下面那行小字。
 * 跑着的步骤优先显示最新日志 —— 老师问的是"现在在干嘛"，
 * 一句「正在读 PDF 的文字层」比固定的「抽出正文与章 / 节标题」有用得多。
 */
function detailOf(s: ImportStep) {
  if (s.state === 'running' && !s.detail) return lastLogText.value || s.hint
  return s.detail || s.hint
}

function iconOf(state: string) {
  if (state === 'done') return Check
  if (state === 'running') return Loader2
  if (state === 'error') return AlertCircle
  return null
}

const summary = computed(() => {
  const r = props.job.result
  if (!r) return ''
  const bits = [`${r.sections_count ?? 0} 节`]
  if (r.nodes_created) bits.push(`新建 ${r.nodes_created} 个知识点`)
  if (r.nodes_reused) bits.push(`复用 ${r.nodes_reused} 个`)
  if (r.structure_chapters) bits.push(`图谱 ${r.structure_chapters}`)
  return bits.join(' · ')
})
</script>

<template>
  <!-- Teleport 到 body：全息主题给外层容器加了自己的定位/裁剪上下文，
       留在组件树里 position: fixed 会被挤到右边界外（实测右下角面板被裁掉一半） -->
  <Teleport to="body">
  <aside class="ip" :class="{ 'is-done': job.status === 'done', 'is-error': failed }">
    <header class="ip-head">
      <div class="ip-file">
        <b :title="job.filename">{{ job.filename }}</b>
        <span>{{ sizeText }} · {{ running ? '正在导入' : failed ? '导入失败' : '导入完成' }}</span>
      </div>
      <button v-if="!running" class="ip-x" type="button" title="收起" @click="emit('close')">×</button>
    </header>

    <div class="ip-bar"><i :style="{ width: Math.max(2, job.pct) + '%' }" /></div>
    <div class="ip-meta">
      <b>{{ job.pct }}%</b>
      <span>{{ stepText || `用时 ${elapsedText}` }}</span>
    </div>

    <ol class="ip-steps">
      <li v-for="s in job.steps" :key="s.id" :class="'is-' + s.state">
        <span class="ip-ico">
          <component
            :is="iconOf(s.state)"
            v-if="iconOf(s.state)"
            :size="11"
            :class="{ spin: s.state === 'running' }"
          />
        </span>
        <div class="ip-txt">
          <b>{{ s.label }}</b>
          <span :title="detailOf(s)">{{ detailOf(s) }}</span>
        </div>
      </li>
    </ol>

    <div v-if="recentLogs.length" class="ip-log">
      <p v-for="(l, i) in recentLogs" :key="l.ts + '-' + i" :class="'is-' + l.kind">{{ l.text }}</p>
    </div>

    <p v-if="failed" class="ip-err">
      <AlertCircle :size="12" />
      <span>{{ job.error }}</span>
    </p>
    <p v-else-if="job.status === 'done' && summary" class="ip-ok">
      <Check :size="12" />
      <span>{{ summary }}</span>
    </p>
    <p v-else-if="running" class="ip-hint">
      <Upload :size="11" />
      <span>可以先去别的页面，导入会继续跑；回来还能看到进度。</span>
    </p>
  </aside>
  </Teleport>
</template>

<style scoped>
.ip {
  position: fixed;
  right: 20px;
  bottom: 74px; /* 让开右下角的主题切换浮球 */
  z-index: 9400;
  width: 356px;
  max-width: calc(100vw - 40px);
  padding: 12px 14px 11px;
  border: 1px solid var(--paper-400);
  border-radius: 12px;
  background: var(--paper-50);
  box-shadow: 0 10px 34px rgba(15, 23, 42, 0.16);
  font-size: 12px;
  color: var(--ink-700);
}
.ip.is-done { border-color: var(--paper-400); }
.ip.is-error { border-left: 3px solid var(--danger); padding-left: 12px; }

.ip-head { display: flex; align-items: flex-start; gap: 8px; }
.ip-file { min-width: 0; flex: 1; }
.ip-file b {
  display: block; font-size: 12.5px; color: var(--ink-900); font-weight: 600;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ip-file span { color: var(--ink-400); font-size: 11px; }
.ip-x {
  border: none; background: transparent; cursor: pointer; padding: 0 2px;
  color: var(--ink-400); font-size: 16px; line-height: 1;
}
.ip-x:hover { color: var(--ink-900); }

.ip-bar {
  height: 4px; margin: 9px 0 5px; border-radius: 999px;
  background: var(--paper-300); overflow: hidden;
}
.ip-bar i {
  display: block; height: 100%; border-radius: 999px;
  background: var(--brand);
  transition: width 0.5s var(--ease-out, ease-out);
}
.is-done .ip-bar i { background: var(--ok); }
.is-error .ip-bar i { background: var(--danger); }

.ip-meta {
  display: flex; align-items: baseline; justify-content: space-between;
  margin-bottom: 8px;
}
.ip-meta b {
  font-size: 12.5px; color: var(--brand); font-variant-numeric: tabular-nums;
}
.is-done .ip-meta b { color: var(--ok); }
.ip-meta span { color: var(--ink-400); font-size: 11px; font-variant-numeric: tabular-nums; }

.ip-steps { list-style: none; margin: 0; padding: 0; }
.ip-steps li {
  display: flex; align-items: flex-start; gap: 7px;
  padding: 3.5px 0;
  color: var(--ink-400);
}
.ip-ico {
  flex: 0 0 15px; height: 15px; margin-top: 1px;
  display: inline-flex; align-items: center; justify-content: center;
  border-radius: 999px;
  border: 1px solid var(--paper-400);
  color: transparent;
  font-size: 0;
}
.ip-steps li.is-done { color: var(--ink-700); }
.ip-steps li.is-done .ip-ico {
  border-color: var(--ok); background: var(--ok); color: #fff;
}
.ip-steps li.is-running { color: var(--ink-900); }
.ip-steps li.is-running .ip-ico {
  border-color: var(--brand); background: transparent; color: var(--brand);
}
.ip-steps li.is-skipped { color: var(--ink-400); }
.ip-steps li.is-skipped .ip-ico { border-style: dashed; }
.ip-steps li.is-error { color: var(--danger); }
.ip-steps li.is-error .ip-ico { border-color: var(--danger); color: var(--danger); }

.ip-txt { min-width: 0; display: flex; flex-direction: column; }
.ip-txt b { font-weight: 500; font-size: 12px; line-height: 1.45; }
.ip-steps li.is-running .ip-txt b { font-weight: 600; }
.ip-txt span {
  display: block;
  font-size: 11px; color: var(--ink-400); line-height: 1.4;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ip-steps li.is-running .ip-txt span { color: var(--brand); }
.ip-steps li.is-done .ip-txt span { color: var(--ink-500); }
.ip-steps li.is-error .ip-txt span { color: var(--danger); }

.ip-log {
  margin-top: 7px; padding-top: 7px;
  border-top: 1px dashed var(--paper-400);
}
.ip-log p {
  margin: 0 0 2px; font-size: 11px; line-height: 1.45; color: var(--ink-500);
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.ip-log p:first-child { color: var(--ink-700); }
.ip-log p.is-warn { color: var(--warn, #b45309); }
.ip-log p.is-error { color: var(--danger); }
.ip-log p.is-ok { color: var(--ok); }

.ip-ok, .ip-err, .ip-hint {
  display: flex; align-items: flex-start; gap: 5px;
  margin: 8px 0 0; padding-top: 8px;
  border-top: 1px solid var(--paper-300);
  font-size: 11px; line-height: 1.45;
}
.ip-ok { color: var(--ok); }
.ip-err { color: var(--danger); }
.ip-hint { color: var(--ink-400); }
.ip-ok svg, .ip-err svg, .ip-hint svg { flex: 0 0 auto; margin-top: 2px; }

.spin { animation: ip-spin 0.9s linear infinite; }
@keyframes ip-spin { to { transform: rotate(360deg); } }

@media (max-width: 640px) {
  .ip { right: 12px; left: 12px; width: auto; bottom: 70px; }
}
</style>
