<template>
  <div class="stage-runner">

    <component
      v-if="renderer"
      :key="resetKey"
      :is="renderer"
      v-model="answer"
      :item="item"
      :disabled="disabled || redoLocked"
      :verdict="verdict"
    />

    <div v-else class="qt-missing">
      未注册的题型「{{ item.type }}」，请在后端 question_types 注册插件后于
      <code>src/question-types/registry.ts</code> 注册对应渲染器。
    </div>

    <div class="sr-actions">
      <button
        v-if="!redoLocked && (verdict || !isAnswerEmpty(answer))"
        type="button"
        class="qt-btn-ghost"
        :disabled="disabled"
        @click="reset"
      >
        重做
      </button>
      <span v-if="verdict" class="sr-score">
        本题得分 <FxNumber :value="Number(verdict.score)" /> / 100
      </span>
    </div>
    <!-- 答错且这道题有备选：不许原地重答（解析已经给了，改个答案再交就是穷举）。
         入口在阶段提示条的「换个情境重做」，那里会重新拉清单换成变式题。 -->
    <p v-if="redoLocked" class="sr-redo-lock">
      这道题已经记错：答案与解析都看过了，原地重答不算数。
      点下方「换题重做」会换成同考点、不同情境的另一道题。
    </p>
    <!-- 换题入口由父组件塞进来：按钮文案/是否可换取决于这道题有没有备选，
         这些只有页面层知道（清单里带了 has_variant）。 -->
    <slot name="after-verdict" />
  </div>
</template>

<script setup lang="ts">
/**
 * 阶段级提交下的受控作答组件：只负责渲染题型、收集与上报作答。
 * 提交/判分/锁定由父级（PackPlayView）统一编排——每阶段一个「提交本阶段」，
 * verdicts 由父级统一下发渲染，这里不再有内部 submit。
 */
import FxNumber from '@/components/common/FxNumber.vue'
import { computed, ref, watch } from 'vue'
// 从入口导入，确保全部内置渲染器完成注册
import { getRenderer } from '@/question-types'
import type { QuestionItem, Verdict } from '@/api/course'
import { isAnswerEmpty } from '@/question-types/shared'

const props = defineProps<{
  item: QuestionItem
  /** 禁用交互（本阶段已提交锁定 / 阶段被锁） */
  disabled?: boolean
  /** 断点续做的初始作答（父级已按「草稿优先、服务端兜底」合成） */
  savedAnswer?: any
  /** 父级阶段提交后统一下发的判题结果 */
  verdict?: Verdict | null
  /**
   * 这道题答错了、且服务端还有备选（变式）题：禁止原地重答。
   * 不锁的话学生看到解析后改个选项再交就过了，"换题防穷举"完全失效。
   */
  redoLocked?: boolean
}>()

const emit = defineEmits<{
  (e: 'answer-change', value: any): void
}>()

const renderer = computed(() => getRenderer(props.item?.type))

const answer = ref<any>(props.savedAnswer)
const resetKey = ref(0)

// 作答变化实时上报父级（含题型内部的深层修改）：父级据此写草稿与「已作答 X/Y」计数
watch(
  answer,
  (v) => emit('answer-change', toPlain(v)),
  { deep: true }
)

// 异步载入的历史作答：仅在当前尚未作答时回填，避免覆盖用户输入
watch(
  () => props.savedAnswer,
  (v) => {
    if (v !== undefined && v !== null && isAnswerEmpty(answer.value)) answer.value = v
  }
)

function toPlain(v: any): any {
  if (v === undefined || v === null) return v
  try {
    return JSON.parse(JSON.stringify(v))
  } catch {
    return v
  }
}

/** 清空本题作答并重挂载渲染器（Order/TableDesign 等会重新生成初始状态）；
 *  清空经 watch 上报父级，草稿与计数同步收敛。 */
function reset() {
  if (props.disabled) return
  answer.value = undefined
  resetKey.value += 1
}
</script>

<style scoped>
.stage-runner {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 16px;
  border: 1px solid var(--meta-border, rgba(16, 185, 129, 0.4));
  border-radius: 10px;
  background: var(--meta-panel, rgba(255, 255, 255, 0.9));
  backdrop-filter: blur(4px);
}

.sr-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.sr-score {
  font-size: 12px;
  color: var(--meta-text-dim, #6B7280);
}

.sr-redo-lock {
  margin: 0;
  padding: 8px 11px;
  font-size: 12.5px;
  line-height: 1.6;
  color: var(--brand-deep, #0b6b7a);
  background: var(--brand-soft, rgba(12, 133, 153, 0.1));
  border-left: 3px solid var(--brand, #0c8599);
  border-radius: 0 6px 6px 0;
}
</style>
