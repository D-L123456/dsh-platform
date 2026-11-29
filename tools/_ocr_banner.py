# -*- coding: utf-8 -*-
"""把 OCR 进度从"空态里"提到"顶部横幅"。

原来只在空态显示，导致：
  - 课程已有节点时，老师点了「识别整本」看不到任何进度，以为没生效；
  - 识别中想继续看图，进度条被图谱顶掉了。
"""
from pathlib import Path

p = Path("frontend/src/views/BookGraphView.vue")
s = p.read_text(encoding="utf-8")


def rep(a, b, cnt=1):
    global s
    assert s.count(a) == cnt, f"count={s.count(a)} for {a[:60]!r}"
    s = s.replace(a, b)


# 1) 顶部：importMsg 之后插入进度横幅
rep(
    '''    <p v-if="importMsg" class="bg-importmsg">{{ importMsg }}</p>''',
    '''    <p v-if="importMsg" class="bg-importmsg">{{ importMsg }}</p>

    <!-- 识别进度：常驻在页头下方。已有的图谱不该把进度条顶掉，
         老师点完"识别整本"要随时能看到跑到哪儿了。 -->
    <div v-if="ocr && ocr.status !== 'idle'" class="bg-banner" :class="'is-' + ocr.status">
      <div class="bg-banner-main">
        <span class="bg-banner-label">
          {{ ocrRunning ? '正在识别教材' : ocr.status === 'done' ? '教材识别完成' : '识别已停止' }}
        </span>
        <span class="bg-banner-msg">{{ ocr.msg }}</span>
      </div>
      <div class="bg-banner-bar"><i :style="{ width: ocrPct + '%' }" /></div>
      <b class="bg-banner-pct">{{ ocrPct }}%</b>
      <button v-if="ocrRunning" class="bg-banner-btn" type="button" @click="stopOcrFlow">暂停</button>
      <button
        v-else-if="ocr.status !== 'done'"
        class="bg-banner-btn" type="button" @click="startOcrFlow()"
      >继续</button>
      <button
        v-else-if="!rawNodes.length"
        class="bg-banner-btn is-primary" type="button" @click="applyStructure()"
      >生成图谱</button>
      <button v-else class="bg-banner-x" type="button" title="收起" @click="ocr = null">×</button>
    </div>''',
)

# 2) 空态里那块进度面板删掉（上面横幅已覆盖），只留启动按钮
rep(
    '''            <div v-if="ocr && ocr.status !== 'idle'" class="bg-ocr">
              <div class="bg-ocr-head">
                <span>{{ ocrRunning ? '正在识别' : ocr.status === 'done' ? '识别完成' : '已停止' }}</span>
                <b>{{ ocrPct }}%</b>
              </div>
              <div class="bg-ocr-bar"><i :style="{ width: ocrPct + '%' }" /></div>
              <p class="bg-ocr-msg">{{ ocr.msg }}</p>
              <div class="bg-ocr-acts">
                <button v-if="ocrRunning" class="bg-d-read bg-ghostbtn" type="button" @click="stopOcrFlow">
                  暂停
                </button>
                <button
                  v-else-if="ocr.status !== 'done'" class="bg-d-read"
                  type="button" @click="startOcrFlow()"
                >
                  继续识别
                </button>
                <button
                  v-else-if="!rawNodes.length" class="bg-d-read"
                  type="button" @click="applyStructure()"
                >
                  生成图谱
                </button>
              </div>
            </div>

            <div v-else class="bg-ocr-acts">''',
    '''            <div class="bg-ocr-acts">''',
)

# 3) 样式：横幅
rep(
    """/* OCR 进度块：空态里最重要的一块，给足宽度和对比度 */""",
    """/* OCR 顶部横幅：一行信息 + 一条细进度 + 一个动作 */
.bg-banner {
  display: flex; align-items: center; gap: 12px;
  margin: 0 0 10px; padding: 9px 14px;
  border: 1px solid var(--paper-400);
  border-left: 3px solid var(--brand);
  border-radius: var(--r-sm);
  background: var(--paper-50);
  font-size: 12px;
}
.bg-banner.is-done { border-left-color: var(--ok); }
.bg-banner.is-error { border-left-color: var(--danger); }
.bg-banner-main { display: flex; align-items: baseline; gap: 10px; min-width: 0; }
.bg-banner-label { font-weight: 600; color: var(--ink-900); white-space: nowrap; }
.bg-banner-msg {
  color: var(--ink-500); font-size: 11.5px;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.bg-banner-bar {
  flex: 1 1 120px; min-width: 80px; height: 4px;
  background: var(--paper-300); border-radius: var(--r-pill); overflow: hidden;
}
.bg-banner-bar i {
  display: block; height: 100%; background: var(--brand);
  border-radius: var(--r-pill); transition: width 0.6s var(--ease-out);
}
.bg-banner-pct {
  font-size: 12.5px; color: var(--brand); font-variant-numeric: tabular-nums;
  min-width: 34px; text-align: right;
}
.bg-banner-btn {
  padding: 4px 12px; border-radius: var(--r-sm); cursor: pointer;
  border: 1px solid var(--paper-400); background: var(--paper-50);
  color: var(--ink-700); font-family: inherit; font-size: 12px;
}
.bg-banner-btn:hover { border-color: var(--brand); color: var(--brand); }
.bg-banner-btn.is-primary {
  background: var(--brand); border-color: var(--brand); color: #fff; font-weight: 600;
}
.bg-banner-x {
  border: none; background: transparent; cursor: pointer;
  color: var(--ink-400); font-size: 16px; line-height: 1; padding: 0 2px;
}

/* OCR 进度块：空态里最重要的一块，给足宽度和对比度 */""",
)

p.write_text(s, encoding="utf-8")
print("ok, lines:", len(s.splitlines()))
