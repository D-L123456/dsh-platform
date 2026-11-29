<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { RogueItem } from '@/api/rogue'

const props = defineProps<{
  question: RogueItem
  judging?: boolean
}>()
const emit = defineEmits<{ (e: 'submit', answer: any): void }>()

const picked = ref<number | null>(null)
const multi = ref<number[]>([])
const judgeValue = ref<boolean | null>(null)

watch(() => props.question?.id, () => {
  picked.value = null
  multi.value = []
  judgeValue.value = null
})

const stem = computed(() => String(props.question?.payload?.stem ?? ''))
const options = computed<string[]>(() => (props.question?.payload?.options ?? []).map(String))
const canSubmit = computed(() => {
  if (props.judging) return false
  if (props.question.type === 'judge') return judgeValue.value !== null
  if (props.question.type === 'multi_choice') return multi.value.length > 0
  return picked.value !== null
})

function toggleMulti(i: number) {
  const idx = multi.value.indexOf(i)
  if (idx >= 0) multi.value.splice(idx, 1)
  else multi.value.push(i)
}

function submit() {
  if (!canSubmit.value) return
  const answer = props.question.type === 'judge'
    ? judgeValue.value
    : props.question.type === 'multi_choice'
      ? [...multi.value].sort((a, b) => a - b)
      : picked.value
  emit('submit', answer)
}
</script>

<template>
  <div class="rq">
    <div class="rq-head">
      <span class="rq-tag">{{ question.type === 'judge' ? '判断题' : question.type === 'multi_choice' ? '多选题' : '单选题' }}</span>
      <span class="rq-hint">答对才能让技能完全生效</span>
    </div>
    <p class="rq-stem">{{ stem }}</p>

    <div v-if="question.type === 'judge'" class="rq-opts rq-judge">
      <button type="button" class="rq-opt" :class="{ on: judgeValue === true }" :disabled="judging" @click="judgeValue = true">
        正确
      </button>
      <button type="button" class="rq-opt" :class="{ on: judgeValue === false }" :disabled="judging" @click="judgeValue = false">
        错误
      </button>
    </div>

    <div v-else class="rq-opts">
      <button
        v-for="(o, i) in options"
        :key="i"
        type="button"
        class="rq-opt"
        :class="{ on: question.type === 'multi_choice' ? multi.includes(i) : picked === i }"
        :disabled="judging"
        @click="question.type === 'multi_choice' ? toggleMulti(i) : (picked = i)"
      >
        <span class="rq-opt-idx">{{ String.fromCharCode(65 + i) }}</span>
        <span>{{ o }}</span>
      </button>
    </div>

    <button type="button" class="rq-submit" :disabled="!canSubmit" @click="submit">
      {{ judging ? '判分中…' : '出招' }}
    </button>
  </div>
</template>
