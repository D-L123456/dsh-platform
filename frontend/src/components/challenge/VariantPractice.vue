<template>
  <div class="vp-mask" @click.self="close">
    <section class="vp-card" role="dialog" aria-label="同类再练">
      <header class="vp-head">
        <div>
          <h3 class="vp-title">同类再练</h3>
          <p class="vp-sub">
            {{ kind === 'variant' ? '换个情境，考点没变' : '同一考点，换一道题' }}
            <span class="vp-note">练习不计入成绩与排名</span>
          </p>
        </div>
        <button class="vp-x" type="button" title="关闭" @click="close">✕</button>
      </header>

      <div v-if="loading" class="vp-state">正在取一道同类题…</div>
      <div v-else-if="error" class="vp-state vp-err">
        {{ error }}
      </div>

      <template v-else-if="item">
        <div class="vp-body">
          <component
            :is="renderer"
            :key="item.id + '-' + round"
            v-model="answer"
            :item="item"
            :disabled="submitting"
            :verdict="verdict"
          />
        </div>

        <div class="vp-actions">
          <button class="vp-primary" type="button" :disabled="!canSubmit" @click="submit">
            {{ submitting ? '判分中…' : '提交' }}
          </button>
          <button
            :class="verdict?.correct ? 'vp-primary' : 'vp-ghost'"
            type="button" :disabled="submitting" @click="next"
          >
            {{ verdict?.correct ? '再练一道 →' : '换一道' }}
          </button>
        </div>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
/**
 * 同类再练弹窗：学生某道题做错后，取一道同考点的变式题当场再练一遍。
 *
 * 判分走 /practice/eval（只判分不入账），所以反复练不会影响总分和排名。
 * 题目渲染复用 question-types 注册表，和闯关页是同一套组件。
 */
import { computed, onMounted, ref } from 'vue'
import { getRenderer } from '@/question-types'
import { isAnswerEmpty } from '@/question-types/shared'
import { evalPractice, pickPractice, type PracticeItem } from '@/api/practice'

const props = defineProps<{
  courseId: string
  taskId: string
  stage: number
  /** 学生刚做错的那道题 */
  itemId: string
}>()
const emit = defineEmits<{ close: [] }>()

const loading = ref(true)
const submitting = ref(false)
const error = ref('')
const item = ref<PracticeItem | null>(null)
const kind = ref<'variant' | 'sibling'>('variant')
const answer = ref<any>(null)
const verdict = ref<any>(null)
const round = ref(0)

const renderer = computed(() => (item.value ? getRenderer(item.value.type) : null))
const canSubmit = computed(
  () => !!item.value && !submitting.value && !isAnswerEmpty(answer.value)
)

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  verdict.value = null
  answer.value = null
  try {
    const res = await pickPractice(props.courseId, props.itemId)
    item.value = res.item
    kind.value = res.kind
    round.value += 1
  } catch (e: any) {
    item.value = null
    error.value =
      e?.response?.data?.detail ||
      '暂时取不到同类题。可以让老师在题目编辑里点「变式」生成一道，或稍后再试。'
  } finally {
    loading.value = false
  }
}

async function submit(): Promise<void> {
  if (!item.value || !canSubmit.value) return
  submitting.value = true
  try {
    const r = await evalPractice(props.courseId, {
      task_id: props.taskId,
      stage: props.stage,
      item_id: item.value.id,
      answer: answer.value,
    })
    verdict.value = {
      item_id: item.value.id,
      type: item.value.type,
      correct: r.correct,
      score: r.score,
      feedback: r.feedback,
      breakdown: r.breakdown,
      detail: r.detail,
    }
  } catch (e: any) {
    error.value = e?.response?.data?.detail || '判分失败，请稍后再试'
  } finally {
    submitting.value = false
  }
}

function next(): void {
  void load()
}

function close(): void {
  emit('close')
}

onMounted(load)
</script>

<style scoped>
.vp-mask {
  position: fixed; inset: 0; z-index: 3200;
  background: rgba(16, 24, 40, 0.42);
  display: grid; place-items: center;
  padding: 24px;
}
.vp-card {
  width: min(720px, 100%);
  max-height: 86vh;
  overflow: auto;
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-modal);
  padding: 18px 20px 16px;
}
.vp-head { display: flex; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
.vp-title { margin: 0; font-size: 15px; font-weight: 700; color: var(--ink-900); }
.vp-sub { margin: 4px 0 0; font-size: 12px; color: var(--ink-500); }
.vp-note {
  margin-left: 8px; padding: 1px 7px; border-radius: var(--r-pill);
  background: var(--brand-soft); color: var(--brand-deep); font-size: 11px;
}
.vp-x {
  margin-left: auto; width: 26px; height: 26px; flex: 0 0 26px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  background: var(--paper-50); color: var(--ink-500);
  cursor: pointer; line-height: 1; font-size: 13px;
}
.vp-x:hover { border-color: var(--brand); color: var(--brand); }

.vp-state { padding: 26px 0; text-align: center; font-size: 13px; color: var(--ink-500); }
.vp-err { color: var(--danger); }

.vp-body { padding: 4px 0 2px; }

.vp-actions { display: flex; gap: 10px; margin-top: 14px; }
.vp-primary,
.vp-ghost {
  padding: 8px 18px; border-radius: var(--r-sm); cursor: pointer;
  font-family: inherit; font-size: 13px; font-weight: 600;
}
.vp-primary { background: var(--brand); border: 1px solid var(--brand); color: #fff; }
.vp-primary:hover:not(:disabled) { background: var(--brand-deep); border-color: var(--brand-deep); }
.vp-primary:disabled { opacity: 0.5; cursor: not-allowed; }
.vp-ghost {
  background: var(--paper-50); border: 1px solid var(--paper-400); color: var(--ink-700);
}
.vp-ghost:hover:not(:disabled) { border-color: var(--brand); color: var(--brand); }
</style>
