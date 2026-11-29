<template>
  <div class="penta-wrap">
    <div v-if="!selected" class="mindmap">

      <div class="ring" />
      <div class="center">
        <div class="zh">课</div>
        <div class="en"><span class="hl">C</span>lass</div>
      </div>
      <div class="label label-tl">课岗融汇</div>
      <div class="label label-tr">课证融通</div>
      <div class="label label-bl">课研融合</div>
      <div class="label label-br">课赛融促</div>
      <div class="line line-tl" />
      <div class="line line-tr" />
      <div class="line line-bl" />
      <div class="line line-br" />

      <div
        v-for="cat in cardCats"
        :key="cat.key"
        class="card"
        :class="[cat.cls, cat.pos]"
        @click="selected = cat.key"
      >
        <div class="bar" />
        <div class="head">
          <div class="glyph">{{ cat.glyph }}</div>
          <div class="head-text">

            <div class="en" v-html="cat.en" />
          </div>
        </div>
        <div class="body">
          <ul>
            <li v-for="item in getItemsByCategory(cat.key, scores)" :key="item.id">
              <div class="item-row">
                <span class="item-title">{{ item.title }}</span>
                <span class="item-score" :class="scoreClass(item.matchScore)">{{ item.matchScore }}%</span>
              </div>
              <div class="item-bar">
                <div class="item-bar-fill" :class="scoreClass(item.matchScore)" :style="{ width: item.matchScore + '%' }" />
              </div>
            </li>
          </ul>
        </div>
      </div>
    </div>

    <div v-else class="module-detail">
      <div class="md-topbar">
        <button class="back-btn" @click="selected = null">← 返回</button>
      </div>
      <button class="recmd-btn" @click="openRecommend">智能推荐</button>
      <div class="md-header" :class="selectedCls">
        <div class="glyph">{{ selectedInfo.glyph }}</div>
        <div class="md-titles">

          <div class="md-sub" v-html="selectedInfo.en" />
        </div>
        <div class="md-count">{{ selectedItems.length }} 项</div>
      </div>
      <div class="md-body">
        <div v-for="item in selectedItems" :key="item.id" class="md-item" :class="{ done: item.unlocked }">
          <span class="md-status">{{ item.unlocked ? '✓' : '○' }}</span>
          <div class="md-info">
            <span class="md-title">{{ item.title }}</span>
            <span class="md-desc">{{ item.desc }}</span>
            <div class="md-match">
              <span class="md-match-label">匹配度</span>
              <span class="md-match-score" :class="scoreClass(item.matchScore)">{{ item.matchScore }}%</span>
              <div class="md-match-bar">
                <div class="md-match-fill" :class="scoreClass(item.matchScore)" :style="{ width: item.matchScore + '%' }" />
              </div>
            </div>
            <div class="md-details">
              <div v-for="d in item.matchDetail" :key="d.dim" class="md-detail-row">
                <span class="md-detail-name">{{ dimName(d.dim) }}</span>
                <span class="md-detail-values">{{ d.actual }} / {{ d.required }}</span>
                <div class="md-detail-bar">
                  <div class="md-detail-fill" :class="scoreClass(d.percent)" :style="{ width: d.percent + '%' }" />
                </div>
                <span class="md-detail-pct" :class="scoreClass(d.percent)">{{ d.percent }}%</span>
              </div>
            </div>
          </div>
          <span class="md-meta">{{ item.meta }}</span>
        </div>
      </div>

      </div>
  </div>
  <Teleport to="body">
    <div v-if="showRecommendModal" class="egg-overlay" @click.self="closeRecommend">
      <div class="egg-modal">
        <div class="egg-modal-header">
          <div class="egg-modal-title">
            <span>{{ recommendTitle }} · 智能推荐</span>
          </div>
          <button class="egg-close-btn" :disabled="recommendLocked" @click="closeRecommend">✕</button>
        </div>
        <div class="egg-modal-body">
          <div v-if="recommendLoading" class="egg-loading">
            <div class="egg-spinner" />
            <span>AI 正在根据您的学习数据生成个性化推荐...</span>
            <span class="egg-loading-sub">大模型首次冷启动用时较长，请耐心等待 ✨</span>
          </div>
          <div v-else-if="recommendContent" class="egg-content" v-html="recommendContent" />
          <div v-else class="egg-loading">
            <div class="egg-spinner" />
            <span>AI 正在结合您的学习数据思考...</span>
            <span class="egg-loading-sub">大模型首次冷启动用时较长，请耐心等待 ✨</span>
          </div>
        </div>
        <div class="egg-modal-footer">
          <span class="egg-hint">💡 基于你的学习数据，由 AI 个性化生成</span>
          <button class="egg-refresh-btn" @click="fetchRecommend(selected || 'course', true)" :disabled="recommendLoading">
            {{ recommendLoading ? '生成中...' : (recommendContent ? '换一批推荐' : '获取推荐') }}
          </button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, watch } from 'vue'
import { useUserStore } from '@/stores/user'
import { getProgress } from '@/api/course'
import { renderMarkdown } from '@/utils/markdown'
import { useSubjectPack } from '@/composables/useSubjectPack'

type Category = 'course' | 'competition' | 'certificate' | 'research' | 'position'
interface MatchDetail { dim: string; actual: number; required: number; percent: number }

const userStore = useUserStore()
const { manifest, currentCourseId } = useSubjectPack()
// 能力分由后端按任务权重算好（/submit/{course}/progress），前端不再自己拼
const abilityScores = ref<Record<string, number>>({})

async function loadData() {
  abilityScores.value = {}
  if (!userStore.isLoggedIn) return
  try {
    const p = await getProgress(currentCourseId.value)
    const m: Record<string, number> = {}
    for (const a of p?.abilities ?? []) m[String(a.id)] = Number(a.score) || 0
    abilityScores.value = m
  } catch {
    abilityScores.value = {}
  }
}

loadData()
watch([() => userStore.isLoggedIn, () => currentCourseId.value], () => loadData())

const scores = computed(() => {
  const result: Record<string, number> = {}
  for (const dim of manifest.value?.ability_dims || []) {
    const v = abilityScores.value[String(dim.id)]
    result[String(dim.id)] = Math.max(0, Math.min(100, Math.round(Number(v) || 0)))
  }
  return result
})

function computeMatchScore(item: any, sc: Record<string, number>): number {
  const reqs = Object.entries(item.requirements || {}).filter(([, v]) => v != null) as [string, number][]
  if (reqs.length === 0) return 0
  let totalWeight = 0, achieved = 0
  for (const [dim, threshold] of reqs) {
    const w = item.weights?.[dim] ?? 1
    totalWeight += threshold * w
    achieved += Math.min(sc[dim] || 0, threshold) * w
  }
  return totalWeight <= 0 ? 0 : Math.round((achieved / totalWeight) * 100)
}

function computeMatchDetail(item: any, sc: Record<string, number>): MatchDetail[] {
  const reqs = Object.entries(item.requirements || {}).filter(([, v]) => v != null) as [string, number][]
  return reqs.map(([dim, threshold]) => {
    const w = item.weights?.[dim] ?? 1
    const actual = sc[dim] || 0
    const percent = threshold > 0 ? Math.round((Math.min(actual, threshold) / threshold) * 100) : 0
    return { dim, actual, required: threshold, percent }
  })
}

function isOutcomeUnlocked(item: any, sc: Record<string, number>): boolean {
  return Object.entries(item.requirements || {}).every(([dim, threshold]) => threshold != null && (sc[dim] || 0) >= threshold)
}

function getItemsByCategory(category: string, sc: Record<string, number>) {
  const outcomes = manifest.value?.outcomes || []
  return outcomes
    .filter((o: any) => o.category === category)
    .map((o: any) => ({
      ...o,
      matchScore: computeMatchScore(o, sc),
      matchDetail: computeMatchDetail(o, sc),
      unlocked: isOutcomeUnlocked(o, sc),
    }))
    .sort((a: any, b: any) => b.matchScore - a.matchScore)
}

const selected = ref<Category | null>(null)
const showRecommendModal = ref(false)
const recommendLoading = ref(false)
const recommendContent = ref('')
const recommendRaw = ref('')
const recommendTitle = ref('智能推荐')
const recommendStarted = ref(false)

const cardCats = [
  { key: 'position' as Category, glyph: '岗', zh: '岗', en: '<span class="hl">C</span>AREER', cls: 'card-career', pos: 'pos-tl' },
  { key: 'certificate' as Category, glyph: '证', zh: '证', en: '<span class="hl">C</span>ERTIFICATION', cls: 'card-cert', pos: 'pos-tr' },
  { key: 'research' as Category, glyph: '研', zh: '研', en: 'RESEAR<span class="hl">C</span>H', cls: 'card-research', pos: 'pos-bl' },
  { key: 'competition' as Category, glyph: '赛', zh: '赛', en: '<span class="hl">C</span>ONTEST', cls: 'card-contest', pos: 'pos-br' },
]

const selectedInfo = computed(() => {
  const cat = cardCats.find(c => c.key === selected.value)
  return cat || cardCats[0]
})
const selectedCls = computed(() => selectedInfo.value.cls)
const selectedItems = computed(() => selected.value ? getItemsByCategory(selected.value, scores.value) : [])

const eggTitleMap: Record<string, string> = {
  course: '课程推荐',
  competition: '竞赛推荐',
  certificate: '认证推荐',
  research: '研究方向',
  position: '就业推荐',
}

const recommendLocked = computed(() => recommendLoading.value && !recommendStarted.value)

function scoreClass(percent: number): string {
  if (percent >= 80) return 'score-high'
  if (percent >= 60) return 'score-mid'
  return 'score-low'
}

function dimName(dim: string): string {
  const dims = manifest.value?.ability_dims || []
  const found = dims.find((d: any) => String(d.id) === dim)
  return found?.name || dim
}

async function openRecommend() {
  if (!userStore.id) { alert('请先登录'); return }
  const category = selected.value || 'course'
  recommendTitle.value = eggTitleMap[category] || '智能推荐'
  showRecommendModal.value = true
  recommendContent.value = ''
  recommendRaw.value = ''
  recommendStarted.value = false
  await fetchRecommend(category)
}

function closeRecommend() {
  if (recommendLocked.value) return
  showRecommendModal.value = false
}

async function fetchRecommend(category: string, refresh = false) {
  if (!userStore.id || !currentCourseId.value) return
  recommendLoading.value = true
  // 「换一批」要重开一份，不能把上一批内容拼在前面
  recommendRaw.value = ''
  recommendContent.value = ''
  recommendStarted.value = false
  try {
    const token = localStorage.getItem('token')
    const res = await fetch(`/api/v1/recommend/${encodeURIComponent(currentCourseId.value)}`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ category, refresh }),
    })
    if (!res.body) throw new Error('No body')
    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buf = ''
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buf += decoder.decode(value, { stream: true })
      const lines = buf.split('\n')
      buf = lines.pop() || ''
      for (const line of lines) {
        if (!line.startsWith('data:')) continue
        const dataStr = line.slice(5).trim()
        if (dataStr === '[DONE]') break
        try {
          const data = JSON.parse(dataStr)
          if (data.content) {
            if (!recommendStarted.value) recommendStarted.value = true
            recommendRaw.value += data.content
            recommendContent.value = renderMarkdown(recommendRaw.value)
          }
        } catch {}
      }
    }
  } catch (e) {
    recommendRaw.value = ''
    recommendContent.value = '<p style="color:#EF4444;">推荐生成失败，请稍后再试</p>'
  } finally {
    recommendLoading.value = false
  }
}
</script>

<style scoped>
.penta-wrap { height: 100%; display: flex; flex-direction: column; }

.mindmap {
  flex: 1;
  position: relative;
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  grid-template-rows: 1fr auto 1fr;
  gap: 4px;
  padding: 4px;
  min-height: 0;
}
.recmd-btn {
  position: absolute;
  top: 8px;
  right: 10px;
  z-index: 20;
  padding: 5px 12px;
  background: linear-gradient(135deg, #0891b2, #06b6d4);
  border: none;
  border-radius: 6px;
  color: #fff;
  font-size: 11px;
  font-weight: 600;
  cursor: pointer;
  letter-spacing: 1px;
  box-shadow: 0 2px 8px rgba(17, 24, 39, 0.25);
}
.recmd-btn:hover {
  box-shadow: 0 4px 12px rgba(17, 24, 39, 0.4);
  transform: translateY(-1px);
}

.ring {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%);
  width: 140px;
  height: 140px;
  border-radius: 50%;
  border: 1px dashed rgba(13, 43, 92, 0.1);
  pointer-events: none;
  z-index: 1;
}

.center {
  grid-column: 2;
  grid-row: 2;
  align-self: center;
  justify-self: center;
  width: 68px;
  height: 68px;
  border-radius: 50%;
  background: radial-gradient(circle at 32% 28%, #3566B0 0%, #0D2B5C 72%);
  color: #fff;
  display: flex;
  flex-direction: column;
  justify-content: center;
  align-items: center;
  box-shadow: 0 8px 20px rgba(13, 43, 92, 0.4), 0 0 0 5px rgba(13, 43, 92, 0.05), inset 0 0 0 1px rgba(255, 255, 255, 0.12);
  z-index: 6;
  position: relative;
}
.center::before { content: ''; position: absolute; inset: 6px; border-radius: 50%; border: 1px solid rgba(255, 255, 255, 0.2); }
.center .zh { font-size: 12px; font-weight: 700; letter-spacing: 2px; }
.center .en { font-size: 11px; letter-spacing: 2px; opacity: 0.65; margin-top: 3px; text-transform: uppercase; }
.center .hl { color: #E53E3E; font-weight: 700; font-size: 13px; }

.label {
  grid-column: 2;
  grid-row: 2;
  padding: 2px 7px;
  border-radius: 999px;
  background: #fff;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 1px;
  box-shadow: 0 2px 6px rgba(13, 43, 92, 0.12);
  z-index: 10;
  white-space: nowrap;
  position: relative;
  align-self: center;
  justify-self: center;
}
.label-tl { color: #3B8FE0; border: 1px solid rgba(59, 143, 224, 0.4); transform: translate(-42px, -42px); }
.label-tr { color: #21B58C; border: 1px solid rgba(33, 181, 140, 0.4); transform: translate(42px, -42px); }
.label-bl { color: #7C5CE6; border: 1px solid rgba(124, 92, 230, 0.4); transform: translate(-42px, 42px); }
.label-br { color: #F0892E; border: 1px solid rgba(240, 137, 46, 0.4); transform: translate(42px, 42px); }

.line {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 22px;
  height: 2px;
  background: rgba(13, 43, 92, 0.15);
  z-index: 2;
  border-radius: 2px;
  transform-origin: 0 50%;
}
.line-tl { transform: rotate(225deg) translateX(34px); }
.line-tr { transform: rotate(-45deg) translateX(34px); }
.line-bl { transform: rotate(135deg) translateX(34px); }
.line-br { transform: rotate(45deg) translateX(34px); }

.card {
  background: #fff;
  border-radius: 10px;
  border: 1px solid #E4ECF7;
  box-shadow: 0 3px 10px rgba(13, 43, 92, 0.06);
  cursor: pointer;
  overflow: hidden;
  transition: box-shadow 0.25s ease, border-color 0.25s ease;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.card:hover { box-shadow: 0 6px 16px rgba(13, 43, 92, 0.1); border-color: var(--c); }
.card .bar { height: 3px; width: 100%; background: linear-gradient(90deg, var(--c), var(--c-lt)); flex-shrink: 0; }
.card .head { display: flex; align-items: center; gap: 5px; padding: 5px 7px; flex-shrink: 0; }
.card .glyph {
  width: 24px; height: 24px; border-radius: 7px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-size: 13px; font-weight: 800; color: #fff;
  background: linear-gradient(135deg, var(--c), var(--c-lt));
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.1);
}
.card .zh { font-size: 12px; font-weight: 700; color: #162B4C; }
.card .head-text { display: flex; flex-direction: column; gap: 1px; min-width: 0; flex: 1; }
.card .en { font-size: 11px; color: #7A8AA8; letter-spacing: 1px; text-transform: uppercase; white-space: nowrap; overflow: hidden; }
.card .en :deep(.hl) { color: #E53E3E; font-weight: 700; font-size: 14px; }
.card .body { flex: 1; overflow: hidden; padding: 0 7px 5px; }
.card .body ul { list-style: none; margin-top: 2px; }
.card .body li {
  font-size: 11px; color: #3A4A6B; line-height: 1.4;
  padding: 3px 0 3px 7px; position: relative;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  display: flex; flex-direction: column; gap: 3px;
}
.card .body li::before { content: ''; position: absolute; left: 0; top: 6px; width: 3px; height: 3px; border-radius: 50%; background: var(--c); }
.card .item-row { display: flex; align-items: center; justify-content: space-between; gap: 6px; }
.card .item-title { overflow: hidden; text-overflow: ellipsis; }
.card .item-score { font-size: 11px; font-weight: 700; flex-shrink: 0; }
.card .item-bar { height: 3px; background: rgba(13, 43, 92, 0.08); border-radius: 999px; overflow: hidden; }
.card .item-bar-fill { height: 100%; border-radius: 999px; transition: width 0.3s; }

.md-match { display: flex; align-items: center; gap: 6px; margin-top: 6px; }
.md-match-label { font-size: 11px; color: #64748b; }
.md-match-score { font-size: 11px; font-weight: 700; }
.md-match-bar { flex: 1; height: 6px; background: rgba(13, 43, 92, 0.08); border-radius: 999px; overflow: hidden; }
.md-match-fill { height: 100%; border-radius: 999px; transition: width 0.3s; }

.md-details { display: flex; flex-direction: column; gap: 4px; margin-top: 8px; padding-top: 8px; border-top: 1px dashed rgba(13, 43, 92, 0.12); }
.md-detail-row { display: flex; align-items: center; gap: 6px; font-size: 11px; color: #475569; }
.md-detail-name { width: 64px; flex-shrink: 0; color: #64748b; }
.md-detail-values { width: 60px; flex-shrink: 0; font-variant-numeric: tabular-nums; }
.md-detail-bar { flex: 1; height: 4px; background: rgba(13, 43, 92, 0.08); border-radius: 999px; overflow: hidden; }
.md-detail-fill { height: 100%; border-radius: 999px; transition: width 0.3s; }
.md-detail-pct { width: 32px; text-align: right; font-weight: 700; flex-shrink: 0; }

.score-high { color: #374151; }
.score-mid { color: #6B7280; }
.score-low { color: #94a3b8; }
.item-bar-fill.score-high { background: #374151; }
.item-bar-fill.score-mid { background: #6B7280; }
.item-bar-fill.score-low { background: #94a3b8; }
.md-match-fill.score-high { background: #374151; }
.md-match-fill.score-mid { background: #6B7280; }
.md-match-fill.score-low { background: #94a3b8; }
.md-detail-fill.score-high { background: #374151; }
.md-detail-fill.score-mid { background: #6B7280; }
.md-detail-fill.score-low { background: #94a3b8; }

.card-career { --c: #3B8FE0; --c-lt: #6FB4F0; --c-bg: rgba(59, 143, 224, 0.12); }
.card-cert { --c: #21B58C; --c-lt: #4FD6B0; --c-bg: rgba(33, 181, 140, 0.12); }
.card-research { --c: #7C5CE6; --c-lt: #A18BF0; --c-bg: rgba(124, 92, 230, 0.12); }
.card-contest { --c: #F0892E; --c-lt: #F7B36B; --c-bg: rgba(240, 137, 46, 0.12); }

.pos-tl { grid-column: 1; grid-row: 1; }
.pos-tr { grid-column: 3; grid-row: 1; }
.pos-bl { grid-column: 1; grid-row: 3; }
.pos-br { grid-column: 3; grid-row: 3; }

.module-detail { flex: 1; display: flex; flex-direction: column; gap: 8px; overflow: auto; animation: fadeIn 0.3s; position: relative; }
.recmd-btn { position: absolute; top: 2px; right: 12px; z-index: 20; padding: 5px 14px; background: linear-gradient(135deg, #0891b2, #06b6d4); border: none; border-radius: 6px; color: #fff; font-size: 11px; font-weight: 600; cursor: pointer; letter-spacing: 1px; box-shadow: 0 2px 8px rgba(17, 24, 39, 0.25); }
.recmd-btn:hover { box-shadow: 0 4px 12px rgba(17, 24, 39, 0.4); transform: translateY(-1px); }
.back-btn { align-self: flex-start; padding: 4px 12px; background: rgba(13, 43, 92, 0.06); border: 1px solid rgba(13, 43, 92, 0.2); border-radius: 6px; color: #162B4C; font-size: 11px; cursor: pointer; transition: all 0.2s; }
.back-btn:hover { background: rgba(13, 43, 92, 0.12); }

.md-header { display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px; border: 1px solid var(--c, #E4ECF7); background: var(--c-bg, rgba(13,43,92,0.04)); }
.md-header .glyph {
  width: 36px; height: 36px; border-radius: 10px; flex-shrink: 0;
  display: flex; align-items: center; justify-content: center;
  font-size: 18px; font-weight: 800; color: #fff;
  background: linear-gradient(135deg, var(--c), var(--c-lt));
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.12);
}
.md-titles { flex: 1; }
.md-name { font-size: 16px; font-weight: 700; color: #162B4C; }
.md-sub { font-size: 11px; color: #7A8AA8; letter-spacing: 1px; text-transform: uppercase; margin-top: 2px; }
.md-sub :deep(.hl) { color: #F5A623; font-weight: 700; }
.md-count { font-size: 11px; color: #7A8AA8; font-weight: 600; }

.md-body { display: flex; flex-direction: column; gap: 5px; }
.md-item { display: flex; align-items: center; gap: 8px; padding: 7px 10px; background: #fff; border: 1px solid #E4ECF7; border-radius: 8px; transition: all 0.2s; }
.md-item.done { border-color: rgba(16, 185, 129, 0.3); background: rgba(16, 185, 129, 0.03); }
.md-status { font-size: 13px; font-weight: 700; flex-shrink: 0; color: #94a3b8; }
.md-item.done .md-status { color: #374151; }
.md-info { flex: 1; display: flex; flex-direction: column; gap: 1px; min-width: 0; }
.md-title { font-size: 12px; color: #162B4C; font-weight: 500; }
.md-desc { font-size: 11px; color: #64748b; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.md-meta { font-size: 11px; color: #7A8AA8; flex-shrink: 0; }

@keyframes fadeIn { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
</style>

<style>
.egg-overlay { position: fixed; inset: 0; z-index: 3000; background: rgba(15, 23, 42, 0.5); backdrop-filter: blur(4px); display: flex; align-items: center; justify-content: center; }
.egg-modal { width: 640px; max-width: 92vw; max-height: 80vh; background: #fff; border-radius: 20px; display: flex; flex-direction: column; box-shadow: 0 20px 60px rgba(0, 0, 0, 0.2); animation: eggModalIn 300ms ease-out; }
.egg-modal-header { display: flex; justify-content: space-between; align-items: center; padding: 20px 24px 16px; border-bottom: 1px solid #F1F5F9; }
.egg-modal-title { display: flex; align-items: center; gap: 10px; font-size: 18px; font-weight: 700; color: #0F172A; }
.egg-close-btn { width: 32px; height: 32px; border: none; border-radius: 8px; background: #F1F5F9; font-size: 14px; color: #64748B; cursor: pointer; display: flex; align-items: center; justify-content: center; transition: all 150ms; }
.egg-close-btn:hover:not(:disabled) { background: #E2E8F0; }
.egg-close-btn:disabled { opacity: 0.4; cursor: not-allowed; }
.egg-modal-body { flex: 1; overflow: auto; padding: 16px 24px; }
.egg-loading { display: flex; flex-direction: column; align-items: center; gap: 12px; color: #64748B; }
.egg-spinner { width: 32px; height: 32px; border: 3px solid #E2E8F0; border-top-color: #0891b2; border-radius: 50%; animation: eggSpin 800ms linear infinite; }
.egg-loading-sub { font-size: 12px; color: #94a3b8; }
.egg-content { color: #0f172a; line-height: 1.7; font-size: 14px; }
.egg-content h2 { font-size: 18px; margin: 16px 0 8px; color: #0f172a; }
.egg-content h3 { font-size: 16px; margin: 12px 0 6px; color: #1e293b; }
.egg-content ul, .egg-content ol { padding-left: 20px; margin: 8px 0; }
.egg-content li { margin: 4px 0; }
.egg-content p { margin: 8px 0; }
.egg-content strong { color: #0e7490; }
.egg-content a { color: #0891b2; text-decoration: none; }
.egg-content a:hover { text-decoration: underline; }
.egg-content code { background: #f1f5f9; padding: 2px 6px; border-radius: 4px; font-size: 12px; }
.egg-content blockquote { border-left: 4px solid #0891b2; padding-left: 12px; color: #475569; margin: 12px 0; }
.egg-modal-footer { display: flex; align-items: center; justify-content: space-between; padding: 12px 24px 16px; border-top: 1px solid #F1F5F9; }
.egg-hint { font-size: 12px; color: #94a3b8; }
.egg-refresh-btn { padding: 6px 16px; background: #0891b2; color: #fff; border: none; border-radius: 8px; font-size: 12px; cursor: pointer; transition: all 150ms; }
.egg-refresh-btn:hover:not(:disabled) { background: #0e7490; }
.egg-refresh-btn:disabled { opacity: 0.6; cursor: not-allowed; }
@keyframes eggSpin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
@keyframes eggModalIn { from { opacity: 0; transform: scale(0.92) translateY(20px); } to { opacity: 1; transform: scale(1) translateY(0); } }
</style>
