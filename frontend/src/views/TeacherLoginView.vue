<template>
  <div class="tl-root">
    <header class="tl-head">
      <div class="tl-brand">
        <span class="tl-mark"><Presentation :size="19" :stroke-width="1.9" /></span>
        <div class="tl-brand-txt">
          <div class="tl-name">教师工作台</div>
          <div class="tl-sub">建课 · 出题 · 5C · 学情</div>
        </div>
      </div>
      <div class="tl-actions">
        <router-link class="tl-switch" to="/">
          <UserRound :size="14" :stroke-width="1.9" />
          学生端登录
        </router-link>
      </div>
    </header>

    <main class="tl-main">
      <section class="tl-intro">
        <p class="tl-eyebrow">教师端</p>
        <h1 class="tl-title">从知识图谱出发，<br />把一门课建成可运行、可诊断的课程</h1>
        <p class="tl-lede">
          导入教材抽出知识点 → 构筑能力图谱并关联知识点 → 编排关卡与任务 →
          AI 生成题目草稿、在题目列表就地放行 → 在看板上看班级与个人学情。每一步都可回溯。
        </p>

        <ol class="tl-steps">
          <li v-for="(s, i) in STEPS" :key="s.title">
            <span class="tl-step-no">{{ i + 1 }}</span>
            <div>
              <b>{{ s.title }}</b>
              <span>{{ s.desc }}</span>
            </div>
          </li>
        </ol>

        <p class="tl-meta">
          <span>教师账号登录</span><i />
          <span>学生请前往学生端</span>
        </p>
      </section>

      <aside class="tl-card">
        <div class="tl-card-head">
          <h2>教师登录</h2>
          <p>请使用学校分配的教师账号登录</p>
        </div>

        <div v-if="studentLoggedIn" class="tl-warn">
          <b>当前登录的是学生账号（{{ userStore.name }}）</b>
          <span>教师端只能使用教师账号。继续登录会替换当前身份。</span>
        </div>

        <LoginForm
          side="teacher"
          :show-title="false"
          :allow-register="false"
          :switch-note="false"
          :logged-in="teacherLoggedIn"
          :current-role="userStore.isLoggedIn ? userStore.role : ''"
          :current-name="userStore.name"
          @entered="onEntered"
        />

        <p class="tl-card-foot">
          登录即表示同意遵守学校信息安全管理规定；账号问题请联系教务处。
        </p>
      </aside>
    </main>

  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useUserStore } from '@/stores/user'
import LoginForm from '@/components/PortalLoginForm.vue'
import { Presentation, UserRound } from 'lucide-vue-next'

const userStore = useUserStore()

const STEPS = [
  { title: '知识图谱', desc: '导入教材自动分章抽知识点，画布直接浏览。' },
  { title: '能力图谱', desc: '写能力维度，知识点手动或 AI 匹配挂到能力下并配权重。' },
  { title: '关卡与任务', desc: '关卡 → 任务 → 闯关三级组织，每题挂知识点。' },
  { title: '出题与审核', desc: 'AI 生成草稿，教师逐题把关后才进入学生题库。' },
  { title: '学情看板', desc: '班级能力、闯关进度、5C 达成、题目质量一屏汇总。' },
]

const teacherLoggedIn = computed(
  () => userStore.isLoggedIn && userStore.role === 'teacher'
)
const studentLoggedIn = computed(
  () => userStore.isLoggedIn && userStore.role !== 'teacher'
)

function onEntered(_payload: { side: string }) {
  /* 登录成功后 LoginForm 直接跳 /teacher，这里无需额外处理 */
}
</script>

<style scoped>
.tl-root {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--paper-200);
  color: var(--ink-900);
  font-family: var(--font-sans);
}

/* ---------- 顶栏 ---------- */
.tl-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
  padding: 18px clamp(20px, 5vw, 56px);
  background: var(--paper-50);
  border-bottom: 1px solid var(--paper-400);
}
.tl-brand { display: flex; align-items: center; gap: 12px; }
.tl-mark {
  width: 36px; height: 36px;
  display: grid; place-items: center;
  border-radius: var(--r-sm);
  background: var(--ink-900);
  color: #fff;
}
.tl-name { font-size: 16px; font-weight: 700; letter-spacing: 0.3px; }
.tl-sub { font-size: 12px; color: var(--ink-500); margin-top: 2px; }

.tl-actions { display: flex; align-items: center; gap: 12px; }
.tl-status {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12px; color: var(--ink-500);
}
.tl-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--ok);
  box-shadow: 0 0 0 3px rgba(var(--ok-rgb), 0.16);
}
.tl-switch {
  display: inline-flex; align-items: center; gap: 6px;
  font-size: 12.5px; padding: 6px 12px;
  border: 1px solid var(--paper-400); border-radius: var(--r-sm);
  color: var(--ink-700); text-decoration: none; background: var(--paper-50);
  transition: border-color var(--dur-1) var(--ease-std), color var(--dur-1) var(--ease-std);
}
.tl-switch:hover { border-color: var(--brand); color: var(--brand); }

/* ---------- 主体 ---------- */
.tl-main {
  flex: 1;
  width: 100%;
  max-width: 1120px;
  margin: 0 auto;
  padding: clamp(28px, 6vh, 60px) clamp(20px, 5vw, 40px) 40px;
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(320px, 0.95fr);
  gap: clamp(32px, 6vw, 72px);
  /* 两栏垂直居中：登录卡不再贴顶，消除右下角空旷观感 */
  align-items: center;
  align-content: center;
}

.tl-eyebrow {
  margin: 0 0 14px;
  font-size: 12px; font-weight: 600; letter-spacing: 1.2px;
  color: var(--brand);
}
.tl-title {
  margin: 0 0 16px;
  font-size: clamp(24px, 2.6vw, 30px);
  line-height: 1.45;
  font-weight: 700;
  letter-spacing: 0.2px;
}
.tl-lede {
  margin: 0 0 26px;
  max-width: 35em;
  font-size: 13.5px; line-height: 1.85; color: var(--ink-500);
}

.tl-steps { list-style: none; margin: 0 0 26px; padding: 0; display: grid; gap: 14px; }
.tl-steps li { display: flex; gap: 11px; align-items: flex-start; }
.tl-step-no {
  width: 22px; height: 22px; flex: 0 0 22px;
  display: grid; place-items: center;
  border-radius: 50%;
  background: var(--paper-50); border: 1px solid var(--paper-400);
  color: var(--ink-500); font-size: 11.5px; font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.tl-steps b { display: block; font-size: 13.5px; font-weight: 600; margin-bottom: 2px; }
.tl-steps span { font-size: 12.5px; line-height: 1.7; color: var(--ink-500); }

.tl-meta {
  display: flex; align-items: center; gap: 10px;
  margin: 0; font-size: 12px; color: var(--ink-400);
}
.tl-meta i { width: 3px; height: 3px; border-radius: 50%; background: var(--paper-500); }

/* ---------- 登录卡 ---------- */
.tl-card {
  background: var(--paper-50);
  border: 1px solid var(--paper-400);
  border-radius: var(--r-md);
  box-shadow: var(--shadow-2);
  padding: 26px 24px 20px;
}
.tl-card-head h2 { margin: 0 0 6px; font-size: 17px; font-weight: 700; }
.tl-card-head p { margin: 0 0 18px; font-size: 12.5px; color: var(--ink-500); }
.tl-warn {
  display: flex; flex-direction: column; gap: 2px;
  margin: 0 0 14px; padding: 9px 12px;
  border-radius: var(--r-sm);
  background: var(--warn-soft);
  border: 1px solid rgba(var(--warn-rgb), 0.25);
}
.tl-warn b { font-size: 12px; color: var(--warn); font-weight: 600; }
.tl-warn span { font-size: 11.5px; color: var(--ink-500); line-height: 1.6; }
.tl-card-foot {
  margin: 16px 0 0;
  padding-top: 14px;
  border-top: 1px solid var(--paper-300);
  font-size: 11.5px; color: var(--ink-400); line-height: 1.6;
}

/* ---------- 页脚 ---------- */
.tl-foot {
  display: flex; align-items: center; justify-content: center; gap: 10px;
  padding: 18px;
  border-top: 1px solid var(--paper-400);
  background: var(--paper-50);
  font-size: 12px; color: var(--ink-400);
}
.tl-foot i { width: 3px; height: 3px; border-radius: 50%; background: var(--paper-500); }

@media (max-width: 900px) {
  .tl-main { grid-template-columns: 1fr; }
}
</style>
