<script setup lang="ts">
/**
 * 题目表单（就地编辑用，也可复用给弹窗）。
 *
 * 直接修改传入的 item 对象（引用），由父组件决定何时保存。
 * 覆盖常用题型：单选 / 多选 / 判断 / 填空 / 排序 / 简答 / 表结构；
 * 其余题型给 JSON 兜底，避免前端每加一个题型就要改这里。
 */
import { computed } from 'vue'

const props = defineProps<{ item: any }>()

const type = computed(() => String(props.item?.type || ''))
const payload = computed<any>(() => props.item?.payload || {})

const LETTERS = 'ABCDEFGH'

function isMulti() {
  return type.value === 'multi_choice'
}

/** 点圆点：单选=替换答案；多选=切换 */
function pick(i: number) {
  const p = payload.value
  if (isMulti()) {
    const list: number[] = Array.isArray(p.answers) ? [...p.answers] : []
    const at = list.indexOf(i)
    if (at >= 0) list.splice(at, 1)
    else list.push(i)
    p.answers = list.sort((a, b) => a - b)
  } else {
    p.answer = i
  }
}

function isPicked(i: number) {
  const p = payload.value
  return isMulti() ? (p.answers || []).includes(i) : p.answer === i
}

function addOption() {
  payload.value.options = [...(payload.value.options || []), '']
}

function delOption(i: number) {
  const list = [...(payload.value.options || [])]
  list.splice(i, 1)
  payload.value.options = list
  // 删掉后修正答案下标，避免指向越界
  if (typeof payload.value.answer === 'number' && payload.value.answer >= list.length) {
    payload.value.answer = Math.max(0, list.length - 1)
  }
  if (Array.isArray(payload.value.answers)) {
    payload.value.answers = payload.value.answers.filter((x: number) => x < list.length)
  }
}

function blankText(b: any) {
  return (b?.accept || []).join(', ')
}

function setBlankText(b: any, v: string) {
  b.accept = v.split(',').map((x) => x.trim()).filter(Boolean)
}

const jsonText = computed({
  get: () => JSON.stringify(payload.value, null, 2),
  set: (v: string) => {
    try {
      props.item.payload = JSON.parse(v)
    } catch {
      /* 输入中途非法，忽略 */
    }
  },
})
</script>

<template>
  <div class="if-wrap">
    <label class="if-field">
      <span>题干</span>
      <textarea v-model="payload.stem" class="if-input" rows="3" placeholder="题目内容" />
    </label>

    <!-- 单选 / 多选 -->
    <div v-if="type === 'choice' || type === 'multi_choice'" class="if-field">
      <span>选项（点字母设为正确答案{{ isMulti() ? '，可多选' : '' }}）</span>
      <div v-for="(opt, i) in payload.options || []" :key="i" class="if-opt">
        <button
          class="if-mark"
          :class="{ on: isPicked(i) }"
          type="button"
          @click="pick(i)"
        >{{ LETTERS[i] || i + 1 }}</button>
        <input v-model="payload.options[i]" class="if-input" placeholder="选项内容" />
        <button class="if-del" type="button" title="删除该选项" @click="delOption(i)">✕</button>
      </div>
      <button class="if-add" type="button" @click="addOption">+ 选项</button>
    </div>

    <!-- 判断 -->
    <div v-else-if="type === 'judge'" class="if-field">
      <span>正确答案</span>
      <div class="if-row">
        <button class="if-chip" :class="{ on: payload.answer === true }" type="button" @click="payload.answer = true">正确</button>
        <button class="if-chip" :class="{ on: payload.answer === false }" type="button" @click="payload.answer = false">错误</button>
      </div>
    </div>

    <!-- 填空 -->
    <div v-else-if="type === 'fill_blank'" class="if-field">
      <span>每空可接受的答案（逗号分隔）</span>
      <div v-for="(b, i) in payload.blanks || []" :key="i" class="if-opt">
        <span class="if-mark on">{{ i + 1 }}</span>
        <input
          class="if-input"
          :value="blankText(b)"
          placeholder="例如：1,2 / {1,2}"
          @change="setBlankText(b, ($event.target as HTMLInputElement).value)"
        />
        <button class="if-del" type="button" @click="payload.blanks.splice(i, 1)">✕</button>
      </div>
      <button class="if-add" type="button" @click="payload.blanks.push({ accept: [''] })">+ 空</button>
    </div>

    <!-- 排序 -->
    <div v-else-if="type === 'order'" class="if-field">
      <span>正确顺序（每行一项）</span>
      <textarea
        class="if-input"
        rows="4"
        :value="(payload.items || []).join('\n')"
        @change="payload.items = ($event.target as HTMLTextAreaElement).value.split('\n').map((x) => x.trim()).filter(Boolean)"
      />
    </div>

    <!-- 连线 -->
    <div v-else-if="type === 'line_match'" class="if-field">
      <span>配对（左 → 右）</span>
      <div v-for="(p, i) in payload.pairs || []" :key="i" class="if-pair">
        <input v-model="p.left" class="if-input" placeholder="左项" />
        <span class="if-arrow">→</span>
        <input v-model="p.right" class="if-input" placeholder="右项" />
        <button class="if-del" type="button" @click="payload.pairs.splice(i, 1)">✕</button>
      </div>
      <button class="if-add" type="button" @click="payload.pairs.push({ left: '', right: '' })">+ 配对</button>
    </div>

    <!-- 简答 -->
    <template v-else-if="type === 'short_answer'">
      <label class="if-field">
        <span>参考答案</span>
        <textarea v-model="payload.reference" class="if-input" rows="3" />
      </label>
      <div class="if-field">
        <span>评分点</span>
        <div v-for="(r, i) in payload.rubric || []" :key="i" class="if-pair">
          <input v-model="r.point" class="if-input" placeholder="评分点描述" />
          <input v-model.number="r.score" class="if-input if-score" type="number" />
          <button class="if-del" type="button" @click="payload.rubric.splice(i, 1)">✕</button>
        </div>
        <button class="if-add" type="button" @click="payload.rubric.push({ point: '', score: 20 })">+ 评分点</button>
      </div>
    </template>

    <!-- 其他题型：JSON 兜底 -->
    <label v-else class="if-field">
      <span>题目内容（JSON）</span>
      <textarea v-model="jsonText" class="if-input if-json" rows="8" spellcheck="false" />
    </label>

    <label class="if-field">
      <span>解析</span>
      <textarea v-model="payload.explain" class="if-input" rows="2" placeholder="为什么这么选" />
    </label>
  </div>
</template>

<style scoped>
.if-wrap { display: flex; flex-direction: column; gap: 12px; }
.if-field { display: block; }
.if-field > span {
  display: block; font-size: 12px; color: #5b7382; margin-bottom: 5px;
}
.if-input {
  width: 100%; border: 1px solid #d7e3ea; border-radius: 8px;
  padding: 7px 10px; font-size: 13px; color: #12232e; background: #fbfdfe;
  outline: none; font-family: inherit; box-sizing: border-box;
}
.if-input:focus { border-color: #14b8a6; background: #fff; }
.if-opt { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.if-mark {
  width: 26px; height: 26px; flex: 0 0 26px; border-radius: 7px;
  border: 1px solid #d7e3ea; background: #fff; cursor: pointer;
  font-size: 11.5px; color: #5b7382;
}
.if-mark.on { background: #14b8a6; border-color: #14b8a6; color: #fff; }
.if-del {
  border: none; background: transparent; color: #c2410c;
  cursor: pointer; font-size: 12px; flex: 0 0 auto;
}
.if-add {
  border: 1px dashed #d7e3ea; background: #fff; border-radius: 7px;
  padding: 5px 12px; cursor: pointer; font-size: 12px; color: #46606f;
}
.if-row { display: flex; gap: 8px; }
.if-chip {
  border: 1px solid #d7e3ea; background: #fff; border-radius: 7px;
  padding: 6px 16px; cursor: pointer; font-size: 12.5px; color: #35505f;
}
.if-chip.on { background: #14b8a6; border-color: #14b8a6; color: #fff; }
.if-pair { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.if-arrow { color: #8ba3b1; flex: 0 0 auto; }
.if-score { width: 84px; flex: 0 0 84px; }
.if-json { font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px; }
</style>
