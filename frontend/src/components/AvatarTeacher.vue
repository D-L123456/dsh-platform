<script setup lang="ts">
/**
 * AI 学生：让学生当一次老师。
 *
 * 完全自包含（状态、请求、弹窗、样式都在这里），父页面只放一行：
 *   <AvatarTeacher :course-id="cid" />
 *
 * 这样即使这块出问题，也只影响自己，不会拖垮整页 —— 上一次就是往
 * CapabilityView 里硬塞弹窗，把整页模板搞崩了。
 */
import { ref } from 'vue'
import api from '@/api/http'

const props = defineProps<{ courseId: string }>()

const open = ref(false)
const loading = ref(false)
const data = ref<any>(null)
const explaining = ref('')
const checking = ref(false)
const result = ref<any>(null)

async function start() {
  open.value = true
  result.value = null
  explaining.value = ''
  loading.value = true
  try {
    const res = await api.post(`/growth/${props.courseId}/avatar/challenge`, {})
    data.value = res.data
  } catch (e: any) {
    open.value = false
    alert(e?.response?.data?.detail || '暂时没有可以让分身犯错的地方')
  } finally {
    loading.value = false
  }
}

async function submit() {
  if (!explaining.value.trim() || !data.value) return
  checking.value = true
  try {
    const res = await api.post(`/growth/${props.courseId}/avatar/teach`, {
      node_id: data.value.node_id,
      avatar_answer: data.value.avatar_answer,
      explanation: explaining.value,
    })
    result.value = res.data
  } catch (e: any) {
    alert(e?.response?.data?.detail || '判定失败，稍后再试')
  } finally {
    checking.value = false
  }
}

function retry() {
  result.value = null
  explaining.value = ''
}
</script>

<template>
  <div class="av-card">
    <div class="av-card-head">
      <span class="av-face">◕</span>
      <b>你的 AI 分身</b>
      <span class="av-tag">和你犯一样的错</span>
    </div>
    <p class="av-card-desc">
      它模仿你的错误思路答题。你能把它讲明白，才算真懂 —— 讲不清楚，它就一直错下去。
    </p>
    <button class="av-card-btn" type="button" @click="start">教教它 →</button>
  </div>

  <div v-if="open" class="av-mask" @click.self="open = false">
    <div class="av-modal">
      <header class="av-head">
        <b>教教你的分身</b>
        <button class="av-close" type="button" @click="open = false">关闭</button>
      </header>

      <div v-if="loading" class="av-loading">分身正在想……</div>

      <div v-else-if="data" class="av-body">
        <p class="av-node">知识点：{{ data.node_name }}</p>
        <p class="av-q">{{ data.question }}</p>

        <div class="av-bubble">
          <span class="av-who">分身</span>
          <p class="av-ans">我选：{{ data.avatar_answer }}</p>
          <p class="av-why">{{ data.avatar_reasoning }}</p>
        </div>

        <div v-if="!result" class="av-input-wrap">
          <label class="av-label">它错在哪？讲给它听：</label>
          <textarea
            v-model="explaining"
            class="av-input"
            rows="4"
            placeholder="别只说结论 —— 说清它为什么想错了、正确的是什么"
          />
          <button
            class="av-submit"
            type="button"
            :disabled="checking || !explaining.trim()"
            @click="submit"
          >{{ checking ? '分身在想…' : '讲完了，看它懂没懂' }}</button>
        </div>

        <div v-else class="av-result" :class="result.passed ? 'ok' : 'no'">
          <div class="av-result-head">
            <b>{{ result.passed ? '分身学会了' : '分身还没懂' }}</b>
            <span class="av-score">{{ result.score }}</span>
          </div>
          <p class="av-feedback">{{ result.feedback }}</p>
          <ul v-if="result.missing?.length" class="av-missing">
            <li v-for="(m, i) in result.missing" :key="i">还差：{{ m }}</li>
          </ul>
          <button class="av-retry" type="button" @click="retry">再讲一次</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.av-card {
  background: #fffdf7; border: 1px solid #e6dbc9; border-left: 3px solid #b5382c;
  border-radius: 4px; padding: 12px 14px 14px;
}
.av-card-head { display: flex; align-items: center; gap: 8px; margin-bottom: 6px; }
.av-face {
  width: 20px; height: 20px; border-radius: 50%;
  background: linear-gradient(140deg, #e8d3ae, #b5382c);
  color: #fffdf7; font-size: 11px; display: grid; place-items: center;
}
.av-card-head b { font-size: 12.5px; color: #3d2f22; }
.av-tag { font-size: 11px; color: #a8896a; margin-left: auto; }
.av-card-desc { font-size: 12px; color: #7a6a55; line-height: 1.6; margin: 0 0 10px; }
.av-card-btn {
  border: 1px solid #b5382c; background: #fffdf7; color: #b5382c;
  border-radius: 3px; padding: 5px 14px; font-size: 12px;
  cursor: pointer; font-family: inherit;
}
.av-card-btn:hover { background: #b5382c; color: #fffdf7; }

.av-mask {
  position: fixed; inset: 0; background: rgba(61, 47, 34, 0.38);
  display: flex; align-items: center; justify-content: center; z-index: 4000;
  backdrop-filter: blur(3px);
}
.av-modal {
  width: min(560px, 94vw); max-height: 88vh; overflow: auto;
  background: #fffdf7; border: 1px solid #d9c297; border-radius: 4px;
  box-shadow: 0 20px 50px rgba(61, 47, 34, 0.25);
}
.av-head {
  display: flex; align-items: center; justify-content: space-between;
  padding: 11px 16px; border-bottom: 1px solid #e6dbc9; font-size: 13.5px;
}
.av-head b { color: #3d2f22; }
.av-close {
  border: 1px solid #e6dbc9; background: #fffdf7; border-radius: 3px;
  padding: 3px 10px; font-size: 11.5px; cursor: pointer; color: #7a6a55; font-family: inherit;
}
.av-loading { padding: 44px; text-align: center; color: #8b7f6d; font-size: 12.5px; }
.av-body { padding: 14px 16px 16px; }
.av-node { font-size: 11.5px; color: #8b7f6d; margin: 0 0 8px; }
.av-q {
  font-size: 13px; line-height: 1.7; color: #2e2418; margin: 0 0 12px;
  padding: 10px 12px; background: #fdf9ef; border-left: 3px solid #d9c297;
}
.av-bubble { background: #f6f0e2; border-radius: 10px 10px 10px 2px; padding: 10px 12px; margin-bottom: 14px; }
.av-who { font-size: 10px; font-weight: 700; color: #b5382c; letter-spacing: 0.5px; display: block; margin-bottom: 4px; }
.av-ans { font-size: 12.5px; color: #3d2f22; margin: 0 0 4px; font-weight: 600; }
.av-why { font-size: 12px; color: #5b4a37; line-height: 1.65; margin: 0; }

.av-label { display: block; font-size: 11.5px; color: #8b7f6d; margin-bottom: 6px; }
.av-input {
  width: 100%; box-sizing: border-box; border: 1px solid #e6dbc9; border-radius: 3px;
  padding: 9px 11px; font-size: 12.5px; line-height: 1.7; color: #2e2418;
  background: #fffdf7; font-family: inherit; outline: none; resize: vertical;
}
.av-input:focus { border-color: #b5382c; }
.av-submit {
  width: 100%; margin-top: 10px; padding: 9px;
  background: #b5382c; border: 1px solid #b5382c; color: #fff6e6;
  border-radius: 3px; font-size: 12.5px; cursor: pointer; font-family: inherit; letter-spacing: 0.5px;
}
.av-submit:disabled { background: #f0e8da; border-color: #e6dbc9; color: #b5a184; cursor: default; }

.av-result { margin-top: 6px; padding: 12px 14px; border-radius: 4px; }
.av-result.ok { background: #f3f6e8; border: 1px solid #cfdda8; }
.av-result.no { background: #fbeceb; border: 1px solid #efc9c3; }
.av-result-head { display: flex; align-items: baseline; justify-content: space-between; margin-bottom: 6px; }
.av-result-head b { font-size: 13px; }
.av-result.ok .av-result-head b { color: #3b6d11; }
.av-result.no .av-result-head b { color: #a32d2d; }
.av-score { font-size: 22px; font-weight: 800; font-variant-numeric: tabular-nums; }
.av-result.ok .av-score { color: #3b6d11; }
.av-result.no .av-score { color: #a32d2d; }
.av-feedback { font-size: 12px; line-height: 1.7; color: #4a3a28; margin: 0 0 6px; }
.av-missing { margin: 0 0 8px; padding-left: 16px; }
.av-missing li { font-size: 11.5px; color: #8a3a2c; line-height: 1.7; }
.av-retry {
  border: 1px solid #d9c297; background: #fffdf7; border-radius: 3px;
  padding: 4px 12px; font-size: 11.5px; cursor: pointer; color: #7a6a55; font-family: inherit;
}
</style>
