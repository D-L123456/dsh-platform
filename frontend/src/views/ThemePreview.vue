<script setup lang="ts">
/**
 * 学生端视觉风格样张（10 种）。
 *
 * 同一道题、同一套 DOM 结构，只有 CSS 不同 —— 选定后只需换皮肤变量，不用重做页面。
 * 风格参考：macOS Big Sur（玻璃）、neumorphism.io（新拟物）、Apple 发布会 Bento、
 * Gumroad / neo-brutalism、GitHub Dark / warp.dev（终端）、Pico-8（像素）。
 */
import { ref } from 'vue'

const picked = ref('glass')

const themes = [
  { key: 'clean', no: '01', name: '清爽学院', tag: '克制耐看 · 改造最低', note: '正式课堂、家长会。学生不会觉得幼稚。' },
  { key: 'glass', no: '02', name: '玻璃拟态', tag: 'macOS / Win11 质感', note: '半透明磨砂，现代感强，适合投屏。' },
  { key: 'neon', no: '03', name: '霓虹赛博', tag: '最像游戏 · 夜间友好', note: '深色荧光，练习/竞赛模式最带感。' },
  { key: 'fun', no: '04', name: '活力闯关', tag: '明亮拟物 · 徽章感', note: '按钮有按压反馈，初高中生最讨喜。' },
  { key: 'bento', no: '05', name: 'Bento 拼贴', tag: '苹果发布会风', note: '卡片分区 + 大数字，信息密度高不显乱。' },
  { key: 'brutal', no: '06', name: '新粗野主义', tag: 'Gumroad 风 · 强对比', note: '粗黑边框 + 硬阴影，年轻人觉得"潮"。' },
  { key: 'book', no: '07', name: '书页知识卡', tag: '纸感 · 衬线 · 沉浸', note: '偏文科/大学课程，长时间阅读不累。' },
  { key: 'term', no: '08', name: '终端极客', tag: 'GitHub Dark / warp', note: '理工科极客感，敲命令式的作答体验。' },
  { key: 'pixel', no: '09', name: '像素复古', tag: 'Pico-8 / itch.io', note: '8-bit 游戏机质感，趣味性最强。' },
  { key: 'soft', no: '10', name: '新拟物', tag: 'neumorphism 柔和立体', note: '凹凸质感，安静、高级，适合低龄。' },
]
</script>

<template>
  <div class="tp-page">
    <header class="tp-head">
      <div>
        <h1 class="tp-title">学生端视觉风格样张 · 10 种</h1>
        <p class="tp-sub">同一道题、同一套结构，只有 CSS 不同。点一张标记选中，我再把它落到真实闯关页。</p>
      </div>
      <div class="tp-current">当前选中：{{ themes.find(t => t.key === picked)?.name }}</div>
    </header>

    <div class="tp-grid">
      <section
        v-for="t in themes"
        :key="t.key"
        class="tp-card"
        :class="[`v-${t.key}`, { on: picked === t.key }]"
        @click="picked = t.key"
      >
        <div class="tp-card-head">
          <span class="tp-name">{{ t.no }} {{ t.name }}</span>
          <span class="tp-tag">{{ t.tag }}</span>
        </div>

        <div class="tp-stage">
          <div class="sk-top">
            <span class="sk-badge">第 3 题 / 共 8 题</span>
            <span class="sk-extra">连答 ×4</span>
          </div>
          <div class="sk-bar"><i style="width: 38%"></i></div>
          <h3 class="sk-stem">下列各组对象中，能构成集合的是？</h3>
          <div class="sk-opt"><span class="sk-key">A</span><span class="sk-txt">接近 1 的所有实数</span></div>
          <div class="sk-opt on"><span class="sk-key">B</span><span class="sk-txt">本校高一年级的所有男生</span></div>
          <div class="sk-opt"><span class="sk-key">C</span><span class="sk-txt">著名的数学家</span></div>
          <button class="sk-btn">提交答案</button>
        </div>

        <p class="tp-note">{{ t.note }}</p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.tp-page {
  min-height: 100vh;
  background: #eef3f7;
  padding: 22px 26px 44px;
  font-family: -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
}
.tp-head {
  display: flex; align-items: flex-start; justify-content: space-between;
  gap: 20px; margin-bottom: 18px; max-width: 1400px;
}
.tp-title { font-size: 18px; margin: 0 0 4px; color: #12232e; }
.tp-sub { font-size: 12.5px; color: #6c8291; margin: 0; }
.tp-current {
  font-size: 12px; color: #1e4e8c; background: #fff;
  border: 1px solid #d7e3ea; border-radius: 8px; padding: 6px 12px; white-space: nowrap;
}

.tp-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr));
  gap: 16px; max-width: 1400px;
}
.tp-card {
  background: #fff; border: 1px solid #d7e3ea; border-radius: 14px;
  padding: 13px; cursor: pointer; transition: box-shadow 0.2s, transform 0.15s;
  min-width: 0;
}
.tp-card:hover { transform: translateY(-2px); box-shadow: 0 10px 26px rgba(18, 35, 46, 0.1); }
.tp-card.on { border-color: #14b8a6; box-shadow: 0 0 0 2px rgba(20, 184, 166, 0.3); }
.tp-card-head { display: flex; align-items: baseline; gap: 8px; margin-bottom: 9px; }
.tp-name { font-size: 13px; font-weight: 700; color: #12232e; white-space: nowrap; }
.tp-tag { font-size: 10.5px; color: #8ba3b1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tp-note { font-size: 11px; color: #7f97a6; margin: 9px 2px 0; line-height: 1.5; }

/* ============ 骨架（所有风格共用，只覆盖外观） ============ */
.tp-stage {
  border-radius: 12px; padding: 15px 14px;
}
.sk-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.sk-badge { font-size: 10.5px; padding: 2px 9px; border-radius: 99px; }
.sk-extra { font-size: 10.5px; opacity: 0; }
.sk-bar { height: 5px; border-radius: 99px; overflow: hidden; margin-bottom: 13px; }
.sk-bar i { display: block; height: 100%; border-radius: 99px; }
.sk-stem { font-size: 13.5px; margin: 0 0 11px; line-height: 1.55; }
.sk-opt {
  display: flex; align-items: center; gap: 9px;
  padding: 8px 11px; margin-bottom: 6px; font-size: 12.5px; min-width: 0;
}
.sk-key {
  width: 20px; height: 20px; flex: 0 0 20px; border-radius: 6px;
  display: grid; place-items: center; font-size: 10.5px;
}
.sk-txt { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.sk-btn {
  width: 100%; margin-top: 5px; padding: 9px; cursor: pointer;
  font-size: 12.5px; font-weight: 600; border: none;
}

/* ============ 01 清爽学院 ============ */
.v-clean .tp-stage { background: #fbfdfe; border: 1px solid #e2ecf2; }
.v-clean .sk-badge { background: #eef4f8; color: #46606f; }
.v-clean .sk-bar { background: #e9f1f6; }
.v-clean .sk-bar i { background: linear-gradient(90deg, #99d9d0, #14b8a6); }
.v-clean .sk-stem { color: #12232e; font-weight: 600; }
.v-clean .sk-opt { border: 1px solid #dbe7ee; border-radius: 9px; color: #35485a; background: #fff; }
.v-clean .sk-key { background: #eef4f8; color: #46606f; }
.v-clean .sk-opt.on { border-color: #1e4e8c; background: #eff5fb; color: #12232e; }
.v-clean .sk-opt.on .sk-key { background: #1e4e8c; color: #fff; }
.v-clean .sk-btn { background: #1e4e8c; color: #fff; border-radius: 9px; }

/* ============ 02 玻璃拟态 ============ */
.v-glass .tp-stage {
  background:
    radial-gradient(120% 100% at 0% 0%, #a5b4fc 0%, transparent 55%),
    radial-gradient(120% 100% at 100% 100%, #5eead4 0%, transparent 55%),
    #dbeafe;
  border: 1px solid rgba(255, 255, 255, 0.7);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.9);
}
.v-glass .sk-badge {
  background: rgba(255, 255, 255, 0.55); color: #334155;
  border: 1px solid rgba(255, 255, 255, 0.8);
}
.v-glass .sk-bar { background: rgba(255, 255, 255, 0.45); }
.v-glass .sk-bar i { background: linear-gradient(90deg, #6366f1, #14b8a6); }
.v-glass .sk-stem { color: #1e293b; font-weight: 600; }
.v-glass .sk-opt {
  background: rgba(255, 255, 255, 0.45);
  border: 1px solid rgba(255, 255, 255, 0.75);
  border-radius: 10px; color: #334155;
  backdrop-filter: blur(8px);
}
.v-glass .sk-key { background: rgba(255, 255, 255, 0.7); color: #475569; }
.v-glass .sk-opt.on {
  background: rgba(255, 255, 255, 0.85);
  border-color: rgba(99, 102, 241, 0.65);
  color: #1e293b;
  box-shadow: 0 4px 14px rgba(99, 102, 241, 0.2);
}
.v-glass .sk-opt.on .sk-key { background: #6366f1; color: #fff; }
.v-glass .sk-btn {
  background: rgba(30, 41, 59, 0.86); color: #fff; border-radius: 10px;
  backdrop-filter: blur(6px);
}

/* ============ 03 霓虹赛博 ============ */
.v-neon .tp-stage {
  background:
    radial-gradient(120% 90% at 10% 0%, rgba(34, 211, 238, 0.18), transparent 55%),
    radial-gradient(120% 90% at 100% 100%, rgba(168, 85, 247, 0.2), transparent 60%),
    #0a0f1c;
  border: 1px solid rgba(34, 211, 238, 0.35);
}
.v-neon .sk-badge {
  color: #67e8f9; border: 1px solid rgba(103, 232, 249, 0.5);
  border-radius: 4px; letter-spacing: 1.2px; text-shadow: 0 0 8px rgba(103, 232, 249, 0.65);
}
.v-neon .sk-extra { opacity: 1; color: #c4b5fd; text-shadow: 0 0 8px rgba(196, 181, 253, 0.6); }
.v-neon .sk-bar { background: rgba(255, 255, 255, 0.1); }
.v-neon .sk-bar i { background: linear-gradient(90deg, #22d3ee, #a855f7); box-shadow: 0 0 10px #22d3ee; }
.v-neon .sk-stem { color: #e6f4ff; font-weight: 600; }
.v-neon .sk-opt {
  border: 1px solid rgba(148, 190, 220, 0.22); border-radius: 8px;
  color: #bcd4e6; background: rgba(255, 255, 255, 0.03);
}
.v-neon .sk-key { border: 1px solid rgba(148, 190, 220, 0.4); color: #8fb6cf; }
.v-neon .sk-opt.on {
  border-color: #22d3ee; color: #eafcff; background: rgba(34, 211, 238, 0.1);
  box-shadow: 0 0 14px rgba(34, 211, 238, 0.3);
}
.v-neon .sk-opt.on .sk-key { background: #22d3ee; border-color: #22d3ee; color: #04202a; }
.v-neon .sk-btn {
  background: linear-gradient(180deg, rgba(34, 211, 238, 0.24), rgba(168, 85, 247, 0.22));
  border: 1px solid rgba(34, 211, 238, 0.65); border-radius: 8px;
  color: #d8fbff; letter-spacing: 0.6px; text-shadow: 0 0 8px rgba(216, 251, 255, 0.7);
}

/* ============ 04 活力闯关 ============ */
.v-fun .tp-stage { background: linear-gradient(180deg, #fffaf2, #fff4e2); border: 2px solid #ffe0b2; }
.v-fun .sk-badge {
  background: #fff0d6; color: #b45309;
  border: 1.5px dashed #fbbf24; border-radius: 99px; font-weight: 700;
}
.v-fun .sk-bar { background: #ffe8c7; height: 7px; }
.v-fun .sk-bar i { background: linear-gradient(90deg, #fbbf24, #f97316); }
.v-fun .sk-stem { color: #7c2d12; font-weight: 700; }
.v-fun .sk-opt { border: 2px solid #ffe0b2; border-radius: 12px; background: #fff; color: #7c4a2d; }
.v-fun .sk-key { background: #fff3e0; color: #c2410c; font-weight: 700; }
.v-fun .sk-opt.on {
  border-color: #f97316; background: #fff7ed; color: #7c2d12;
  box-shadow: 0 3px 0 #fdba74;
}
.v-fun .sk-opt.on .sk-key { background: #f97316; color: #fff; }
.v-fun .sk-btn {
  background: linear-gradient(180deg, #fb923c, #f97316); color: #fff;
  border-radius: 12px; font-weight: 800;
  box-shadow: 0 4px 0 #c2410c, 0 6px 14px rgba(249, 115, 22, 0.3);
}

/* ============ 05 Bento 拼贴 ============ */
.v-bento .tp-stage { background: #f5f5f7; border: 1px solid #e5e5ea; }
.v-bento .sk-top { gap: 8px; }
.v-bento .sk-badge {
  background: #fff; color: #1d1d1f; border-radius: 10px;
  padding: 4px 11px; font-weight: 600; box-shadow: 0 1px 2px rgba(0, 0, 0, 0.06);
}
.v-bento .sk-extra { opacity: 1; color: #1d1d1f; font-weight: 600; font-size: 11px; }
.v-bento .sk-bar { background: #fff; height: 6px; }
.v-bento .sk-bar i { background: #1d1d1f; }
.v-bento .sk-stem { color: #1d1d1f; font-weight: 600; letter-spacing: -0.2px; }
.v-bento .sk-opt {
  background: #fff; border-radius: 12px; border: 1px solid transparent;
  color: #1d1d1f; box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}
.v-bento .sk-key { background: #f5f5f7; color: #6e6e73; font-weight: 600; }
.v-bento .sk-opt.on {
  border-color: #0071e3; color: #0071e3;
  box-shadow: 0 2px 10px rgba(0, 113, 227, 0.16);
}
.v-bento .sk-opt.on .sk-key { background: #0071e3; color: #fff; }
.v-bento .sk-btn { background: #1d1d1f; color: #fff; border-radius: 12px; }

/* ============ 06 新粗野主义 ============ */
.v-brutal .tp-stage { background: #fef08a; border: 3px solid #000; border-radius: 4px; }
.v-brutal .sk-badge {
  background: #000; color: #fef08a; border-radius: 0; font-weight: 700;
  padding: 3px 10px;
}
.v-brutal .sk-bar { background: #fff; border: 2px solid #000; height: 10px; border-radius: 0; }
.v-brutal .sk-bar i { background: #f43f5e; border-radius: 0; }
.v-brutal .sk-stem {
  color: #000; font-weight: 800; font-size: 14px;
  text-transform: none; letter-spacing: -0.3px;
}
.v-brutal .sk-opt {
  border: 2.5px solid #000; border-radius: 0; background: #fff; color: #000;
  font-weight: 600; box-shadow: 3px 3px 0 #000;
}
.v-brutal .sk-key { background: #000; color: #fff; border-radius: 0; font-weight: 700; }
.v-brutal .sk-opt.on { background: #a5f3fc; box-shadow: 3px 3px 0 #000; }
.v-brutal .sk-opt.on .sk-key { background: #000; color: #a5f3fc; }
.v-brutal .sk-btn {
  background: #f43f5e; color: #fff; border: 2.5px solid #000; border-radius: 0;
  font-weight: 800; box-shadow: 4px 4px 0 #000; letter-spacing: 0.4px;
}

/* ============ 07 书页知识卡 ============ */
.v-book .tp-stage {
  background: #fffdf7; border: 1px solid #e6dbc9;
  box-shadow: inset 0 0 0 5px #fffdf7, inset 0 0 0 6px #efe6d6;
  font-family: Georgia, "Songti SC", "SimSun", serif;
}
.v-book .sk-badge { color: #8b6f4e; letter-spacing: 1px; border-radius: 0; padding-left: 0; }
.v-book .sk-bar { background: #f0e8da; }
.v-book .sk-bar i { background: #c9b79c; }
.v-book .sk-stem { color: #3d2f22; font-size: 14px; }
.v-book .sk-opt {
  border-bottom: 1px dotted #e4d8c6; border-radius: 0; padding: 7px 2px;
  color: #5b4a37; margin-bottom: 1px;
}
.v-book .sk-key { background: transparent; color: #a8896a; font-style: italic; }
.v-book .sk-opt.on { background: #fdf6e8; color: #3d2f22; }
.v-book .sk-opt.on .sk-key { color: #8b5e34; font-weight: 700; }
.v-book .sk-btn {
  background: #fdf8ee; color: #6b4f34; border: 1px solid #c9b79c;
  border-radius: 3px; letter-spacing: 1px; font-family: inherit;
}

/* ============ 08 终端极客 ============ */
.v-term .tp-stage {
  background: #0d1117; border: 1px solid #30363d; border-radius: 8px;
  font-family: ui-monospace, "Cascadia Code", Consolas, monospace;
}
.v-term .sk-badge {
  color: #7ee787; border: 1px solid #238636; border-radius: 3px;
  background: rgba(35, 134, 54, 0.12);
}
.v-term .sk-extra { opacity: 1; color: #79c0ff; font-size: 10.5px; }
.v-term .sk-bar { background: #21262d; height: 6px; border-radius: 2px; }
.v-term .sk-bar i { background: #7ee787; border-radius: 2px; }
.v-term .sk-stem { color: #c9d1d9; font-size: 12.5px; font-weight: 500; }
.v-term .sk-stem::before { content: '$ '; color: #7ee787; }
.v-term .sk-opt {
  border: 1px solid #30363d; border-radius: 5px; background: #161b22; color: #8b949e;
}
.v-term .sk-key { background: #21262d; color: #79c0ff; border-radius: 3px; }
.v-term .sk-opt.on {
  border-color: #7ee787; color: #c9d1d9; background: rgba(35, 134, 54, 0.14);
}
.v-term .sk-opt.on .sk-key { background: #238636; color: #fff; }
.v-term .sk-btn {
  background: #238636; color: #fff; border-radius: 5px;
  font-family: inherit; letter-spacing: 0.5px;
}

/* ============ 09 像素复古 ============ */
.v-pixel .tp-stage {
  background: #1a1c2c; border: 3px solid #ffcd75;
  border-radius: 0; font-family: ui-monospace, Consolas, monospace;
  image-rendering: pixelated;
}
.v-pixel .sk-badge {
  background: #ffcd75; color: #1a1c2c; border-radius: 0;
  font-weight: 700; letter-spacing: 0.8px;
}
.v-pixel .sk-bar { background: #29366f; border-radius: 0; height: 9px; }
.v-pixel .sk-bar i { background: #5fcde4; border-radius: 0; }
.v-pixel .sk-stem { color: #f4f4f4; font-weight: 700; font-size: 12.5px; letter-spacing: 0.3px; }
.v-pixel .sk-opt {
  background: #29366f; border: 2px solid #41a6f6; border-radius: 0;
  color: #94b0c2; font-size: 12px;
}
.v-pixel .sk-key { background: #41a6f6; color: #1a1c2c; border-radius: 0; font-weight: 700; }
.v-pixel .sk-opt.on { background: #ef7d57; border-color: #ffcd75; color: #1a1c2c; }
.v-pixel .sk-opt.on .sk-key { background: #ffcd75; color: #1a1c2c; }
.v-pixel .sk-btn {
  background: #38b764; color: #1a1c2c; border-radius: 0;
  border-bottom: 4px solid #257179; font-weight: 800;
}

/* ============ 10 新拟物 ============ */
.v-soft .tp-stage { background: #e8edf2; border: none; }
.v-soft .sk-badge {
  background: #e8edf2; color: #64748b;
  box-shadow: -2px -2px 4px #ffffff, 2px 2px 4px #cbd5e1;
}
.v-soft .sk-bar { background: #dde5ec; box-shadow: inset 1px 1px 3px #c3ced9; }
.v-soft .sk-bar i { background: linear-gradient(90deg, #a5b4fc, #818cf8); }
.v-soft .sk-stem { color: #475569; font-weight: 600; }
.v-soft .sk-opt {
  background: #e8edf2; border-radius: 12px; color: #64748b;
  box-shadow: -3px -3px 6px #ffffff, 3px 3px 6px #cbd5e1;
}
.v-soft .sk-key { background: #e8edf2; color: #64748b; box-shadow: inset -1px -1px 2px #fff, inset 1px 1px 2px #cbd5e1; }
.v-soft .sk-opt.on {
  color: #4338ca;
  box-shadow: inset -3px -3px 6px #ffffff, inset 3px 3px 6px #cbd5e1;
}
.v-soft .sk-opt.on .sk-key { background: #818cf8; color: #fff; box-shadow: none; }
.v-soft .sk-btn {
  background: #e8edf2; color: #4338ca; border-radius: 12px;
  box-shadow: -3px -3px 6px #ffffff, 3px 3px 6px #cbd5e1;
}
</style>
