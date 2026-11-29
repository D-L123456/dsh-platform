<script setup lang="ts">
/**
 * 5C 专家团右栏「协作流」：阶段胶囊 + 共用拓扑 + 最新动态卡 + 三格统计。
 * 拓扑本体在 SwarmTopology.vue（入场页也用它，保证整条链路同一张图）。
 * 这里只读事件，不发请求、不改评分、不落库；完整文字事件流保留在折叠区。
 */
import { computed } from 'vue'
import SwarmTopology from './SwarmTopology.vue'
import { renderMarkdown } from '@/utils/markdown'
import type { SwarmEvent, SwarmSeat } from '@/api/swarm'

/** Markdown 渲染 + 引用标记徽章化：正文里的 [1] [2] 转为上标徽章。
 *  按 pre/code 段切分后只处理正文段，避免破坏代码块内的 [n] 语义。 */
function mdHtml(text: string): string {
  const html = renderMarkdown(text)
  const parts = html.split(/(<pre[\s\S]*?<\/pre>|<code[\s\S]*?<\/code>)/g)
  return parts
    .map((seg, i) => (i % 2 === 1 ? seg : seg.replace(/\[(\d{1,2})\]/g, '<sup class="md-cite">[$1]</sup>')))
    .join('')
}

const props = defineProps<{
  events: SwarmEvent[]
  seats: SwarmSeat[]
  /** 直接取简报的来源数，避免从 tool 事件自行去重算出与顶栏不一致的数字 */
  sourceCount?: number
  agentName: (a?: string) => string
  eventLabel: (t: string) => string
  fmtClock: (ts?: string) => string
}>()

const chain = computed(() =>
  props.events.filter((e) => e.type !== 'message_delta'),
)

const PHASE_DEF = [
  { key: 'boot', label: '入场', types: ['stage'], color: '#94a3b8', hint: '席位就位与阶段推进' },
  { key: 'search', label: '探查', types: ['tool'], color: '#378add', hint: '联网检索公开来源' },
  { key: 'delegate', label: '分派', types: ['delegate', 'handoff'], color: '#534ab7', hint: '主理人把任务派给子智能体' },
  { key: 'opinion', label: '意见', types: ['opinion', 'thought', 'debate'], color: '#0f766e', hint: '子智能体产出意见卡与存疑' },
  {
    key: 'merge', label: '汇总', color: '#0c8599', hint: '汇总、发言与报告',
    types: ['merge', 'message', 'report', 'interview_question', 'interview_score', 'interview_done', 'error'],
  },
]
const phases = computed(() =>
  PHASE_DEF.map((p) => ({ ...p, count: chain.value.filter((e) => p.types.includes(e.type)).length })),
)
const currentPhase = computed(() => {
  const t = chain.value[chain.value.length - 1]?.type || ''
  return PHASE_DEF.find((p) => p.types.includes(t))?.key || ''
})

/** 三格：来源数与顶栏简报同源，事件数就是 tab 徽标那个数，不另立口径 */
const stats = computed(() => {
  let opinions = 0
  for (const e of chain.value) if (e.type === 'opinion') opinions++
  return [
    { label: '公开来源', value: props.sourceCount || 0 },
    { label: '意见消息', value: opinions },
    { label: '协作事件', value: chain.value.length },
  ]
})

const last = computed(() => chain.value[chain.value.length - 1] || null)
const lastKey = computed(() => `${chain.value.length}-${last.value?.type || ''}`)
const clip = (s?: string) => {
  const t = (s || '').replace(/\s+/g, ' ').trim()
  return t.length > 80 ? t.slice(0, 80) + '…' : t
}
</script>

<template>
  <div class="sf-wrap">
    <!-- 阶段：把几十条事件压成 5 个可读的进度胶囊 -->
    <div class="sf-phases">
      <div
        v-for="p in phases"
        :key="p.key"
        class="sf-phase"
        :class="{ on: p.key === currentPhase, done: p.count > 0 }"
        :title="p.hint"
      >
        <i :style="{ background: p.color }" />
        <span>{{ p.label }}</span>
        <b>{{ p.count }}</b>
      </div>
    </div>

    <!-- 与入场页共用同一张拓扑图 -->
    <SwarmTopology :events="events" :seats="seats" variant="chain" />

    <!-- 最新一条动态：只留一张卡，不再堆一屏文字 -->
    <div v-if="last" :key="lastKey" class="sf-latest fx-rise">
      <span class="sf-tag">{{ eventLabel(last.type) }}</span>
      <div class="sf-latest-body">
        <b>{{ agentName(last.agent) }}<template v-if="last.to"> → {{ agentName(last.to) }}</template></b>
        <p>{{ clip(last.text) }}</p>
      </div>
      <time>{{ fmtClock(last.ts) }}</time>
    </div>
    <div v-else class="sf-empty">
      开启会话后，这里会实时显示专家之间的分派、检索与意见传递；<br />
      鼠标悬停节点可看到席位名称。
    </div>

    <!-- 协作概览：三个数字，填补右栏下方留白，也不增加阅读负担 -->
    <div class="sf-stats">
      <div v-for="s in stats" :key="s.label" class="sf-stat">
        <b>{{ s.value }}</b><small>{{ s.label }}</small>
      </div>
    </div>

    <!-- 完整文字事件流：默认收起，DOM 常驻（回放 / 探针 / 需要逐条核对时展开） -->
    <details class="sf-log">
      <summary>完整事件流 <span>{{ chain.length }} 条</span></summary>
      <div class="sf-log-list">
        <div v-for="(e, i) in chain" :key="i" class="sw-ev" :class="['ev-' + e.type]">
          <div class="sw-ev-head">
            <span class="sw-ev-tag">{{ eventLabel(e.type) }}</span>
            <b>{{ agentName(e.agent) }}</b>
            <i v-if="e.to">→ {{ agentName(e.to) }}</i>
            <time>{{ fmtClock(e.ts) }}</time>
          </div>
          <div v-if="e.text" class="sw-md" v-html="mdHtml(e.text)"></div>
          <div v-if="e.type === 'tool' && e.payload?.links?.length" class="sw-links">
            <a v-for="l in e.payload.links.slice(0, 3)" :key="l.url" :href="l.url" target="_blank" rel="noopener">
              {{ l.title || l.url }}
            </a>
          </div>
        </div>
      </div>
    </details>
  </div>
</template>

<style>
/* 非 scoped：折叠区复用了 .sw-ev 系列类名，scoped 会让它们拿不到样式。
   拓扑相关样式在 SwarmTopology.vue；这里只管右栏的信息层。 */
.sf-wrap { display: flex; flex-direction: column; gap: 10px; padding: 12px 12px 18px; }

.sf-phases { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 4px; }
.sf-phase {
  display: flex; align-items: center; justify-content: center; gap: 3px;
  padding: 6px 2px; border: 1px solid var(--sw-line, #dcdbd1); border-radius: 8px;
  background: var(--sw-sub, #fafaf6); color: var(--sw-mid, #6b7280);
  font-size: 10px; white-space: nowrap; transition: all .3s var(--fx-ease, ease);
}
.sf-phase i { width: 6px; height: 6px; border-radius: 50%; opacity: .35; flex: 0 0 6px; }
.sf-phase b { font-size: 10px; font-variant-numeric: tabular-nums; opacity: .6; }
.sf-phase.done { color: var(--sw-ink, #1a1f29); background: var(--sw-card, #fff); }
.sf-phase.done i { opacity: 1; }
.sf-phase.done b { opacity: 1; }
.sf-phase.on {
  border-color: var(--sw-brand, #0c8599); color: var(--sw-brand, #0c8599);
  box-shadow: 0 0 0 2px rgba(12, 133, 153, .12); font-weight: 600;
}
.sf-phase.on i { opacity: 1; animation: fx-halo 1.9s var(--fx-ease, ease) infinite; transform-box: fill-box; }

.sf-latest {
  display: flex; align-items: flex-start; gap: 8px; padding: 10px;
  border: 1px solid rgba(12, 133, 153, .28); border-left: 3px solid var(--sw-brand, #0c8599);
  border-radius: 10px; background: var(--sw-card, #fff);
  box-shadow: 0 2px 10px rgba(15, 23, 42, .05);
}
.sf-tag {
  flex: 0 0 auto; font-size: 9.5px; padding: 2px 6px; border-radius: 5px;
  background: rgba(12, 133, 153, .1); color: var(--sw-brand, #0c8599); font-weight: 600;
}
.sf-latest-body { flex: 1; min-width: 0; }
.sf-latest-body b { display: block; font-size: 11px; color: var(--sw-ink, #1a1f29); font-weight: 600; }
.sf-latest-body p { margin: 4px 0 0; font-size: 10.5px; line-height: 1.55; color: var(--sw-mid, #6b7280); word-break: break-word; }
.sf-latest time { flex: 0 0 auto; font-size: 9.5px; color: var(--sw-mid, #6b7280); }
.sf-empty {
  padding: 14px 12px; border: 1px dashed var(--sw-line, #dcdbd1); border-radius: 10px;
  font-size: 10.5px; line-height: 1.7; color: var(--sw-mid, #6b7280); text-align: center;
}
.sf-stats {
  display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 1px;
  background: var(--sw-line, #dcdbd1); border: 1px solid var(--sw-line, #dcdbd1);
  border-radius: 10px; overflow: hidden;
}
.sf-stat { background: var(--sw-card, #fff); padding: 9px 4px 8px; text-align: center; }
.sf-stat b {
  display: block; font-size: 17px; line-height: 1.1; font-weight: 600;
  color: var(--sw-brand, #0c8599); font-variant-numeric: tabular-nums;
}
.sf-stat small { font-size: 9.5px; color: var(--sw-mid, #6b7280); }

/* 折叠：默认只看可视化，需要逐条核对时再展开 */
.sf-log { border-top: 1px dashed var(--sw-soft, #eae9e1); padding-top: 9px; }
.sf-log summary {
  cursor: pointer; list-style: none; font-size: 10.5px; color: var(--sw-mid, #6b7280);
  display: flex; align-items: center; gap: 6px; user-select: none;
}
.sf-log summary::-webkit-details-marker { display: none; }
.sf-log summary::before { content: '▸'; font-size: 11px; transition: transform .2s ease; }
.sf-log[open] summary::before { transform: rotate(90deg); }
.sf-log summary span { background: var(--sw-sub, #fafaf6); border-radius: 999px; padding: 1px 6px; font-size: 9.5px; }
.sf-log summary:hover { color: var(--sw-brand, #0c8599); }
.sf-log-list { margin-top: 10px; padding: 2px 2px 0; max-height: 360px; overflow-y: auto; }

/* 折叠区复用的事件样式（父页 scoped 样式作用不到子组件） */
.sf-log .sw-ev { border-left: 2px solid var(--sw-soft, #eae9e1); padding: 0 0 12px 10px; margin-left: 4px; }
.sf-log .sw-ev.ev-tool { border-left-color: #378add; }
.sf-log .sw-ev.ev-handoff { border-left-color: #7f77dd; }
.sf-log .sw-ev.ev-delegate { border-left-color: #534ab7; }
.sf-log .sw-ev.ev-opinion { border-left-color: #0f766e; }
.sf-log .sw-ev.ev-merge { border-left-color: #185fa5; }
.sf-log .sw-ev.ev-debate { border-left-color: #ba7517; }
.sf-log .sw-ev.ev-report { border-left-color: #0f766e; }
.sf-log .sw-ev.ev-error { border-left-color: #e24b4a; }
.sf-log .sw-ev-head { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; font-size: 10.5px; }
.sf-log .sw-ev-head b { font-weight: 600; color: var(--sw-ink, #1a1f29); }
.sf-log .sw-ev-head i { font-style: normal; color: #7f77dd; }
.sf-log .sw-ev-head time { margin-left: auto; color: var(--sw-mid, #6b7280); font-size: 10px; }
.sf-log .sw-ev-tag { font-size: 9.5px; padding: 1px 5px; border-radius: 4px; background: var(--sw-sub, #fafaf6); color: var(--sw-mid, #6b7280); }
.sf-log .sw-ev p { margin: 4px 0 0; font-size: 11.5px; line-height: 1.6; color: var(--sw-ink, #1a1f29); word-break: break-word; }
/* 事件消息的 markdown 渲染：表格/分隔线/引用等块级元素在右栏窄容器内的适配 */
.sf-log .sw-md { font-size: 11.5px; line-height: 1.6; color: var(--sw-ink, #1a1f29); word-break: break-word; }
.sf-log .sw-md > :first-child { margin-top: 0 !important; }
/* 引用标记 [n] 徽章（mdHtml 后处理产出）：上标小徽章，可感知但低调 */
.sf-log .sw-md .md-cite { color: var(--sw-brand, #1f4e9c); font-size: 9.5px; font-weight: 700; vertical-align: super; line-height: 1; margin: 0 1px; }
.sf-log .sw-md h1, .sf-log .sw-md h2, .sf-log .sw-md h3,
.sf-log .sw-md h4, .sf-log .sw-md h5, .sf-log .sw-md h6 {
  margin: 8px 0 4px; font-size: 12px; font-weight: 600; line-height: 1.4; color: var(--sw-ink, #1a1f29);
}
.sf-log .sw-md ul, .sf-log .sw-md ol { margin: 4px 0 0; padding-left: 18px; }
.sf-log .sw-md li { margin: 2px 0; }
.sf-log .sw-md blockquote {
  margin: 6px 0 0; padding: 4px 8px; border-left: 3px solid var(--sw-line, #dcdbd1);
  border-radius: 0 6px 6px 0; background: var(--sw-sub, #fafaf6); color: var(--sw-mid, #6b7280);
}
.sf-log .sw-md blockquote p { margin: 0; font-size: 11px; }
.sf-log .sw-md hr { margin: 8px 0; border: none; border-top: 1px dashed var(--sw-soft, #eae9e1); }
.sf-log .sw-md table {
  display: block; max-width: 100%; overflow-x: auto; margin: 6px 0 0;
  border-collapse: collapse; font-size: 10.5px; line-height: 1.5;
}
.sf-log .sw-md th, .sf-log .sw-md td { padding: 4px 8px; border: 1px solid var(--sw-line, #dcdbd1); text-align: left; vertical-align: top; }
.sf-log .sw-md th { background: var(--sw-sub, #fafaf6); font-weight: 600; white-space: nowrap; }
.sf-log .sw-md pre {
  margin: 6px 0 0; padding: 8px; border-radius: 6px; background: var(--sw-sub, #fafaf6);
  overflow-x: auto; font-size: 10.5px; line-height: 1.5;
}
.sf-log .sw-md code { font-size: 10.5px; }
.sf-log .sw-md a { color: var(--sw-brand, #0c8599); text-decoration: none; }
.sf-log .sw-md a:hover { text-decoration: underline; }
.sf-log .sw-links { display: flex; flex-direction: column; gap: 3px; margin-top: 5px; }
.sf-log .sw-links a { font-size: 10.5px; color: var(--sw-brand, #0c8599); text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sf-log .sw-links a:hover { text-decoration: underline; }

@media (max-width: 760px) {
  .sf-phases { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
</style>
