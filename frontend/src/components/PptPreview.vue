<script setup lang="ts">
/**
 * PPT 在线预览（纯前端解析 .pptx，不依赖后端转换服务）。
 *
 * 背景：旧版那个「课件 PPT」弹窗是写死的假内容（只有「▸ 内容建设中」一行），
 * 后来的版本又把点击改成 window.open —— 直接下载。两边都不是真预览。
 * 这里用 pptx-preview 在浏览器里把 .pptx 渲染成可翻页的幻灯片。
 *
 * 限制：只支持 .pptx（OOXML）。老的 .ppt 二进制格式无法解析，降级为下载。
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { init } from 'pptx-preview'
import api from '@/api/http'

const props = defineProps<{ url: string; title?: string }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const host = ref<HTMLElement | null>(null)
const loading = ref(true)
const error = ref('')
/** 下载进度 0~100；解析阶段是未知时长，进度条切到"滚动条纹" */
const percent = ref(0)
const phase = ref<'download' | 'parse'>('download')
const totalMB = ref('')
/** 转码后的 PDF 地址：有值就用浏览器原生 PDF 阅读器渲染（页数完整、可缩放、可跳页） */
const pdfUrl = ref('')
const converting = ref(false)

type Previewer = { preview: (buf: ArrayBuffer) => Promise<void> | void }
let previewer: Previewer | null = null

/**
 * 带进度的下载：19MB 的课件走 fetch 一等就是几秒，没有反馈很容易让人以为卡死。
 * 按 content-length 分块累加，把 0~88% 给下载，剩下留给解析。
 */
async function fetchWithProgress(url: string): Promise<ArrayBuffer> {
  const res = await fetch(url, { credentials: 'omit' })
  if (!res.ok) throw new Error(`读取文件失败（HTTP ${res.status}）`)
  const total = Number(res.headers.get('content-length') || 0)
  if (total > 0) totalMB.value = (total / 1024 / 1024).toFixed(1) + ' MB'

  if (!res.body || !total) {
    // 不支持流式读取或拿不到长度：退化为一次性读取
    const buf = await res.arrayBuffer()
    percent.value = 88
    return buf
  }

  const reader = res.body.getReader()
  const chunks: Uint8Array[] = []
  let received = 0
  for (;;) {
    const { done, value } = await reader.read()
    if (done) break
    if (value) {
      chunks.push(value)
      received += value.length
      percent.value = Math.min(88, Math.round((received / total) * 88))
    }
  }
  const merged = new Uint8Array(received)
  let offset = 0
  for (const c of chunks) {
    merged.set(c, offset)
    offset += c.length
  }
  return merged.buffer
}

function isLegacyPpt(url: string): boolean {
  return /\.ppt$/i.test(url.split('?')[0] || '')
}

function courseIdFromUrl(u: string): string {
  const m = String(u).match(/\/static\/uploads\/([^/]+)\//)
  return m ? m[1] : ''
}

/**
 * 优先让服务端用 PowerPoint 转 PDF。
 * 纯前端库（pptx-preview）在这类真实课件上只解析出前 2 页（29 页的 PPT），
 * 而且异常被吞掉；浏览器原生 PDF 阅读器页数完整、缩放翻页都现成。
 */
async function tryServerPdf(): Promise<boolean> {
  const cid = courseIdFromUrl(props.url)
  if (!cid) return false
  converting.value = true
  try {
    const { data } = await api.post(`/admin/${cid}/resources/to-pdf`, { url: props.url })
    if (data?.pdf_url) {
      pdfUrl.value = data.pdf_url
      return true
    }
  } catch {
    /* 转不了就走前端解析兜底 */
  } finally {
    converting.value = false
  }
  return false
}

async function render() {
  error.value = ''
  loading.value = true
  pdfUrl.value = ''
  if (!props.url || !host.value) return

  if (await tryServerPdf()) {
    loading.value = false
    return
  }

  if (isLegacyPpt(props.url)) {
    error.value = '旧版 .ppt 格式无法在线解析，请另存为 .pptx 后重新上传，或点右上角下载。'
    loading.value = false
    return
  }
  percent.value = 0
  phase.value = 'download'
  try {
    const buf = await fetchWithProgress(props.url)
    if (buf.byteLength < 1024) throw new Error('文件内容为空或已损坏')
    // 下载完，进入解析：这一步库不提供进度回调，进度条切成不确定态
    phase.value = 'parse'
    percent.value = 90
    host.value.innerHTML = ''
    previewer = init(host.value, { width: 960, height: 540, mode: 'slide' }) as Previewer
    await previewer.preview(buf)
    percent.value = 100
  } catch (e: any) {
    error.value = e?.message || '解析失败，可能不是标准的 .pptx 文件'
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void render()
})

// 切换课件时重新渲染（此时组件已挂载）
watch(() => props.url, () => {
  if (props.url) void render()
})

onBeforeUnmount(() => {
  previewer = null
  if (host.value) host.value.innerHTML = ''
})
</script>

<template>
  <div class="ppt-mask" @click.self="emit('close')">
    <div class="ppt-box">
      <header class="ppt-head">
        <div class="ppt-name">
          <span class="ppt-tag">课件</span>
          {{ title || 'PPT 预览' }}
        </div>
        <div class="ppt-ops">
          <a class="ppt-btn" :href="url" target="_blank" rel="noreferrer" download>下载原文件</a>
          <button class="ppt-btn ppt-close" type="button" @click="emit('close')">✕</button>
        </div>
      </header>

      <div class="ppt-body">
        <iframe v-if="pdfUrl" :src="pdfUrl" class="ppt-pdf" title="课件预览" />
        <div v-if="loading" class="ppt-state">
          <div class="ppt-progress">
            <div class="ppt-bar">
              <i
                class="ppt-bar-fill"
                :class="{ parsing: phase === 'parse' }"
                :style="phase === 'parse' ? undefined : { width: percent + '%' }"
              ></i>
            </div>
            <div class="ppt-progress-text">
              <template v-if="converting">
                正在转码课件…<span class="ppt-size">首次约 15 秒，之后秒开</span>
              </template>
              <template v-else-if="phase === 'download'">
                正在下载课件 <b>{{ percent }}%</b>
                <span v-if="totalMB" class="ppt-size">（{{ totalMB }}）</span>
              </template>
              <template v-else>
                正在解析幻灯片…
                <span v-if="totalMB" class="ppt-size">（{{ totalMB }}）</span>
              </template>
            </div>
          </div>
        </div>
        <div v-if="error" class="ppt-state ppt-error">
          <p>{{ error }}</p>
          <a :href="url" target="_blank" rel="noreferrer">直接打开文件 →</a>
        </div>
        <div ref="host" class="ppt-host" :class="{ hidden: loading || !!error }"></div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.ppt-mask {
  position: fixed;
  inset: 0;
  z-index: 3000;
  background: rgba(8, 20, 32, 0.72);
  backdrop-filter: blur(6px);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
}
.ppt-box {
  width: min(1040px, 96vw);
  height: min(760px, 92vh);
  display: flex;
  flex-direction: column;
  background: #0f1a24;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 14px;
  overflow: hidden;
  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.45);
}
.ppt-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 16px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.08);
  color: #e6f1f5;
  font-size: 13px;
}
.ppt-name {
  display: flex;
  align-items: center;
  gap: 8px;
  font-weight: 600;
}
.ppt-tag {
  font-size: 11px;
  padding: 2px 7px;
  border-radius: 5px;
  background: rgba(232, 163, 23, 0.18);
  color: #e8a317;
}
.ppt-ops {
  display: flex;
  align-items: center;
  gap: 8px;
}
.ppt-btn {
  font-size: 12px;
  padding: 5px 10px;
  border-radius: 6px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  background: transparent;
  color: #cfe3ea;
  cursor: pointer;
  text-decoration: none;
}
.ppt-btn:hover {
  background: rgba(255, 255, 255, 0.08);
}
.ppt-close {
  padding: 4px 9px;
}
.ppt-body {
  flex: 1;
  overflow: auto;
  position: relative;
  background: #16232e;
  display: flex;
  align-items: flex-start;
  justify-content: center;
}
/* 内嵌 PDF 阅读器自己会布局，必须占满整个区域，不能被 flex 居中压缩 */
.ppt-body:has(.ppt-pdf) {
  display: block;
}
.ppt-pdf {
  display: block;
  width: 100%;
  height: 100%;
  border: 0;
  background: #525659;
}
.ppt-host {
  width: 100%;
  padding: 12px 0 24px;
}
.ppt-host.hidden {
  display: none;
}
.ppt-state {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 10px;
  color: #9fb6c2;
  font-size: 13px;
  padding: 24px;
  text-align: center;
}
.ppt-progress {
  width: min(420px, 80%);
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.ppt-bar {
  position: relative;
  height: 6px;
  border-radius: 99px;
  background: rgba(255, 255, 255, 0.1);
  overflow: hidden;
}
.ppt-bar-fill {
  display: block;
  height: 100%;
  width: 0;
  border-radius: 99px;
  background: linear-gradient(90deg, #14b8a6, #4ec9b0);
  transition: width 0.2s ease;
}
/* 解析阶段时长不可知：改用滚动条纹表示"还在动" */
.ppt-bar-fill.parsing {
  width: 100%;
  background: repeating-linear-gradient(
    90deg,
    rgba(78, 201, 176, 0.35) 0 12px,
    rgba(78, 201, 176, 0.75) 12px 24px
  );
  background-size: 200% 100%;
  animation: ppt-stripe 1s linear infinite;
}
@keyframes ppt-stripe {
  from { background-position: 0 0; }
  to { background-position: -48px 0; }
}
.ppt-progress-text {
  font-size: 12px;
  color: #9fb6c2;
}
.ppt-progress-text b {
  color: #4ec9b0;
  font-variant-numeric: tabular-nums;
}
.ppt-size {
  color: #7c93a0;
}
.ppt-error a {
  color: #4ec9b0;
  text-decoration: underline;
}
</style>
