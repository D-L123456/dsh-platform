<template>
  <div class="sw-page">
    <!-- 顶栏 -->
    <header class="sw-topbar">
      <button class="sw-back" type="button" @click="goBack">← 返回</button>
      <div class="sw-crumb">
        <span>5C 专区</span><i>/</i>
        <b>{{ team?.title || '专家团' }}</b>
        <span v-if="session?.student_snapshot?.course_name" class="sw-course">
          {{ session.student_snapshot.course_name }}
        </span>
      </div>
      <div class="sw-top-right">
        <span class="sw-badge" :class="'st-' + (session?.status || 'pick')">{{ statusText }}</span>
        <span v-if="briefing && !briefing.online" class="sw-offline">本次未联网</span>
        <button class="sw-chain-toggle" type="button" @click="rightOpen = !rightOpen">思考链</button>
        <button
          class="sw-report-btn"
          type="button"
          :disabled="busy || !sid || phase === 'booting' || !sessionReady || (isInterview && !interview.transcript.length)"
          @click="generateReport"
        >{{ reporting ? '评审中…' : (report ? '重新生成报告' : (isInterview ? '生成面试报告' : '生成评审报告')) }}</button>
      </div>
    </header>

    <div class="sw-body">
      <!-- 左栏：专家团 + 席位 + 历史 -->
      <aside class="sw-left">
        <section class="sw-block">
          <h3 class="sw-h3">专家团</h3>
          <button
            v-for="t in teams"
            :key="t.category"
            class="sw-team"
            :class="{ on: t.category === category, off: !t.enabled }"
            type="button"
            @click="pickTeam(t)"
          >
            <span class="sw-team-glyph" :style="{ background: t.color }">{{ t.glyph }}</span>
            <span class="sw-team-txt">
              <b>{{ t.title }}</b>
              <small>{{ t.enabled ? t.subtitle : '筹备中 · 即将开放' }}</small>
            </span>
            <span v-if="t.category === category && sid" class="sw-dot" />
          </button>
          <p class="sw-note">「课」不设团：闯关与能力图谱是其余 4C 的输入。</p>
        </section>

        <section v-if="team" class="sw-block">
          <h3 class="sw-h3">本团席位 <span>{{ team.seats.length }} 位</span></h3>
          <div v-for="s in team.seats" :key="s.key" class="sw-seat" :class="'seat-' + s.key">
            <span class="sw-seat-glyph">{{ s.glyph }}</span>
            <div class="sw-seat-txt">
              <b>{{ s.name }}</b>
              <small>{{ s.role_label }} · {{ s.duty }}</small>
            </div>
            <span class="sw-seat-state" :class="{ live: sid && phase !== 'pick' }">
              {{ sid && phase !== 'pick' ? (phase === 'booting' ? '入场中' : '在线') : '待命' }}
            </span>
          </div>
        </section>

        <section class="sw-block sw-history">
          <h3 class="sw-h3">历史会诊</h3>
          <button v-if="!sid" class="sw-new" type="button" @click="startSession">＋ 开启新会话</button>
          <button v-else class="sw-new" type="button" @click="startSession">＋ 另开一次会诊</button>
          <div v-if="!history.length" class="sw-note">暂无历史记录</div>
          <button
            v-for="h in history"
            :key="h.sid"
            class="sw-hist"
            :class="{ on: h.sid === sid }"
            type="button"
            @click="openHistory(h.sid)"
          >
            <span>{{ teamName(h.category) }}{{ h.target ? ' · ' + h.target : '' }}</span>
            <small>{{ fmtTime(h.created_at) }} · {{ h.mode === 'interview' ? '模拟面试' : '专家问答' }} · {{ statusLabel(h.status) }}</small>
          </button>
        </section>
      </aside>

      <!-- 中栏：入场 / 对话 -->
      <main class="sw-center">
        <!-- 未登录 -->
        <div v-if="!authed" class="sw-empty">
          <div class="sw-empty-glyph">专</div>
          <h2>登录后进入专家团</h2>
          <p>专家团需要读取你的真实学情快照，才能给出不带编造的建议。</p>
          <button class="sw-primary" type="button" @click="router.push('/')">去登录</button>
        </div>

        <!-- 选团 -->
        <div v-else-if="phase === 'pick'" class="sw-empty">
          <div class="sw-empty-glyph">团</div>
          <h2>选择一个专家团</h2>
          <p>每个专家团由 3 位智能体组成：情报探查、总览主聊、评审报告。导入时他们会先联网核对背景资料。</p>
          <p v-if="errorMsg" class="sw-error">{{ errorMsg }}</p>
          <div class="sw-pick-list">
            <button
              v-for="t in teams"
              :key="t.category"
              class="sw-pick"
              :class="{ off: !t.enabled }"
              type="button"
              :disabled="!t.enabled"
              @click="pickTeam(t)"
            >
              <span class="sw-team-glyph" :style="{ background: t.color }">{{ t.glyph }}</span>
              <span><b>{{ t.title }}</b><small>{{ t.subtitle }}</small></span>
              <em>{{ t.enabled ? '进入 →' : '筹备中' }}</em>
            </button>
          </div>
        </div>

        <!-- 会诊设置：先锁定一个具体目标，再选交流方式 -->
        <div v-else-if="phase === 'setup'" class="sw-setup">
          <div class="sw-setup-card">
            <div class="sw-setup-head fx-rise" :style="{ '--fx-i': 0 }">
              <span class="sw-team-glyph" :style="{ background: team?.color || '#1f4e9c' }">{{ team?.glyph || '团' }}</span>
              <div>
                <h2>{{ team?.title || '专家团' }}</h2>
                <p>{{ team?.subtitle }}</p>
              </div>
            </div>

            <!-- 本团席位预览：与入场页、右栏拓扑同一套颜色/字形，进场后逐个点亮 -->
            <div class="sw-seat-preview fx-rise" :style="{ '--fx-i': 1 }">
              <span class="sw-seat-preview-label">本团席位</span>
              <span
                v-for="(k, i) in SEAT_KEYS"
                :key="k"
                class="sw-seat-pill fx-pop"
                :style="{ '--fx-i': i, '--fx-delay': '80ms' }"
                :title="team?.seats.find(s => s.key === k)?.name || SEAT_META[k].label"
              >
                <i :style="{ background: SEAT_META[k].soft, color: SEAT_META[k].color, borderColor: SEAT_META[k].color }">{{ SEAT_META[k].glyph }}</i>
                <b>{{ SEAT_META[k].label }}</b>
              </span>
            </div>

            <section class="sw-setup-sec fx-rise" :style="{ '--fx-i': 1 }">
              <h3><i>1</i> 这次想聚焦哪个具体目标？</h3>
              <p class="sw-setup-desc">
                填入具体岗位 / 赛事 / 证书 / 研究方向后，探查官会改用<strong>这个目标</strong>的公开要求检索，
                提问、逐题评分与报告也围绕它展开；留空则按课程做通用会诊。
              </p>
              <input
                v-model="targetInput"
                class="sw-target-input"
                type="text"
                maxlength="60"
                :placeholder="team?.target_hint || '输入你感兴趣的具体目标'"
              />
              <div v-if="targetOptions.length" class="sw-setup-chips">
                <button
                  v-for="t in targetOptions"
                  :key="t"
                  type="button"
                  :class="{ on: targetInput === t }"
                  @click="targetInput = t"
                >{{ t }}</button>
              </div>
              <small class="sw-setup-hint">快捷项来自本课程包「{{ categoryLabel }}」类 5C 目标，也可以自己输入。</small>
            </section>

            <section class="sw-setup-sec fx-rise" :style="{ '--fx-i': 2 }">
              <h3><i>2</i> 选择会诊方式</h3>
              <div class="sw-mode-grid">
                <button class="sw-mode fx-rise" :class="{ on: mode === 'chat' }" :style="{ '--fx-i': 3 }" type="button" @click="mode = 'chat'">
                  <b>✦ 专家问答</b>
                  <small>自由提问：导师主聊、探查官按需补查、评审官全程旁听，随时可出报告。</small>
                  <em>开放交流</em>
                </button>
                <button class="sw-mode fx-rise" :class="{ on: mode === 'interview' }" :style="{ '--fx-i': 4 }" type="button" @click="mode = 'interview'">
                  <b>◉ {{ team?.interview?.label || '模拟面试' }}</b>
                  <small>{{ team?.interview?.rounds || 5 }} 道结构化题目，逐题作答、逐题评分，最后按面试量规出评审报告。</small>
                  <em>结构化评估</em>
                </button>
              </div>
              <div v-if="mode === 'interview' && team?.interview" class="sw-dim-preview">
                <span>题目维度</span>
                <b v-for="d in team.interview.dimensions" :key="d">{{ d }}</b>
              </div>
            </section>

            <div class="sw-setup-foot fx-rise" :style="{ '--fx-i': 5 }">
              <p>评审分是专家团独立诊断分，不计入、也不影响课程能力分与成绩。</p>
              <button class="sw-primary" type="button" :disabled="!team?.enabled || busy" @click="beginSetup">
                开始会诊 →
              </button>
            </div>
            <p v-if="errorMsg" class="sw-error">{{ errorMsg }}</p>
          </div>
        </div>

        <!-- 入场等待：时间轴 + 席位签到，与右栏「消息传递拓扑」职责分离 -->
        <SwarmBoot
          v-else-if="phase === 'booting'"
          :events="events"
          :seats="team?.seats || []"
          :pct="bootPct"
          :hint="bootHint"
          :stalled="bootStalled"
          :event-label="eventLabel"
          :agent-name="agentName"
          :fmt-clock="fmtClock"
          @retry="retryBoot"
        />

        <!-- 对话 / 模拟面试 -->
        <template v-else>
          <div v-if="briefing" class="sw-brief" :class="{ warn: !briefing.online }">
            <details :open="!isInterview">
              <summary>
                <span class="sw-brief-tag">{{ briefing.online ? '背景简报 · 已联网' : '背景简报 · 未联网' }}</span>
                <small v-if="briefing.findings?.length">
                  <FxNumber :value="briefing.findings.length" :duration="500" /> 条可核对结论 · <FxNumber :value="briefing.sources?.length || 0" :duration="500" /> 条来源
                </small>
              </summary>
              <p>{{ briefing.summary }}</p>
            </details>
          </div>

          <!-- 模拟面试工作台 -->
          <div v-if="isInterview" class="sw-iv">
            <div class="sw-iv-head fx-rise">
              <div class="sw-iv-title">
                <b>{{ interview.label || team?.interview?.label || '模拟面试' }}</b>
                <small>聚焦目标：{{ target || '本方向' }} · 已答 <FxNumber :value="interview.transcript.length" :duration="450" /> / {{ ivTotal }} 题</small>
              </div>
              <div class="sw-iv-score" v-if="interview.transcript.length">
                逐题均分 <b><FxNumber :value="ivAvg" :duration="700" /></b>
              </div>
              <div class="sw-iv-track"><i class="fx-bar" :style="{ width: ivPct + '%' }" /></div>
            </div>
            <p v-if="errorMsg" class="sw-error sw-iv-error">{{ errorMsg }}</p>

            <div ref="ivEl" class="sw-iv-scroll">
              <div v-if="interview.state === 'idle'" class="sw-iv-start fx-rise">
                <div class="sw-iv-start-glyph">◉</div>
                <h3>专家团已就位，可以开始{{ interview.label || '模拟面试' }}</h3>
                <p>
                  {{ team?.seats.find((s) => s.key === 'host')?.name || '主聊官' }}将根据
                  「{{ target || '本方向' }}」的公开要求与你的真实学情出 {{ team?.interview?.rounds || 5 }} 道题，
                  评审官逐题评分并给出可照着改的说法，最后按面试量规出评审报告。
                </p>
                <button class="sw-primary" type="button" :disabled="busy" @click="startInterview">
                  {{ busy ? '正在组卷…' : '开始出题 →' }}
                </button>
              </div>

              <div v-for="(t, i) in interview.transcript" :key="'rec-' + i" class="sw-iv-record fx-rise" :style="{ '--fx-i': fxIdx(i) }">
                <div class="sw-iv-rec-head">
                  <span>第 {{ i + 1 }} 题 · {{ t.dimension }}</span>
                  <b :class="[scoreClass(t.score), 'fx-pop']"><FxNumber :value="Number(t.score)" :duration="620" /> 分</b>
                </div>
                <p class="sw-iv-q">{{ t.question }}</p>
                <p class="sw-iv-a">{{ t.answer }}</p>
                <p class="sw-iv-c"><b>评审官：</b>{{ t.comment }}</p>
                <p v-if="t.better" class="sw-iv-b"><b>可以这样说：</b>{{ t.better }}</p>
                <div v-if="t.hits?.length || t.miss?.length" class="sw-iv-tags">
                  <span v-for="h in t.hits || []" :key="'h' + h" class="hit">✓ {{ h }}</span>
                  <span v-for="m in t.miss || []" :key="'m' + m" class="miss">△ {{ m }}</span>
                </div>
              </div>

              <div v-if="interview.state === 'asking' && currentQuestion" class="sw-iv-current fx-rise">
                <span class="sw-iv-tag">
                  第 {{ interview.index + 1 }} 题 / {{ ivTotal }} · {{ currentQuestion.dimension }}
                </span>
                <h3>{{ currentQuestion.question }}</h3>
                <details v-if="currentQuestion.rationale" class="sw-iv-why">
                  <summary>这道题的依据</summary>
                  <p>{{ currentQuestion.rationale }}</p>
                </details>
                <textarea
                  v-model="answerInput"
                  rows="5"
                  :disabled="busy"
                  placeholder="像真实面试一样作答：先给结论，再讲依据与例子，最后说你会怎么验证。"
                  @keydown.ctrl.enter.prevent="submitAnswer"
                />
                <div class="sw-iv-actions">
                  <small>{{ answerInput.length }} 字 · Ctrl + Enter 提交</small>
                  <button type="button" :disabled="busy || !answerInput.trim()" @click="submitAnswer">
                    {{ busy ? '评审官正在评分…' : '提交本题作答' }}
                  </button>
                </div>
              </div>

              <div v-if="interview.state === 'finished'" class="sw-iv-finish fx-rise">
                <b>全部 <FxNumber :value="interview.transcript.length" :duration="450" /> 题已作答</b>
                <p>逐题均分 <FxNumber :value="ivAvg" :duration="700" /> 分。评审官已汇总证据链，可以生成面试评审报告了。</p>
                <button class="sw-primary" type="button" :disabled="busy || reporting" @click="generateReport">
                  {{ reporting ? '评审中…' : (report ? '重新生成面试报告' : '生成面试评审报告') }}
                </button>
              </div>
            </div>
          </div>

          <div v-else ref="chatEl" class="sw-chat">
            <div v-if="!messages.length" class="sw-chat-empty">
              <b>{{ team?.seats.find((s) => s.key === 'host')?.name || '总览官' }}</b>
              <p>专家团已就位。你可以问我这个方向需要什么能力、我目前差在哪，或者让探查官核查最新的公开要求。</p>
              <div class="sw-suggest">
                <button v-for="q in suggestions" :key="q" type="button" @click="quickAsk(q)">{{ q }}</button>
              </div>
            </div>
            <div
              v-for="(m, i) in messages"
              :key="i"
              class="sw-msg"
              :class="m.role === 'user' ? 'from-user' : 'from-agent'"
            >
              <span class="sw-avatar" :class="'av-' + (m.role === 'user' ? 'user' : 'host')">
                {{ m.role === 'user' ? '我' : '导' }}
              </span>
              <div class="sw-bubble">
                <div class="sw-msg-name">{{ m.role === 'user' ? '你' : hostName }}</div>
                <div class="sw-md" v-html="renderMd(m.text)" />
                <span v-if="m.streaming" class="sw-caret" />
              </div>
            </div>
            <div v-if="busy && !reporting && !streamingText" class="sw-typing">
              专家团正在协作…（右栏可见实时交接与检索）
            </div>
          </div>

          <template v-if="!isInterview">
          <div class="sw-input-wrap">
            <p v-if="errorMsg" class="sw-error">{{ errorMsg }}</p>

            <div class="sw-input">
              <textarea
                v-model="input"
                rows="2"
                :disabled="busy || !sid"
                placeholder="向专家团提问，例如：以我现在的能力，最接近哪个岗位？"
                @keydown.enter.exact.prevent="send"
              />
              <button type="button" :disabled="busy || !input.trim() || !sid" @click="send">
                {{ busy && !reporting ? '协作中' : '发送' }}
              </button>
            </div>
            <small class="sw-disclaim">外部情报来自公开网页并标注来源；学生侧只使用平台真实学情。评审分不影响课程能力分。</small>
          </div>
          </template>
        </template>
      </main>

      <!-- 右栏：思考链 / 来源 / 报告 -->
      <aside class="sw-right" :class="{ open: rightOpen }">
        <div class="sw-tabs">
          <button
            v-for="t in tabs"
            :key="t.key"
            type="button"
            :class="{ on: rightTab === t.key }"
            @click="rightTab = t.key"
          >{{ t.label }}<i v-if="t.key === 'chain' && events.length">{{ events.length }}</i></button>
          <button class="sw-close" type="button" @click="rightOpen = false">×</button>
        </div>

        <!-- 协作流：拓扑图 + 阶段胶囊 + 最新动态，完整文字事件流折叠收纳在组件内 -->
        <div v-if="rightTab === 'chain'" class="sw-panel sw-chain">
          <SwarmFlow
            :events="events"
            :seats="team?.seats || []"
            :source-count="briefing?.sources?.length || 0"
            :agent-name="agentName"
            :event-label="eventLabel"
            :fmt-clock="fmtClock"
          />
        </div>

        <!-- 情报来源 -->
        <div v-else-if="rightTab === 'sources'" class="sw-panel">
          <p class="sw-note">
            以下为<b>行业公开情报</b>，由探查官联网检索获得，不代表学生个人情况。
            学生侧数据只来自平台真实学情，两类来源在报告中分开标注。
          </p>
          <p v-if="briefing && !briefing.online" class="sw-warn">本次未取得可核对的公开来源，专家团已降级为仅使用平台学情。</p>
          <div v-for="(f, i) in briefing?.findings || []" :key="i" class="sw-finding fx-rise" :style="{ '--fx-i': i }">
            <span class="sw-find-tag" :class="f.origin === 'web' ? 'web' : 'platform'">
              {{ f.origin === 'web' ? '外部公开情报' : '平台内部学情' }} · {{ f.confidence }}
            </span>
            <p>{{ f.claim }}</p>
            <div v-if="f.urls?.length" class="sw-links">
              <a v-for="u in f.urls.slice(0, 3)" :key="u" :href="u" target="_blank" rel="noopener">{{ shortUrl(u) }}</a>
            </div>
          </div>
          <div v-if="briefing?.sources?.length" class="sw-sources">
            <h4>全部来源（<FxNumber :value="briefing.sources.length" :duration="500" />）</h4>
            <a v-for="s in briefing.sources" :key="s.url" :href="s.url" target="_blank" rel="noopener">
              <b>{{ s.title || shortUrl(s.url) }}</b><small>{{ shortUrl(s.url) }}</small>
            </a>
          </div>
        </div>

        <!-- 评审报告 -->
        <div v-else class="sw-panel">
          <div v-if="!report" class="sw-note">
            评审官全程旁听并记录证据链。交流结束后点右上角「生成评审报告」，
            将按四项量规逐项打分，每项都必须给出可核对的依据。
          </div>
          <template v-else>
            <div class="sw-score fx-rise">
              <svg class="sw-score-ring" viewBox="0 0 42 42" aria-hidden="true">
                <circle class="ring-bg" cx="21" cy="21" r="18" pathLength="1" />
                <circle
                  :key="'ring-' + report.score"
                  class="ring-fg fx-ring" cx="21" cy="21" r="18" pathLength="1"
                  :style="{ '--fx-to': String(1 - (report.score || 0) / 100) }"
                />
              </svg>
              <div class="sw-score-num"><FxNumber :value="report.score" :duration="900" /><small>/100</small></div>
              <div class="sw-score-txt">
                <b>专家团评审分</b>
                <span>置信度 {{ report.confidence }}{{ report.degraded ? ' · 固定规则降级' : '' }}</span>
              </div>
            </div>
            <div class="sw-rubric">
              <div v-for="(r, ri) in report.rubric" :key="r.key" class="sw-rub fx-rise" :style="{ '--fx-i': ri }">
                <div class="sw-rub-top"><b>{{ r.label }}</b><span><FxNumber :value="r.score" :duration="650" />/{{ r.max }}</span></div>
                <i><em class="fx-bar" :style="{ width: (r.score / (r.max || 25)) * 100 + '%', '--fx-i': ri }" /></i>
                <small>{{ r.reason }}｜依据：{{ r.evidence }}</small>
              </div>
            </div>
            <div v-if="report.transcript?.length" class="sw-rep-transcript">
              <h4>逐题复盘（{{ report.transcript.length }}）</h4>
              <details v-for="(t, ti) in report.transcript" :key="ti" class="sw-rep-q fx-rise" :style="{ '--fx-i': fxIdx(ti) }">
                <summary>第 {{ ti + 1 }} 题 · {{ t.dimension }} <b :class="scoreClass(t.score)">{{ t.score }} 分</b></summary>
                <p><b>问：</b>{{ t.question }}</p>
                <p><b>答：</b>{{ t.answer }}</p>
                <p><b>点评：</b>{{ t.comment }}</p>
                <p v-if="t.better"><b>可以这样说：</b>{{ t.better }}</p>
              </details>
            </div>
            <template v-for="(grp, gi) in reportGroups" :key="gi">
              <div v-if="report[grp.key]?.length" class="sw-rep-grp">
                <h4>{{ grp.label }}</h4>
                <p v-for="(x, xi) in report[grp.key]" :key="xi">· {{ x }}</p>
              </div>
            </template>
            <details class="sw-rep-more">
              <summary>完整报告与证据链（<FxNumber :value="report.evidence?.length || 0" :duration="450" /> 条）</summary>
              <pre>{{ report.content }}</pre>
              <div v-for="(e, i) in report.evidence || []" :key="i" class="sw-evi">
                <span>{{ e.kind }}</span>{{ e.text }}
              </div>
            </details>
            <p class="sw-disclaimer">{{ report.disclaimer }}</p>
          </template>
        </div>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { hasValidSession } from '@/utils/auth'
import { renderMarkdown } from '@/utils/markdown'
import FxNumber from '@/components/common/FxNumber.vue'
import SwarmFlow from '@/components/swarm/SwarmFlow.vue'
import SwarmBoot from '@/components/swarm/SwarmBoot.vue'
import { SEAT_KEYS, SEAT_META } from '@/components/swarm/seatMeta'
import {
  createSwarmSession, getSwarmSession, getSwarmTargets, getSwarmTeams, listSwarmSessions,
  streamBoot, streamInterviewAnswer, streamInterviewStart, streamMessage, streamReport,
  type InterviewQuestion, type InterviewState, type SwarmEvent, type SwarmReport,
  type SwarmSessionDetail, type SwarmSessionInfo, type SwarmTeam,
} from '@/api/swarm'

const route = useRoute()
const router = useRouter()
const authed = ref(hasValidSession())
const courseId = computed(() => String(route.params.courseId || ''))
const category = ref(String(route.params.category || ''))

const teams = ref<SwarmTeam[]>([])
const team = computed(() => teams.value.find((t) => t.category === category.value) || null)
const teamName = (c: string) => teams.value.find((t) => t.category === c)?.title || c
const hostName = computed(() => team.value?.seats.find((s) => s.key === 'host')?.name || '总览官')

const sid = ref('')
const session = ref<SwarmSessionDetail['session'] | null>(null)
const events = ref<SwarmEvent[]>([])
const report = ref<SwarmReport | null>(null)
const history = ref<SwarmSessionInfo[]>([])
const messages = ref<{ role: 'user' | 'assistant'; text: string; streaming?: boolean }[]>([])
const briefing = computed(() => session.value?.briefing || null)

const phase = ref<'pick' | 'setup' | 'booting' | 'chat'>('pick')
const sessionReady = computed(() => ['ready', 'chatting', 'interviewing', 'reported'].includes(session.value?.status || ''))

/* 会诊设置：聚焦目标 + 模式 */
const mode = ref<'chat' | 'interview'>('chat')
const target = ref('')
const targetInput = ref('')
const targetOptions = ref<string[]>([])
const categoryLabel = computed(() => CATEGORY_LABELS[category.value] || category.value)
const isInterview = computed(() => mode.value === 'interview')

/* 模拟面试状态：实时靠 SSE 事件推进，流结束再用服务端 meta 覆盖一次 */
const emptyInterview = (): InterviewState => ({ state: 'idle', index: 0, questions: [], transcript: [] })
/** 老会话的 meta 里没有 interview 字段，回放时统一补齐，避免读到 undefined。 */
const normalizeInterview = (v: any): InterviewState => ({
  state: ['idle', 'asking', 'finished'].includes(v?.state) ? v.state : 'idle',
  index: Number(v?.index ?? 0),
  questions: Array.isArray(v?.questions) ? v.questions : [],
  transcript: Array.isArray(v?.transcript) ? v.transcript : [],
  target: v?.target || '', label: v?.label || '', question_label: v?.question_label || '',
})
const interview = ref<InterviewState>(emptyInterview())
const answerInput = ref('')
const currentQuestion = computed<InterviewQuestion | null>(
  () => interview.value.questions[interview.value.index] || null,
)
const ivTotal = computed(() => interview.value.questions.length || team.value?.interview?.rounds || 5)
const ivPct = computed(() => Math.min(100, Math.round(interview.value.transcript.length / (ivTotal.value || 5) * 100)))
const ivAvg = computed(() => {
  const rows = interview.value.transcript
  return rows.length ? Math.round(rows.reduce((s, r) => s + (Number(r.score) || 0), 0) / rows.length) : 0
})
const scoreClass = (n: number) => (Number(n) >= 75 ? 'high' : Number(n) >= 50 ? 'mid' : 'low')
/** 错峰序号封顶，避免长列表后半段全部同一时刻入场。 */
const fxIdx = (i: number) => (i > 7 ? 7 : i < 0 ? 0 : i)
const CATEGORY_LABELS: Record<string, string> = {
  course: '课', competition: '赛', certificate: '证', research: '研', position: '岗',
}

/* SSE 流的生命周期：组件卸载（用户快速切页）时立刻中止在跑的流，
   否则 boot/message 这类 20s+ 的流会在后台继续占连接、逐个堆积。 */
let streamCtl: AbortController | null = null
/** 当前流所属的会话：applyEvent 只把事件写进"发起这条流时的会话"，
 *  切换会话后旧 SSE 流的迟到事件不再污染新会话的右栏（切团不刷新的根因） */
let streamSid = ''
function beginStream(ownSid: string): AbortSignal {
  streamCtl?.abort()
  streamCtl = new AbortController()
  streamSid = ownSid
  return streamCtl.signal
}
/** 切换会话/开新会话时主动断流：旧 boot/message 流停止向（已清空的）events 写入 */
function dropStream() {
  streamCtl?.abort()
  streamCtl = null
  streamSid = ''
}
const isAbort = (e: unknown) =>
  !!e && typeof e === 'object' && (e as { name?: string }).name === 'AbortError'
onBeforeUnmount(() => {
  streamCtl?.abort()
  streamCtl = null
})
const busy = ref(false)
const reporting = ref(false)
const booting = ref(false)
const bootStalled = ref(false)
const bootPct = ref(0)
const bootHint = ref('正在建立会话与读取你的学情快照…')
const streamingText = ref('')
const input = ref('')

const errorMsg = ref('')
const rightOpen = ref(true)
const rightTab = ref<'chain' | 'sources' | 'report'>('chain')
const tabs = [{ key: 'chain', label: '协作流' }, { key: 'sources', label: '情报来源' }, { key: 'report', label: '评审报告' }] as const
const reportGroups = [
  { key: 'strengths', label: '优势' },
  { key: 'gaps', label: '待补短板' },
  { key: 'actions', label: '下一步' },
] as const

const chatEl = ref<HTMLElement | null>(null)
const ivEl = ref<HTMLElement | null>(null)

const statusText = computed(() => {
  if (!sid.value) return phase.value === 'setup' ? '待设置' : '待选择'
  if (phase.value === 'booting') return '入场中'
  return statusLabel(session.value?.status || '')
})
const statusLabel = (s: string) => ({
  booting: '入场中', ready: '已就位', chatting: '交流中', interviewing: '面试中',
  reported: '已出报告', failed: '中断', pick: '待选择',
} as Record<string, string>)[s] || s

const suggestions = computed(() => {
  const c = category.value
  if (c === 'position') return ['以我现在的能力，最接近哪个岗位？', '这类岗位通常要求哪些技能？', '我下一步该先补哪几关？']
  if (c === 'competition') return ['我现在的水平适合参加哪类比赛？', '备赛要先补哪些能力？']
  if (c === 'certificate') return ['我离认证要求还差多少？', '先考哪一个更合适？']
  return ['我现在的知识储备能做什么方向？', '该从哪个知识点补起？']
})

const eventLabel = (t: string) => ({
  stage: '进度', thought: '思考', tool: '检索', handoff: '交接',
  delegate: '分派', opinion: '意见', merge: '汇总',
  debate: '存疑', message: '发言', report: '报告', error: '异常',
  interview_question: '提问', interview_score: '评分', interview_done: '结束',
} as Record<string, string>)[t] || t
/** 席位名一律从团队配置读，新增子智能体不用改这里；lead/grader 是历史别名 */
const agentName = (a?: string) => {
  const key = a || ''
  const fixed: Record<string, string> = {
    system: '编排器', user: '你',
    lead: hostName.value, grader: '主考官', coach: '主考官',
  }
  if (fixed[key]) return fixed[key]
  return team.value?.seats.find((s) => s.key === key)?.name || key || '系统'
}

function fmtClock(ts?: string) {
  if (!ts) return ''
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleTimeString('zh-CN', { hour12: false })
}
function fmtTime(ts?: string) {
  if (!ts) return ''
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? '' : d.toLocaleString('zh-CN', { hour12: false, month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}
function shortUrl(u: string) {
  try { return new URL(u).hostname.replace(/^www\./, '') } catch { return u.slice(0, 40) }
}
function esc(s: string) {
  return s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] || c))
}
/** 主聊气泡渲染：与右栏事件流同一套 marked+GFM 渲染，再做来源引用后处理。
 *  兼容「来源」包裹（全角/半角，编号可再带括号）与裸 [n] 标记；编号 n 对应
 *  briefing.sources[n-1]，越界编号原样保留为文本。pre/code 段整段跳过，
 *  不破坏代码块内的 [n] 语义。流式期间文本不完整时由 marked 容错渲染。 */
function renderMd(s: string) {
  if (!s) return '<p class="sw-md-hint">正在组织回答…</p>'
  const sources = briefing.value?.sources || []
  const cite = (n: number, fallback: string) => {
    const src = n >= 1 && n <= sources.length ? sources[n - 1] : null
    return src
      ? `<a class="md-cite" href="${esc(src.url)}" target="_blank" rel="noopener" title="${esc(src.title || '')}">[${n}]</a>`
      : fallback
  }
  return renderMarkdown(s)
    .split(/(<pre[\s\S]*?<\/pre>|<code[\s\S]*?<\/code>)/g)
    .map((seg, i) => (i % 2 === 1 ? seg : seg.replace(
      /([\[［]\s*来源\s*[\[［]?(\d{1,2})[\]］]?\s*[\]］])|([\[［](\d{1,2})[\]］])/g,
      (m, wrap, wn, bare, bn) => cite(Number(wn || bn), m),
    )))
    .join('')
}

function goBack() {
  router.push(courseId.value ? `/capability/${courseId.value}` : '/capability')
}

async function scrollAll() {
  await nextTick()
  if (chatEl.value) chatEl.value.scrollTop = chatEl.value.scrollHeight
  // 右栏已改为拓扑可视化：只有用户主动展开「完整事件流」时才跟随滚动，
  // 否则每次事件都会把拓扑图顶出视野。
  const openLog = document.querySelector<HTMLElement>('.sf-log[open] .sf-log-list')
  if (openLog) openLog.scrollTop = openLog.scrollHeight
  // 入场日志同样只在展开时跟随，否则会把拓扑图往下推
  const openBoot = document.querySelector<HTMLElement>('.sb-log[open] .sb-log-lines')
  if (openBoot) openBoot.scrollTop = openBoot.scrollHeight
  if (ivEl.value) ivEl.value.scrollTop = ivEl.value.scrollHeight
}

function applyEvent(e: SwarmEvent) {
  // 竞态守卫：事件只属于发起流时的会话；已切换到其他会话则丢弃（防旧流串台）
  if (streamSid !== sid.value) return
  if (e.type === 'message_delta') {
    streamingText.value += e.text || ''
    const last = messages.value[messages.value.length - 1]
    if (last && last.streaming) last.text = streamingText.value
    else messages.value.push({ role: 'assistant', text: streamingText.value, streaming: true })
    scrollAll()
    return
  }
  events.value.push(e)
  if (e.type === 'interview_question') {
    const p = e.payload || {}
    const idx = Number(p.index ?? 0)
    const qs = interview.value.questions.slice()
    qs[idx] = {
      dimension: String(p.dimension || ''),
      question: String(p.question || e.text || ''),
      rationale: String(p.rationale || ''),
    }
    interview.value = { ...interview.value, questions: qs, index: idx, state: 'asking' }
    answerInput.value = ''
  }
  if (e.type === 'interview_done') {
    interview.value = { ...interview.value, state: 'finished' }
  }
  if (e.type === 'stage' && typeof e.payload?.pct === 'number') {
    bootPct.value = Math.max(bootPct.value, Math.min(100, e.payload.pct))
    if (phase.value === 'booting') {
      if (e.payload.step === 'assemble') bootHint.value = `${SEAT_KEYS.length} 位专家正在逐个就位…`
      else if (e.payload.step === 'briefing') bootHint.value = '情报与学情两张意见卡正在并行归纳…'
      else if (e.payload.step === 'ready') bootHint.value = '专家团已就位，马上可以开始交流。'
    }
  }
  if (e.type === 'tool' && phase.value === 'booting') {
    bootHint.value = e.payload?.phase === 'planned' ? '探查官正在联网核对公开资料…' : '正在整理命中来源与证据链…'
  }
  if (e.type === 'message' && e.agent === 'host') {
    const last = messages.value[messages.value.length - 1]
    if (last && last.streaming) { last.text = e.text || last.text; last.streaming = false }
    else messages.value.push({ role: 'assistant', text: e.text || '' })
    streamingText.value = ''
  }

  if (e.type === 'report' && e.payload?.report) {
    report.value = e.payload.report as SwarmReport
    rightTab.value = 'report'
    rightOpen.value = true
  }
  if (e.type === 'error') errorMsg.value = e.text || '专家团运行中断'
  scrollAll()
}

async function loadHistory() {
  if (!courseId.value || !authed.value) return
  try {
    const r = await listSwarmSessions(courseId.value)
    history.value = r.sessions || []
  } catch { /* 历史失败不阻断主流程 */ }
}

/** 从课程包的 5C 目标里取快捷项，取不到就让用户自己填，不写死任何一门课。 */
async function loadTargets() {
  targetOptions.value = []
  if (!courseId.value || !category.value) return
  try {
    const r = await getSwarmTargets(courseId.value, category.value)
    targetOptions.value = r.targets || []
  } catch { /* 课程包未配该分类目标时，仍允许手输 */ }
}

async function startSession(opts: { target?: string; mode?: 'chat' | 'interview' } = {}) {
  if (!authed.value || !courseId.value || !category.value) return
  dropStream() // 断开旧会话的流：新会诊从空事件流开始
  mode.value = opts.mode || mode.value
  target.value = (opts.target ?? target.value).trim()
  errorMsg.value = ''
  sid.value = ''
  session.value = null
  events.value = []
  report.value = null
  messages.value = []

  streamingText.value = ''
  answerInput.value = ''
  interview.value = emptyInterview()
  bootPct.value = 0
  bootStalled.value = false
  phase.value = 'booting'
  booting.value = true
  rightTab.value = 'chain'
  try {
    const r = await createSwarmSession(courseId.value, category.value, {
      target: target.value, mode: mode.value,
    })
    sid.value = r.sid
    router.replace({ name: 'FiveCAgent', params: { courseId: courseId.value, category: category.value }, query: { sid: r.sid } })
    await runBoot()
    await loadHistory()
  } catch (e: any) {
    errorMsg.value = e?.message || '创建会话失败'
    bootStalled.value = true
  } finally {
    booting.value = false
  }
}

async function runBoot() {
  if (!sid.value) return
  try {
    await streamBoot(sid.value, applyEvent, beginStream(sid.value))
    if (sid.value !== streamSid) return // 流期间已切换会话：丢弃旧收尾
    const d = await getSwarmSession(sid.value)
    session.value = d.session
    mode.value = d.session.mode || mode.value
    target.value = d.session.target || target.value
    interview.value = normalizeInterview(d.session.interview)
    phase.value = 'chat'
    // 面试模式：入场完成后自动组卷出第一题，用户不必再点一次
    if (isInterview.value && interview.value.state === 'idle') await startInterview()
  } catch (e: any) {
    errorMsg.value = e?.message || '入场失败'
    bootStalled.value = true
  }
}

async function startInterview() {
  if (!sid.value || busy.value) return
  busy.value = true
  errorMsg.value = ''
  interview.value = emptyInterview()
  try {
    await streamInterviewStart(sid.value, applyEvent, beginStream(sid.value))
    if (sid.value !== streamSid) return // 流期间已切换会话：丢弃旧收尾
    const d = await getSwarmSession(sid.value)
    session.value = d.session
    interview.value = normalizeInterview(d.session.interview)
  } catch (e: any) {
    errorMsg.value = e?.message || '出题失败'
  } finally {
    busy.value = false
    scrollAll()
  }
}

async function submitAnswer() {
  const a = answerInput.value.trim()
  if (!a || busy.value || !sid.value) return
  answerInput.value = ''
  busy.value = true
  errorMsg.value = ''
  // 学生作答由后端落库；这里补一条本地事件，让右栏思考链实时显示这一轮问答
  events.value.push({
    type: 'message', agent: 'user', to: 'judge', text: a,
    ts: new Date().toISOString(), payload: { role: 'user' },
  })
  scrollAll()
  try {
    await streamInterviewAnswer(sid.value, a, applyEvent, beginStream(sid.value))
    if (sid.value !== streamSid) return // 流期间已切换会话：丢弃旧收尾
    const d = await getSwarmSession(sid.value)
    session.value = d.session
    interview.value = normalizeInterview(d.session.interview)
  } catch (e: any) {
    errorMsg.value = e?.message || '提交失败'
  } finally {
    busy.value = false
    scrollAll()
  }
}

function beginSetup() {
  target.value = targetInput.value.trim()
  startSession({ target: target.value, mode: mode.value })
}

async function retryBoot() {
  if (!sid.value) return startSession()
  bootStalled.value = false
  errorMsg.value = ''
  events.value = []
  bootPct.value = 0
  phase.value = 'booting'
  await runBoot()
}

async function pickTeam(t: SwarmTeam) {
  if (!t.enabled) { errorMsg.value = '该专家团正在筹备，当前开放「岗位专家团」'; return }
  dropStream() // 断开旧会话的流：换团即换事件流
  category.value = t.category
  mode.value = 'chat'
  target.value = ''
  targetInput.value = ''
  sid.value = ''
  session.value = null
  events.value = []
  report.value = null
  messages.value = []

  interview.value = emptyInterview()
  errorMsg.value = ''
  phase.value = 'setup'
  await loadTargets()
}

async function openHistory(id: string) {
  errorMsg.value = ''
  dropStream() // 断开旧会话的 boot/message SSE 流，防止迟到事件写入新会话
  sid.value = id
  phase.value = 'chat'
  try {
    const d = await getSwarmSession(id)
    session.value = d.session
    category.value = d.session.category
    mode.value = d.session.mode || 'chat'
    target.value = d.session.target || ''
    interview.value = normalizeInterview(d.session.interview)
    events.value = d.events || []
    report.value = d.report

    messages.value = (d.events || [])
      .filter((e) => e.type === 'message')
      .map((e) => ({ role: e.agent === 'user' ? 'user' : 'assistant', text: e.text || '' }))
    if (d.session.status === 'booting') {
      // 入场流被刷新打断：停在入场页并给「重新入场」入口，不能把用户丢进空白聊天
      bootStalled.value = true
      phase.value = 'booting'
      bootHint.value = '上一次入场被中断，可重新让专家团探查背景资料。'
    }
    router.replace({ name: 'FiveCAgent', params: { courseId: d.session.course_id, category: d.session.category }, query: { sid: id } })
    scrollAll()
  } catch (e: any) {
    errorMsg.value = e?.message || '读取会话失败'
  }
}

async function send() {
  const q = input.value.trim()
  if (!q || busy.value || !sid.value) return
  input.value = ''
  errorMsg.value = ''
  busy.value = true
  streamingText.value = ''
  messages.value.push({ role: 'user', text: q })
  messages.value.push({ role: 'assistant', text: '', streaming: true })
  scrollAll()
  try {
    await streamMessage(sid.value, q, applyEvent, beginStream(sid.value))
    if (sid.value !== streamSid) return // 流期间已切换会话：丢弃旧收尾
    const last = messages.value[messages.value.length - 1]
    if (last?.streaming) last.streaming = false
    const d = await getSwarmSession(sid.value)
    session.value = d.session
  } catch (e: any) {
    errorMsg.value = e?.message || '发送失败'
    const last = messages.value[messages.value.length - 1]
    if (last?.streaming && !last.text) last.text = '专家团暂时没有回应，请稍后重试。'
    if (last) last.streaming = false
  } finally {
    busy.value = false
    streamingText.value = ''
  }
}

function quickAsk(q: string) {
  input.value = q
  send()
}

async function generateReport() {
  if (!sid.value || busy.value) return
  busy.value = true
  reporting.value = true
  rightTab.value = 'chain'
  rightOpen.value = true
  errorMsg.value = ''
  events.value.push({
    type: 'stage', agent: 'judge', text: '开始汇总全程证据链…',
    ts: new Date().toISOString(), payload: { pct: 5 },
  })
  try {
    await streamReport(sid.value, applyEvent, beginStream(sid.value))
    if (sid.value !== streamSid) return // 流期间已切换会话：丢弃旧收尾
    const d = await getSwarmSession(sid.value)
    session.value = d.session
    report.value = d.report
  } catch (e: any) {
    errorMsg.value = e?.message || '生成报告失败'
  } finally {
    busy.value = false
    reporting.value = false
  }
}

/** 首屏可能被快速跳转打断一次请求，重试一次，避免专家团列表整块空白。 */
async function loadTeams(retry = 1): Promise<void> {
  try {
    const r = await getSwarmTeams()
    teams.value = r.teams || []
  } catch (e: any) {
    if (retry > 0) {
      await new Promise((resolve) => setTimeout(resolve, 700))
      return loadTeams(retry - 1)
    }
    errorMsg.value = e?.message || '专家团配置加载失败'
  }
}

onMounted(async () => {
  if (window.innerWidth <= 1180) rightOpen.value = false
  await loadTeams()
  await loadHistory()
  const sidParam = String(route.query.sid || '')
  if (sidParam && authed.value) {
    await openHistory(sidParam)
  } else if (category.value && teams.value.find((t) => t.category === category.value)?.enabled && authed.value) {
    // 从 5C 卡片带分类进来：先选聚焦目标与会诊方式，再入场
    phase.value = 'setup'
    mode.value = 'chat'
    await loadTargets()
  } else {
    category.value = category.value || 'position'
    phase.value = 'pick'
  }
})
</script>

<style scoped>
.sw-page {
  --sw-bg: var(--paper-200, #f4f4ef);
  --sw-card: var(--paper-50, #fff);
  --sw-sub: var(--paper-100, #fafaf6);
  --sw-line: var(--paper-400, #dcdbd1);
  --sw-soft: var(--paper-300, #eae9e1);
  --sw-ink: var(--ink-900, #1a1f29);
  --sw-mid: var(--ink-500, #6b7280);
  --sw-brand: var(--brand, #1f4e9c);
  height: 100vh; min-height: 0; display: flex; flex-direction: column;
  background: var(--sw-bg); color: var(--sw-ink);
  font-family: var(--font-sans, system-ui, sans-serif); font-size: 13px;
}
.sw-topbar {
  height: 56px; flex: 0 0 56px; display: flex; align-items: center; gap: 14px;
  padding: 0 16px; background: var(--sw-card); border-bottom: 1px solid var(--sw-line);
}
.sw-back {
  border: 1px solid var(--sw-line); background: var(--sw-card); color: var(--sw-ink);
  border-radius: 8px; padding: 6px 12px; cursor: pointer; font-size: 12px;
}
.sw-back:hover { border-color: var(--sw-brand); color: var(--sw-brand); }
.sw-crumb { display: flex; align-items: center; gap: 8px; min-width: 0; font-size: 12px; color: var(--sw-mid); }
.sw-crumb i { font-style: normal; opacity: .5; }
.sw-crumb b { font-size: 14px; color: var(--sw-ink); font-weight: 600; white-space: nowrap; }
.sw-course { padding-left: 10px; border-left: 1px solid var(--sw-line); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.sw-top-right { margin-left: auto; display: flex; align-items: center; gap: 8px; }
.sw-badge { font-size: 11px; padding: 3px 9px; border-radius: 999px; border: 1px solid var(--sw-line); color: var(--sw-mid); white-space: nowrap; }
.sw-badge.st-ready, .sw-badge.st-chatting, .sw-badge.st-reported { color: #0f766e; border-color: #9ad5c9; background: #ecfdf5; }
.sw-badge.st-booting { color: #a16207; border-color: #e8d19a; background: #fefce8; }
.sw-badge.st-failed { color: #b91c1c; border-color: #f3b9b9; background: #fef2f2; }
.sw-offline { font-size: 11px; color: #a16207; background: #fefce8; border: 1px solid #e8d19a; padding: 3px 8px; border-radius: 6px; white-space: nowrap; }
.sw-chain-toggle { display: none; border: 1px solid var(--sw-line); background: var(--sw-card); color: var(--sw-ink); border-radius: 8px; padding: 6px 10px; cursor: pointer; font-size: 12px; }
.sw-report-btn {
  border: 1px solid var(--sw-brand); background: var(--sw-brand); color: #fff;
  border-radius: 8px; padding: 7px 14px; font-size: 12px; cursor: pointer; white-space: nowrap;
}
.sw-report-btn:disabled { opacity: .45; cursor: not-allowed; }
.sw-body { flex: 1; min-height: 0; display: grid; grid-template-columns: 250px minmax(0, 1fr) 340px; }

/* 左栏 */
.sw-left { border-right: 1px solid var(--sw-line); background: var(--sw-sub); overflow-y: auto; padding: 14px 12px; }
.sw-block { margin-bottom: 20px; }
.sw-h3 { font-size: 11px; font-weight: 600; letter-spacing: .5px; color: var(--sw-mid); margin: 0 0 9px; display: flex; justify-content: space-between; }
.sw-h3 span { font-weight: 400; }
.sw-team, .sw-new, .sw-hist {
  width: 100%; display: flex; align-items: center; gap: 9px; text-align: left;
  background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 9px;
  padding: 8px 9px; margin-bottom: 7px; cursor: pointer; color: var(--sw-ink);
}
.sw-team.on { border-color: var(--sw-brand); box-shadow: inset 3px 0 0 var(--sw-brand); }
.sw-team.off { opacity: .55; }
.sw-team-glyph { width: 30px; height: 30px; border-radius: 8px; color: #fff; display: grid; place-items: center; font-weight: 700; flex: 0 0 30px; font-size: 14px; }
.sw-team-txt { display: flex; flex-direction: column; min-width: 0; gap: 2px; }
.sw-team-txt b { font-size: 12px; font-weight: 600; }
.sw-team-txt small { font-size: 10px; color: var(--sw-mid); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sw-dot { width: 7px; height: 7px; border-radius: 50%; background: #16a34a; margin-left: auto; flex: 0 0 7px; }
.sw-seat { display: flex; align-items: center; gap: 8px; padding: 8px 6px; border-bottom: 1px dashed var(--sw-soft); }
.sw-seat-glyph { width: 26px; height: 26px; border-radius: 7px; display: grid; place-items: center; font-size: 11px; font-weight: 600; flex: 0 0 26px; background: #e6f1fb; color: #185fa5; }
.seat-host .sw-seat-glyph { background: #e8ecf7; color: #1f4e9c; box-shadow: 0 0 0 1.5px rgba(31, 78, 156, .22); }
.seat-judge .sw-seat-glyph { background: #faeeda; color: #854f0b; }
.seat-analyst .sw-seat-glyph { background: #e1f5ee; color: #0f6e56; }
.seat-examiner .sw-seat-glyph { background: #faece7; color: #993c1d; }
.sw-seat-txt { min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.sw-seat-txt b { font-size: 11.5px; font-weight: 600; }
.sw-seat-txt small { font-size: 10px; color: var(--sw-mid); line-height: 1.35; }
.sw-seat-state { margin-left: auto; font-size: 10px; color: var(--sw-mid); white-space: nowrap; }
.sw-seat-state.live { color: #0f766e; }
.sw-note { font-size: 10.5px; line-height: 1.6; color: var(--sw-mid); margin: 8px 2px; }
.sw-note b { color: var(--sw-ink); }
.sw-new { justify-content: center; font-size: 11.5px; color: var(--sw-brand); border-style: dashed; }
.sw-hist { flex-direction: column; align-items: flex-start; gap: 3px; padding: 7px 9px; }
.sw-hist.on { border-color: var(--sw-brand); }
.sw-hist span { font-size: 11.5px; font-weight: 600; }
.sw-hist small { font-size: 10px; color: var(--sw-mid); }

/* 中栏 */
.sw-center { min-width: 0; min-height: 0; display: flex; flex-direction: column; background: var(--sw-bg); }
.sw-empty { margin: auto; max-width: 520px; padding: 32px; text-align: center; }
.sw-empty-glyph { width: 54px; height: 54px; margin: 0 auto 14px; border-radius: 16px; display: grid; place-items: center; background: var(--sw-brand); color: #fff; font-size: 22px; font-weight: 600; }
.sw-empty h2 { font-size: 19px; font-weight: 600; margin: 0 0 8px; }
.sw-empty p { color: var(--sw-mid); line-height: 1.7; margin: 0 0 18px; }
.sw-primary { background: var(--sw-brand); color: #fff; border: 0; border-radius: 8px; padding: 9px 20px; cursor: pointer; }
.sw-pick-list { display: grid; gap: 8px; text-align: left; }
.sw-pick { display: flex; align-items: center; gap: 11px; background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 10px; padding: 11px; cursor: pointer; color: var(--sw-ink); }
.sw-pick:hover { border-color: var(--sw-brand); }
.sw-pick.off { opacity: .5; cursor: not-allowed; }
.sw-pick > span:nth-child(2) { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.sw-pick b { font-size: 13px; }
.sw-pick small { font-size: 11px; color: var(--sw-mid); }
.sw-pick em { margin-left: auto; font-style: normal; color: var(--sw-brand); font-size: 11.5px; white-space: nowrap; }

/* 入场 */
/* 设置页席位预览：与入场页、右栏拓扑同色同字形 */
.sw-seat-preview { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 14px; padding: 10px 12px; background: var(--sw-sub); border: 1px solid var(--sw-line); border-radius: 10px; }
.sw-seat-preview-label { font-size: 10px; color: var(--sw-mid); letter-spacing: .5px; margin-right: 4px; }
.sw-seat-pill { display: inline-flex; align-items: center; gap: 5px; padding: 3px 8px 3px 3px; background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 999px; }
.sw-seat-pill i { width: 20px; height: 20px; border-radius: 50%; border: 1.5px solid; display: grid; place-items: center; font-style: normal; font-size: 10px; font-weight: 700; }
.sw-seat-pill b { font-size: 10.5px; font-weight: 600; color: var(--sw-ink); }
.sw-link { background: none; border: 0; color: var(--sw-brand); cursor: pointer; text-decoration: underline; font-size: 11px; }

/* 会诊设置 */
.sw-setup { flex: 1; min-height: 0; overflow-y: auto; padding: 26px 20px; display: flex; justify-content: center; }
.sw-setup-card { width: min(720px, 100%); align-self: flex-start; background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 14px; padding: 22px 24px; }
.sw-setup-head { display: flex; align-items: center; gap: 13px; padding-bottom: 16px; border-bottom: 1px solid var(--sw-line); }
.sw-setup-head h2 { margin: 0 0 3px; font-size: 18px; font-weight: 600; }
.sw-setup-head p { margin: 0; color: var(--sw-mid); font-size: 11.5px; }
.sw-setup-sec { padding: 18px 0 4px; }
.sw-setup-sec h3 { margin: 0 0 8px; font-size: 13px; font-weight: 600; display: flex; align-items: center; gap: 8px; }
.sw-setup-sec h3 i { width: 19px; height: 19px; border-radius: 6px; background: var(--sw-brand); color: #fff; font-style: normal; font-size: 11px; display: grid; place-items: center; }
.sw-setup-desc { margin: 0 0 10px; font-size: 11.5px; line-height: 1.7; color: var(--sw-mid); }
.sw-setup-desc strong { color: var(--sw-ink); }
.sw-target-input { width: 100%; box-sizing: border-box; border: 1px solid var(--sw-line); border-radius: 9px; padding: 10px 12px; background: var(--sw-sub); color: var(--sw-ink); font: inherit; font-size: 12.5px; outline: none; }
.sw-target-input:focus { border-color: var(--sw-brand); background: var(--sw-card); }
.sw-setup-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 9px; }
.sw-setup-chips button { border: 1px solid var(--sw-line); background: var(--sw-card); color: var(--sw-ink); border-radius: 999px; padding: 5px 11px; font-size: 11px; cursor: pointer; }
.sw-setup-chips button.on, .sw-setup-chips button:hover { border-color: var(--sw-brand); color: var(--sw-brand); background: #eef4ff; }
.sw-setup-hint { display: block; margin-top: 7px; color: var(--sw-mid); font-size: 10.5px; }
.sw-mode-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.sw-mode { text-align: left; display: flex; flex-direction: column; gap: 6px; border: 1px solid var(--sw-line); background: var(--sw-sub); border-radius: 11px; padding: 13px; cursor: pointer; color: var(--sw-ink); }
.sw-mode.on { border-color: var(--sw-brand); background: #eef4ff; box-shadow: inset 0 0 0 1px var(--sw-brand); }
.sw-mode b { font-size: 13px; }
.sw-mode small { font-size: 11px; line-height: 1.6; color: var(--sw-mid); }
.sw-mode em { font-style: normal; font-size: 10px; color: var(--sw-brand); }
.sw-dim-preview { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-top: 10px; }
.sw-dim-preview span { font-size: 10.5px; color: var(--sw-mid); margin-right: 2px; }
.sw-dim-preview b { font-weight: 500; font-size: 10.5px; border: 1px solid var(--sw-line); border-radius: 999px; padding: 3px 8px; background: var(--sw-card); }
.sw-setup-foot { display: flex; align-items: center; gap: 14px; margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--sw-line); }
.sw-setup-foot p { flex: 1; margin: 0; font-size: 10.5px; line-height: 1.6; color: var(--sw-mid); }

/* 模拟面试工作台 */
.sw-iv { flex: 1; min-height: 0; display: flex; flex-direction: column; }
.sw-iv-head { flex: 0 0 auto; margin: 10px 16px 8px; padding: 10px 12px; background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 10px; display: grid; grid-template-columns: 1fr auto; gap: 8px 12px; align-items: center; }
.sw-iv-title { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.sw-iv-title b { font-size: 13px; }
.sw-iv-title small { font-size: 10.5px; color: var(--sw-mid); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sw-iv-score { font-size: 11px; color: var(--sw-mid); white-space: nowrap; }
.sw-iv-score b { font-size: 17px; color: var(--sw-brand); }
.sw-iv-track { grid-column: 1 / -1; height: 5px; border-radius: 5px; background: var(--sw-soft); overflow: hidden; }
.sw-iv-track i { display: block; height: 100%; background: #0f766e; transition: width .4s ease; }
.sw-iv-error { margin: 0 16px 6px; }
.sw-iv-scroll { flex: 1; min-height: 0; overflow-y: auto; padding: 6px 16px 20px; }
.sw-iv-start { max-width: 520px; margin: 34px auto; text-align: center; background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 12px; padding: 26px; }
.sw-iv-start-glyph { width: 46px; height: 46px; margin: 0 auto 12px; border-radius: 14px; background: var(--sw-brand); color: #fff; display: grid; place-items: center; font-size: 20px; }
.sw-iv-start h3 { margin: 0 0 8px; font-size: 15px; }
.sw-iv-start p { color: var(--sw-mid); font-size: 11.5px; line-height: 1.75; margin: 0 0 16px; }
.sw-iv-record { background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 10px; padding: 11px 13px; margin-bottom: 10px; }
.sw-iv-rec-head { display: flex; justify-content: space-between; align-items: center; font-size: 11px; color: var(--sw-mid); }
.sw-iv-rec-head b { font-size: 15px; }
.sw-iv-rec-head b.high { color: #0f766e; }
.sw-iv-rec-head b.mid { color: #a16207; }
.sw-iv-rec-head b.low { color: #b91c1c; }
.sw-iv-q { margin: 8px 0 6px; font-size: 12.5px; font-weight: 600; line-height: 1.6; }
.sw-iv-a { margin: 0 0 8px; padding: 8px 10px; background: var(--sw-sub); border-radius: 7px; font-size: 12px; line-height: 1.7; white-space: pre-wrap; }
.sw-iv-c, .sw-iv-b { margin: 4px 0; font-size: 11.5px; line-height: 1.65; }
.sw-iv-c b, .sw-iv-b b { color: var(--sw-brand); font-weight: 600; }
.sw-iv-b { color: var(--sw-mid); }
.sw-iv-tags { display: flex; flex-wrap: wrap; gap: 5px; margin-top: 8px; }
.sw-iv-tags span { font-size: 10px; border-radius: 999px; padding: 2px 8px; }
.sw-iv-tags .hit { background: #e1f5ee; color: #0f6e56; }
.sw-iv-tags .miss { background: #fef3e2; color: #a16207; }
.sw-iv-current { background: var(--sw-card); border: 1px solid var(--sw-brand); border-radius: 12px; padding: 15px; margin-top: 4px; }
.sw-iv-tag { display: inline-block; font-size: 10px; color: var(--sw-brand); background: #eef4ff; border-radius: 999px; padding: 3px 9px; }
.sw-iv-current h3 { margin: 10px 0 8px; font-size: 15px; line-height: 1.6; font-weight: 600; }
.sw-iv-why { margin: 0 0 10px; font-size: 10.5px; color: var(--sw-mid); }
.sw-iv-why summary { cursor: pointer; color: var(--sw-brand); }
.sw-iv-why p { margin: 6px 0 0; line-height: 1.6; }
.sw-iv-current textarea { width: 100%; box-sizing: border-box; resize: vertical; border: 1px solid var(--sw-line); border-radius: 9px; padding: 10px 11px; background: var(--sw-sub); color: var(--sw-ink); font: inherit; font-size: 12.5px; line-height: 1.7; outline: none; }
.sw-iv-current textarea:focus { border-color: var(--sw-brand); background: var(--sw-card); }
.sw-iv-actions { display: flex; align-items: center; gap: 10px; margin-top: 9px; }
.sw-iv-actions small { flex: 1; font-size: 10.5px; color: var(--sw-mid); }
.sw-iv-actions button { border: 0; background: var(--sw-brand); color: #fff; border-radius: 9px; padding: 9px 18px; font-size: 12px; cursor: pointer; }
.sw-iv-actions button:disabled { opacity: .45; cursor: not-allowed; }
.sw-iv-finish { text-align: center; background: #ecfdf5; border: 1px solid #9ad5c9; border-radius: 12px; padding: 20px; margin-top: 12px; }
.sw-iv-finish b { font-size: 14px; }
.sw-iv-finish p { margin: 7px 0 14px; font-size: 11.5px; color: var(--sw-mid); }

/* 对话 */
.sw-brief { margin: 12px 16px 0; padding: 10px 12px; background: var(--sw-card); border: 1px solid var(--sw-line); border-left: 3px solid var(--sw-brand); border-radius: 8px; }
.sw-brief.warn { border-left-color: #b45309; }
.sw-brief-tag { font-size: 10px; color: var(--sw-brand); font-weight: 600; }
.sw-brief.warn .sw-brief-tag { color: #b45309; }
.sw-brief p { margin: 5px 0 3px; line-height: 1.6; font-size: 11.5px; }
.sw-brief small { color: var(--sw-mid); font-size: 10px; }
.sw-brief summary { cursor: pointer; display: flex; align-items: center; gap: 8px; list-style: none; }
.sw-brief summary::-webkit-details-marker { display: none; }
.sw-brief summary::before { content: '▸'; font-size: 10px; color: var(--sw-mid); }
.sw-brief details[open] summary::before { content: '▾'; }
.sw-brief details[open] summary { margin-bottom: 5px; }
.sw-chat { flex: 1; min-height: 0; overflow-y: auto; padding: 16px 18px; max-width: 920px; margin: 0 auto; width: 100%; }
.sw-chat-empty { max-width: 500px; margin: 24px auto; text-align: center; color: var(--sw-mid); }
.sw-chat-empty b { color: var(--sw-ink); font-size: 14px; }
.sw-chat-empty p { line-height: 1.7; font-size: 12px; }
.sw-suggest { display: flex; flex-wrap: wrap; gap: 7px; justify-content: center; margin-top: 14px; }
.sw-suggest button { border: 1px solid var(--sw-line); background: var(--sw-card); color: var(--sw-ink); border-radius: 999px; padding: 6px 12px; font-size: 11.5px; cursor: pointer; }
.sw-suggest button:hover { border-color: var(--sw-brand); color: var(--sw-brand); }
.sw-msg { display: flex; gap: 9px; margin-bottom: 16px; }
.sw-msg.from-user { flex-direction: row-reverse; }
.sw-avatar { width: 28px; height: 28px; flex: 0 0 28px; border-radius: 8px; display: grid; place-items: center; font-size: 11px; font-weight: 600; background: #e8ecf7; color: #1f4e9c; }
.av-user { background: #e1f5ee; color: #0f6e56; }
.sw-bubble { max-width: min(680px, 82%); background: var(--sw-card); border: 1px solid var(--sw-line); border-radius: 10px; padding: 9px 12px; }
.from-user .sw-bubble { background: #eef4ff; border-color: #cbdcf7; }
.sw-msg-name { font-size: 10.5px; color: var(--sw-mid); margin-bottom: 4px; }
.sw-md { line-height: 1.7; font-size: 12.5px; word-break: break-word; }
.sw-md p { margin: 3px 0; }
.sw-md h4 { margin: 8px 0 4px; font-size: 13px; font-weight: 600; }
.sw-md li { margin: 2px 0 2px 16px; }
.sw-md blockquote { margin: 6px 0; padding-left: 9px; border-left: 2px solid var(--sw-line); color: var(--sw-mid); }
.sw-md a { color: var(--sw-brand); text-decoration: underline; word-break: break-all; }
/* 来源引用徽章（renderMd 后处理产出）：上标可点击链接，形制与右栏事件流 .md-cite 同款 */
.sw-md .md-cite { color: var(--sw-brand); font-size: 9.5px; font-weight: 700; vertical-align: super; line-height: 1; margin: 0 1px; text-decoration: none; }
.sw-md-hint { color: var(--sw-mid); }
.sw-caret { display: inline-block; width: 6px; height: 12px; background: var(--sw-brand); vertical-align: middle; animation: swblink 1s steps(2) infinite; }
@keyframes swblink { 50% { opacity: 0; } }
.sw-typing { font-size: 11.5px; color: var(--sw-mid); text-align: center; padding: 8px; }
.sw-input-wrap { flex: 0 0 auto; padding: 10px 16px 12px; border-top: 1px solid var(--sw-line); background: var(--sw-sub); }

.sw-input { display: flex; gap: 8px; align-items: flex-end; }
.sw-input textarea { flex: 1; resize: none; border: 1px solid var(--sw-line); border-radius: 9px; padding: 9px 11px; background: var(--sw-card); color: var(--sw-ink); font: inherit; font-size: 12.5px; outline: none; }
.sw-input textarea:focus { border-color: var(--sw-brand); }
.sw-input button { border: 0; background: var(--sw-brand); color: #fff; border-radius: 9px; padding: 0 18px; height: 38px; cursor: pointer; font-size: 12px; }
.sw-input button:disabled { opacity: .45; cursor: not-allowed; }
.sw-disclaim { display: block; margin-top: 7px; font-size: 10px; color: var(--sw-mid); line-height: 1.5; }
.sw-error { margin: 0 0 7px; color: #b91c1c; font-size: 11.5px; }

/* 右栏 */
.sw-right {
  border-left: 1px solid var(--sw-line);
  background: linear-gradient(180deg, var(--sw-card) 0%, var(--sw-sub) 100%);
  min-height: 0; display: flex; flex-direction: column;
}
.sw-tabs { flex: 0 0 46px; display: flex; align-items: center; gap: 3px; border-bottom: 1px solid var(--sw-line); padding: 0 8px; }
.sw-tabs button:not(.sw-close) {
  border: 1px solid transparent; background: transparent; color: var(--sw-mid);
  font-size: 11px; padding: 6px 9px; cursor: pointer; border-radius: 8px;
  transition: color .25s var(--fx-ease, ease), background .25s var(--fx-ease, ease), box-shadow .25s var(--fx-ease, ease);
}
.sw-tabs button:not(.sw-close).on {
  color: var(--sw-brand); background: var(--sw-card); border-color: var(--sw-line);
  font-weight: 600; box-shadow: 0 1px 5px rgba(15, 23, 42, .07);
}
.sw-tabs button i { font-style: normal; margin-left: 4px; font-size: 10px; background: var(--sw-sub); border-radius: 999px; padding: 1px 5px; }
.sw-close { display: none; margin-left: auto; font-size: 18px !important; padding: 6px 10px !important; background: none; border: 0; color: var(--sw-mid); cursor: pointer; }
.sw-panel { flex: 1; min-height: 0; overflow-y: auto; padding: 12px; }
.sw-chain { padding: 0; }
.sw-ev { border-left: 2px solid var(--sw-soft); padding: 0 0 12px 10px; margin-left: 4px; }
.sw-ev.ev-tool { border-left-color: #378add; }
.sw-ev.ev-handoff { border-left-color: #7f77dd; }
.sw-ev.ev-delegate { border-left-color: #534ab7; }
.sw-ev.ev-opinion { border-left-color: #0f766e; }
.sw-ev.ev-merge { border-left-color: #185fa5; }
.sw-ev.ev-debate { border-left-color: #ba7517; }
.sw-ev.ev-report { border-left-color: #0f766e; }
.sw-ev.ev-error { border-left-color: #e24b4a; }
.sw-ev-head { display: flex; align-items: center; gap: 5px; flex-wrap: wrap; font-size: 10.5px; }
.sw-ev-head b { font-weight: 600; color: var(--sw-ink); }
.sw-ev-head i { font-style: normal; color: #7f77dd; }
.sw-ev-head time { margin-left: auto; color: var(--sw-mid); font-size: 10px; }
.sw-ev-tag { font-size: 9.5px; padding: 1px 5px; border-radius: 4px; background: var(--sw-sub); color: var(--sw-mid); }
.sw-ev p { margin: 4px 0 0; font-size: 11.5px; line-height: 1.6; color: var(--sw-ink); word-break: break-word; }
.sw-links { display: flex; flex-direction: column; gap: 3px; margin-top: 5px; }
.sw-links a { font-size: 10.5px; color: var(--sw-brand); text-decoration: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sw-links a:hover { text-decoration: underline; }
.sw-warn { font-size: 11px; color: #a16207; background: #fefce8; border: 1px solid #e8d19a; border-radius: 7px; padding: 8px; }
.sw-finding { background: var(--sw-sub); border: 1px solid var(--sw-line); border-radius: 8px; padding: 9px; margin-bottom: 8px; }
.sw-find-tag { font-size: 9.5px; padding: 2px 6px; border-radius: 4px; background: #e6f1fb; color: #185fa5; }
.sw-find-tag.platform { background: #e1f5ee; color: #0f6e56; }
.sw-finding p { margin: 6px 0 0; font-size: 11.5px; line-height: 1.65; }
.sw-sources { margin-top: 14px; }
.sw-sources h4 { font-size: 11px; margin: 0 0 7px; color: var(--sw-mid); }
.sw-sources a { display: flex; flex-direction: column; gap: 2px; padding: 7px 0; border-bottom: 1px dashed var(--sw-soft); text-decoration: none; color: var(--sw-ink); }
.sw-sources a b { font-size: 11.5px; font-weight: 500; }
.sw-sources a small { font-size: 10px; color: var(--sw-mid); }
.sw-score { display: flex; align-items: center; gap: 12px; padding: 12px; border-radius: 10px; background: var(--sw-sub); border: 1px solid var(--sw-line); margin-bottom: 14px; }
.sw-score-ring { width: 46px; height: 46px; flex: 0 0 46px; transform: rotate(-90deg); }
.sw-score-ring circle { fill: none; stroke-width: 3; }
.sw-score-ring .ring-bg { stroke: var(--sw-soft); }
.sw-score-ring .ring-fg { stroke: var(--sw-brand); stroke-linecap: round; }
.sw-score-num { font-size: 30px; font-weight: 600; color: var(--sw-brand); line-height: 1; white-space: nowrap; }
.sw-score-num small { font-size: 12px; color: var(--sw-mid); font-weight: 400; }
.sw-score-txt { display: flex; flex-direction: column; gap: 3px; }
.sw-score-txt b { font-size: 12.5px; }
.sw-score-txt span { font-size: 10.5px; color: var(--sw-mid); }
.sw-rub { margin-bottom: 12px; }
.sw-rub-top { display: flex; justify-content: space-between; font-size: 11.5px; }
.sw-rub-top b { font-weight: 600; }
.sw-rub-top span { color: var(--sw-brand); }
.sw-rub > i { display: block; height: 5px; border-radius: 5px; background: var(--sw-soft); margin: 5px 0; overflow: hidden; }
.sw-rub > i em { display: block; height: 100%; background: var(--sw-brand); font-style: normal; }
.sw-rub small { display: block; font-size: 10px; color: var(--sw-mid); line-height: 1.55; }
.sw-rep-grp { margin: 12px 0; }
.sw-rep-grp h4 { font-size: 11.5px; margin: 0 0 6px; }
.sw-rep-grp p { margin: 3px 0; font-size: 11.5px; line-height: 1.6; }
.sw-rep-more { margin-top: 14px; border-top: 1px solid var(--sw-line); padding-top: 10px; }
.sw-rep-more summary { cursor: pointer; font-size: 11.5px; color: var(--sw-brand); }
.sw-rep-more pre { white-space: pre-wrap; font: inherit; font-size: 11px; line-height: 1.6; background: var(--sw-sub); padding: 9px; border-radius: 7px; }
.sw-evi { font-size: 10.5px; color: var(--sw-mid); padding: 4px 0; border-bottom: 1px dashed var(--sw-soft); }
.sw-evi span { display: inline-block; min-width: 52px; color: var(--sw-brand); }
.sw-disclaimer { margin-top: 14px; font-size: 10.5px; line-height: 1.65; color: #a16207; background: #fefce8; border: 1px solid #e8d19a; border-radius: 7px; padding: 9px; }
.sw-rep-transcript { margin: 12px 0; }
.sw-rep-transcript h4 { font-size: 11.5px; margin: 0 0 7px; }
.sw-rep-q { border: 1px solid var(--sw-line); border-radius: 8px; padding: 7px 9px; margin-bottom: 6px; background: var(--sw-sub); }
.sw-rep-q summary { cursor: pointer; font-size: 11px; display: flex; justify-content: space-between; gap: 6px; }
.sw-rep-q summary b.high { color: #0f766e; }
.sw-rep-q summary b.mid { color: #a16207; }
.sw-rep-q summary b.low { color: #b91c1c; }
.sw-rep-q p { margin: 7px 0 0; font-size: 10.5px; line-height: 1.65; color: var(--sw-mid); white-space: pre-wrap; }
.sw-rep-q p b { color: var(--sw-ink); }

/* cosmos：深空背景 + 半透明白全息屏，屏内仍保持浅色卡片。
   body 自带 8px 内边距，若不减掉 16px，100vw/100vh 会把右与下各顶出 8px 横向滚动条。 */
:global(body[data-theme='cosmos']) .sw-page {
  width: calc(100vw - 16px); max-width: calc(100vw - 16px);
  height: calc(100vh - 16px);
  border-radius: 8px; overflow: hidden;
  background: rgba(255, 255, 255, .1) !important;
}
:global(body[data-theme='cosmos']) .sw-body {
  margin: 0 8px 8px; border-radius: 8px; overflow: hidden;
  background: rgba(255, 255, 255, .9);
}

@media (max-width: 1180px) {
  .sw-body { grid-template-columns: 210px minmax(0, 1fr); }
  .sw-right {
    position: fixed; right: 0; top: 56px; bottom: 0; width: min(360px, 92vw);
    z-index: 40; box-shadow: -8px 0 28px rgba(0, 0, 0, .16);
    transform: translateX(102%); transition: transform .25s ease;
  }
  .sw-right.open { transform: none; }
  .sw-chain-toggle, .sw-close { display: block; }
}
@media (max-width: 760px) {
  .sw-body { grid-template-columns: minmax(0, 1fr); }
  .sw-left { display: none; }
  .sw-course, .sw-offline { display: none; }
  .sw-mode-grid { grid-template-columns: 1fr; }
  .sw-setup { padding: 14px; }
  .sw-setup-card { padding: 16px; }
  .sw-setup-foot { flex-direction: column; align-items: stretch; }
}
</style>
